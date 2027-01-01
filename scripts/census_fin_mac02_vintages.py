#!/usr/bin/env python3
"""FIN-MAC-02 source census; no market outcomes or forecasts read."""
import argparse
import bisect
import calendar
import csv
import hashlib
import io
import json
import re
import time
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "https://alfred.stlouisfed.org"
SERIES = ("T10Y3M", "DGS10", "DGS3MO")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

class Options(HTMLParser):
    def __init__(self):
        super().__init__()
        self.dates = set()
    def handle_starttag(self, tag, attrs):
        if tag == "option":
            value = dict(attrs).get("value", "") or ""
            if DATE.fullmatch(value):
                self.dates.add(date.fromisoformat(value))

def fetch(url):
    req = Request(url, headers={"User-Agent": "IDEALAB-FIN-MAC02-source-census/1.0"})
    with urlopen(req, timeout=30) as response:
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("Response exceeds size limit")
    return raw

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def list_vintages(raw):
    p = Options()
    p.feed(raw.decode("utf-8"))
    if not p.dates:
        raise ValueError("No ISO dates recovered from option values; inspect official form")
    return sorted(p.dates)

def month(k):
    return date(k // 12, k % 12 + 1, 1)

def end(d):
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])

def parse_snapshot(raw, series, vintage, first, last):
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    field = series + "_" + vintage.strftime("%Y%m%d")
    if not rows.fieldnames or len(rows.fieldnames) != 2 or field not in rows.fieldnames:
        raise ValueError("Unexpected vintage header: " + repr(rows.fieldnames))
    key = next(x for x in rows.fieldnames if x != field)
    if key.lower() not in ("date", "observation_date"):
        raise ValueError("Unexpected observation date header")
    data = {}
    seen = set()
    for row in rows:
        day = date.fromisoformat(row[key])
        if not first <= day <= last or day in seen:
            raise ValueError("Out-of-window or duplicate observation")
        seen.add(day)
        value = row[field].strip()
        if value not in ("", "."):
            from math import isfinite
            v = float(value)
            if not isfinite(v):
                raise ValueError("Nonfinite observation")
            data[day] = v
    return data

def snapshot(series, vintages, cutoff, first, last, fetcher=fetch):
    i = bisect.bisect_right(vintages, cutoff) - 1
    if i < 0:
        return {}, {"status": "NO_LISTED_VINTAGE_BY_CUTOFF"}
    vintage = vintages[i]
    url = BASE + "/graph/alfredgraph.csv?" + urlencode({
        "id": series, "vintage_date": vintage.isoformat(),
        "cosd": first.isoformat(), "coed": last.isoformat()})
    raw = fetcher(url)
    data = parse_snapshot(raw, series, vintage, first, last)
    return data, {"status": "OK", "vintage": str(vintage), "url": url,
                  "sha256": digest(raw), "bytes": len(raw), "nonmissing": len(data)}

def evaluate_month(k, vintage_lists, fetcher=fetch):
    target, cutoff, first = month(k), end(month(k-1)), month(k-3)
    last = end(first)
    values, evidence = {}, {}
    for series in SERIES:
        if series not in vintage_lists:
            values[series], evidence[series] = {}, {"status": "VINTAGE_LIST_UNAVAILABLE"}
            continue
        try:
            values[series], evidence[series] = snapshot(
                series, vintage_lists[series], cutoff, first, last, fetcher)
        except (OSError, ValueError, UnicodeError, csv.Error) as exc:
            values[series], evidence[series] = {}, {"status": "FETCH_OR_PARSE_FAILED",
                                                   "error": str(exc)[:300]}
    direct = values["T10Y3M"]
    a, b = values["DGS10"], values["DGS3MO"]
    common = sorted(a.keys() & b.keys())
    direct_mean = sum(direct.values()) / len(direct) if len(direct) >= 15 else None
    rebuilt_mean = sum(a[d]-b[d] for d in common) / len(common) if len(common) >= 15 else None
    return {"target": str(target), "cutoff": str(cutoff), "feature_month": str(first),
            "series": evidence, "direct_n": len(direct), "paired_n": len(common),
            "direct_mean": direct_mean, "rebuilt_mean": rebuilt_mean,
            "direct_inversion": None if direct_mean is None else direct_mean <= 0,
            "rebuilt_inversion": None if rebuilt_mean is None else rebuilt_mean <= 0}

def self_test():
    v = date(2020, 4, 30)
    assert list_vintages(b'<option value="2020-04-30">x</option>') == [v]
    raw = b'observation_date,DGS10_20200430\n2020-02-03,1.2\n2020-02-04,.\n'
    assert parse_snapshot(raw, "DGS10", v, date(2020,2,1), date(2020,2,29)) == {date(2020,2,3):1.2}
    assert snapshot("DGS10", [v], date(2020,4,29), date(2020,2,1), date(2020,2,29))[1]["status"] == "NO_LISTED_VINTAGE_BY_CUTOFF"
    try:
        parse_snapshot(raw, "DGS10", date(2020,5,1), date(2020,2,1), date(2020,2,29))
    except ValueError:
        pass
    else:
        raise AssertionError("Wrong vintage accepted")
    row = evaluate_month(2020*12+4, {s:[v] for s in SERIES}, lambda _: raw)
    assert row["direct_inversion"] is None and row["rebuilt_inversion"] is None
    print("Synthetic checks passed")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--full", action="store_true")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        self_test()
        return
    lists, evidence = {}, {}
    for series in SERIES:
        url = BASE + "/series/downloaddata?" + urlencode({"seid":series})
        try:
            raw = fetch(url)
            dates = list_vintages(raw)
            lists[series] = dates
            evidence[series] = {"url":url,"sha256":digest(raw),"count":len(dates),
                                "first":str(dates[0]),"last":str(dates[-1])}
        except (OSError, ValueError, UnicodeError) as exc:
            evidence[series] = {"url":url,"status":"UNAVAILABLE","error":str(exc)[:300]}
    origins = range(2005*12+6,2025*12) if args.full else [
        2005*12+6, 2014*12+1, 2019*12+8, 2024*12+11]
    rows = []
    for k in origins:
        rows.append(evaluate_month(k, lists))
        time.sleep(0.5)
    print(json.dumps({"status":"SOURCE_CENSUS_ONLY", "full":args.full,
        "captured_utc":datetime.now(timezone.utc).isoformat(),
        "vintage_lists":evidence,"months":rows,
        "direct_eligible":sum(r["direct_mean"] is not None for r in rows),
        "rebuilt_eligible":sum(r["rebuilt_mean"] is not None for r in rows),
        "new_forecasts":0,"modified_forecasts":0}, indent=2, allow_nan=False))

if __name__ == "__main__":
    main()
