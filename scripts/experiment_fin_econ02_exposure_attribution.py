#!/usr/bin/env python3
"""FIN-ECON-02 issue 192: exposure-matched timing attribution."""
import argparse,hashlib,json,math,statistics
from pathlib import Path
import experiment_fin_econ01_risk_targeting as econ
import experiment_fin01_monthly_downside as monthly
import experiment_fin01_volatility as daily

ROOT=Path(__file__).resolve().parents[1]
FIRST,LAST=econ.FIRST,econ.LAST
WARMUP=monthly.month_index("198001")
MODELS=("har","causal_mean","full_sample_mean_diagnostic","trailing12","equity100")

def targets(variance):
    har={t:econ.weight(daily.predict(variance,t,3)["har_proxy"]) for t in range(WARMUP,LAST+1)}
    causal={}
    cumulative=math.fsum(har[t] for t in range(WARMUP,FIRST))
    n=FIRST-WARMUP
    for t in range(FIRST,LAST+1):
        causal[t]=cumulative/n
        cumulative+=har[t];n+=1
    return har,causal,statistics.mean(har[t] for t in range(FIRST,LAST+1))

def simulate(market,cash,variance,bps,har,causal,full):
    out={m:[] for m in MODELS};prior={m:0. for m in MODELS}
    for t in range(FIRST,LAST+1):
        weights=dict(zip(MODELS,(har[t],causal[t],full,econ.weight(daily.predict(variance,t,3)["trailing12"]),1.)))
        for m,w in weights.items():
            ret,prior[m],turn=econ.step(w,prior[m],market[t],cash[t],bps)
            out[m].append((t,ret,cash[t],turn,w))
    return out

def compare(rows):
    a,b=rows["har"],rows["causal_mean"]
    ar,br=[x[1] for x in a],[x[1] for x in b]
    return {"annualized_ce_difference":econ.ce(ar)-econ.ce(br),
            "annualized_arithmetic_net_return_difference":12*(statistics.mean(ar)-statistics.mean(br)),
            "bootstrap_ce_difference":{str(k):econ.bootstrap(a,b,k) for k in (1,3)}}

def timing(market,cash,har):
    w=[har[t] for t in range(FIRST,LAST+1)]
    x=[market[t]-cash[t] for t in range(FIRST,LAST+1)]
    mw,mx=statistics.mean(w),statistics.mean(x)
    cov=statistics.mean((a-mw)*(b-mx) for a,b in zip(w,x))
    direct=statistics.mean(a*b for a,b in zip(w,x))-mw*mx
    assert abs(cov-direct)<1e-14
    return {"mean_weight":mw,"annualized_gross_timing_covariance":12*cov,
            "annualized_gross_difference":12*direct,
            "status":"EX_POST_DESCRIPTIVE_NOT_INVESTABLE"}

def self_test():
    from unittest.mock import patch
    v={t:.0016 for t in range(WARMUP,LAST+1)}
    with patch.object(daily,"predict",side_effect=lambda x,t,lag:{"har_proxy":x[t]}):
        h,c,f=targets(v)
        assert abs(c[FIRST]-1)<1e-12
        v[FIRST]=.0064
        h2,c2,f2=targets(v)
        assert c[FIRST]==c2[FIRST]
        assert c2[FIRST+1]<c[FIRST+1]
        assert h2[FIRST]==.5 and f2<f
    print("Causal comparator no-current-weight leakage test passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    rm,rd=monthly.retrieve(),daily.retrieve()
    hm,hd=hashlib.sha256(rm).hexdigest(),hashlib.sha256(rd).hexdigest()
    reference=json.loads((ROOT/"data/fin-econ01-risk-targeting.json").read_text())
    if reference["source_hashes"]!={"monthly":hm,"daily":hd}:raise ValueError("Frozen source digest mismatch")
    market,member=monthly.parse(rm);cash=econ.cash_returns(rm,market,member)
    variance,_=daily.parse(rd)
    har,causal,full=targets(variance)
    results={}
    for bps in econ.COSTS:
        rows=simulate(market,cash,variance,bps,har,causal,full)
        metrics={m:econ.metrics(v) for m,v in rows.items()}
        for k,v in reference["results"][str(bps)]["models"]["har_proxy"].items():
            if abs(metrics["har"][k]-v)>1e-10:raise ValueError("HAR replay mismatch: "+k)
        results[str(bps)]={"models":metrics,"primary_comparison":compare(rows),
            "annualized_net_return_difference_vs_full_sample_mean":12*(statistics.mean(x[1] for x in rows["har"])-statistics.mean(x[1] for x in rows["full_sample_mean_diagnostic"])),
            "periods":{f"{lo}-{hi}":{m:econ.metrics([x for x in v if lo<=x[0]//12<=hi]) for m,v in rows.items()} for lo,hi in [(1990,2004),(2005,2014),(2015,2024)]}}
    print(json.dumps({"status":"EXPLORATORY_EXPOSURE_ATTRIBUTION_NOT_ALPHA_PROOF","source_hashes":{"monthly":hm,"daily":hd},
        "primary_cost_bps":10,"timing_attribution":timing(market,cash,har),"results":results,
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
