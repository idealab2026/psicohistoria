#!/usr/bin/env python3
"""MAC-02B uniform alternative calendar; MAC-02A remains blocked."""
import json
from pathlib import Path
from experiment_mac02_real_gdp import capture,parse_gdp,quarter,end_vintage,qname,name,predict,summary,SHA,coverage
ROOT=Path(__file__).resolve().parents[1]
FIRST=quarter(1970,1)
LAST=quarter(2024,4)

def origin(q):return end_vintage(q-1)-1
def resolution(q):return end_vintage(q+2)-2

def features(panel,q):
    x=panel[origin(q)];end=q-2
    g1=x[end]/x[end-1]-1;g4=x[end]/x[end-4]-1
    return int(g1<0),int(g1<g4/4)

def target(panel,q):
    x=panel[resolution(q)]
    return int(x[q]<x[q-1])

def forecast(panel,q):
    train=[(features(panel,o),target(panel,o)) for o in range(FIRST,q-2)]
    if resolution(q-3)>=origin(q) or resolution(q-2)<origin(q):
        raise ValueError("Temporal convention mismatch")
    return predict(train,features(panel,q))

def audit(panel):
    missing_features=[];missing_resolution=[]
    for q in range(FIRST,LAST+1):
        for v,obs,missing in ((origin(q),(q-2,q-3,q-6),missing_features),(resolution(q),(q,q-1),missing_resolution)):
            for t in obs:
                if t not in panel[v]:missing.append({"target_quarter":qname(q),"vintage":name(v),"missing_observation":qname(t)})
    return {"target_quarters_checked":LAST-FIRST+1,"missing_features":missing_features,"missing_resolution":missing_resolution}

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
        vintages={v for q in range(FIRST,LAST+1) for v in (origin(q),resolution(q))}
        panel,structure=parse_gdp(book,required=vintages)
        a=audit(panel)
        print("MAC02B_COVERAGE_BEGIN",flush=True)
        print(json.dumps(a,sort_keys=True,indent=2))
        print("MAC02B_COVERAGE_END",flush=True)
        if a["missing_features"] or a["missing_resolution"]:raise ValueError("Alternative coverage blocked; no scoring")
        results=evaluate(panel)
    finally:book.close()
    return {"status":"RETROSPECTIVE_ALTERNATIVE_CALENDAR_AFTER_COVERAGE_FAILURE_NOT_PROSPECTIVE",
        "source_sha256":SHA,"source_bytes":701567,"structure":structure,"coverage":a,
        "endpoint":"QUARTERLY_REAL_GDP_CONTRACTION_SECOND_FOLLOWING_QUARTER_FIRST_MONTH_VINTAGE",
        "origin_convention":"PREVIOUS_QUARTER_MIDDLE_MONTH","primary_model":"joint","primary_reference":"recent",
        "original_benchmark_status":"BLOCKED_PREREGISTERED_COVERAGE",
        "results":results,"new_forecasts":0,"modified_forecasts":0}
if __name__=="__main__":
    print("MAC02B_GDP_BEGIN",flush=True)
    print(json.dumps(run(),sort_keys=True,indent=2,allow_nan=False))
    print("MAC02B_GDP_END",flush=True)
