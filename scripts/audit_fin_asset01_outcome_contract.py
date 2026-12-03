#!/usr/bin/env python3
"""FIN-ASSET-01 normalized monthly security-level outcome gate; no vendor download."""
import argparse,csv,hashlib,io,json,re
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path

FIELDS=("security_id","target_month","eligible_at_origin","eligibility_observed_utc",
        "outcome_status","total_return","outcome_observed_utc")
STATES={"OBSERVED","DELISTED_RESOLVED","MISSING","DELISTED_UNRESOLVED"}
MAX=2_000_000_000

def month(s):
    if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",s):raise ValueError("Invalid month")
    y,m=map(int,s.split("-"));return datetime(y,m,1,tzinfo=timezone.utc)

def ts(s):
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    if d.tzinfo is None:raise ValueError("Missing timezone")
    return d

def next_month(d):
    return datetime(d.year+(d.month==12),d.month%12+1,1,tzinfo=timezone.utc)

def sha(s):
    return isinstance(s,str) and re.fullmatch(r"[a-f0-9]{64}",s) is not None

def validate(stream,manifest,now):
    if manifest.get("status")!="REVIEWED_SECURITY_SOURCE_CONTRACT":
        raise ValueError("Missing reviewed source contract")
    for k in ("vendor","dataset","release_id","rights_review_ref","universe_review_ref",
              "permanent_id_definition","total_return_definition","delisting_policy"):
        if not isinstance(manifest.get(k),str) or not manifest[k].strip():raise ValueError("Missing "+k)
    for k in ("historical_universe_reviewed","corporate_actions_reviewed","terminal_proceeds_reviewed",
              "redistribution_policy_reviewed","historical_timestamp_reviewed"):
        if manifest.get(k) is not True:raise ValueError("Review gate "+k)
    first,last=month(manifest["first_month"]),month(manifest["last_month"])
    if first>last or next_month(last)>now:raise ValueError("Invalid coverage")
    counts=manifest["expected_eligible_by_month"]
    expected={};d=first
    while d<=last:
        key=d.strftime("%Y-%m")
        n=counts.get(key)
        if type(n)!=int or n<=0:raise ValueError("Missing independent universe count")
        expected[key]=n;d=next_month(d)
    if set(expected)!=set(counts):raise ValueError("Unexpected universe count months")
    reader=csv.DictReader(stream)
    if tuple(reader.fieldnames or ())!=FIELDS:raise ValueError("Unexpected normalized schema")
    seen=set();eligible=Counter();states=Counter();per_month=defaultdict(Counter)
    for row in reader:
        if None in row or any(v is None for v in row.values()):raise ValueError("Malformed row")
        sid=row["security_id"];key=row["target_month"];d=month(key)
        if not sid or sid!=sid.strip() or len(sid)>128 or not first<=d<=last:raise ValueError("Invalid security or month")
        if (sid,key) in seen:raise ValueError("Duplicate security-month")
        seen.add((sid,key))
        if row["eligible_at_origin"] not in ("0","1"):raise ValueError("Invalid eligibility")
        if ts(row["eligibility_observed_utc"])>=d:raise ValueError("Eligibility uses future information")
        if row["eligible_at_origin"]=="0":
            # Ineligible securities cannot enter the evaluation panel.
            if row["outcome_status"] or row["total_return"] or row["outcome_observed_utc"]:
                raise ValueError("Ineligible outcome attached")
            continue
        eligible[key]+=1;state=row["outcome_status"]
        if state not in STATES:raise ValueError("Unknown outcome state")
        states[state]+=1;per_month[key][state]+=1
        if not next_month(d)<=ts(row["outcome_observed_utc"])<=now:
            raise ValueError("Outcome observation chronology invalid")
        if state in ("OBSERVED","DELISTED_RESOLVED"):
            r=Decimal(row["total_return"])
            if not r.is_finite() or r< -1:raise ValueError("Invalid total return")
        elif row["total_return"]!="":raise ValueError("Missing outcome cannot be imputed")
    if dict(eligible)!=expected:raise ValueError("Eligible universe counts do not reconcile")
    missing=states["MISSING"]+states["DELISTED_UNRESOLVED"]
    return {"status":"NORMALIZED_OUTCOME_CONTRACT_PASSED" if missing==0 else "BLOCKED_UNRESOLVED_OUTCOMES",
            "eligible_security_months":sum(eligible.values()),"months":len(expected),
            "outcome_state_counts":{k:states[k] for k in sorted(STATES)},
            "months_with_unresolved_outcomes":sum(x["MISSING"]+x["DELISTED_UNRESOLVED"]>0 for x in per_month.values()),
            "independent_source_review_required":True,"labels_generated":0,"new_forecasts":0,"modified_forecasts":0}

def self_test():
    m={"status":"REVIEWED_SECURITY_SOURCE_CONTRACT","first_month":"2020-01","last_month":"2020-01",
       "expected_eligible_by_month":{"2020-01":2}}
    for k in ("vendor","dataset","release_id","rights_review_ref","universe_review_ref",
              "permanent_id_definition","total_return_definition","delisting_policy"):m[k]="synthetic"
    for k in ("historical_universe_reviewed","corporate_actions_reviewed","terminal_proceeds_reviewed",
              "redistribution_policy_reviewed","historical_timestamp_reviewed"):m[k]=True
    head=",".join(FIELDS)+"\n"
    a="A,2020-01,1,2019-12-31T12:00:00Z,OBSERVED,0.1,2020-02-02T00:00:00Z\n"
    b="B,2020-01,1,2019-12-31T12:00:00Z,DELISTED_RESOLVED,-1,2020-02-02T00:00:00Z\n"
    now=datetime(2026,12,3,tzinfo=timezone.utc)
    assert validate(io.StringIO(head+a+b),m,now)["status"]=="NORMALIZED_OUTCOME_CONTRACT_PASSED"
    missing=b.replace("DELISTED_RESOLVED,-1","DELISTED_UNRESOLVED,")
    assert validate(io.StringIO(head+a+missing),m,now)["status"]=="BLOCKED_UNRESOLVED_OUTCOMES"
    for bad in (head+a,head+a+a,head+a+b.replace("2019-12-31","2020-01-01"),head+a+b.replace("DELISTED_RESOLVED,-1","MISSING,0")):
        try:validate(io.StringIO(bad),m,now)
        except ValueError:pass
        else:raise AssertionError("Invalid panel accepted")
    print("Universe reconciliation, duplicate keys, chronology, delisting and missing outcome tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true")
    p.add_argument("--panel",type=Path);p.add_argument("--manifest",type=Path);a=p.parse_args()
    if a.self_test:self_test();return
    if not a.panel or not a.manifest:raise ValueError("Local licensed panel and reviewed manifest required")
    m=json.loads(a.manifest.read_text())
    if not sha(m.get("panel_sha256")) or a.panel.stat().st_size>MAX:raise ValueError("Invalid panel hash or size")
    h=hashlib.sha256()
    with a.panel.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    if h.hexdigest()!=m["panel_sha256"]:raise ValueError("Panel digest mismatch")
    with a.panel.open(encoding="utf-8",newline="") as f:
        report=validate(f,m,datetime.now(timezone.utc))
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=="__main__":main()
