#!/usr/bin/env python3
"""FIN-MAC-05 point-in-time money growth state census; no outcomes."""
import argparse
import json
import time
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlencode
from census_fin_mac02_vintages import BASE, fetch, digest, list_vintages, month, end, snapshot

SERIES = "M2SL"
FIRST, STOP = 1980*12+2, 2025*12
PILOT = [FIRST, 1990*12, 2008*12+9, 2020*12+7, 2024*12+11]

def state(a,b,c):
    a,b,c = (Decimal(str(x)) for x in (a,b,c))
    if not all(x.is_finite() and x>0 for x in (a,b,c)):
        raise ValueError("Invalid money stock")
    return int(a*c < b*b)

def row(t, vintages, fetcher=fetch):
    cutoff=end(month(t-1))
    dates=[month(t-i) for i in (3,6,9)]
    result={"target":str(month(t)),"cutoff":str(cutoff),
            "feature_months":[str(d) for d in dates],
            "definition_change_window":dates[-1]<=month(2020*12+4)<=dates[0],
            "deceleration":None}
    try:
        values,evidence=snapshot(SERIES,vintages,cutoff,dates[-1],end(dates[0]),fetcher)
        result["source"]=evidence
        if all(d in values for d in dates):
            result["deceleration"]=state(*(values[d] for d in dates))
    except (OSError,ValueError,UnicodeError) as exc:
        result["source"]={"status":"FETCH_OR_PARSE_FAILED","error":type(exc).__name__}
    return result

def self_test():
    from datetime import date
    t=2024*12+11
    v=date(2024,11,29)
    def fake(_):
        return b"observation_date,M2SL_20241129\n2024-03-01,100\n2024-06-01,110\n2024-09-01,120\n"
    assert row(t,[v],fake)["deceleration"]==1
    assert row(t,[date(2024,12,1)],fake)["deceleration"] is None
    assert row(t,[v],lambda _:fake(_).replace(b"110",b"."))["deceleration"] is None
    assert state(121,110,100)==0 and state(122,110,100)==0
    assert row(2020*12+7,[],fake)["definition_change_window"]
    try:
        state(0,100,100)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid stock accepted")
    print("Synthetic cutoff, missingness, definition boundary and tie checks passed")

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
    print(json.dumps({"status":"M2_SOURCE_CENSUS_ONLY","full":args.full,
        "captured_utc":datetime.now(timezone.utc).isoformat(),"vintage_list":meta,
        "months":rows,"eligible":sum(r["deceleration"] is not None for r in rows),
        "eligible_excluding_definition_change":sum(r["deceleration"] is not None and not r["definition_change_window"] for r in rows),
        "deceleration_months":sum(r["deceleration"]==1 for r in rows),
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":
    main()
