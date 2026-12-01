#!/usr/bin/env python3
"""FIN-MAC-03 source-only audit. No market labels, raw credit values or forecasts."""
import argparse
import json
import time
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlencode
from census_fin_mac02_vintages import BASE, fetch, digest, list_vintages, month, end, snapshot

SERIES = ("BAA", "GS10", "BAA10YM")
FIRST, STOP = 1997*12, 2025*12
PILOT = [FIRST, 2008*12+9, 2016*12+11, 2017*12+4, STOP-1]

def widening(new, old):
    return int(Decimal(str(new)) > Decimal(str(old)))

def credit_row(t, lists, fetcher=fetch):
    cutoff = end(month(t-1))
    old, new = month(t-6), month(t-3)
    values, evidence = {}, {}
    for series in SERIES:
        if series not in lists:
            values[series], evidence[series] = {}, {"status":"VINTAGE_LIST_UNAVAILABLE"}
            continue
        try:
            values[series], evidence[series] = snapshot(
                series, lists[series], cutoff, old, end(new), fetcher)
        except (OSError, ValueError, UnicodeError) as exc:
            values[series], evidence[series] = {}, {
                "status":"FETCH_OR_PARSE_FAILED","error":type(exc).__name__}
    def ready(*series):
        return all(old in values[s] and new in values[s] for s in series)
    def spread(d):
        return Decimal(str(values["BAA"][d]))-Decimal(str(values["GS10"][d]))
    rebuilt = int(spread(new)>spread(old)) if ready("BAA","GS10") else None
    direct = widening(values["BAA10YM"][new],values["BAA10YM"][old]) if ready("BAA10YM") else None
    # Do not publish proprietary observations or exact spread values.
    return {"target":str(month(t)),"cutoff":str(cutoff),
            "old_feature_month":str(old),"new_feature_month":str(new),
            "series":evidence,"rebuilt_widening":rebuilt,"direct_widening":direct}

def self_test():
    from datetime import date
    t=2024*12+11
    v=date(2024,11,29)
    def fake(url):
        from urllib.parse import parse_qs,urlsplit
        q=parse_qs(urlsplit(url).query)
        series=q["id"][0]
        data={"BAA":("5.20","5.30"),"GS10":("4.10","4.20"),"BAA10YM":("1.10","1.10")}
        x,y=data[series]
        return (f"observation_date,{series}_20241129\n2024-06-01,{x}\n2024-09-01,{y}\n").encode()
    lists={s:[v] for s in SERIES}
    row=credit_row(t,lists,fake)
    assert row["rebuilt_widening"]==row["direct_widening"]==0
    assert credit_row(t,{"BAA":[date(2024,12,1)],"GS10":[v]},fake)["rebuilt_widening"] is None
    def missing(url):
        return fake(url).replace(b"5.30",b".")
    assert credit_row(t,lists,missing)["rebuilt_widening"] is None
    assert widening("1.1001","1.1")==1
    print("Synthetic cutoff, missingness and exact-decimal tie checks passed")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--full",action="store_true")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return
    lists,meta={},{}
    for s in SERIES:
        url=BASE+"/series/downloaddata?"+urlencode({"seid":s})
        try:
            raw=fetch(url)
            dates=list_vintages(raw)
            lists[s]=dates
            meta[s]={"url":url,"sha256":digest(raw),"count":len(dates),
                     "first":str(dates[0]),"last":str(dates[-1])}
        except (OSError,ValueError,UnicodeError) as exc:
            meta[s]={"url":url,"status":"UNAVAILABLE","error":type(exc).__name__}
    rows=[]
    for t in (range(FIRST,STOP) if args.full else PILOT):
        rows.append(credit_row(t,lists))
        time.sleep(.5)
    common=[r for r in rows if r["rebuilt_widening"] is not None and r["direct_widening"] is not None]
    print(json.dumps({"status":"CREDIT_SOURCE_CENSUS_ONLY","full":args.full,
        "captured_utc":datetime.now(timezone.utc).isoformat(),
        "vintage_lists":meta,"months":rows,
        "rebuilt_eligible":sum(r["rebuilt_widening"] is not None for r in rows),
        "direct_eligible":sum(r["direct_widening"] is not None for r in rows),
        "overlap":len(common),
        "widening_disagreements":sum(r["rebuilt_widening"]!=r["direct_widening"] for r in common),
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":
    main()
