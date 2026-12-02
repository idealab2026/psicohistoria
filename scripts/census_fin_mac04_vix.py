#!/usr/bin/env python3
"""FIN-MAC-04: as-of VIX source census; no outcome access."""
import argparse
import json
import math
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from census_fin_mac02_vintages import BASE, fetch, digest, list_vintages, month, end, snapshot

SERIES="VIXCLS"
FIRST,STOP=2010*12+11,2025*12
PILOT=[FIRST,2014*12+5,2020*12+5,2024*12+11]

def row(t,vintages,fetcher=fetch):
    cutoff=end(month(t-1))
    first=month(t-3)
    result={"target":str(month(t)),"cutoff":str(cutoff),
            "feature_month":str(first),"high_vix":None}
    try:
        values,e=snapshot(SERIES,vintages,cutoff,first,end(first),fetcher)
        result["source"]=e
        if len(values)>=15 and all(math.isfinite(x) and x>0 for x in values.values()):
            result["high_vix"]=int(math.fsum(values.values())>=20*len(values))
    except (OSError,ValueError,UnicodeError) as exc:
        result["source"]={"status":"FETCH_OR_PARSE_FAILED","error":type(exc).__name__}
    return result

def self_test():
    from datetime import date
    t=2024*12+11
    v=date(2024,11,29)
    def fake(_):
        return ("observation_date,VIXCLS_20241129\n"+"".join(
            f"2024-09-{i:02d},20\n" for i in range(1,16))).encode()
    assert row(t,[v],fake)["high_vix"]==1
    assert row(t,[date(2024,12,1)],fake)["high_vix"] is None
    assert row(t,[v],lambda _:fake(_).replace(b",20\n",b",19\n"))["high_vix"]==0
    assert row(t,[v],lambda _:fake(_).replace(b"2024-09-01,20",b"2024-09-01,."))["high_vix"] is None
    assert row(t,[v],lambda _:fake(_).replace(b"2024-09-01,20",b"2024-09-01,-1"))["high_vix"] is None
    print("Synthetic cutoff, threshold, positive and coverage checks passed")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--full",action="store_true")
    p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    if args.self_test:
        self_test()
        return
    url=BASE+"/series/downloaddata?"+urlencode({"seid":SERIES})
    try:
        raw=fetch(url)
        vintages=list_vintages(raw)
        meta={"url":url,"sha256":digest(raw),"count":len(vintages),
              "first":str(vintages[0]),"last":str(vintages[-1])}
    except (OSError,ValueError,UnicodeError) as exc:
        vintages=[]
        meta={"url":url,"status":"UNAVAILABLE","error":type(exc).__name__}
    rows=[]
    for t in (range(FIRST,STOP) if args.full else PILOT):
        rows.append(row(t,vintages))
        time.sleep(.5)
    print(json.dumps({"status":"VIX_SOURCE_CENSUS_ONLY","full":args.full,
        "captured_utc":datetime.now(timezone.utc).isoformat(),"vintage_list":meta,
        "months":rows,"eligible":sum(r["high_vix"] is not None for r in rows),
        "high_vix_months":sum(r["high_vix"]==1 for r in rows),
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":
    main()
