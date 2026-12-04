#!/usr/bin/env python3
"""FIN-FACTOR-04, issue 202: overlapping multi-horizon outcomes."""
import argparse,json,math,random,statistics
import numpy as np
from scipy.special import expit
from experiment_fin_factor03_fundamentals import (
    PIN,N,MODELS,source,rank_values,design,fit,loss,auc,select,avg)
FIRST,LAST=1992*12,2024*12
HORIZONS=(3,6,12)
PERIODS=((1992,2004),(2005,2014),(2015,2024))
COMPARISONS=(("M3","M0"),("M4","M3"))

def cohort(values,t,h):
    hist=[values[j] for j in range(t-14,t-2)]
    rank=rank_values([math.prod(1+x[i] for x in hist)-1 for i in range(N)])
    bm=np.repeat(np.arange(5)/4,5);op=np.tile(np.arange(5)/4,5)
    x=np.column_stack([bm,op,rank,bm*op])
    actual=np.array([math.prod(1+values[j][i] for j in range(t,t+h))-1 for i in range(N)])
    y=(actual>statistics.mean(actual.tolist())).astype(float)
    return x,y,actual

def evaluate(values,h,start=FIRST,end=LAST):
    cs={t:cohort(values,t,h) for t in range(min(values)+14,max(values)-h+2)}
    rows=[]
    for t in range(start,end+1):
        train=[c for j,c in cs.items() if j+h-1<=t-3]
        if len(train)<120:raise ValueError("Insufficient matured training outcomes")
        x=np.concatenate([c[0] for c in train]);y=np.concatenate([c[1] for c in train])
        xt,yt,actual=cs[t]
        p={"M0":np.full(N,(1+float(sum(y))/N)/(len(train)+2))}
        for m,cols in MODELS.items():
            p[m]=np.clip(expit(design(xt,cols)@fit(x,y,cols)),1e-12,1-1e-12)
        result={}
        ref=float(np.mean(actual))
        for m,q in p.items():
            b,ll=loss(q,yt);w=select(q)
            result[m]={"brier":b,"log_loss":ll,"auc":auc(q,yt),"gross_active_horizon_return":float(w@actual)-ref}
        rows.append({"t":t,"train_origins":len(train),"last_training_origin":t-h-2,
                     "last_training_outcome_month":t-3,"models":result})
    return rows

def summarize(rows):
    out={}
    for m in ("M0",*MODELS):
        v=[r["models"][m] for r in rows]
        out[m]={k:avg([x[k] for x in v if x[k] is not None]) for k in ("brier","log_loss","auc","gross_active_horizon_return")}
        out[m]["brier_skill_vs_M0"]=1-out[m]["brier"]/avg([r["models"]["M0"]["brier"] for r in rows])
    return {"origins":len(rows),"portfolio_origins":N*len(rows),"models":out}

def bootstrap(rows,h,block,reps=20000):
    years=sorted({r["t"]//12 for r in rows})
    groups=[]
    for y in years:
        a=[r for r in rows if r["t"]//12==y]
        groups.append((len(a),[sum(r["models"][m]["brier"]-r["models"][n]["brier"] for r in a) for m,n in COMPARISONS]))
    rng=random.Random(20261204+h*10+block);draws=[[] for _ in COMPARISONS]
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
    start=1979*12;t=start+160
    v={j:tuple((i-12)/1000 for i in range(N)) for j in range(start,start+180)}
    for h in HORIZONS:
        a=evaluate(v,h,t,t)
        assert a[0]["train_origins"]==160-h-2-14+1
        assert a[0]["last_training_origin"]+h-1==t-3
        assert a[0]["models"]["M0"]["auc"]==.5
        assert a[0]["models"]["M4"]["auc"]==1
        assert a[0]["models"]["M4"]["brier"]<a[0]["models"]["M0"]["brier"]
        x,y,actual=cohort(v,t,h)
        assert np.allclose(x[0],[0,0,0,0]) and np.allclose(x[-1],[1,1,1,1])
        assert abs(actual[-1]-((1.012)**h-1))<1e-12
        changed=dict(v)
        for j in (t-2,t-1,t+h):changed[j]=tuple(reversed(v[j]))
        assert evaluate(changed,h,t,t)==a
        assert len(bootstrap(a,h,3,100))==2
    print("Matured outcomes, compounding, fixed ranks and embargo/future invariance tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=source.capture()
    if meta["sha256"]!=PIN:raise ValueError("Frozen archive mismatch")
    out={}
    for h in HORIZONS:
        rows=evaluate(values,h)
        if len(rows)!=385:raise ValueError("Unexpected common origin count")
        out[str(h)]={"results":summarize(rows),"first_train_origins":rows[0]["train_origins"],
            "january_nonoverlapping_sensitivity":summarize([r for r in rows if r["t"]%12==0]),
            "periods":{f"{lo}-{hi}":summarize([r for r in rows if lo<=r["t"]//12<=hi]) for lo,hi in PERIODS},
            "paired_brier_difference_bootstrap95":{str(k):bootstrap(rows,h,k) for k in (3,5)}}
    print(json.dumps({"status":"EXPLORATORY_MULTI_HORIZON_REVISED_PORTFOLIOS",
        "source_sha256":PIN,"primary_comparison":"H12 M3-M0","primary_block_years":5,
        "origins_overlap":True,"independent_holdout":False,"horizons":out,
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
