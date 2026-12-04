#!/usr/bin/env python3
"""FIN-FACTOR-05, issue 203: fixed adaptive training modes."""
import argparse,json,random
from pathlib import Path
import numpy as np
from scipy.special import expit
from experiment_fin_factor04_horizons import (
    FIRST,LAST,PERIODS,cohort,PIN,N,source,design,fit,loss,auc,select,avg,
    evaluate as original_evaluate)
H=12
MODES=("E","R","D")
COLS={"M2":[1],"M3":[0,1]}
COMPARISONS=(("R_M3","E_M3"),("R_M3","R_M0"),("D_M3","E_M3"),
 ("D_M3","D_M0"),("R_M2","E_M2"),("D_M2","E_M2"),
 ("R_M2","R_M0"),("D_M2","D_M0"),("E_M2","E_M0"))

def weights(n,mode):
    if n<120:raise ValueError("Insufficient matured origins")
    if mode=="E":return np.ones(n)
    if mode=="R":return np.r_[np.zeros(n-120),np.ones(120)]
    if mode=="D":
        w=2.**(-np.arange(n-1,-1,-1)/60)
        return w*n/w.sum()
    raise ValueError("Unknown mode")

def weighted_fit(x,y,cols,w):
    a=design(x,cols);v=np.repeat(w,N)/N
    if len(set(y[v>0]))!=2:raise ValueError("Both classes required")
    penalty=np.diag([0.]+[1.]*len(cols))
    def terms(b):
        z=a@b;p=expit(z)
        val=float(v@(np.logaddexp(0,z)-y*z)+.5*b@penalty@b)
        g=a.T@(v*(p-y))+penalty@b
        h=a.T@((v*p*(1-p))[:,None]*a)+penalty
        return val,g,h
    b=np.zeros(a.shape[1])
    for _ in range(100):
        val,g,h=terms(b)
        if not np.all(np.isfinite(h)) or np.min(np.linalg.eigvalsh(h))<=0:
            raise ValueError("Invalid Hessian")
        if np.max(np.abs(g))<=1e-6:return b
        step=np.linalg.solve(h,g);slope=float(g@step)
        for k in range(40):
            scale=2.**(-k);c=b-scale*step
            cv,cg,_=terms(c)
            if cv<=val-1e-4*scale*slope or (cv<=val+1e-12 and np.max(np.abs(cg))<=1e-6):
                b=c;break
        else:raise ValueError("Line search failed")
    raise ValueError("Optimization did not converge")

def evaluate(values,modes=MODES,start=FIRST,end=LAST):
    cs={t:cohort(values,t,H) for t in range(min(values)+14,max(values)-H+2)}
    rows=[]
    for t in range(start,end+1):
        train=[c for j,c in cs.items() if j+H-1<=t-3]
        n=len(train)
        x=np.concatenate([c[0] for c in train]);y=np.concatenate([c[1] for c in train])
        xt,yt,actual=cs[t];ref=float(np.mean(actual))
        result={}
        for mode in modes:
            w=weights(n,mode)
            p={"M0":np.full(N,(1+float(w@y.reshape(n,N).mean(axis=1)))/(w.sum()+2))}
            for m,cols in COLS.items():
                if mode=="E":b=fit(x,y,cols)
                elif mode=="R":b=fit(x[-120*N:],y[-120*N:],cols)
                else:b=weighted_fit(x,y,cols,w)
                p[m]=np.clip(expit(design(xt,cols)@b),1e-12,1-1e-12)
            for m,q in p.items():
                bl,ll=loss(q,yt)
                result[mode+"_"+m]={"brier":bl,"log_loss":ll,"auc":auc(q,yt),
                    "gross_active_horizon_return":float(select(q)@actual)-ref}
        rows.append({"t":t,"models":result})
    return rows

def summarize(rows):
    out={}
    for m in rows[0]["models"]:
        v=[r["models"][m] for r in rows]
        out[m]={k:avg([x[k] for x in v if x[k] is not None]) for k in
            ("brier","log_loss","auc","gross_active_horizon_return")}
        base=avg([r["models"][m[0]+"_M0"]["brier"] for r in rows])
        out[m]["brier_skill_vs_M0"]=1-out[m]["brier"]/base
    return {"origins":len(rows),"portfolio_origins":N*len(rows),"models":out}

def replay(rows):
    path=Path(__file__).resolve().parents[1]/"data/fin-factor04-horizons.json"
    old=json.loads(path.read_text())["horizons"]["12"]["results"]
    new=summarize(rows)
    if new["origins"]!=old["origins"]:raise ValueError("Replay coverage")
    for m in ("M0","M2","M3"):
        for k,v in old["models"][m].items():
            if abs(v-new["models"]["E_"+m][k])>1e-10:
                raise ValueError(f"Replay mismatch {m} {k}: expected {v!r}, observed {new['models']['E_'+m][k]!r}")
    return True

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
    start=1979*12;t=start+160
    v={j:tuple((i-12)/1000 for i in range(N)) for j in range(start,start+180)}
    w=weights(150,"R");assert np.count_nonzero(w)==120 and w.sum()==120
    w=weights(150,"D");assert abs(w.sum()-150)<1e-10 and abs(w[-61]/w[-1]-.5)<1e-12
    x,y,_=cohort(v,t,H);x=np.tile(x,(120,1));y=np.tile(y,120)
    assert np.allclose(fit(x,y,[0,1]),weighted_fit(x,y,[0,1],np.ones(120)),atol=1e-8,rtol=0)
    a=evaluate(v,start=t,end=t)
    changed=dict(v)
    for j in (t-2,t-1,t+H):changed[j]=tuple(reversed(v[j]))
    assert evaluate(changed,start=t,end=t)==a
    assert a[0]["models"]["D_M3"]["auc"]==1
    assert len(bootstrap(a,3,100))==len(COMPARISONS)
    print("Fixed weights, solver agreement, embargo/future invariance tests passed")

def diagnose(values):
    import experiment_fin_factor04_horizons as original
    tol=1e-12
    calls=[]
    saved=original.auc
    def record(q,y):
        calls.append((q.copy(),y.copy()))
        return saved(q,y)
    original.auc=record
    try:
        raw=original_evaluate(values,H)
    finally:
        original.auc=saved
    order=["M0",*original.MODELS]
    if len(calls)!=len(raw)*len(order):raise ValueError("Unexpected scorer call count")
    rows=[{"t":r["t"],"models":{"E_"+m:r["models"][m] for m in ("M0","M2","M3")}} for r in raw]
    old=json.loads((Path(__file__).resolve().parents[1]/"data/fin-factor04-horizons.json").read_text())["horizons"]["12"]["results"]
    new=summarize(rows)
    deltas={m:{k:{"expected":v,"observed":new["models"]["E_"+m][k],
        "delta":new["models"]["E_"+m][k]-v} for k,v in old["models"][m].items()}
        for m in ("M0","M2","M3")}
    lo=[];hi=[];retlo=[];rethi=[];near=exact=boundary=0
    for i,r in enumerate(raw):
        q,y=calls[i*len(order)+order.index("M3")]
        if not np.any(y==1) or not np.any(y==0):raise ValueError("Undefined AUC")
        d=q[y==1,None]-q[None,y==0]
        if abs(float(np.mean((d>0)+.5*(d==0)))-r["models"]["M3"]["auc"])>1e-12:
            raise ValueError("AUC pair reconstruction mismatch")
        near+=int(np.sum(np.abs(d)<=tol));exact+=int(np.sum(d==0))
        lo.append(float(np.mean(d>tol)));hi.append(float(np.mean(d>=-tol)))
        cut=sorted(q,reverse=True)[2]
        fixed=q>cut+tol;amb=np.abs(q-cut)<=tol
        k=3-int(sum(fixed))
        if not 0<=k<=sum(amb):raise ValueError("Invalid boundary envelope")
        _,_,actual=cohort(values,r["t"],H);a=sorted(actual[amb])
        if sum(amb)>k:boundary+=1
        ref=float(np.mean(actual));base=float(sum(actual[fixed]))
        retlo.append((base+sum(a[:k]))/3-ref)
        rethi.append((base+sum(a[len(a)-k:]))/3-ref)
    envelopes={"auc":[avg(lo),avg(hi)],"gross_active_horizon_return":[avg(retlo),avg(rethi)]}
    print(json.dumps({"status":"REPLAY_DIAGNOSTIC_ONLY","source_sha256":PIN,
       "origins":len(rows),"absolute_probability_tolerance":tol,
       "m3_near_class_pairs_including_exact":near,"m3_exact_class_pairs":exact,
       "m3_ambiguous_top3_origins":boundary,"m3_envelopes":envelopes,
       "m3_original_inside_envelopes":{k:bool(bounds[0]-1e-12<=old["models"]["M3"][k]<=bounds[1]+1e-12) for k,bounds in envelopes.items()},
       "replay_deltas":deltas,"adaptive_scoring_performed":False,"new_forecasts":0,"modified_forecasts":0},
       indent=2,allow_nan=False))

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--diagnose-only",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=source.capture()
    if meta["sha256"]!=PIN:raise ValueError("Frozen archive mismatch")
    if a.diagnose_only:diagnose(values);return
    original=original_evaluate(values,H)
    prior=[{"t":r["t"],"models":{"E_"+m:r["models"][m] for m in ("M0","M2","M3")}} for r in original]
    replay(prior)
    print("Original FIN-FACTOR-04 replay passed",file=__import__("sys").stderr)
    adaptive=evaluate(values,("R","D"))
    if len(prior)!=385 or len(adaptive)!=385:raise ValueError("Unexpected coverage")
    rows=[]
    for p,a in zip(prior,adaptive):
        if p["t"]!=a["t"]:raise ValueError("Origin alignment mismatch")
        rows.append({"t":p["t"],"models":{**p["models"],**a["models"]}})
    replay(rows)
    print(json.dumps({"status":"EXPLORATORY_ADAPTIVE_REVISED_PORTFOLIOS",
      "source_sha256":PIN,"primary_comparison":"R_M3-E_M3","primary_block_years":5,
      "replay_passed":True,"independent_holdout":False,"horizon_months":H,
      "results":summarize(rows),"periods":{f"{lo}-{hi}":summarize([r for r in rows if lo<=r["t"]//12<=hi]) for lo,hi in PERIODS},
      "january_nonoverlapping_sensitivity":summarize([r for r in rows if r["t"]%12==0]),
      "paired_brier_difference_bootstrap95":{str(k):bootstrap(rows,k) for k in (3,5)},
      "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
