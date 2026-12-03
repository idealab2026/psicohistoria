#!/usr/bin/env python3
"""FIN-FACTOR-02 issue 200: post-discovery static momentum attribution."""
import argparse,json,math,random,statistics
from pathlib import Path
import numpy as np
from scipy.special import expit
import census_fin_factor01 as source
import census_fin_factor02 as risk
import experiment_fin_factor01_baseline as base

ROOT=Path(__file__).resolve().parents[1]
MOM_PIN="ddf2d51164f44ab1950837ab8469885e03e186a1f86c96f5297623b8b3c5c604"
PERIODS=((1990,2004),(2005,2014),(2015,2024))

# Regression and block bootstrap reused unchanged from FIN-SECTOR-02.
def fit(y,x,lag=12):
    n,k=x.shape
    if n<=max(k,lag) or np.linalg.matrix_rank(x)!=k:raise ValueError("Invalid regression design")
    beta=np.linalg.lstsq(x,y,rcond=None)[0]
    u=y-x@beta
    g=x*u[:,None]
    meat=g.T@g
    for j in range(1,lag+1):
        a=g[j:].T@g[:-j]
        meat+=(1-j/(lag+1))*(a+a.T)
    bread=np.linalg.inv(x.T@x)
    var=(n/(n-k))*bread@meat@bread
    se=np.sqrt(np.maximum(np.diag(var),0.))
    tss=np.sum((y-y.mean())**2)
    contrib=12*beta[1:]*x[:,1:].mean(axis=0)
    active=12*y.mean()
    alpha=12*beta[0]
    if abs(active-alpha-contrib.sum())>1e-10:raise ValueError("Attribution identity failed")
    return {"n":n,"annualized_active_return":float(active),"annualized_intercept":float(alpha),
        "intercept_hac95":[float(12*(beta[0]-1.96*se[0])),float(12*(beta[0]+1.96*se[0]))],
        "coefficients":beta[1:].tolist(),"factor_contributions":contrib.tolist(),
        "r_squared":float(1-np.sum(u*u)/tss) if tss>0 else None,"hac_lag":lag}

def bootstrap(t,y,x,block,reps=20000):
    years=np.unique(t//12)
    groups=[]
    for yr in years:
        a=x[t//12==yr];b=y[t//12==yr]
        groups.append((a.T@a,a.T@b))
    rng=random.Random(20261203+block);draws=[];bad=0
    for _ in range(reps):
        ids=[]
        while len(ids)<len(groups):
            i=rng.randrange(len(groups));ids.extend((i+j)%len(groups) for j in range(block))
        ids=ids[:len(groups)]
        g=sum((groups[i][0] for i in ids));h=sum((groups[i][1] for i in ids))
        if np.linalg.matrix_rank(g)!=x.shape[1]:bad+=1;continue
        draws.append(float(12*np.linalg.solve(g,h)[0]))
    if len(draws)<.99*reps:raise ValueError("Excess rank deficient bootstrap draws")
    draws.sort()
    return {"ci95":[draws[int(.025*(len(draws)-1))],draws[int(.975*(len(draws)-1))]],"valid_draws":len(draws),"rank_deficient":bad}


def compare(a,b,path="root"):
    if isinstance(b,dict):
        if set(a)!=set(b):raise ValueError("Replay keys mismatch "+path)
        for k in b:compare(a[k],b[k],path+"."+k)
    elif isinstance(b,list):
        if not isinstance(a,list) or len(a)!=len(b):raise ValueError("Replay list mismatch "+path)
        for i,(av,bv) in enumerate(zip(a,b)):compare(av,bv,path+"."+str(i))
    elif b is None:
        if a is not None:raise ValueError("Replay null mismatch "+path)
    elif isinstance(b,(float,int)):
        if not math.isclose(a,b,abs_tol=1e-10,rel_tol=0):raise ValueError("Replay mismatch "+path)
    elif a!=b:raise ValueError("Replay mismatch "+path)

def static_control(values,rows):
    cs={t:base.cohort(values,t) for t in range(min(values)+14,max(values)+1)}
    high=np.array([.2 if i%5==4 else 0. for i in range(base.N)])
    low=np.array([.2 if i%5==0 else 0. for i in range(base.N)])
    x=np.array([(i%5)/4 for i in range(base.N)])
    result=[];counts={"high":0,"low":0,"other":0};max_difference=0.
    for r in rows:
        t=r["t"];train=[c["static"] for j,c in cs.items() if j<=t-3]
        beta=base.fit(train)
        p=np.clip(expit(beta[0]+beta[1]*x),1e-12,1-1e-12)
        w=base.select(p);actual=np.array(values[t])
        if abs(float(w@actual)-r["models"]["static_logit"]["gross_return"])>1e-10:
            raise ValueError("Static selection replay mismatch")
        if np.allclose(w,high,rtol=0,atol=1e-12):counts["high"]+=1
        elif np.allclose(w,low,rtol=0,atol=1e-12):counts["low"]+=1
        else:counts["other"]+=1
        max_difference=max(max_difference,float(np.max(np.abs(w-high))))
        result.append(float(high@actual))
    return result,{"selection_counts":counts,"max_absolute_weight_difference_vs_high":max_difference}

def paired(t,columns,block,reps=20000):
    years=np.unique(t//12);groups=[]
    for year in years:
        a=columns[t//12==year]
        groups.append((len(a),a.sum(axis=0)))
    rng=random.Random(20261203+block);draws=[]
    for _ in range(reps):
        ids=[]
        while len(ids)<len(groups):
            i=rng.randrange(len(groups));ids.extend((i+j)%len(groups) for j in range(block))
        ids=ids[:len(groups)]
        draws.append(sum(groups[i][1] for i in ids)/sum(groups[i][0] for i in ids))
    draws=np.sort(np.array(draws),axis=0)
    return {"brier_difference_ci95":draws[[int(.025*(reps-1)),int(.975*(reps-1))],0].tolist(),
            "annualized_gross_active_ci95":(12*draws[[int(.025*(reps-1)),int(.975*(reps-1))],1]).tolist(),
            "reps":reps}

def self_test():
    compare({"ci":[.001+1e-14,-.002]},{"ci":[.001,-.002]})
    for bad in ([.001,.002],[.001],["wrong",-.002]):
        try:compare(bad,[.001,-.002])
        except (ValueError,TypeError):pass
        else:raise AssertionError("Invalid replay list accepted")
    rng=np.random.default_rng(42)
    x=np.column_stack([np.ones(120),rng.normal(0,.04,(120,4))])
    y=x@np.array([.002,.5,-.2,.3,.8]);t=np.arange(1990*12,2000*12)
    result=fit(y,x)
    assert abs(result["annualized_intercept"]-.024)<1e-12
    assert np.allclose(result["coefficients"],[.5,-.2,.3,.8])
    assert np.allclose(bootstrap(t,y,x,3,200)["ci95"],[.024,.024])
    assert np.allclose(paired(t,np.tile([-.001,.002],(120,1)),3,200)["annualized_gross_active_ci95"],[.024,.024])
    try:fit(y,np.ones((120,5)))
    except ValueError:pass
    else:raise AssertionError("Rank deficient design accepted")
    v={j:tuple((i%5-2)/100 for i in range(25)) for j in range(1979*12,1979*12+145)}
    rows,_=base.evaluate(v,1979*12+136,1979*12+136)
    high,control=static_control(v,rows)
    assert control["selection_counts"]["high"]==1 and abs(high[0]-.02)<1e-12
    print("Known four-factor coefficients, paired bootstrap and static selection equivalence tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=source.capture()
    if meta["sha256"]!=base.PIN:raise ValueError("Frozen portfolio source mismatch")
    factors,fmeta=risk.capture()
    if fmeta["mom"]["sha256"]!=MOM_PIN:raise ValueError("Frozen Mom source mismatch")
    rows,skipped=base.evaluate(values)
    old=json.loads((ROOT/"data/fin-factor01-baseline.json").read_text())
    compare(base.summarize(rows),old["results"])
    compare(skipped,old["warmup_exclusions"])
    compare({f"{lo}-{hi}":base.summarize([r for r in rows if lo<=r["t"]//12<=hi]) for lo,hi in PERIODS},old["periods"])
    compare({str(k):base.bootstrap(rows,k) for k in (1,3)},old["paired_brier_difference_bootstrap95"])
    t=np.array([r["t"] for r in rows])
    if set(t)!=set(factors) or len(t)!=416:raise ValueError("Factor alignment mismatch")
    static=np.array([r["models"]["static_logit"]["gross_return"] for r in rows])
    ref=np.array([r["equal25_return"] for r in rows]);y=static-ref
    x=np.array([[1.,*factors[i]] for i in t])
    bd=np.array([r["models"]["static_logit"]["brier"]-r["models"]["prevalence"]["brier"] for r in rows])
    high,control=static_control(values,rows)
    control.update(economic_gross=base.economic(high,ref.tolist()),
                   max_absolute_monthly_return_difference=float(np.max(np.abs(static-high))),
                   annualized_static_minus_high=float(12*np.mean(static-high)))
    result={"status":"EXPLORATORY_STATIC_FACTOR_ATTRIBUTION_NOT_ALPHA_PROOF",
            "source_hashes":{"portfolios":base.PIN,"ff3":risk.FF3_PIN,"mom":MOM_PIN},"months":len(rows),
            "factor_order":["Mkt-RF","SMB","HML","Mom"],"baseline_replay_passed":True,
            "ff4":fit(y,x),"ff3":fit(y,x[:,:4]),
            "periods":{f"{lo}-{hi}":fit(y[(t//12>=lo)&(t//12<=hi)],x[(t//12>=lo)&(t//12<=hi)]) for lo,hi in PERIODS},
            "bootstrap_alpha":{str(k):bootstrap(t,y,x,k) for k in (1,3)},
            "mean_brier_difference":float(bd.mean()),
            "paired_uncertainty":{str(k):paired(t,np.column_stack([bd,y]),k) for k in (1,3)},
            "static_high_quintile_control":control,"internal_costs_known":False,"new_forecasts":0,"modified_forecasts":0}
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=="__main__":main()
