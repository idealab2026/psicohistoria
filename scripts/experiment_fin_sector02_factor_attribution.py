#!/usr/bin/env python3
"""FIN-SECTOR-02, issue 194: fixed FF3 attribution of sector momentum."""
import argparse,csv,hashlib,io,json,math,random,zipfile
from decimal import Decimal
from pathlib import Path
import numpy as np
import experiment_fin_sector01_momentum as s
import census_fin_sector01 as source
import experiment_fin01_monthly_downside as market

ROOT=Path(__file__).resolve().parents[1]
PERIODS=((1990,2004),(2005,2014),(2015,2024))

def factors(raw,member,mkt):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text=z.read(member).decode("utf-8-sig")
    out={}
    for row in csv.reader(io.StringIO(text)):
        if len(row)!=5:continue
        d=row[0].strip()
        if len(d)!=6 or not d.isascii() or not d.isdigit():continue
        t=market.month_index(d)
        vals=[Decimal(x.strip())/100 for x in row[1:]]
        if t in out or t not in mkt or any(not x.is_finite() for x in vals) or float(vals[0]+vals[3])!=mkt[t]:
            raise ValueError("Invalid factor row")
        out[t]=tuple(float(x) for x in vals[:3])
    if set(out)!=set(mkt):raise ValueError("Factor coverage mismatch")
    return out

def design(a,b,f,k=3):
    if [x[0] for x in a]!=[x[0] for x in b]:raise ValueError("Unpaired months")
    return np.array([x[0] for x in a]),np.array([x[1]-z[1] for x,z in zip(a,b)]),np.array([[1.,*f[x[0]][:k]] for x in a])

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

def self_test():
    rng=np.random.default_rng(42)
    f=rng.normal(0,.04,(120,3))
    x=np.column_stack([np.ones(120),f])
    y=x@np.array([.002,.5,-.2,.3])
    a=fit(y,x)
    assert abs(a["annualized_intercept"]-.024)<1e-12
    assert np.allclose(a["coefficients"],[.5,-.2,.3])
    assert abs(a["r_squared"]-1)<1e-12
    t=np.arange(1990*12,2000*12)
    b=bootstrap(t,y,x,3,200)
    assert all(abs(q-.024)<1e-10 for q in b["ci95"])
    try:fit(y,np.ones((120,4)))
    except ValueError:pass
    else:raise AssertionError("Rank deficient design accepted")
    print("Known coefficients, attribution identity, HAC and block bootstrap tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=source.capture()
    if meta["sha256"]!=s.PIN:raise ValueError("Frozen sector digest mismatch")
    raw=market.retrieve();h=hashlib.sha256(raw).hexdigest()
    if h!=s.MARKET_PIN:raise ValueError("Frozen market digest mismatch")
    mkt,member=market.parse(raw);rf=s.cash_returns(raw,member,mkt);f=factors(raw,member,mkt)
    ref=json.loads((ROOT/"data/fin-sector01-momentum.json").read_text())
    out={}
    for cost in (0,10,25):
        rows,_=s.simulate(values,mkt,rf,cost)
        for name in ("momentum12","equal12"):
            actual=s.metrics(rows[name],rows["equal12"])
            expected=ref["results"][str(cost)]["models"][name]
            for k,v in expected.items():
                if v is None:
                    if actual[k] is not None:raise ValueError("Null metric replay mismatch")
                elif abs(actual[k]-v)>1e-10:raise ValueError("Metric replay mismatch: "+k)
        t,y,x=design(rows["momentum12"],rows["equal12"],f)
        out[str(cost)]={"ff3":fit(y,x),"capm":fit(y,x[:,:2]),
            "periods":{f"{lo}-{hi}":fit(y[(t//12>=lo)&(t//12<=hi)],x[(t//12>=lo)&(t//12<=hi)]) for lo,hi in PERIODS}}
        if cost==10:out[str(cost)]["bootstrap_intercept"]={str(k):bootstrap(t,y,x,k) for k in (1,3)}
    print(json.dumps({"status":"EXPLORATORY_FACTOR_ATTRIBUTION_NOT_ALPHA_PROOF",
        "source_hashes":{"sector":s.PIN,"market":h},"primary_cost_bps":10,
        "factor_order":["Mkt-RF","SMB","HML"],"results":out,"new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
