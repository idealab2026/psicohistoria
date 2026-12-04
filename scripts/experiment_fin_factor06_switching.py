#!/usr/bin/env python3
"""FIN-FACTOR-06 issue 204: causal expert switching on matured forecast losses."""
import argparse,json,random,statistics
from pathlib import Path
from collections import Counter
import experiment_fin_factor05_adaptive as adapt
import experiment_fin_factor04_horizons as original

H=12
FIRST,LAST=1999*12,2024*12
EXPERTS=("R_M3","E_M3","D_M3")
CANDIDATES=(*EXPERTS,"R_M0","S60","S36")
COMPARISONS=(("S60","R_M3"),("S60","E_M3"),("S60","D_M3"),("S60","R_M0"),("S36","R_M3"))
PERIODS=((1999,2004),(2005,2014),(2015,2024))

def choose(history,t,n):
    matured=[r for r in history if r["t"]+H-1<=t-3]
    if len(matured)<n:raise ValueError("Insufficient matured forecast history")
    recent=matured[-n:]
    if [r["t"] for r in recent]!=list(range(t-H-2-n+1,t-H-1)):
        raise ValueError("Incomplete matured calendar")
    return min(EXPERTS,key=lambda m:statistics.mean(r["models"][m]["brier"] for r in recent))

def switch(rows,start=FIRST,end=LAST):
    if [r["t"] for r in rows]!=list(range(rows[0]["t"],rows[-1]["t"]+1)):
        raise ValueError("Noncontiguous history")
    out=[]
    for r in rows:
        t=r["t"]
        if not start<=t<=end:continue
        choice={f"S{n}":choose(rows,t,n) for n in (60,36)}
        metrics={m:r["models"][m] for m in (*EXPERTS,"R_M0")}
        metrics.update({s:r["models"][m] for s,m in choice.items()})
        out.append({"t":t,"models":metrics,"choice":choice})
    if len(out)!=end-start+1:raise ValueError("Incomplete evaluation")
    return out

def replay(values):
    calls=[]
    saved=original.auc
    def record(q,y):
        calls.append(adapt.tie_fields(q,y))
        return saved(q,y)
    original.auc=record
    try:
        raw=adapt.original_evaluate(values,H)
    finally:
        original.auc=saved
    order=["M0",*original.MODELS]
    if len(calls)!=len(raw)*len(order):raise ValueError("Unexpected scorer call count")
    prior=[{"t":r["t"],"models":{"E_"+m:{**r["models"][m],
       **calls[i*len(order)+order.index(m)]} for m in ("M0","M2","M3")}} for i,r in enumerate(raw)]
    audit=adapt.replay(prior)
    adaptive=adapt.evaluate(values,("R","D"))
    if len(prior)!=385 or len(adaptive)!=385:raise ValueError("Unexpected replay coverage")
    rows=[]
    for p,a in zip(prior,adaptive):
        if p["t"]!=a["t"]:raise ValueError("Replay origin alignment mismatch")
        rows.append({"t":p["t"],"models":{**p["models"],**a["models"]}})
    old=json.loads((Path(__file__).resolve().parents[1]/"data/fin-factor05-adaptive.json").read_text())
    if old["source_sha256"]!=adapt.PIN or old["results"]["origins"]!=385:raise ValueError("Frozen reference mismatch")
    new=adapt.summarize(rows)
    deltas={}
    for m in (*EXPERTS,"R_M0"):
        deltas[m]={}
        for k in ("brier","log_loss","gross_active_horizon_return"):
            d=new["models"][m][k]-old["results"]["models"][m][k]
            if abs(d)>1e-10:raise ValueError(f"Replay mismatch {m} {k}: {d}")
            deltas[m][k]=d
    return rows,{"factor04":audit,"factor05_deltas":deltas}

def summarize(rows):
    out={};ref=statistics.mean(r["models"]["R_M0"]["brier"] for r in rows)
    for m in CANDIDATES:
        v=[r["models"][m] for r in rows]
        out[m]={k:adapt.avg([x[k] for x in v if x[k] is not None]) for k in
            ("brier","log_loss","auc","auc_tie_lower","auc_tie_upper","auc_tie_midpoint","gross_active_horizon_return")}
        out[m]["brier_skill_vs_R_M0"]=1-out[m]["brier"]/ref
    choices={}
    for s in ("S60","S36"):
        seq=[r["choice"][s] for r in rows]
        c=Counter(seq)
        choices[s]={"counts":{m:c[m] for m in EXPERTS},
            "switches_between_sampled_origins":sum(a!=b for a,b in zip(seq,seq[1:]))}
    return {"origins":len(rows),"portfolio_origins":adapt.N*len(rows),"models":out,"selection":choices}

def bootstrap(rows,block,reps=20000):
    years=sorted({r["t"]//12 for r in rows});groups=[]
    for y in years:
        a=[r for r in rows if r["t"]//12==y]
        groups.append((len(a),[sum(r["models"][m]["brier"]-r["models"][n]["brier"]
            for r in a) for m,n in COMPARISONS]))
    rng=random.Random(20261204+block);draws=[[] for _ in COMPARISONS]
    for _ in range(reps):
        ids=[]
        while len(ids)<len(groups):
            i=rng.randrange(len(groups));ids.extend((i+j)%len(groups) for j in range(block))
        ids=ids[:len(groups)];den=sum(groups[i][0] for i in ids)
        for k in range(len(COMPARISONS)):draws[k].append(sum(groups[i][1][k] for i in ids)/den)
    return {m+"-"+n:[sorted(d)[int(.025*(reps-1))],sorted(d)[int(.975*(reps-1))]]
            for (m,n),d in zip(COMPARISONS,draws)}

def self_test():
    from copy import deepcopy
    rows=[{"t":j,"models":{m:{"brier":.2} for m in (*EXPERTS,"R_M0")}} for j in range(101)]
    t=80
    assert choose(rows,t,60)=="R_M3"
    last=t-H-2
    for j in range(last-59,last+1):rows[j]["models"]["D_M3"]["brier"]=.1
    assert choose(rows,t,60)=="D_M3"
    changed=deepcopy(rows)
    for j in range(last+1,len(rows)):
        changed[j]["models"]["E_M3"]["brier"]=0.
        changed[j]["models"]["D_M3"]["brier"]=1.
    assert choose(changed,t,60)==choose(rows,t,60)
    assert choose(changed,t,36)==choose(rows,t,36)
    assert switch(changed,t,t)[0]["choice"]==switch(rows,t,t)[0]["choice"]
    assert choose(rows,last+H+1,60)=="D_M3"
    try:choose(rows[:last],t,60)
    except ValueError:pass
    else:raise AssertionError("Incomplete maturity calendar accepted")
    assert len(bootstrap(switch(rows,t,t),3,100))==len(COMPARISONS)
    print("Matured loss calendar, exact tie priority and future mutation tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=adapt.source.capture()
    if meta["sha256"]!=adapt.PIN:raise ValueError("Frozen archive mismatch")
    history,audit=replay(values)
    rows=switch(history)
    if len(rows)!=301:raise ValueError("Unexpected evaluation coverage")
    print(json.dumps({"status":"EXPLORATORY_CAUSAL_EXPERT_SWITCHING",
       "source_sha256":adapt.PIN,"replay_audit":audit,"primary_comparison":"S60-R_M3","primary_block_years":5,
       "independent_holdout":False,"horizon_months":H,"results":summarize(rows),
       "periods":{f"{lo}-{hi}":summarize([r for r in rows if lo<=r["t"]//12<=hi]) for lo,hi in PERIODS},
       "january_nonoverlapping_sensitivity":summarize([r for r in rows if r["t"]%12==0]),
       "paired_brier_difference_bootstrap95":{str(k):bootstrap(rows,k) for k in (3,5)},
       "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
