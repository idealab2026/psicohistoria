#!/usr/bin/env python3
"""FIN-VOL-DEC2026 candidate, fixed model and exact source."""
import hashlib,json,math
from datetime import datetime,timezone
from urllib.request import Request,urlopen
from experiment_fin_vol_dec2026_census import LIVE,census
from experiment_fin01_volatility import parse,predict,month_index,MODELS,LIMIT
SHA="96c23b88e651cbfff3740a53f8225e59ee39893371e96385a1d8125ec2cd9c89"
DEADLINE=datetime(2026,12,1,tzinfo=timezone.utc)

def check(meta,now):
    if now.tzinfo is None or now>=DEADLINE:raise ValueError("Candidate deadline passed")
    if (meta["sha256"],meta["bytes"],meta["daily_rows"],meta["last_date"],meta["months"])!=(SHA,178326,26338,"20260930",1203):
        raise ValueError("Exact source identity changed")

def build(values,meta,now):
    check(meta,now)
    p=predict(values,month_index("202612"),3)
    if set(p)!=set(MODELS) or not all(math.isfinite(x) and x>0 for x in p.values()):
        raise ValueError("Invalid variance forecast")
    return {"schema":"idealab.psico.fin_vol_dec2026.candidate.v1",
        "status":"CANDIDATE_REQUIRES_PUBLICATION_EVIDENCE",
        "endpoint":"MONTHLY_REALIZED_VARIANCE_SUM_DAILY_MARKET_TOTAL_RETURNS_SQUARED",
        "target_start":"2026-12-01","target_end":"2026-12-31","feature_last_month":"2026-09","feature_lag_months":3,
        "primary_model":"har_proxy","primary_reference":"trailing12",
        "variance_forecasts":{k:round(p[k],15) for k in MODELS},
        "monthly_volatility_forecasts":{k:round(math.sqrt(round(p[k],15)),12) for k in MODELS},
        "source":{"url":LIVE,"sha256":SHA,"bytes":178326,"last_date":"20260930","daily_rows":26338},
        "protocol_commit":"7fc22715fb21b9cb8bc99da15f2918eec5d54679",
        "publication_deadline_utc":"2026-12-01T00:00:00Z",
        "outcomes_resolved":0,"demonstrated_predictive_skill":False,"previous_forecasts_modified":0}

def canonical(d):
    return (json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()

def main():
    if datetime.now(timezone.utc)>=DEADLINE:raise ValueError("Candidate deadline passed")
    with urlopen(Request(LIVE,headers={"User-Agent":"IDEA-LAB-institutional-science-audit/1.0"}),timeout=90) as response:
        if response.url!=LIVE:raise ValueError("Unexpected source redirect")
        raw=response.read(LIMIT+1)
    if len(raw)!=178326 or hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError("Exact source identity changed")
    meta=census(raw)
    values,_=parse(raw,expected_last="202609")
    d=build(values,meta,datetime.now(timezone.utc))
    b=canonical(d)
    if datetime.now(timezone.utc)>=DEADLINE:raise ValueError("Candidate deadline passed")
    print("FIN_VOL_DEC2026_CANDIDATE_BEGIN",flush=True)
    print(b.decode().rstrip("\n"))
    print("FIN_VOL_DEC2026_CANDIDATE_END",flush=True)
    print("FIN_VOL_DEC2026_SHA256="+hashlib.sha256(b).hexdigest())
if __name__=="__main__":main()
