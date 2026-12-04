#!/usr/bin/env python3
"""FIN-FACTOR-03 issue 201: frozen portfolio-level incremental skill."""
import argparse,json,math,random,statistics
import numpy as np
from scipy.special import expit
import census_fin_factor03 as source
from experiment_fin_factor01_baseline import rank_values,auc,select,loss,economic,avg

PIN="c8caf5c34e858c595d4cf8c7970707add704a613a0ce5bc6ddebc1efe19d59e3"
FIRST,LAST=1990*12+4,2024*12+11
N=25
MODELS={"M1":[0],"M2":[1],"M3":[0,1],"M4":[0,1,2],"M5":[0,1,2,3]}
PERIODS=((1990,2004),(2005,2014),(2015,2024))
COMPARISONS=(("M4","M3"),("M5","M4"),("M1","M0"),("M2","M0"),("M3","M0"))

def cohort(values,t):
    h=[values[j] for j in range(t-14,t-2)]
    rank=rank_values([math.prod(1+x[i] for x in h)-1 for i in range(N)])
    bm=np.repeat(np.arange(5)/4,5);op=np.tile(np.arange(5)/4,5)
    actual=np.array(values[t])
    y=(actual>statistics.mean(values[t])).astype(float)
    return np.column_stack([bm,op,rank,bm*op]),y,actual

def design(x,cols):
    return np.column_stack([np.ones(len(x)),x[:,cols]])

def fit(x,y,cols):
    a=design(x,cols);w=1/N
    if len(set(y))!=2:raise ValueError("Both classes required")
    penalty=np.diag([0.]+[1.]*len(cols))
    def terms(b):
        z=a@b;p=expit(z)
        v=float(w*np.sum(np.logaddexp(0,z)-y*z)+.5*b@penalty@b)
        g=w*(a.T@(p-y))+penalty@b
        h=w*(a.T@((p*(1-p))[:,None]*a))+penalty
        return v,g,h
    b=np.zeros(a.shape[1])
    for _ in range(100):
        v,g,h=terms(b)
        if not np.all(np.isfinite(h)) or np.min(np.linalg.eigvalsh(h))<=0:raise ValueError("Invalid Hessian")
        if np.max(np.abs(g))<=1e-6:return b
        step=np.linalg.solve(h,g);slope=float(g@step)
        for k in range(40):
            scale=2.**(-k);c=b-scale*step
            cv,cg,_=terms(c)
            if cv<=v-1e-4*scale*slope or (cv<=v+1e-12 and np.max(np.abs(cg))<=1e-6):
                b=c;break
        else:raise ValueError("Line search failed")
    raise ValueError("Optimization did not converge")

def evaluate(values,start=FIRST,end=LAST):
    cs={t:cohort(values,t) for t in range(min(values)+14,max(values)+1)}
    rows=[]
    for t in range(start,end+1):
        train=[c for j,c in cs.items() if j<=t-3]
        if len(train)<120:raise ValueError("Insufficient historical months")
        x=np.concatenate([c[0] for c in train]);y=np.concatenate([c[1] for c in train])
        xt,yt,actual=cs[t]
        p={"M0":np.full(N,(1+float(sum(y))/N)/(len(train)+2))}
        for m,cols in MODELS.items():
            p[m]=np.clip(expit(design(xt,cols)@fit(x,y,cols)),1e-12,1-1e-12)
        result={}
        for m,q in p.items():
            b,ll=loss(q,yt);w=select(q)
            result[m]={"brier":b,"log_loss":ll,"auc":auc(q,yt),"gross_return":float(w@actual)}
        rows.append({"t":t,"train_months":len(train),"models":result,"equal25_return":float(np.mean(actual))})
    return rows

def summarize(rows):
    ref=[r["equal25_return"] for r in rows];out={}
    for m in ("M0",*MODELS):
        v=[r["models"][m] for r in rows]
        out[m]={k:avg([x[k] for x in v if x[k] is not None]) for k in ("brier","log_loss","auc")}
        out[m]["brier_skill_vs_M0"]=1-out[m]["brier"]/avg([r["models"]["M0"]["brier"] for r in rows])
        out[m]["economic_gross"]=economic([x["gross_return"] for x in v],ref)
    return {"months":len(rows),"portfolio_months":N*len(rows),"models":out,"equal25_economic_gross":economic(ref,ref)}

def bootstrap(rows,block,reps=20000):
    years=sorted({r["t"]//12 for r in rows})
    groups=[]
    for y in years:
        a=[r for r in rows if r["t"]//12==y]
        groups.append((len(a),[sum(r["models"][m]["brier"]-r["models"][n]["brier"] for r in a) for m,n in COMPARISONS]))
    rng=random.Random(20261204+block);draws=[[] for _ in COMPARISONS]
    for _ in range(reps):
        ids=[]
        while len(ids)<len(groups):
            i=rng.randrange(len(groups));ids.extend((i+j)%len(groups) for j in range(block))
        ids=ids[:len(groups)];den=sum(groups[i][0] for i in ids)
        for k in range(len(COMPARISONS)):draws[k].append(sum(groups[i][1][k] for i in ids)/den)
    out={}
    for (m,n),d in zip(COMPARISONS,draws):
        d.sort();out[m+"-"+n]=[d[int(.025*(reps-1))],d[int(.975*(reps-1))]]
    return out

def self_test():
    start=1979*12;t=start+136
    v={j:tuple((i-12)/1000 for i in range(N)) for j in range(start,start+150)}
    a=evaluate(v,t,t)
    assert a[0]["train_months"]==120
    assert a[0]["models"]["M0"]["auc"]==.5
    assert a[0]["models"]["M4"]["auc"]==1
    assert a[0]["models"]["M4"]["brier"]<a[0]["models"]["M0"]["brier"]
    x,y,_=cohort(v,t)
    assert np.allclose(x[0],[0,0,0,0]) and np.allclose(x[-1],[1,1,1,1])
    v[t-2]=tuple(reversed(v[t-2]));v[t+1]=tuple(reversed(v[t+1]))
    assert evaluate(v,t,t)==a
    assert len(bootstrap(a,1,100))==5
    print("Temporal cutoff, fixed features, equal month weights, fractional ties and future invariance tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=source.capture()
    if meta["sha256"]!=PIN:raise ValueError("Frozen archive mismatch")
    rows=evaluate(values)
    if len(rows)!=416:raise ValueError("Unexpected evaluation coverage")
    print(json.dumps({"status":"EXPLORATORY_REVISED_ACADEMIC_PORTFOLIOS_NOT_STOCK_PREDICTIONS",
        "source_sha256":PIN,"feature_lag_months":3,"primary_comparison":"M4-M3",
        "results":summarize(rows),"periods":{f"{lo}-{hi}":summarize([r for r in rows if lo<=r["t"]//12<=hi]) for lo,hi in PERIODS},
        "paired_brier_difference_bootstrap95":{str(k):bootstrap(rows,k) for k in (1,3)},
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
