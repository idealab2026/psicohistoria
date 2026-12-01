#!/usr/bin/env python3
"""FIN-MAC-05 matched monetary deceleration benchmark, issue 188."""
import argparse
import calendar
import hashlib
import json
from datetime import date
from pathlib import Path
from experiment_fin_mac02_yield_curve import matched, summarize, bootstrap, index
from experiment_fin01_monthly_downside import retrieve, parse, label, month_index, month_name

ROOT=Path(__file__).resolve().parents[1]
FIRST,LAST=month_index("198003"),month_index("202412")
CHANGE=month_index("202005")

def admit(census, exclude_change=False):
    if census["status"]!="M2_SOURCE_CENSUS_ONLY" or census["full"] is not True:
        raise ValueError("Full M2 census required")
    if census["new_forecasts"] or census["modified_forecasts"]:
        raise ValueError("Unexpected forecasts")
    rows=census["months"]
    if [index(r["target"]) for r in rows]!=list(range(FIRST,LAST+1)):
        raise ValueError("Incomplete or duplicate census")
    keys={}
    for r in rows:
        t=index(r["target"])
        cutoff=date.fromisoformat(r["cutoff"])
        if cutoff.year*12+cutoff.month-1!=t-1 or cutoff.day!=calendar.monthrange(cutoff.year,cutoff.month)[1]:
            raise ValueError("Wrong cutoff")
        if [index(d) for d in r["feature_months"]]!=[t-3,t-6,t-9]:
            raise ValueError("Wrong feature months")
        changed=t-9<=CHANGE<=t-3
        if r["definition_change_window"] is not changed:
            raise ValueError("Incorrect definition boundary")
        k=r["deceleration"]
        if k is None:
            continue
        if type(k) is not int or k not in (0,1):
            raise ValueError("Invalid money state")
        e=r["source"]
        if e["status"]!="OK" or date.fromisoformat(e["vintage"])>cutoff or e["nonmissing"]<3:
            raise ValueError("Ineligible vintage")
        if len(e["sha256"])!=64 or any(c not in "0123456789abcdef" for c in e["sha256"]):
            raise ValueError("Missing source hash")
        if not (exclude_change and changed):
            keys[t]=k
    count="eligible_excluding_definition_change" if exclude_change else "eligible"
    if len(keys)!=census[count]:
        raise ValueError("Eligibility total mismatch")
    return keys

def rename(report):
    if report is not None:
        report["models"]["m2"]=report["models"].pop("inversion")
    return report

def evaluate(values,keys):
    rows=[(t,label(values[t]),matched(values,keys,t)) for t in sorted(keys)
          if t>=month_index("199001") and sum(j<=t-3 for j in keys)>=120]
    if not rows:
        return {"status":"BLOCKED_INSUFFICIENT_TRAINING","eligible":len(keys)}
    result=rename(summarize(rows))
    result.update({"status":"EXPLORATORY_MATCHED_REVISED_MARKET_SOURCE",
        "eligible":len(keys),"first_target":month_name(rows[0][0]),
        "last_target":month_name(rows[-1][0]),
        "evaluation_months":[month_name(t) for t,_,_ in rows],
        "periods":{f"{a}-{b}":rename(summarize([r for r in rows if a<=r[0]//12<=b]))
                   for a,b in [(1990,2004),(2005,2014),(2015,2024)]},
        "uncertainty":{str(k):bootstrap(rows,k) for k in (1,3)}})
    return result

def self_test():
    from experiment_fin_mac02_yield_curve import self_test as shared_test
    shared_test()
    from census_fin_mac05_m2 import month,end
    rows=[]
    for t in range(FIRST,LAST+1):
        cut=end(month(t-1))
        rows.append({"target":str(month(t)),"cutoff":str(cut),
          "feature_months":[str(month(t-i)) for i in (3,6,9)],
          "definition_change_window":t-9<=CHANGE<=t-3,
          "deceleration":t%2,"source":{"status":"OK","vintage":str(cut),
          "nonmissing":7,"sha256":"a"*64}})
    c={"status":"M2_SOURCE_CENSUS_ONLY","full":True,"new_forecasts":0,
       "modified_forecasts":0,"months":rows,"eligible":len(rows),
       "eligible_excluding_definition_change":len(rows)-7}
    assert len(admit(c))==538 and len(admit(c,True))==531
    rows[0]["source"]["vintage"]=rows[0]["target"]
    try:
        admit(c)
    except ValueError:
        pass
    else:
        raise AssertionError("Future vintage accepted")
    print("M2 source admission and structural-break checks passed")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("census",nargs="?")
    p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    if args.self_test:
        self_test()
        return
    if not args.census:
        p.error("Full census required")
    raw=Path(args.census).read_bytes()
    census=json.loads(raw)
    keys={"primary":admit(census),"exclude_definition_change":admit(census,True)}
    market=retrieve()
    expected=json.loads((ROOT/"data/fin01-monthly-downside.json").read_text())["source"]["sha256"]
    if hashlib.sha256(market).hexdigest()!=expected:
        raise ValueError("Frozen market archive changed")
    values,_=parse(market)
    print(json.dumps({"status":"EXPLORATORY_NO_FORECAST_ISSUANCE",
       "source_census_sha256":hashlib.sha256(raw).hexdigest(),"market_sha256":expected,
       "variants":{v:evaluate(values,k) for v,k in keys.items()},
       "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":
    main()
