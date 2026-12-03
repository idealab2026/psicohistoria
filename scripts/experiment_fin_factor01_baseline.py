#!/usr/bin/env python3
"""FIN-FACTOR-01 issue 199: frozen academic portfolio-level probability benchmark."""
import argparse,json,math,random,statistics
import numpy as np
from scipy.special import expit
import census_fin_factor01 as source
import experiment_fin_asset02_baseline as asset

PIN="c5facfa3f26a4eccf70d3cad87865e8128ed040f8a8f902b9732560a908d820e"
FIRST,LAST=1990*12,2024*12+11
N=25
MODELS=("trailing_logit","static_logit","prevalence")
PERIODS=((1990,2004),(2005,2014),(2015,2024))

def rank_values(v):
    rr=asset.ranks(dict(enumerate(v)))
    return np.array([rr[i] for i in range(len(v))])

def cohort(values,t):
    history=[values[j] for j in range(t-14,t-2)]
    scores=[math.prod(1+x[i] for x in history)-1 for i in range(N)]
    rank=rank_values(scores)
    actual=values[t]
    base=statistics.mean(actual)
    y=[int(r>base) for r in actual]
    static=[(i%5)/4 for i in range(N)]
    return {"trailing":{"rows":[(i,float(rank[i]),y[i],actual[i]) for i in range(N)]},
            "static":{"rows":[(i,static[i],y[i],actual[i]) for i in range(N)]},
            "rank":rank,"actual":np.array(actual),"y":np.array(y)}

def auc(score,y):
    n=len(y);pos=int(sum(y));neg=n-pos
    if not pos or not neg:return None
    rr=rank_values(score)*(n-1)+1
    return float((sum(rr[y==1])-pos*(pos+1)/2)/(pos*neg))

def select(scores,k=3):
    cut=sorted(scores,reverse=True)[k-1]
    n=int(sum(scores>cut));t=int(sum(scores==cut))
    return np.array([1/k if x>cut else (k-n)/(k*t) if x==cut else 0. for x in scores])

def loss(p,y):
    return float(np.mean((p-y)**2)),float(np.mean(-y*np.log(p)-(1-y)*np.log1p(-p)))

def fit(train):
    # Same objective as asset.fit; solve the two-dimensional strictly convex
    # problem with a damped Newton method rather than changing the model.
    x=np.array([r[1] for c in train for r in c["rows"]],dtype=float)
    y=np.array([r[2] for c in train for r in c["rows"]],dtype=float)
    w=np.array([1/len(c["rows"]) for c in train for r in c["rows"]],dtype=float)
    if len(set(y))!=2:raise ValueError("Training lacks both classes")
    a=np.column_stack([np.ones(len(x)),x])
    penalty=np.array([[0.,0.],[0.,1.]])
    def terms(beta):
        z=a@beta;p=expit(z)
        value=float(np.sum(w*(np.logaddexp(0,z)-y*z))+.5*beta[1]**2)
        gradient=a.T@(w*(p-y))+penalty@beta
        hessian=a.T@((w*p*(1-p))[:,None]*a)+penalty
        return value,gradient,hessian
    beta=np.zeros(2)
    for _ in range(100):
        value,g,h=terms(beta)
        if not np.all(np.isfinite(h)) or np.min(np.linalg.eigvalsh(h))<=0:
            raise ValueError("Nonpositive logistic Hessian")
        if np.max(np.abs(g))<=1e-6:return beta
        step=np.linalg.solve(h,g);slope=float(g@step)
        for k in range(40):
            scale=2.**(-k);candidate=beta-scale*step
            cv,cg,_=terms(candidate)
            # Roundoff may obscure tiny objective decrements near the optimum;
            # accept only if the original gradient gate is satisfied.
            if cv<=value-1e-4*scale*slope or (cv<=value+1e-12 and np.max(np.abs(cg))<=1e-6):
                beta=candidate;break
        else:raise ValueError("Newton line search failed")
    raise ValueError("Newton optimization did not converge")

def evaluate(values,start=FIRST,end=LAST):
    cs={t:cohort(values,t) for t in range(min(values)+14,max(values)+1)}
    rows=[];skipped=[]
    for t in range(start,end+1):
        train=[c for j,c in cs.items() if j<=t-3]
        if len(train)<120:
            skipped.append(source.month_name(t) if hasattr(source,"month_name") else f"{t//12:04d}-{t%12+1:02d}")
            continue
        c=cs[t];y=c["y"];actual=c["actual"]
        prevalence=(1+sum(float(np.mean(x["y"])) for x in train))/(len(train)+2)
        b1=fit([x["trailing"] for x in train]);b2=fit([x["static"] for x in train])
        p={"trailing_logit":np.clip(expit(b1[0]+b1[1]*c["rank"]),1e-12,1-1e-12),
           "static_logit":np.clip(expit(b2[0]+b2[1]*np.array([(i%5)/4 for i in range(N)])),1e-12,1-1e-12),
           "prevalence":np.full(N,prevalence)}
        truth=select(actual);metrics={}
        for m,q in p.items():
            b,ll=loss(q,y);w=select(q)
            metrics[m]={"brier":b,"log_loss":ll,"auc":auc(q,y),
                        "top3_overlap_fraction":float(3*w@truth),"gross_return":float(w@actual)}
        rows.append({"t":t,"train_months":len(train),"models":metrics,
                     "raw_rank_auc":auc(c["rank"],y),"equal25_return":float(np.mean(actual))})
    return rows,skipped

def avg(v):return statistics.mean(v) if v else None

def economic(returns,ref):
    nav=peak=1.;dd=0.
    for r in returns:
        nav*=1+r;peak=max(peak,nav);dd=min(dd,nav/peak-1)
    return {"cagr":nav**(12/len(returns))-1,"annualized_volatility":math.sqrt(12)*statistics.pstdev(returns),
            "max_drawdown_month_end":dd,"annualized_arithmetic_active_return":12*avg([a-b for a,b in zip(returns,ref)])}

def summarize(rows):
    if not rows:return None
    ref=[r["equal25_return"] for r in rows];models={}
    for m in MODELS:
        vals=[r["models"][m] for r in rows]
        metrics={k:avg([x[k] for x in vals if x[k] is not None]) for k in ("brier","log_loss","auc","top3_overlap_fraction")}
        metrics["brier_skill_vs_prevalence"]=1-metrics["brier"]/avg([r["models"]["prevalence"]["brier"] for r in rows])
        metrics["economic_gross"]=economic([x["gross_return"] for x in vals],ref)
        models[m]=metrics
    return {"months":len(rows),"portfolio_months":N*len(rows),"models":models,
            "raw_rank_auc":avg([r["raw_rank_auc"] for r in rows if r["raw_rank_auc"] is not None]),
            "equal25_economic_gross":economic(ref,ref)}

def bootstrap(rows,block,reps=20000):
    years=sorted({r["t"]//12 for r in rows})
    groups=[]
    for y in years:
        a=[r for r in rows if r["t"]//12==y]
        groups.append((len(a),sum(r["models"]["trailing_logit"]["brier"]-r["models"]["prevalence"]["brier"] for r in a)))
    rng=random.Random(20261203+block);draws=[]
    for _ in range(reps):
        ids=[]
        while len(ids)<len(groups):
            i=rng.randrange(len(groups));ids.extend((i+j)%len(groups) for j in range(block))
        ids=ids[:len(groups)]
        draws.append(sum(groups[i][1] for i in ids)/sum(groups[i][0] for i in ids))
    draws.sort()
    return [draws[int(.025*(reps-1))],draws[int(.975*(reps-1))]]

def self_test():
    assert np.allclose(select(np.ones(N)),np.ones(N)/N)
    assert auc(np.array([1,1]),np.array([0,1]))==.5
    start=1979*12
    v={t:tuple((i-12)/1000 for i in range(N)) for t in range(start,start+150)}
    t=start+136
    train=[cohort(v,j)["trailing"] for j in range(start+14,t-2)]
    assert np.allclose(fit(train),asset.fit(train),atol=2e-6,rtol=0)
    a,skip=evaluate(v,t-1,t)
    assert len(skip)==1 and len(a)==1 and a[0]["train_months"]==120
    assert a[0]["models"]["trailing_logit"]["auc"]==1
    assert a[0]["models"]["trailing_logit"]["top3_overlap_fraction"]>0.999999
    v[t+1]=tuple(reversed(v[t+1]))
    assert evaluate(v,t,t)[0]==a
    assert bootstrap(a,1,100)[0]<0
    print("Fixed temporal cutoff, month weights, ties, AUC and future invariance tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=source.capture()
    if meta["sha256"]!=PIN:raise ValueError("Frozen factor archive mismatch")
    rows,skipped=evaluate(values)
    if len(rows)!=416 or len(skipped)!=4:raise ValueError("Unexpected warmup coverage")
    print(json.dumps({"status":"EXPLORATORY_REVISED_ACADEMIC_PORTFOLIOS_NOT_STOCK_PREDICTIONS",
        "source_sha256":PIN,"feature_lag_months":3,"solver":"DAMPED_NEWTON_SAME_RIDGE_OBJECTIVE","warmup_exclusions":skipped,
        "results":summarize(rows),"periods":{f"{lo}-{hi}":summarize([r for r in rows if lo<=r["t"]//12<=hi]) for lo,hi in PERIODS},
        "paired_brier_difference_bootstrap95":{str(k):bootstrap(rows,k) for k in (1,3)},
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
