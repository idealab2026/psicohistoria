#!/usr/bin/env python3
"""FIN-VOL source-only admission and lag-3 sensitivity; no candidate."""
import csv,hashlib,io,json,re,zipfile
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from experiment_fin01_volatility import parse,evaluate,run as original_run,LIMIT

ROOT=Path(__file__).resolve().parents[1]
LIVE="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip"

def census(raw):
    values,meta=parse(raw,expected_last=None,complete_through="202609")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows=csv.reader(io.StringIO(z.read(meta["csv_member"]).decode("utf-8-sig")))
        dates=[r[0].strip() for r in rows if r and re.fullmatch(r"[0-9]{8}",r[0].strip())]
    counts=Counter(x[:6] for x in dates)
    if max((x for x in dates if x.startswith("202609")),default="")!="20260930":
        raise ValueError("September required terminal date missing")
    if len(dates)!=meta["daily_rows"]:raise ValueError("Date count disagreement")
    return {"url":LIVE,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),**meta,
            "first_date":min(dates),"last_date":max(dates),
            "recent_month_counts":{k:counts[k] for k in ("202607","202608","202609","202610","202611")},
            "admitted_feature_last_month":"2026-09","feature_lag_months":3}

def main():
    with urlopen(Request(LIVE,headers={"User-Agent":"IDEA-LAB-institutional-science-audit/1.0"}),timeout=90) as response:
        if response.url!=LIVE:raise ValueError("Unexpected source redirect")
        raw=response.read(LIMIT+1)
    if not raw or len(raw)>LIMIT:raise ValueError("Invalid source size")
    info=census(raw)
    info["observed_at_utc"]=datetime.now(timezone.utc).isoformat()
    print("FIN_VOL_CENSUS_BEGIN",flush=True)
    print(json.dumps(info,sort_keys=True,indent=2,allow_nan=False))
    print("FIN_VOL_CENSUS_END",flush=True)
    frozen=json.loads((ROOT/"data/fin01-volatility.json").read_text())
    original=original_run()
    if original!=frozen:raise ValueError("Original benchmark changed")
    from experiment_fin01_volatility import retrieve
    old=retrieve()
    if hashlib.sha256(old).hexdigest()!=frozen["source"]["sha256"]:raise ValueError("Archive changed")
    values,_=parse(old)
    report={"status":"RETROSPECTIVE_LAG_SENSITIVITY_NOT_PROSPECTIVE",
            "source_sha256":frozen["source"]["sha256"],"lag2_reproduced":True,
            "feature_lag_months":3,"results":evaluate(values,3),"new_forecasts":0,"modified_forecasts":0}
    print("FIN_VOL_LAG3_BEGIN",flush=True)
    print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
    print("FIN_VOL_LAG3_END",flush=True)
if __name__=="__main__":main()
