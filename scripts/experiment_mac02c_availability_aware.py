#!/usr/bin/env python3
"""MAC-02C availability-aware, outcome-blind GDP feature calendar."""
import json,sys
from collections import Counter
from pathlib import Path
from experiment_mac02_real_gdp import capture,parse_gdp,quarter,end_vintage,qname,name,predict,summary,SHA,coverage
from experiment_mac02b_uniform_vintage import resolution,audit as audit_b,origin as origin_b
ROOT=Path(__file__).resolve().parents[1]
FIRST=quarter(1970,1)
LAST=quarter(2024,4)

def select_vintage(panel,q):
    for v in range(end_vintage(q-1),end_vintage(q-1)-3,-1):
        if all(t in panel[v] for t in (q-2,q-3,q-6)):return v
    raise ValueError("No complete preceding-quarter vintage: "+qname(q))

def feature(panel,q,v):
    if not end_vintage(q-1)-2<=v<=end_vintage(q-1):raise ValueError("Feature outside origin window")
    x=panel[v];end=q-2
    g1=x[end]/x[end-1]-1;g4=x[end]/x[end-4]-1
    return int(g1<0),int(g1<g4/4)

def target(panel,q):
    x=panel[resolution(q)]
    return int(x[q]<x[q-1])

def forecast(panel,q):
    train=[(feature(panel,o,select_vintage(panel,o)),target(panel,o)) for o in range(FIRST,q-2)]
    if resolution(q-3)>=end_vintage(q-1) or resolution(q-2)<=end_vintage(q-1):
        raise ValueError("Temporal convention mismatch")
    return predict(train,feature(panel,q,select_vintage(panel,q)))

def audit(panel):
    missing_features=[];missing_resolution=[];fallbacks=[];counts=Counter()
    for q in range(FIRST,LAST+1):
        try:
            v=select_vintage(panel,q)
            offset=end_vintage(q-1)-v
            counts[str(offset)]+=1
            if offset:fallbacks.append({"target_quarter":qname(q),"selected_vintage":name(v),"months_older":offset})
        except ValueError:missing_features.append(qname(q))
        for t in (q,q-1):
            if t not in panel[resolution(q)]:missing_resolution.append({"target_quarter":qname(q),"missing_observation":qname(t)})
    return {"target_quarters_checked":LAST-FIRST+1,"selected_offsets":dict(counts),"fallbacks":fallbacks,
            "missing_features":missing_features,"missing_resolution":missing_resolution}

def evaluate(panel):
    rows=[(q,target(panel,q),forecast(panel,q)) for q in range(quarter(1990,1),LAST+1)]
    report=summary(rows)
    report["periods"]={f"{a}-{b}":summary([row for row in rows if a<=row[0]//4<=b]) for a,b in [(1990,2004),(2005,2014),(2015,2024)]}
    report["years"]={str(y):summary([row for row in rows if row[0]//4==y]) for y in range(1990,2025)}
    return report

def run():
    book,meta=capture("routput")
    try:
        if meta["sha256"]!=SHA or meta["bytes"]!=701567:raise ValueError("Frozen GDP source changed")
        p,_=parse_gdp(book)
        old=json.loads((ROOT/"data/mac02a-coverage-blocked.json").read_text())
        if coverage(p)!=old["coverage"]:raise ValueError("Original coverage evidence changed")
        del p
        vintages={v for q in range(FIRST,LAST+1) for v in (origin_b(q),resolution(q))}
        p,_=parse_gdp(book,required=vintages)
        old=json.loads((ROOT/"data/mac02b-coverage-blocked.json").read_text())
        if audit_b(p)!=old["coverage"]:raise ValueError("Alternative coverage evidence changed")
        del p
        vintages={v for q in range(FIRST,LAST+1) for v in (*range(end_vintage(q-1)-2,end_vintage(q-1)+1),resolution(q))}
        panel,structure=parse_gdp(book,required=vintages)
        a=audit(panel)
        print("MAC02C_COVERAGE_BEGIN",flush=True)
        print(json.dumps(a,sort_keys=True,indent=2))
        print("MAC02C_COVERAGE_END",flush=True)
        if a["missing_features"] or a["missing_resolution"]:raise ValueError("Availability-aware coverage blocked")
        results=evaluate(panel)
    finally:book.close()
    return {"status":"RETROSPECTIVE_AVAILABILITY_AWARE_AFTER_COVERAGE_FAILURES_NOT_PROSPECTIVE",
        "source_sha256":SHA,"source_bytes":701567,"structure":structure,"coverage":a,
        "endpoint":"QUARTERLY_REAL_GDP_CONTRACTION_SECOND_FOLLOWING_QUARTER_FIRST_MONTH_VINTAGE",
        "origin_convention":"PREVIOUS_QUARTER_END_LATEST_COMPLETE_VINTAGE","primary_model":"joint","primary_reference":"recent",
        "original_benchmark_status":"BLOCKED_PREREGISTERED_COVERAGE","alternative_benchmark_status":"BLOCKED_PREREGISTERED_COVERAGE",
        "results":results,"new_forecasts":0,"modified_forecasts":0}
if __name__=="__main__":
    print("MAC02C_GDP_BEGIN",flush=True)
    report=run()
    if "--check" in sys.argv and report!=json.loads((ROOT/"data/mac02c-availability-aware.json").read_text()):
        raise ValueError("Frozen GDP benchmark changed")
    print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
    print("MAC02C_GDP_END",flush=True)
