#!/usr/bin/env python3
"""FIN-FACTOR-08: causal logit recalibration, fixed protocol issue 206."""
import argparse,json,statistics,random
from pathlib import Path
import numpy as np
from scipy.special import expit,logit
import experiment_fin_factor07_ensemble as ens
import experiment_fin_factor05_adaptive as adapt
import experiment_fin_factor06_switching as sw

FIRST,LAST=ens.FIRST,ens.LAST
H=12
CANDIDATES=("R_M3","R_M0","T60","I60")
COMPARISONS=(("T60","R_M3"),("I60","R_M3"),("T60","R_M0"),("I60","R_M0"))

def fit(q,y,slope=True):
    z=logit(np.clip(q,1e-12,1-1e-12))
    x=np.column_stack([np.ones(len(z)),z]) if slope else np.ones((len(z),1))
    offset=np.zeros(len(z)) if slope else z
    center=np.array([0.,1.]) if slope else np.zeros(1)
    penalty=np.diag([0.,1.]) if slope else np.zeros((1,1))
    w=1/adapt.N
    def terms(b):
        a=x@b+offset;p=expit(a);d=b-center
        return (float(w*np.sum(np.logaddexp(0,a)-y*a)+.5*d@penalty@d),
           w*(x.T@(p-y))+penalty@d,w*(x.T@((p*(1-p))[:,None]*x))+penalty)
    if len(set(y))!=2:raise ValueError("Both classes required")
    b=center.copy()
    for _ in range(100):
        v,g,h=terms(b)
        if not np.all(np.isfinite(h)) or np.min(np.linalg.eigvalsh(h))<=0:raise ValueError("Invalid Hessian")
        if np.max(np.abs(g))<=1e-6:return (float(b[0]),float(b[1]) if slope else 1.)
        step=np.linalg.solve(h,g);d=float(g@step)
        for k in range(40):
            scale=2.**(-k);c=b-scale*step
            cv,cg,_=terms(c)
            if cv<=v-1e-4*scale*d or (cv<=v+1e-12 and np.max(np.abs(cg))<=1e-6):
                b=c;break
        else:raise ValueError("Calibration line search failed")
    raise ValueError("Calibration did not converge")

def apply(q,b):
    return np.clip(expit(b[0]+b[1]*logit(np.clip(q,1e-12,1-1e-12))),1e-12,1-1e-12)

def matured(captured,t):
    ids=sorted(j for j in captured if j+H-1<=t-3)[-60:]
    if ids!=list(range(t-H-61,t-H-1)):raise ValueError("Incomplete matured calibration calendar")
    return np.concatenate([captured[j][0]["R_M3"] for j in ids]),np.concatenate([captured[j][1] for j in ids])

def reliability(q,y):
    idx=np.minimum((q*10).astype(int),9)
    base=float(np.mean(y));unc=base*(1-base);res=rel=0.;bins=[]
    for i in range(10):
        mask=idx==i;n=int(sum(mask))
        if n:
            p=float(np.mean(q[mask]));o=float(np.mean(y[mask]));w=n/len(y)
            rel+=w*(p-o)**2;res+=w*(o-base)**2
        else:p=o=None
        bins.append({"lower":i/10,"upper":(i+1)/10,"n":n,"mean_probability":p,"event_frequency":o})
    raw=float(np.mean((q-y)**2))
    return {"bins":bins,"uncertainty":unc,"resolution":res,"reliability":rel,
       "grouped_brier":unc-res+rel,"raw_brier":raw,"residual":raw-(unc-res+rel),
       "dependent_labels":True}

def replay(values):
    rows,captured,audit=ens.capture(values)
    old=json.loads((Path(__file__).resolve().parents[1]/"data/fin-factor07-ensemble.json").read_text())
    if old["source_sha256"]!=adapt.PIN or old["results"]["origins"]!=301:raise ValueError("Frozen reference mismatch")
    new=ens.summarize(ens.evaluate(rows,captured))
    deltas={}
    for m in ("R_M3","R_M0","U","W60","C"):
        deltas[m]={}
        for k in ("brier","log_loss","gross_active_horizon_return"):
            d=new["models"][m][k]-old["results"]["models"][m][k]
            if abs(d)>1e-10:raise ValueError(f"Factor07 replay mismatch {m} {k}: {d}")
            deltas[m][k]=d
    return rows,captured,{"inherited":audit,"factor07_deltas":deltas}

def evaluate(rows,captured,start=FIRST,end=LAST):
    out=[]
    for r in rows:
        t=r["t"]
        if not start<=t<=end:continue
        probs,y,actual=captured[t]
        q0,y0=matured(captured,t)
        params={"T60":fit(q0,y0),"I60":fit(q0,y0,False)}
        p={m:probs[m] for m in ("R_M3","R_M0")}
        p.update({m:apply(probs["R_M3"],b) for m,b in params.items()})
        metrics={m:ens.score(q,y,actual) for m,q in p.items()}
        out.append({"t":t,"models":metrics,"p":p,"y":y,"params":params})
    if len(out)!=end-start+1:raise ValueError("Incomplete evaluation")
    return out

def summarize(rows):
    out={};ref=statistics.mean(r["models"]["R_M0"]["brier"] for r in rows)
    y=np.concatenate([r["y"] for r in rows])
    for m in CANDIDATES:
        v=[r["models"][m] for r in rows]
        out[m]={k:adapt.avg([x[k] for x in v if x[k] is not None]) for k in
            ("brier","log_loss","auc","auc_tie_lower","auc_tie_upper","auc_tie_midpoint","gross_active_horizon_return")}
        out[m]["brier_skill_vs_R_M0"]=1-out[m]["brier"]/ref
        out[m]["reliability"]=reliability(np.concatenate([r["p"][m] for r in rows]),y)
    params={}
    for m in ("T60","I60"):
        a=np.array([r["params"][m] for r in rows])
        params[m]={k:{"mean":float(a[:,i].mean()),"min":float(a[:,i].min()),"max":float(a[:,i].max())}
                   for i,k in enumerate(("intercept","slope"))}
        params[m]["negative_slope_count"]=int(sum(a[:,1]<0))
    return {"origins":len(rows),"portfolio_origins":adapt.N*len(rows),"models":out,"calibration_parameters":params}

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
    q=np.tile(np.repeat([.2,.8],5),150)
    y=np.tile([1,0,0,0,0,1,1,1,1,0],150).astype(float)
    assert np.allclose(fit(q,y),(0.,1.),atol=1e-8)
    assert np.allclose(fit(q,y,False),(0.,1.),atol=1e-8)
    assert np.allclose(apply(q,(0.,1.)),q)
    assert abs(reliability(q,y)["residual"])<1e-12
    q2=np.linspace(.1,.9,len(y));b=fit(q2,y)
    p=apply(q2,b);z=logit(q2)
    assert abs(sum(p-y)/adapt.N)<1e-6
    assert abs(z@(p-y)/adapt.N+b[1]-1)<1e-6
    c={j:({"R_M3":q[:25].copy()},y[:25].copy(),None) for j in range(101)}
    t=80;a=matured(c,t);d=deepcopy(c)
    for j in range(t-H-1,101):d[j][1][:]=1-d[j][1]
    assert all(np.array_equal(x,z) for x,z in zip(a,matured(d,t)))
    assert fit(*a)==fit(*matured(d,t))
    try:matured({j:v for j,v in c.items() if j!=t-H-2},t)
    except ValueError:pass
    else:raise AssertionError("Missing mature origin accepted")
    print("Identity, penalized gradient, calibration reliability and maturity invariance tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=adapt.source.capture()
    if meta["sha256"]!=adapt.PIN:raise ValueError("Frozen archive mismatch")
    history,captured,audit=replay(values)
    rows=evaluate(history,captured)
    if len(rows)!=301:raise ValueError("Unexpected coverage")
    print(json.dumps({"status":"EXPLORATORY_CAUSAL_PROBABILITY_CALIBRATION","source_sha256":adapt.PIN,
      "primary_comparison":"T60-R_M3","primary_block_years":5,"replay_audit":audit,
      "independent_holdout":False,"horizon_months":H,"results":summarize(rows),
      "periods":{f"{lo}-{hi}":summarize([r for r in rows if lo<=r["t"]//12<=hi]) for lo,hi in sw.PERIODS},
      "january_nonoverlapping_sensitivity":summarize([r for r in rows if r["t"]%12==0]),
      "paired_brier_difference_bootstrap95":{str(k):bootstrap(rows,k) for k in (3,5)},
      "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
