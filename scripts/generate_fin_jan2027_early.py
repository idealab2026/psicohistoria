#!/usr/bin/env python3
"""FIN-JAN2027-EARLY issue 208: fixed September cutoff, lag four."""
import argparse,hashlib,json,math,statistics
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
import experiment_fin01_monthly_downside as downside
import experiment_fin01_publication_lag as lagged
import experiment_fin01_volatility as vol
import generate_fin_dic2026_candidate as decm
import generate_fin_vol_dec2026_candidate as decv

ROOT=Path(__file__).resolve().parents[1]
DEADLINE=datetime(2027,1,1,tzinfo=timezone.utc)
TARGET=downside.month_index("202701")
CUTOFF=TARGET-4
def clock(now):
    if now.tzinfo is None or now>=DEADLINE:raise ValueError("Publication deadline passed")
def pin(raw,sha,n):
    if len(raw)!=n or hashlib.sha256(raw).hexdigest()!=sha:raise ValueError("Pinned source unavailable or changed")
def monthly_predict(values,t,lag):
    if lag not in (3,4):raise ValueError("Unregistered lag")
    first=min(values)
    past=[downside.label(values[j]) for j in range(first,t-lag+1)]
    if len(past)<120:raise ValueError("Insufficient training")
    recent=(sum(past[-120:])+1)/122
    v,key=lagged.features(values,t,lag)
    normal=0.0 if v==0 else .5*math.erfc(.05/(v*math.sqrt(2)))
    groups=[[],[]]
    for j in range(first+lag+11,t-lag+1):
        _,k=lagged.features(values,j,lag)
        if k[0]==key[0]:groups[0].append(downside.label(values[j]))
        if k==key:groups[1].append(downside.label(values[j]))
    return dict(zip(downside.MODELS,map(downside.probability,[(sum(past)+1)/(len(past)+2),recent,normal,
        (sum(groups[0])+24*recent)/(len(groups[0])+24),
        (sum(groups[1])+24*recent)/(len(groups[1])+24)])))
def variance_predict(values,t,lag):
    if lag not in (3,4):raise ValueError("Unregistered lag")
    # Original volatility model depends solely on the absolute feature cutoff.
    return vol.predict(values,t-lag+3,3)
def retrieve(url,limit):
    with urlopen(Request(url,headers={"User-Agent":"IDEA-LAB-institutional-science-audit/1.0"}),timeout=90) as response:
        if response.url!=url:raise ValueError("Unexpected redirect")
        raw=response.read(limit+1)
    if not raw or len(raw)>limit:raise ValueError("Invalid archive")
    return raw
def build(mraw,vraw,now):
    clock(now)
    pin(mraw,decm.SOURCE_SHA,decm.SOURCE_BYTES)
    pin(vraw,decv.SHA,178326)
    mv,member=downside.parse(mraw,"202609")
    meta=decv.census(vraw)
    vv,_=vol.parse(vraw,expected_last="202609")
    if len(mv)!=1203 or max(mv)!=CUTOFF or max(vv)!=CUTOFF:raise ValueError("Wrong feature cutoff")
    if (meta["daily_rows"],meta["last_date"],meta["months"])!=(26338,"20260930",1203):raise ValueError("Daily coverage changed")
    oldm=json.loads((ROOT/"data/forecast-fin-dic2026.json").read_text())
    oldv=json.loads((ROOT/"data/forecast-fin-vol-dec2026.json").read_text())
    dec=TARGET-1
    mp=monthly_predict(mv,dec,3)
    if mp!=lagged.lag_predict(mv,dec,3):raise ValueError("Lag-3 implementation changed")
    if {k:round(p,12) for k,p in mp.items()}!=oldm["probabilities"]:raise ValueError("December downside replay failed")
    vp=variance_predict(vv,dec,3)
    if {k:round(p,15) for k,p in vp.items()}!=oldv["variance_forecasts"]:raise ValueError("December variance replay failed")
    p=monthly_predict(mv,TARGET,4);v=variance_predict(vv,TARGET,4)
    if not all(0<x<1 for x in p.values()) or not all(math.isfinite(x) and x>0 for x in v.values()):raise ValueError("Invalid forecast")
    if v!=vp:raise ValueError("Same cutoff variance identity failed")
    return {"schema":"idealab.psico.fin_jan2027_early.candidate.v1",
        "status":"CANDIDATE_REQUIRES_PUBLICATION_EVIDENCE","protocol_issue":208,
        "target_month":"2027-01","target_start":"2027-01-01","target_end":"2027-01-31",
        "publication_deadline_utc":"2027-01-01T00:00:00Z","feature_last_month":"2026-09","feature_lag_months":4,
        "downside":{"endpoint":"US_BROAD_MARKET_MONTHLY_TOTAL_RETURN_LE_MINUS_5_PERCENT",
           "primary_model":"vol_regime","primary_reference":"recent",
           "probabilities":{k:round(x,12) for k,x in p.items()}},
        "volatility":{"endpoint":"MONTHLY_REALIZED_VARIANCE_SUM_DAILY_MARKET_TOTAL_RETURNS_SQUARED",
           "primary_model":"har_proxy","primary_reference":"trailing12",
           "variance_forecasts":{k:round(x,15) for k,x in v.items()},
           "monthly_volatility_forecasts":{k:round(math.sqrt(round(x,15)),12) for k,x in v.items()},
           "same_as_december_due_to_identical_cutoff":True},
        "sources":{"monthly":{"url":decm.LIVE,"sha256":decm.SOURCE_SHA,"bytes":len(mraw),"csv_member":member},
                   "daily":{"url":decv.LIVE,"sha256":decv.SHA,"bytes":len(vraw),"csv_member":meta["csv_member"],"last_date":meta["last_date"]}},
        "december_replay_passed":True,"demonstrated_lag4_skill":False,
        "outcomes_resolved":0,"previous_forecasts_modified":0}
def canonical(d):
    return (json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
def self_test():
    start=downside.month_index("195001")
    v={j:((j%13)-6)/100 for j in range(start,TARGET+1)}
    assert monthly_predict(v,TARGET-1,3)==lagged.lag_predict(v,TARGET-1,3)
    before=monthly_predict(v,TARGET,4)
    d=dict(v)
    for j in range(CUTOFF+1,TARGET+1):d[j]=-.5
    assert monthly_predict(d,TARGET,4)==before
    vv={j:.001+(j%13)/10000 for j in v}
    assert variance_predict(vv,TARGET,4)==variance_predict(vv,TARGET-1,3)
    d=dict(vv)
    for j in range(CUTOFF+1,TARGET+1):d[j]=.5
    assert variance_predict(d,TARGET,4)==variance_predict(vv,TARGET,4)
    raw=b"test";pin(raw,hashlib.sha256(raw).hexdigest(),len(raw))
    for fn in (lambda:pin(b"changed",hashlib.sha256(raw).hexdigest(),len(raw)),lambda:clock(DEADLINE)):
        try:fn()
        except ValueError:pass
        else:raise AssertionError("Invalid source or time accepted")
    print("Lag-3 equivalence, lag-4 cutoff, future invariance, variance identity, pin and deadline tests passed")
def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    clock(datetime.now(timezone.utc))
    raw=retrieve(decm.LIVE,downside.LIMIT);daily_raw=retrieve(decv.LIVE,vol.LIMIT)
    d=build(raw,daily_raw,datetime.now(timezone.utc));b=canonical(d)
    clock(datetime.now(timezone.utc))
    print("FIN_JAN2027_EARLY_CANDIDATE_BEGIN",flush=True)
    print(b.decode().rstrip(),flush=True)
    print("FIN_JAN2027_EARLY_CANDIDATE_END",flush=True)
    print("FIN_JAN2027_EARLY_SHA256="+hashlib.sha256(b).hexdigest())
if __name__=="__main__":main()
