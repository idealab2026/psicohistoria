#!/usr/bin/env python3
"""FIN-MAC-03 credit widening test, preregistered in issue 187."""
import argparse
import calendar
import hashlib
import json
from datetime import date
from pathlib import Path
from experiment_fin_mac02_yield_curve import matched, summarize, bootstrap, index
from experiment_fin01_monthly_downside import retrieve, parse, label, month_index, month_name

ROOT=Path(__file__).resolve().parents[1]
FIRST, LAST=month_index("199701"),month_index("202412")

def admit(census,variant):
    if census["status"]!="CREDIT_SOURCE_CENSUS_ONLY" or census["full"] is not True:
        raise ValueError("Full credit census required")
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
        if index(r["old_feature_month"])!=t-6 or index(r["new_feature_month"])!=t-3:
            raise ValueError("Wrong feature months")
        k=r[variant+"_widening"]
        if k is None:
            continue
        if type(k) is not int or k not in (0,1):
            raise ValueError("Invalid credit state")
        for s in (("BAA","GS10") if variant=="rebuilt" else ("BAA10YM",)):
            e=r["series"][s]
            if e["status"]!="OK" or date.fromisoformat(e["vintage"])>cutoff or e["nonmissing"]<2:
                raise ValueError("Ineligible vintage")
            if len(e["sha256"])!=64 or any(c not in "0123456789abcdef" for c in e["sha256"]):
                raise ValueError("Missing source hash")
        keys[t]=k
    if len(keys)!=census[variant+"_eligible"]:
        raise ValueError("Eligibility total mismatch")
    return keys

def rename(report):
    if report is not None:
        report["models"]["credit"]=report["models"].pop("inversion")
    return report

def evaluate(values,keys):
    rows=[(t,label(values[t]),matched(values,keys,t)) for t in sorted(keys)
          if sum(j<=t-3 for j in keys)>=120]
    if not rows:
        return {"status":"BLOCKED_INSUFFICIENT_TRAINING","eligible":len(keys)}
    result=rename(summarize(rows))
    result.update({"status":"EXPLORATORY_MATCHED_REVISED_MARKET_SOURCE",
        "eligible":len(keys),"first_target":month_name(rows[0][0]),
        "last_target":month_name(rows[-1][0]),
        "evaluation_months":[month_name(t) for t,_,_ in rows],
        "periods":{f"{a}-{b}":rename(summarize([r for r in rows if a<=r[0]//12<=b]))
                   for a,b in [(2007,2014),(2015,2019),(2020,2024)]},
        "uncertainty":{str(k):bootstrap(rows,k) for k in (1,3)}})
    return result

def self_test():
    from experiment_fin_mac02_yield_curve import self_test as shared_test
    shared_test()
    from census_fin_mac03_credit import credit_row, month, end
    # Complete synthetic source census, no network; check rejection of future vintage.
    rows=[]
    for t in range(FIRST,LAST+1):
        cut=end(month(t-1))
        rows.append({"target":str(month(t)),"cutoff":str(cut),
          "old_feature_month":str(month(t-6)),"new_feature_month":str(month(t-3)),
          "rebuilt_widening":t%2,"direct_widening":None,
          "series":{s:{"status":"OK","vintage":str(cut),"nonmissing":4,"sha256":"a"*64}
                    for s in ("BAA","GS10")}})
    c={"status":"CREDIT_SOURCE_CENSUS_ONLY","full":True,"new_forecasts":0,
       "modified_forecasts":0,"months":rows,"rebuilt_eligible":len(rows)}
    assert len(admit(c,"rebuilt"))==336
    rows[0]["series"]["BAA"]["vintage"]=rows[0]["target"]
    try:
        admit(c,"rebuilt")
    except ValueError:
        pass
    else:
        raise AssertionError("Future vintage accepted")
    print("Credit source admission and shared cutoff tests passed")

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
    keys={v:admit(census,v) for v in ("rebuilt","direct")}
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
