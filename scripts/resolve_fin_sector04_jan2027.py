#!/usr/bin/env python3
"""FIN-SECTOR-04: offline issuance audit and January outcome resolver."""
import argparse,csv,hashlib,json,math,re,tempfile
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import census_fin_sector03_ciz as ciz
import census_fin_sector01 as source
import experiment_fin_sector01_momentum as model
import generate_fin_sector04_jan2027 as gen

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/"data/forecast-fin-sector-jan2027.json"
MANIFEST=ROOT/"data/forecast-fin-sector-jan2027-manifest.json"
RELEASE=ROOT/"data/fin-sector04-jan2027-outcome-source.json"
END=datetime(2027,2,1,tzinfo=timezone.utc)
TARGET=2027*12

def digest(raw):return hashlib.sha256(raw).hexdigest()
def timestamp(x):
    d=datetime.fromisoformat(x.replace("Z","+00:00"))
    if d.tzinfo is None:raise ValueError("Naive timestamp")
    return d

def require_sha(x,n=64):
    if not isinstance(x,str) or not re.fullmatch("[0-9a-f]{"+str(n)+"}",x):
        raise ValueError("Invalid digest or commit identifier")

def audit(raw,m):
    d=json.loads(raw)
    if gen.canonical(d)!=raw:raise ValueError("Noncanonical candidate")
    if m["status"]!="ISSUED_EXPERIMENTAL_UNRESOLVED" or m["candidate_sha256"]!=digest(raw):
        raise ValueError("Invalid issuance manifest")
    if m["candidate_file"]!=str(CANDIDATE.relative_to(ROOT)) or m["independently_notarized"] is not False:
        raise ValueError("Invalid publication claim")
    if d["schema"]!="idealab.psico.fin_sector04.jan2027.candidate.v1" or d["status"]!="CANDIDATE_REQUIRES_PUBLICATION_EVIDENCE" or d["protocol_issue"]!=196:
        raise ValueError("Invalid candidate schema")
    if (d["target_month"],d["target_start"],d["target_end"],d["feature_start"],d["feature_end"],d["feature_lag_months"],d["model"])!=("2027-01","2027-01-01","2027-01-31","2025-11","2026-10",3,"momentum12"):
        raise ValueError("Candidate scope changed")
    if d["outcomes_resolved"]!=0 or d["previous_forecasts_modified"]!=0 or d["demonstrated_predictive_skill"] is not False:
        raise ValueError("Unsupported candidate status")
    if d["publication_deadline_utc"]!="2027-01-01T00:00:00Z" or m["publication_deadline_utc"]!=d["publication_deadline_utc"]:
        raise ValueError("Deadline mismatch")
    obs,run,doc=map(timestamp,(d["source_observed_utc"],m["first_public_candidate_at_utc"],m["document_published_at_utc"]))
    if not obs<=run<=doc<gen.DEADLINE:raise ValueError("Publication chronology invalid")
    for k in ("candidate_run_head","first_document_commit"):require_sha(m[k],40)
    for k in ("candidate_run_id","candidate_job_id"):
        if not str(m[k]).isdigit() or int(m[k])<=0:raise ValueError("Missing run evidence")
    require_sha(d["source"]["sha256"])
    groups=d["ranking_tie_groups"];flat=[x for g in groups for x in g]
    if any(not g for g in groups) or sorted(flat)!=sorted(source.NAMES):raise ValueError("Invalid ranking")
    scores={name:-i for i,g in enumerate(groups) for name in g}
    expected=model.select(tuple(scores[name] for name in source.NAMES))
    if set(d["top3_weights"])!=set(source.NAMES) or set(d["reference_weights"])!=set(source.NAMES):
        raise ValueError("Invalid weights universe")
    for name,w in zip(source.NAMES,expected):
        if not math.isclose(d["top3_weights"][name],w,abs_tol=1e-14,rel_tol=0) or not math.isclose(d["reference_weights"][name],1/12,abs_tol=1e-14,rel_tol=0):
            raise ValueError("Frozen weights inconsistent with rank")
    return d,tuple(scores[name] for name in source.NAMES)

def outcome(raw,registry,now):
    if now.tzinfo is None or now<END:raise ValueError("January has not ended")
    if registry["status"]!="REVIEWED_FIRST_ELIGIBLE_JAN2027_RELEASE" or registry["first_release_independently_reviewed"] is not True:
        raise ValueError("No reviewed first-release evidence")
    observed=timestamp(registry["observed_utc"])
    if not END<=observed<=now:raise ValueError("Invalid outcome observation time")
    if registry["coverage_month"]!="2027-01" or registry["url"]!="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/12_Industry_Portfolios_CSV.zip":
        raise ValueError("Wrong official source or coverage")
    if not registry.get("release_evidence_url") or not registry.get("review_evidence_url"):
        raise ValueError("Missing first-release review references")
    require_sha(registry["sha256"])
    if digest(raw)!=registry["sha256"] or len(raw)!=registry["bytes"]:raise ValueError("Outcome archive mismatch")
    text,member=ciz.csv_text(raw)
    if member!=registry["csv_member"]:raise ValueError("CSV member mismatch")
    section=header=False;seen=set();prior=-1;result=None
    for row in csv.reader(io.StringIO(text)):
        c=tuple(x.strip() for x in row)
        if not section:
            if c and re.fullmatch(r"Average Value Weighted Returns\s*--\s*Monthly",c[0],re.I):section=True
            continue
        if not header:
            if not any(c):continue
            if c!=("",*source.NAMES):raise ValueError("Unexpected sector header")
            header=True;continue
        if not c or not re.fullmatch(r"[0-9]{6}",c[0]):
            if seen:break
            continue
        t=source.month(c[0])
        if t<=prior or len(c)!=13:raise ValueError("Invalid outcome calendar")
        seen.add(t);prior=t
        if t==TARGET:
            vals=[Decimal(x)/100 for x in c[1:]]
            if any(not x.is_finite() or x in (Decimal("-.9999"),Decimal("-9.99")) or x<=-1 for x in vals):
                raise ValueError("Invalid outcome return")
            result=tuple(float(x) for x in vals)
    if not seen or min(seen)!=1926*12+6 or set(seen)!=set(range(min(seen),prior+1)) or prior!=TARGET or result is None:
        raise ValueError("Expected complete first release ending January")
    return result

def score(d,ranks,actual):
    w=tuple(d["top3_weights"][name] for name in source.NAMES)
    base=tuple(d["reference_weights"][name] for name in source.NAMES)
    gross=math.fsum(a*b for a,b in zip(w,actual))
    ref=math.fsum(a*b for a,b in zip(base,actual))
    truth=model.select(actual)
    return {"status":"RESOLVED_SINGLE_EXPERIMENT_NO_SKILL_CLAIM","target_month":"2027-01",
        "gross_model_return":gross,"gross_reference_return":ref,"gross_active_return":gross-ref,
        "net_model_return_10bp_entry":.999*(1+gross)-1,"net_reference_return_10bp_entry":.999*(1+ref)-1,
        "net_active_return_10bp_entry":.999*(gross-ref),
        "top3_overlap_fraction":3*math.fsum(a*b for a,b in zip(w,truth)),
        "spearman":model.spearman(ranks,actual),"resolved_targets":1,
        "demonstrated_predictive_skill":False,"previous_forecasts_modified":0}

def self_test():
    v={t:tuple(i/100 for i in range(12)) for t in range(gen.START,gen.END+1)}
    meta={"url":"test","sha256":"0"*64,"bytes":1,"csv_member":"test.csv","feature_months_present":12,
          "last_available_month":"2026-10","feature_window_complete":True,"official_live_page_ciz_statement_verified":True}
    now=datetime(2026,12,3,tzinfo=timezone.utc)
    r=gen.census(meta,now);r.update(status="REVIEWED_JAN2027_SOURCE",source_run_id=1)
    d=gen.build(v,meta,r,now);raw=gen.canonical(d)
    m={"status":"ISSUED_EXPERIMENTAL_UNRESOLVED","candidate_sha256":digest(raw),
       "candidate_file":str(CANDIDATE.relative_to(ROOT)),"independently_notarized":False,
       "publication_deadline_utc":d["publication_deadline_utc"],"first_public_candidate_at_utc":now.isoformat(),
       "document_published_at_utc":now.isoformat(),"candidate_run_head":"a"*40,"first_document_commit":"b"*40,
       "candidate_run_id":1,"candidate_job_id":2}
    d,ranks=audit(raw,m)
    a=score(d,ranks,tuple(i/100 for i in range(12)))
    assert abs(a["gross_active_return"]-.045)<1e-12 and abs(a["top3_overlap_fraction"]-1)<1e-12
    assert a["spearman"]==1
    try:audit(raw,dict(m,document_published_at_utc="2027-01-01T00:00:00Z"))
    except ValueError:pass
    else:raise AssertionError("Late publication accepted")
    try:outcome(b"",{},now)
    except ValueError:pass
    else:raise AssertionError("Premature outcome accepted")
    print("Synthetic issuance hash, chronology, rank scoring, costs and future outcome gates passed")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true");p.add_argument("--outcome-archive",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return
    if not CANDIDATE.exists() or not MANIFEST.exists():
        if a.outcome_archive:raise ValueError("No issued candidate")
        print(json.dumps({"status":"AWAITING_ISSUANCE","resolved_targets":0}));return
    raw=CANDIDATE.read_bytes();d,ranks=audit(raw,json.loads(MANIFEST.read_text()))
    if not a.outcome_archive:
        print(json.dumps({"status":"ISSUANCE_BYTES_AND_CHRONOLOGY_AUDITED","resolved_targets":0,
                          "candidate_sha256":digest(raw),"external_receipts_require_review":True}));return
    now=datetime.now(timezone.utc)
    if now<END:raise ValueError("January has not ended")
    reg=json.loads(RELEASE.read_text())
    actual=outcome(a.outcome_archive.read_bytes(),reg,now)
    result=score(d,ranks,actual);result.update(candidate_sha256=digest(raw),outcome_source_sha256=reg["sha256"])
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=="__main__":main()
