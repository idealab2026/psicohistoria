#!/usr/bin/env python3
"""MAC-01B: fully future three-calendar-month payroll contraction."""
import json,sys
from pathlib import Path
from experiment_mac01_realtime_employment import capture,parse_employ,month,features,predict,summary

ROOT=Path(__file__).resolve().parents[1]
FIRST=month(1970,1)

def target(panel,v):
    x=panel[v+5]
    return int(x[v+3]<x[v])

def forecast(panel,v):
    train=[(features(panel,o),target(panel,o)) for o in range(FIRST,v-5)]
    return predict(train,features(panel,v))

def evaluate(panel):
    rows=[(v,target(panel,v),forecast(panel,v)) for v in range(month(1990,1),month(2024,12)+1)]
    report=summary(rows)
    report["periods"]={f"{a}-{b}":summary([row for row in rows if a<=row[0]//12<=b]) for a,b in [(1990,2004),(2005,2014),(2015,2024)]}
    report["disjoint_offsets"]={str(i):summary([row for row in rows if row[0]%3==i]) for i in range(3)}
    report["years"]={str(y):summary([row for row in rows if row[0]//12==y]) for y in range(1990,2025)}
    return report

def run():
    frozen=json.loads((ROOT/"data/mac01-realtime-employment.json").read_text())
    book,meta=capture("employ")
    try:
        if meta["sha256"]!=frozen["source_sha256"]:raise ValueError("Frozen workbook changed")
        panel,structure=parse_employ(book,last=month(2025,5))
        result=evaluate(panel)
    finally: book.close()
    return {"status":"RETROSPECTIVE_FULLY_FUTURE_VINTAGE_RECONSTRUCTION",
            "source_sha256":meta["sha256"],"structure":structure,
            "endpoint":"PAYROLL_NET_CONTRACTION_NEXT_THREE_WHOLE_MONTHS",
            "first_target_offset":1,"last_target_offset":3,
            "feature_cutoff_months":2,"resolution_vintage_lag_months":5,
            "results":result,"new_forecasts":0,"modified_forecasts":0}

if __name__=="__main__":
    print("MAC01_FUTURE_BEGIN",flush=True)
    report=run()
    if "--check" in sys.argv and report!=json.loads((ROOT/"data/mac01-fully-future.json").read_text()):
        raise ValueError("Frozen fully future report changed")
    print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
    print("MAC01_FUTURE_END",flush=True)
