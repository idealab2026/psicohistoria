#!/usr/bin/env python3
"""FIN-MAC-04 VIX regime benchmark; issue 189. Aggregate output only."""
import argparse
import calendar
import hashlib
import json
from datetime import date
from pathlib import Path
from experiment_fin_mac02_yield_curve import matched, summarize, bootstrap, index
from experiment_fin01_monthly_downside import retrieve, parse, label, month_index, month_name

ROOT=Path(__file__).resolve().parents[1]
FIRST,LAST=month_index("201012"),month_index("202412")

def admit(census):
    if census["status"]!="VIX_SOURCE_CENSUS_ONLY" or census["full"] is not True:
        raise ValueError("Full VIX census required")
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
        if index(r["feature_month"])!=t-3:
            raise ValueError("Wrong feature month")
        k=r["high_vix"]
        if k is None:
            continue
        if type(k) is not int or k not in (0,1):
            raise ValueError("Invalid VIX state")
        e=r["source"]
        if e["status"]!="OK" or date.fromisoformat(e["vintage"])>cutoff or e["nonmissing"]<15:
            raise ValueError("Ineligible vintage")
        if len(e["sha256"])!=64 or any(c not in "0123456789abcdef" for c in e["sha256"]):
            raise ValueError("Missing source hash")
        keys[t]=k
    if len(keys)!=census["eligible"]:
        raise ValueError("Eligibility total mismatch")
    return keys

def rename(report):
    if report is not None:
        report["models"]["vix"]=report["models"].pop("inversion")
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
        "periods":{f"{a}-{b}":rename(summarize([r for r in rows if a<=r[0]//12<=b]))
                   for a,b in [(2020,2022),(2023,2024)]},
        "uncertainty":{str(k):bootstrap(rows,k) for k in (1,3)}})
    return result

def self_test():
    from experiment_fin_mac02_yield_curve import self_test as shared_test
    shared_test()
    from census_fin_mac04_vix import month,end
    rows=[]
    for t in range(FIRST,LAST+1):
        cut=end(month(t-1))
        rows.append({"target":str(month(t)),"cutoff":str(cut),
          "feature_month":str(month(t-3)),"high_vix":t%2,
          "source":{"status":"OK","vintage":str(cut),"nonmissing":20,"sha256":"a"*64}})
    c={"status":"VIX_SOURCE_CENSUS_ONLY","full":True,"new_forecasts":0,
       "modified_forecasts":0,"months":rows,"eligible":len(rows)}
    assert len(admit(c))==169
    rows[0]["source"]["vintage"]=rows[0]["target"]
    try:
        admit(c)
    except ValueError:
        pass
    else:
        raise AssertionError("Future vintage accepted")
    rows[0]["source"]["vintage"]=rows[0]["cutoff"]
    rows[0]["source"]["nonmissing"]=14
    try:
        admit(c)
    except ValueError:
        pass
    else:
        raise AssertionError("Inadequate coverage accepted")
    print("VIX source admission checks passed")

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
    keys=admit(json.loads(raw))
    market=retrieve()
    expected=json.loads((ROOT/"data/fin01-monthly-downside.json").read_text())["source"]["sha256"]
    if hashlib.sha256(market).hexdigest()!=expected:
        raise ValueError("Frozen market archive changed")
    values,_=parse(market)
    print(json.dumps({"status":"EXPLORATORY_NO_FORECAST_ISSUANCE",
       "source_census_sha256":hashlib.sha256(raw).hexdigest(),"market_sha256":expected,
       "variants":{"primary":evaluate(values,keys)},
       "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":
    main()
