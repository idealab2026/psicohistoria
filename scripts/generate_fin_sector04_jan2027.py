#!/usr/bin/env python3
"""FIN-SECTOR-04 issue 196: January 2027 source gate and candidate."""
import argparse,csv,hashlib,io,json,math,re
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import census_fin_sector03_ciz as ciz
import census_fin_sector01 as old
import experiment_fin_sector01_momentum as model

ROOT=Path(__file__).resolve().parents[1]
TARGET=2027*12
END=TARGET-3
START=TARGET-14
DEADLINE=datetime(2027,1,1,tzinfo=timezone.utc)
REGISTRY=ROOT/"data/fin-sector04-jan2027-source.json"

def clock(now):
    if now.tzinfo is None or now>=DEADLINE:raise ValueError("Publication deadline passed")

def parse(raw):
    text,member=ciz.csv_text(raw)
    section=header=False;seen=set();values={};prior=-1
    for row in csv.reader(io.StringIO(text)):
        c=tuple(x.strip() for x in row)
        if not section:
            if c and re.fullmatch(r"Average Value Weighted Returns\s*--\s*Monthly",c[0],re.I):section=True
            continue
        if not header:
            if not any(c):continue
            if c!=("",*old.NAMES):raise ValueError("Unexpected industry header")
            header=True;continue
        if not c or not re.fullmatch(r"[0-9]{6}",c[0]):
            if seen:break
            continue
        t=old.month(c[0])
        if t<=prior or len(c)!=13:raise ValueError("Invalid calendar or sector fields")
        prior=t;seen.add(t)
        if not START<=t<=END:continue
        v=[Decimal(x)/100 for x in c[1:]]
        if any(not x.is_finite() or x in (Decimal("-.9999"),Decimal("-9.99")) or x<=-1 for x in v):
            raise ValueError("Invalid feature return")
        values[t]=tuple(float(x) for x in v)
    if not seen or min(seen)!=1926*12+6:raise ValueError("Missing historical section")
    if set(seen)!=set(range(min(seen),prior+1)):raise ValueError("Incomplete source calendar")
    return values,{"csv_member":member,"last_available_month":month(prior),
        "feature_months_present":len(values),"feature_window_complete":set(values)==set(range(START,END+1))}

def month(t):return f"{t//12:04d}-{t%12+1:02d}"

def capture():
    page=old.get(ciz.PAGE);url=ciz.locate(page)["sector"];raw=old.get(url)
    values,meta=parse(raw)
    return values,{"url":url,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),
        "page_url":ciz.PAGE,"page_sha256":hashlib.sha256(page).hexdigest(),
        "official_live_page_ciz_statement_verified":True,**meta}

def census(meta,now):
    clock(now)
    return {"status":"SOURCE_READY_FOR_REVIEW" if meta["feature_window_complete"] else "BLOCKED_MISSING_FEATURE_MONTH",
        "observed_utc":now.isoformat(),"target_month":"2027-01","required_last_month":"2026-10",
        "source":meta,"ranking_computed":False,"new_forecasts":0,"modified_forecasts":0}

def build(values,meta,registry,now):
    clock(now)
    if registry.get("status")!="REVIEWED_JAN2027_SOURCE" or registry.get("ranking_computed") is not False:
        raise ValueError("No reviewed source-only registry")
    seen=datetime.fromisoformat(registry["observed_utc"].replace("Z","+00:00"))
    clock(seen)
    if seen>now or registry.get("target_month")!="2027-01":raise ValueError("Invalid registry chronology")
    if not meta["feature_window_complete"] or not meta["official_live_page_ciz_statement_verified"]:
        raise ValueError("Incomplete or unverified source")
    for k in ("url","sha256","bytes","csv_member","feature_months_present","last_available_month"):
        if meta[k]!=registry["source"][k]:raise ValueError("Pinned source mismatch: "+k)
    if set(values)!=set(range(START,END+1)):raise ValueError("Feature window not exact")
    score=model.scores(values,TARGET,12)
    order=sorted(set(score),reverse=True)
    groups=[[old.NAMES[i] for i,x in enumerate(score) if x==v] for v in order]
    w=model.select(score)
    if not math.isclose(sum(w),1.,abs_tol=1e-12):raise ValueError("Invalid basket weights")
    return {"schema":"idealab.psico.fin_sector04.jan2027.candidate.v1",
        "status":"CANDIDATE_REQUIRES_PUBLICATION_EVIDENCE","protocol_issue":196,
        "target_month":"2027-01","target_start":"2027-01-01","target_end":"2027-01-31",
        "publication_deadline_utc":"2027-01-01T00:00:00Z","feature_start":month(START),
        "feature_end":month(END),"feature_lag_months":3,"model":"momentum12",
        "ranking_tie_groups":groups,"top3_weights":dict(zip(old.NAMES,w)),
        "reference_weights":{k:1/12 for k in old.NAMES},
        "source":{k:meta[k] for k in ("url","sha256","bytes","csv_member")},
        "source_observed_utc":registry["observed_utc"],"source_registry_run_id":registry["source_run_id"],
        "outcomes_resolved":0,"demonstrated_predictive_skill":False,"previous_forecasts_modified":0}

def canonical(d):return (json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()

def self_test():
    v={t:tuple(i/100 for i in range(12)) for t in range(START,END+1)}
    meta={"url":"test","sha256":"0"*64,"bytes":1,"csv_member":"test.csv","feature_months_present":12,
          "last_available_month":"2026-10","feature_window_complete":True,"official_live_page_ciz_statement_verified":True}
    now=datetime(2026,12,3,tzinfo=timezone.utc)
    r=census(meta,now);r.update(status="REVIEWED_JAN2027_SOURCE",source_run_id=1)
    d=build(v,meta,r,now)
    assert d["ranking_tie_groups"][0]==[old.NAMES[-1]]
    assert sum(x>0 for x in d["top3_weights"].values())==3
    assert canonical(d)==canonical(build(v,meta,r,now))
    for vals,m,reg,date in [(v,meta,r,DEADLINE),(v,dict(meta,sha256="1"*64),r,now),(v,meta,{},now),
                             ({k:x for k,x in v.items() if k!=END},meta,r,now)]:
        try:build(vals,m,reg,date)
        except ValueError:pass
        else:raise AssertionError("Invalid source or time admitted")
    assert census(dict(meta,feature_window_complete=False),now)["status"]=="BLOCKED_MISSING_FEATURE_MONTH"
    print("Exact feature window, source pin, ranking, determinism and deadline tests passed")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true");p.add_argument("--candidate",action="store_true")
    a=p.parse_args()
    if a.self_test:self_test();return
    clock(datetime.now(timezone.utc))
    values,meta=capture();now=datetime.now(timezone.utc)
    if a.candidate:
        d=build(values,meta,json.loads(REGISTRY.read_text()),now);raw=canonical(d)
        print("FIN_SECTOR04_CANDIDATE_BEGIN");print(raw.decode().rstrip());print("FIN_SECTOR04_CANDIDATE_END")
        print("FIN_SECTOR04_SHA256="+hashlib.sha256(raw).hexdigest())
    else:print(json.dumps(census(meta,now),indent=2,allow_nan=False))

if __name__=="__main__":main()
