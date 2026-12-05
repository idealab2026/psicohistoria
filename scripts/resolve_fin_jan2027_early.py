#!/usr/bin/env python3
"""FIN-JAN2027-RESOLUTION issue 209: reviewed first release only."""
import argparse,csv,hashlib,io,json,math,re,zipfile,sys
from contextlib import redirect_stdout
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlparse
import experiment_fin01_monthly_downside as monthly
import experiment_fin01_volatility as daily
import audit_fin_jan2027_early_issuance as audit
from resolve_fin_dec2026 import score_month,score_daily

ROOT=Path(__file__).resolve().parents[1]
END=datetime(2027,2,1,tzinfo=timezone.utc)
TARGET=monthly.month_index("202701")
URLS={"monthly":"https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip",
      "daily":"https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip"}
FILE=audit.FILE
SHA=audit.SHA
LIMITS={"monthly":monthly.LIMIT,"daily":daily.LIMIT}

def stamp(s):
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    if d.tzinfo is None:raise ValueError("Timezone required")
    return d

def clock(now):
    if now.tzinfo is None or now<END:raise ValueError("Target month not complete")

def evidence_url(s):
    p=urlparse(s)
    if p.scheme!="https" or not p.hostname or p.username or p.password:
        raise ValueError("Public evidence URL required")

def registry_gate(kind,reg,raw,now):
    clock(now)
    if reg.get("status")!="REVIEWED_FIRST_ELIGIBLE_JAN2027_RELEASE" or reg.get("kind")!=kind or reg.get("target_month")!="2027-01":
        raise ValueError("No matching reviewed first-release registry")
    if reg.get("outcome_extracted") is not False or reg.get("first_eligible_release_verified") is not True or reg.get("independent_source_review") is not True:
        raise ValueError("Missing evidentiary review")
    for k in ("release_evidence_url","independent_review_evidence_url"):evidence_url(reg[k])
    released,observed,reviewed=[stamp(reg[k]) for k in ("release_utc","observed_utc","reviewed_utc")]
    if not END<=released<=observed<=reviewed<=now:raise ValueError("Invalid source chronology")
    if reg.get("url")!=URLS[kind] or reg.get("bytes")!=len(raw) or not 0<len(raw)<=LIMITS[kind]:
        raise ValueError("Source identity mismatch")
    if reg.get("sha256")!=hashlib.sha256(raw).hexdigest():raise ValueError("Source hash mismatch")
    last=reg["last_month"]
    if not re.fullmatch(r"[0-9]{6}",last) or monthly.month_index(last)<TARGET:
        raise ValueError("Incomplete target month")
    if kind=="daily":
        if reg.get("independent_calendar_review") is not True:raise ValueError("No independent calendar review")
        evidence_url(reg["calendar_evidence_url"])
        dates=reg["expected_trading_dates"]
        if not isinstance(dates,list) or not 15<=len(dates)<=23 or dates!=sorted(set(dates)):
            raise ValueError("Invalid reviewed calendar")
        for d in dates:
            if not re.fullmatch(r"202701[0-9]{2}",d) or datetime.strptime(d,"%Y%m%d").weekday()>4:
                raise ValueError("Invalid trading date")
    return True

def check_dates(raw,member,expected):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text=z.read(member).decode("utf-8-sig")
    actual=[]
    for row in csv.reader(io.StringIO(text)):
        if row and re.fullmatch(r"202701[0-9]{2}",row[0].strip()):
            actual.append(row[0].strip())
    if actual!=expected:raise ValueError("Daily target coverage differs from reviewed exchange calendar")

def resolve(kind,raw,reg,now):
    registry_gate(kind,reg,raw,now)
    with redirect_stdout(sys.stderr):
        audit.run()
    d=json.loads((ROOT/FILE).read_bytes())
    if kind=="monthly":
        v,member=monthly.parse(raw,reg["last_month"])
        if member!=reg["csv_member"]:raise ValueError("CSV member mismatch")
        out=score_month(v[TARGET],d["downside"]["probabilities"])
    else:
        v,meta=daily.parse(raw,reg["last_month"],complete_through="202701")
        member=meta["csv_member"]
        if member!=reg["csv_member"]:raise ValueError("CSV member mismatch")
        check_dates(raw,member,reg["expected_trading_dates"])
        out=score_daily(v[TARGET],d["volatility"]["variance_forecasts"])
    return {"status":"RESOLVED_EXPERIMENTAL_SINGLE_OUTCOME","kind":kind,"target_month":"2027-01",
        "candidate_sha256":SHA,"source_sha256":reg["sha256"],
        "source_registry":reg,"evaluated_utc":now.isoformat(),
        "result":out,"outcomes_resolved":1,"demonstrated_predictive_skill":False,
        "previous_forecasts_modified":0,"independent_review_claim_from_registry_not_verified_by_code":True}

def self_test():
    from copy import deepcopy
    now=datetime(2027,3,1,tzinfo=timezone.utc);raw=b"synthetic"
    reg={"status":"REVIEWED_FIRST_ELIGIBLE_JAN2027_RELEASE","kind":"monthly","target_month":"2027-01",
       "outcome_extracted":False,"first_eligible_release_verified":True,"independent_source_review":True,
       "release_evidence_url":"https://example.org/release","independent_review_evidence_url":"https://example.org/review",
       "release_utc":"2027-02-26T00:00:00Z","observed_utc":"2027-02-26T01:00:00Z","reviewed_utc":"2027-02-27T00:00:00Z",
       "url":URLS["monthly"],"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"last_month":"202701"}
    assert registry_gate("monthly",reg,raw,now)
    for r,b,t in [(reg,raw,END.replace(year=2026)),(reg,b"changed",now),
                  (dict(reg,first_eligible_release_verified=False),raw,now),
                  (dict(reg,last_month="202612"),raw,now),
                  (dict(reg,reviewed_utc="2027-03-02T00:00:00Z"),raw,now)]:
        try:registry_gate("monthly",r,b,t)
        except ValueError:pass
        else:raise AssertionError("Invalid source admitted")
    a=score_month(-.05,{m:.2 for m in monthly.MODELS})
    assert a["event"]==1 and math.isclose(a["scores"]["recent"]["brier"],.64)
    assert score_month(-.049,{m:.2 for m in monthly.MODELS})["event"]==0
    a=score_daily(.01,{m:.01 for m in daily.MODELS})
    assert a["scores"]["har_proxy"]=={"qlike":0.,"absolute_volatility_error":0.}
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:z.writestr("x.csv","20270101,0,0,0,0\n20270102,0,0,0,0\n")
    check_dates(buf.getvalue(),"x.csv",["20270101","20270102"])
    try:check_dates(buf.getvalue(),"x.csv",["20270101"])
    except ValueError:pass
    else:raise AssertionError("Incomplete calendar accepted")
    print("Synthetic chronology, source hash, first-release review, exact calendar and score tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true")
    p.add_argument("--kind",choices=URLS);p.add_argument("--archive",type=Path);p.add_argument("--registry",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return
    now=datetime.now(timezone.utc);clock(now)
    if not a.kind or not a.archive or not a.registry:p.error("Reviewed registry and exact archive required")
    if a.archive.stat().st_size>LIMITS[a.kind]:raise ValueError("Archive too large")
    result=resolve(a.kind,a.archive.read_bytes(),json.loads(a.registry.read_text()),now)
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=="__main__":main()
