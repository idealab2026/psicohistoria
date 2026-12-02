#!/usr/bin/env python3
"""FIN-ECON-01, issue 191: fixed risk targeting, retrospective only."""
import argparse,csv,hashlib,io,json,math,random,statistics,zipfile
from decimal import Decimal
from pathlib import Path
import experiment_fin01_monthly_downside as monthly
import experiment_fin01_volatility as daily

ROOT=Path(__file__).resolve().parents[1]
FIRST,LAST=monthly.month_index("199001"),monthly.month_index("202412")
MODELS=(*daily.MODELS,"equity100","equity50","cash100")
COSTS=(0,10,25)

def cash_returns(raw,market,member):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text=z.read(member).decode("utf-8-sig")
    out={}
    for row in csv.reader(io.StringIO(text)):
        if len(row)!=5:continue
        s=row[0].strip()
        if len(s)!=6 or not s.isascii() or not s.isdigit():continue
        t=monthly.month_index(s)
        if t not in market or t in out:raise ValueError("Unexpected monthly cash row")
        rf=Decimal(row[4].strip())/100
        eq=(Decimal(row[1].strip())+Decimal(row[4].strip()))/100
        if not rf.is_finite() or not -1<float(rf)<1 or float(eq)!=market[t]:
            raise ValueError("Cash/market mismatch")
        out[t]=float(rf)
    if set(out)!=set(market):raise ValueError("Incomplete RF coverage")
    return out

def weight(v):
    if not math.isfinite(v) or v<=0:raise ValueError("Invalid predicted variance")
    return min(1.,.04/math.sqrt(v))

def step(w,prior,e,c,bps):
    turnover=abs(w-prior)
    gross=1+w*e+(1-w)*c
    factor=(1-bps/10000*turnover)*gross
    drift=w*(1+e)/gross
    if not (0<=w<=1 and 0<=prior<=1 and factor>0 and -1e-12<=drift<=1+1e-12):
        raise ValueError("Invalid portfolio transition")
    return factor-1,min(1,max(0,drift)),turnover

def paths(market,cash,variance,bps):
    out={m:[] for m in MODELS}
    prior={m:0. for m in MODELS}
    for t in range(FIRST,LAST+1):
        weights={m:weight(v) for m,v in daily.predict(variance,t,3).items()}
        weights.update(equity100=1.,equity50=.5,cash100=0.)
        for m,w in weights.items():
            ret,prior[m],turn=step(w,prior[m],market[t],cash[t],bps)
            out[m].append((t,ret,cash[t],turn,w))
    return out

def ce(returns):
    return 12*(statistics.mean(returns)-1.5*statistics.pvariance(returns))

def metrics(rows):
    if not rows:return None
    r=[a[1] for a in rows]
    ex=[a[1]-a[2] for a in rows]
    nav=peak=1.;dd=0.
    for x in r:
        nav*=1+x;peak=max(peak,nav);dd=min(dd,nav/peak-1)
    sd=statistics.pstdev(ex)
    # Identically risk-free excess returns can have machine-rounding residuals.
    if max(abs(x) for x in ex)<1e-14: sd=0.
    return {"n":len(r),"certainty_equivalent":ce(r),"cagr":nav**(12/len(r))-1,
            "annualized_volatility":math.sqrt(12)*statistics.pstdev(r),
            "sharpe":math.sqrt(12)*statistics.mean(ex)/sd if sd else None,
            "max_drawdown_month_end":dd,"annualized_turnover":12*statistics.mean(a[3] for a in rows),
            "worst_month":min(r),"mean_equity_weight":statistics.mean(a[4] for a in rows)}

def bootstrap(a,b,block,reps=20000):
    if [x[0] for x in a]!=[x[0] for x in b]:raise ValueError("Unpaired months")
    years=sorted({x[0]//12 for x in a})
    # sufficient statistics preserve the mean-variance utility of resampled monthly returns
    groups=[]
    for y in years:
        ar=[x[1] for x in a if x[0]//12==y];br=[x[1] for x in b if x[0]//12==y]
        groups.append((len(ar),sum(ar),sum(x*x for x in ar),sum(br),sum(x*x for x in br)))
    rng=random.Random(20261202+block);draws=[]
    for _ in range(reps):
        ids=[]
        while len(ids)<len(groups):
            i=rng.randrange(len(groups))
            ids.extend((i+j)%len(groups) for j in range(block))
        n,sa,qa,sb,qb=(sum(groups[i][k] for i in ids[:len(groups)]) for k in range(5))
        ma,mb=sa/n,sb/n
        draws.append(12*((ma-mb)-1.5*(qa/n-ma*ma-qb/n+mb*mb)))
    draws.sort()
    return [draws[int(.025*(reps-1))],draws[int(.975*(reps-1))]]

def self_test():
    assert weight(.0016)==1 and weight(.0064)==.5
    a,d,t=step(.5,0,.1,0,10)
    assert abs(a-(.9995*1.05-1))<1e-12 and abs(d-.55/1.05)<1e-12 and t==.5
    assert step(0,0,.1,.01,25)[0]==1.01-1
    assert abs(ce([.01]*12)-.12)<1e-12
    x=[(FIRST+i,.01,0,0,.5) for i in range(24)]
    assert bootstrap(x,x,1,100)==[0.,0.]
    cash=[(FIRST+i,(1+c)-1,c,0.,0.) for i,c in enumerate((.001,.002,.003,.004))]
    assert metrics(cash)["sharpe"] is None
    print("Exposure, costs, drift, utility, zero excess return and paired bootstrap tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    rm,rd=monthly.retrieve(),daily.retrieve()
    hm,hd=hashlib.sha256(rm).hexdigest(),hashlib.sha256(rd).hexdigest()
    if hm!="fc9e41cc3b66c62fa8f565a01fb4c8c0d7962c777303c46b8ab7102190b98ea2" or hd!="2ea687afb4b1b8f75c67bcb8b414a6bc5510e42d36b8671335b0fced2ae3b985":
        raise ValueError("Frozen source digest mismatch")
    market,member=monthly.parse(rm)
    cash=cash_returns(rm,market,member)
    variance,_=daily.parse(rd)
    results={}
    for cost in COSTS:
        rows=paths(market,cash,variance,cost)
        results[str(cost)]={"models":{m:metrics(v) for m,v in rows.items()},
            "periods":{f"{lo}-{hi}":{m:metrics([x for x in v if lo<=x[0]//12<=hi])
                                  for m,v in rows.items()} for lo,hi in [(1990,2004),(2005,2014),(2015,2024)]},
            "har_minus_trailing12_ce":ce([x[1] for x in rows["har_proxy"]])-ce([x[1] for x in rows["trailing12"]]),
            "bootstrap_ce_difference":{str(k):bootstrap(rows["har_proxy"],rows["trailing12"],k) for k in (1,3)}}
    print(json.dumps({"status":"EXPLORATORY_REVISED_SOURCE_NOT_INVESTABLE_PROOF",
        "source_hashes":{"monthly":hm,"daily":hd},"target_monthly_volatility":.04,
        "feature_lag_months":3,"risk_aversion":3,"primary_cost_bps":10,"results":results,
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
