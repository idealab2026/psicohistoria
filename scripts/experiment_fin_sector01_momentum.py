#!/usr/bin/env python3
"""FIN-SECTOR-01, issue 193: fixed sector momentum, aggregate output."""
import argparse,csv,hashlib,io,json,math,random,statistics,zipfile
from decimal import Decimal
import census_fin_sector01 as source
import experiment_fin01_monthly_downside as market

FIRST,LAST=1990*12,2024*12+11
N=12
MODELS=("momentum12","momentum3","bottom12","equal12","market")
PIN="27aa7e47d7c525a9ad00ee6fc498d96f96d5536b018cd17d6db54f117171a3eb"
MARKET_PIN="fc9e41cc3b66c62fa8f565a01fb4c8c0d7962c777303c46b8ab7102190b98ea2"

def scores(values,t,k):
    if k not in (3,12):raise ValueError("Unregistered horizon")
    return tuple(math.prod(1+values[j][i] for j in range(t-k-2,t-2))-1 for i in range(N))

def select(s,bottom=False):
    a=tuple(-x if bottom else x for x in s)
    cut=sorted(a,reverse=True)[2]
    above=sum(x>cut for x in a); tied=sum(x==cut for x in a)
    return tuple(1/3 if x>cut else (3-above)/(3*tied) if x==cut else 0. for x in a)

def ranks(a):
    order=sorted(range(len(a)),key=lambda i:a[i])
    out=[0.]*len(a);j=0
    while j<len(a):
        k=j+1
        while k<len(a) and a[order[k]]==a[order[j]]:k+=1
        for i in order[j:k]:out[i]=(j+k+1)/2
        j=k
    return out

def spearman(a,b):
    x,y=ranks(a),ranks(b)
    if statistics.pstdev(x)==0 or statistics.pstdev(y)==0:return None
    return statistics.correlation(x,y)

def cash_returns(raw,member,values):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text=z.read(member).decode("utf-8-sig")
    out={}
    for row in csv.reader(io.StringIO(text)):
        if len(row)!=5:continue
        s=row[0].strip()
        if len(s)!=6 or not s.isascii() or not s.isdigit():continue
        t=market.month_index(s)
        rf=Decimal(row[4].strip())/100
        eq=(Decimal(row[1].strip())+Decimal(row[4].strip()))/100
        if t not in values or t in out or not rf.is_finite() or float(eq)!=values[t]:
            raise ValueError("Unexpected RF row")
        out[t]=float(rf)
    if set(out)!=set(values):raise ValueError("Incomplete RF coverage")
    return out

def step(w,prior,r,bps):
    if not math.isclose(sum(w),1,abs_tol=1e-12) or min(w)<0:raise ValueError("Invalid weights")
    turn=math.fsum(abs(a-b) for a,b in zip(w,prior))
    gross=math.fsum(a*(1+b) for a,b in zip(w,r))
    if gross<=0:raise ValueError("Nonpositive portfolio")
    return (1-bps/10000*turn)*gross-1,tuple(a*(1+b)/gross for a,b in zip(w,r)),turn

def simulate(values,mkt,rf,bps):
    prev={m:(0.,)*N for m in MODELS[:-1]};prev["market"]=(0.,)
    rows={m:[] for m in MODELS};diagnostics={m:[] for m in MODELS[:3]}
    for t in range(FIRST,LAST+1):
        a,b=scores(values,t,12),scores(values,t,3)
        w={"momentum12":select(a),"momentum3":select(b),"bottom12":select(a,True),"equal12":(1/N,)*N,"market":(1.,)}
        actual=values[t];truth=select(actual)
        for m,s in (("momentum12",a),("momentum3",b),("bottom12",tuple(-x for x in a))):
            # Expected fraction of selected names actually in top 3 under independent uniform tie breaks.
            overlap=3*math.fsum(x*y for x,y in zip(w[m],truth))
            diagnostics[m].append((t,overlap,spearman(s,actual)))
        for m in MODELS:
            ret,prev[m],turn=step(w[m],prev[m],(mkt[t],) if m=="market" else actual,bps)
            rows[m].append((t,ret,rf[t],turn))
    return rows,diagnostics

def metrics(rows,base):
    if not rows:return None
    if [x[0] for x in rows]!=[x[0] for x in base]:raise ValueError("Unpaired months")
    r=[x[1] for x in rows];ex=[x[1]-x[2] for x in rows]
    active=[x[1]-y[1] for x,y in zip(rows,base)]
    nav=peak=1.;dd=0.
    for x in r:
        nav*=1+x;peak=max(peak,nav);dd=min(dd,nav/peak-1)
    sd=statistics.pstdev(ex);tracking=statistics.pstdev(active)
    return {"n":len(rows),"cagr":nav**(12/len(r))-1,"annualized_volatility":math.sqrt(12)*statistics.pstdev(r),
            "sharpe":math.sqrt(12)*statistics.mean(ex)/sd if sd>1e-14 else None,
            "max_drawdown_month_end":dd,"annualized_turnover":12*statistics.mean(x[3] for x in rows),
            "annualized_net_active_return":12*statistics.mean(active),
            "information_ratio":math.sqrt(12)*statistics.mean(active)/tracking if tracking>1e-14 else None}

def bootstrap(a,b,block,reps=20000):
    if [x[0] for x in a]!=[x[0] for x in b]:raise ValueError("Unpaired months")
    years=sorted({x[0]//12 for x in a})
    groups=[(sum(x[0]//12==y for x in a),math.fsum(x[1]-z[1] for x,z in zip(a,b) if x[0]//12==y)) for y in years]
    rng=random.Random(20261203+block);draws=[]
    for _ in range(reps):
        ids=[]
        while len(ids)<len(groups):
            i=rng.randrange(len(groups));ids.extend((i+j)%len(groups) for j in range(block))
        ids=ids[:len(groups)]
        draws.append(12*math.fsum(groups[i][1] for i in ids)/sum(groups[i][0] for i in ids))
    draws.sort()
    return [draws[int(.025*(reps-1))],draws[int(.975*(reps-1))]]

def diagnostic(rows):
    a=[x[2] for x in rows if x[2] is not None]
    return {"n":len(rows),"top3_overlap_fraction":statistics.mean(x[1] for x in rows),
            "mean_spearman":statistics.mean(a) if a else None,"spearman_valid_months":len(a)}

def self_test():
    assert select((0.,)*12)==(1/12,)*12
    w=select((4.,3.,3.,3.,0.,0.,0.,0.,0.,0.,0.,0.))
    assert w[0]==1/3 and all(abs(x-2/9)<1e-14 for x in w[1:4]) and abs(sum(w)-1)<1e-14
    assert spearman(tuple(range(12)),tuple(reversed(range(12))))==-1
    v={j:tuple(i/100 for i in range(12)) for j in range(FIRST-14,FIRST+1)}
    a=scores(v,FIRST,12);v[FIRST]=v[FIRST-1]=v[FIRST-2]=(.9,)*12
    assert scores(v,FIRST,12)==a
    w=(.5,.5);r,p,t=step(w,(0.,0.),(.1,0.),10)
    assert abs(r-(.999*1.05-1))<1e-12 and t==1 and abs(p[0]-.55/1.05)<1e-12
    assert bootstrap([(FIRST,.01,0,0)],[(FIRST,.01,0,0)],1,100)==[0.,0.]
    print("Ranking, fractional ties, temporal embargo, costs, drift and bootstrap tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=source.capture()
    if meta["sha256"]!=PIN:raise ValueError("Frozen sector digest mismatch")
    raw=market.retrieve();h=hashlib.sha256(raw).hexdigest()
    if h!=MARKET_PIN:raise ValueError("Frozen market digest mismatch")
    mkt,member=market.parse(raw);rf=cash_returns(raw,member,mkt)
    results={}
    for cost in (0,10,25):
        rows,diag=simulate(values,mkt,rf,cost)
        results[str(cost)]={"models":{m:metrics(v,rows["equal12"]) for m,v in rows.items()},
            "periods":{f"{lo}-{hi}":{m:metrics([x for x in v if lo<=x[0]//12<=hi],
                                                [x for x in rows["equal12"] if lo<=x[0]//12<=hi]) for m,v in rows.items()}
                       for lo,hi in [(1990,2004),(2005,2014),(2015,2024)]},
            "primary_bootstrap_active_return":{str(k):bootstrap(rows["momentum12"],rows["equal12"],k) for k in (1,3)}}
    print(json.dumps({"status":"EXPLORATORY_REVISED_SOURCE_NOT_INVESTABLE_PROOF",
        "source_hashes":{"sector":PIN,"market":h},"primary_cost_bps":10,"feature_lag_months":3,
        "diagnostics":{m:diagnostic(v) for m,v in diag.items()},"results":results,
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
