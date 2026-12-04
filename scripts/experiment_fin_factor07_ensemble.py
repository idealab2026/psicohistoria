#!/usr/bin/env python3
"""FIN-FACTOR-07 issue 205: probability ensembles with matured loss weighting."""
import argparse,json,random,statistics
from pathlib import Path
import numpy as np
import experiment_fin_factor06_switching as sw
import experiment_fin_factor05_adaptive as adapt
import experiment_fin_factor04_horizons as original

H=sw.H
FIRST,LAST=sw.FIRST,sw.LAST
EXPERTS=sw.EXPERTS
CANDIDATES=(*EXPERTS,"R_M0","U","W60","C")
COMPARISONS=(("U","R_M3"),("W60","R_M3"),("C","R_M3"),("U","R_M0"),("W60","R_M0"),("C","R_M0"))

def dynamic_weights(history,t):
    recent=[r for r in history if r["t"]+H-1<=t-3][-60:]
    if [r["t"] for r in recent]!=list(range(t-H-61,t-H-1)):
        raise ValueError("Incomplete matured loss history")
    losses=np.array([statistics.mean(r["models"][m]["brier"] for r in recent) for m in EXPERTS])
    w=np.exp(-100*(losses-losses.min()))
    return w/w.sum()

def combine(probs,w):
    a=np.stack([probs[m] for m in EXPERTS])
    if not np.all(np.isfinite(a)) or np.any(a<0) or np.any(a>1):
        raise ValueError("Invalid probabilities")
    if np.any(w<0) or abs(float(sum(w))-1)>1e-12:raise ValueError("Invalid weights")
    return w@a

def score(q,y,actual):
    b,ll=adapt.loss(q,y)
    return {"brier":b,"log_loss":ll,"auc":adapt.auc(q,y),
        "gross_active_horizon_return":float(adapt.select(q)@actual)-float(np.mean(actual)),
        **adapt.tie_fields(q,y)}

def capture(values):
    ec=[];ac=[]
    old_e,old_a=original.auc,adapt.auc
    def rec_e(q,y):
        ec.append((q.copy(),y.copy()))
        return old_e(q,y)
    def rec_a(q,y):
        ac.append((q.copy(),y.copy()))
        return old_a(q,y)
    original.auc=rec_e;adapt.auc=rec_a
    try:
        rows,audit=sw.replay(values)
    finally:
        original.auc=old_e;adapt.auc=old_a
    eo=["M0",*original.MODELS]
    ao=[mode+"_"+m for mode in ("R","D") for m in ("M0",*adapt.COLS)]
    if len(ec)!=385*len(eo) or len(ac)!=385*len(ao) or len(rows)!=385:
        raise ValueError("Capture count mismatch")
    out={}
    for i,r in enumerate(rows):
        _,y,actual=adapt.cohort(values,r["t"],H)
        captured={"E_M3":ec[i*len(eo)+eo.index("M3")]}
        captured.update({m:ac[i*len(ao)+ao.index(m)] for m in ("R_M3","D_M3","R_M0")})
        probs={}
        for m,(q,yy) in captured.items():
            if not np.array_equal(y,yy):raise ValueError("Label alignment mismatch")
            metrics=score(q,y,actual)
            for k in ("brier","log_loss","gross_active_horizon_return"):
                if abs(metrics[k]-r["models"][m][k])>1e-10:raise ValueError(f"Capture metric mismatch {m} {k}")
            probs[m]=q
        out[r["t"]]=(probs,y,actual)
    old=json.loads((Path(__file__).resolve().parents[1]/"data/fin-factor06-switching.json").read_text())
    if old["source_sha256"]!=adapt.PIN or old["results"]["origins"]!=301:raise ValueError("Frozen reference mismatch")
    deltas={}
    for m in (*EXPERTS,"R_M0"):
        deltas[m]={}
        for k in ("brier","log_loss","gross_active_horizon_return"):
            v=statistics.mean(r["models"][m][k] for r in rows if FIRST<=r["t"]<=LAST)
            d=v-old["results"]["models"][m][k]
            if abs(d)>1e-10:raise ValueError(f"Factor06 replay mismatch {m} {k}: {d}")
            deltas[m][k]=d
    return rows,out,{"inherited":audit,"factor06_deltas":deltas,"captured_vectors_verified":385*4}

def evaluate(rows,captured,start=FIRST,end=LAST):
    out=[]
    for r in rows:
        t=r["t"]
        if not start<=t<=end:continue
        probs,y,actual=captured[t]
        w=dynamic_weights(rows,t)
        u=combine(probs,np.ones(3)/3)
        p={"U":u,"W60":combine(probs,w),"C":.5*u+.5*probs["R_M0"]}
        metrics={m:r["models"][m] for m in (*EXPERTS,"R_M0")}
        metrics.update({m:score(q,y,actual) for m,q in p.items()})
        out.append({"t":t,"models":metrics,"weights":w.tolist()})
    if len(out)!=end-start+1:raise ValueError("Incomplete evaluation")
    return out

def summarize(rows):
    out={};ref=statistics.mean(r["models"]["R_M0"]["brier"] for r in rows)
    for m in CANDIDATES:
        v=[r["models"][m] for r in rows]
        out[m]={k:adapt.avg([x[k] for x in v if x[k] is not None]) for k in
            ("brier","log_loss","auc","auc_tie_lower","auc_tie_upper","auc_tie_midpoint","gross_active_horizon_return")}
        out[m]["brier_skill_vs_R_M0"]=1-out[m]["brier"]/ref
    w=np.array([r["weights"] for r in rows])
    return {"origins":len(rows),"portfolio_origins":adapt.N*len(rows),"models":out,
        "W60_weights":{m:{"mean":float(w[:,i].mean()),"min":float(w[:,i].min()),"max":float(w[:,i].max())} for i,m in enumerate(EXPERTS)}}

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
    rows=[{"t":j,"models":{m:{"brier":.2} for m in EXPERTS}} for j in range(101)]
    t=80
    assert np.allclose(dynamic_weights(rows,t),np.ones(3)/3)
    last=t-H-2
    for j in range(last-59,last+1):rows[j]["models"]["D_M3"]["brier"]=.1
    w=dynamic_weights(rows,t)
    assert w[2]>w[0] and abs(sum(w)-1)<1e-12
    changed=deepcopy(rows)
    for j in range(last+1,len(rows)):changed[j]["models"]["E_M3"]["brier"]=0.
    assert np.array_equal(dynamic_weights(rows,t),dynamic_weights(changed,t))
    p={m:np.array([a,1-a]) for m,a in zip(EXPERTS,(.2,.5,.8))}
    u=combine(p,np.ones(3)/3)
    assert np.allclose(u,[.5,.5])
    y=np.array([1.,0.])
    assert adapt.loss(u,y)[0]<statistics.mean(adapt.loss(q,y)[0] for q in p.values())
    try:dynamic_weights(rows[:last],t)
    except ValueError:pass
    else:raise AssertionError("Incomplete maturity calendar accepted")
    print("Probability pooling, nonlinear loss, normalization and maturity invariance tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=adapt.source.capture()
    if meta["sha256"]!=adapt.PIN:raise ValueError("Frozen archive mismatch")
    history,captured,audit=capture(values)
    rows=evaluate(history,captured)
    if len(rows)!=301:raise ValueError("Unexpected evaluation coverage")
    print(json.dumps({"status":"EXPLORATORY_PROBABILITY_ENSEMBLES","source_sha256":adapt.PIN,
      "primary_comparison":"U-R_M3","primary_block_years":5,"replay_audit":audit,
      "independent_holdout":False,"horizon_months":H,"results":summarize(rows),
      "periods":{f"{lo}-{hi}":summarize([r for r in rows if lo<=r["t"]//12<=hi]) for lo,hi in sw.PERIODS},
      "january_nonoverlapping_sensitivity":summarize([r for r in rows if r["t"]%12==0]),
      "paired_brier_difference_bootstrap95":{str(k):bootstrap(rows,k) for k in (3,5)},
      "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
