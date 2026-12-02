#!/usr/bin/env python3
"""FIN-MAC-06 issue 190: common-sample additive ridge, aggregate output."""
import argparse,hashlib,json,math
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from experiment_fin01_monthly_downside import retrieve,parse,label,month_index,month_name
from experiment_fin01_publication_lag import features,lag_predict
from experiment_fin_mac02_yield_curve import admit as admit_curve,index,bootstrap
from experiment_mac01_realtime_employment import capture,parse_employ,features as employ

ROOT=Path(__file__).resolve().parents[1]
PIN={"curve":"c02cba31739860e8f3aa56771866c4928ada8f888715cfeb4639a70d8d647ee9",
     "credit":"af8eb3a28a688936cf1060e63646b1eb6415aaa448b666318f12712397b58cc8",
     "m2":"b8da41f4cc3023c352e85d397c1ceeb73cb244f76d4f6cc03d80d68cc8b03dcf"}
MOD=("intercept","price","macro","combined","matched_regime","original_price_joint","recent")

def read(path,kind):
    raw=Path(path).read_bytes()
    h=hashlib.sha256(raw).hexdigest()
    if kind in PIN and h!=PIN[kind]:
        raise ValueError("Pinned source digest mismatch: "+kind)
    return json.loads(raw),h

def binary_states(d,key,count):
    if d["full"] is not True or d["new_forecasts"] or d["modified_forecasts"]:
        raise ValueError("Invalid source census")
    keys={}
    seen=set()
    for r in d["months"]:
        t=index(r["target"])
        if t in seen: raise ValueError("Duplicate target")
        seen.add(t)
        k=r[key]
        if k is None: continue
        if type(k) is not int or k not in (0,1):
            raise ValueError("Invalid state")
        keys[t]=k
    if len(keys)!=d[count]: raise ValueError("Eligibility mismatch")
    return keys

def ridge(x,y,z):
    x=np.asarray(x,dtype=float); y=np.asarray(y,dtype=float)
    a=np.column_stack((np.ones(len(y)),x))
    q=np.r_[1.,np.asarray(z,dtype=float)]
    def objective(b):
        eta=a@b
        return float(np.sum(np.logaddexp(0,eta)-y*eta)+.5*np.dot(b[1:],b[1:]))
    def gradient(b):
        g=a.T@(expit(a@b)-y)
        g[1:]+=b[1:]
        return g
    def hessian(b):
        p=expit(a@b)
        h=a.T@((p*(1-p))[:,None]*a)
        h[1:,1:]+=np.eye(a.shape[1]-1)
        return h
    start=np.zeros(a.shape[1]);start[0]=math.log(y.mean()/(1-y.mean()))
    result=minimize(objective,start,jac=gradient,hess=hessian,method="trust-exact",
                    options={"gtol":1e-8,"maxiter":150})
    if np.max(np.abs(gradient(result.x)))>1e-6 or not np.isfinite(result.x).all():
        raise ValueError("Ridge failed convergence")
    p=float(expit(q@result.x))
    if not 0<p<1: raise ValueError("Degenerate probability")
    return p

def predict(values,keys,t,hist):
    if len(hist)<120 or any(j>t-3 for j in hist):
        raise ValueError("Invalid training window")
    y=[label(values[j]) for j in hist]
    if min(y)==max(y): return None
    x=[keys[j] for j in hist]; z=keys[t]
    p={}
    p["intercept"]=sum(y)/len(y)
    p["price"]=ridge([a[:2] for a in x],y,z[:2])
    p["macro"]=ridge([a[2:] for a in x],y,z[2:])
    p["combined"]=ridge(x,y,z)
    p["recent"]=(sum(y[-120:])+1)/122
    group=[b for a,b in zip(x,y) if a[:2]==z[:2]]
    p["matched_regime"]=(sum(group)+24*p["recent"])/(len(group)+24)
    p["original_price_joint"]=lag_predict(values,t,3)["joint_regime"]
    return p

def summary(rows):
    if not rows:return None
    out={}
    for m in MOD:
        ps=[p[m] for _,_,p in rows];ys=[y for _,y,_ in rows]
        out[m]={"brier":sum((p-y)**2 for p,y in zip(ps,ys))/len(rows),
                "log_loss":sum(-math.log(p) if y else -math.log1p(-p) for p,y in zip(ps,ys))/len(rows)}
    for m in MOD:
        for ref in ("price","original_price_joint"):
            out[m]["brier_skill_vs_"+ref]=1-out[m]["brier"]/out[ref]["brier"]
    return {"n":len(rows),"positives":sum(y for _,y,_ in rows),"models":out}

def evaluate(values,states,employment):
    common=sorted(set.intersection(set(employment),*(set(s) for s in states)))
    keys={t:tuple(features(values,t,3)[1])+tuple(employment[t])+tuple(s[t] for s in states) for t in common}
    rows=[]; blocked=0
    for t in common:
        hist=[j for j in common if j<=t-3]
        if len(hist)<120:continue
        p=predict(values,keys,t,hist)
        if p is None:blocked+=1;continue
        rows.append((t,label(values[t]),p))
    out=summary(rows)
    if out is None:return {"status":"BLOCKED_NO_EVALUABLE_TARGETS","eligible":len(common),"single_class_blocked":blocked}
    out.update({"status":"EXPLORATORY_NOT_INDEPENDENT","eligible":len(common),
                "single_class_blocked":blocked,"first_target":month_name(rows[0][0]),
                "last_target":month_name(rows[-1][0]),
                "periods":{f"{a}-{b}":summary([r for r in rows if a<=r[0]//12<=b]) for a,b in [(2015,2019),(2020,2024)]},
                "uncertainty":{str(k):bootstrap(rows,k) for k in (1,3)}})
    return out

def self_test():
    x=[(i%2,(i//2)%2) for i in range(120)]
    y=[i%2 for i in range(120)]
    assert ridge(x,y,(1,0))>ridge(x,y,(0,0))
    assert abs(ridge([(0,)]*120,[0,1]*60,(0,))-.5)<1e-8
    try:predict({}, {},1000,list(range(880,1000)))
    except ValueError:pass
    else:raise AssertionError("Future training admitted")
    t=month_index("202412")
    vals={j:(-.08 if j%7==0 else .015) for j in range(t-300,t+1)}
    keys={j:(j%2,(j//2)%2,(j//3)%2) for j in range(t-150,t+1)}
    hist=[j for j in keys if j<=t-3]
    p=predict(vals,keys,t,hist)
    vals[t]=vals[t-1]=vals[t-2]=-.9
    assert predict(vals,keys,t,hist)==p
    print("Ridge, embargo and target mutation tests passed")

def main():
    a=argparse.ArgumentParser()
    for k in ("curve","credit","m2","vix"):a.add_argument("--"+k)
    a.add_argument("--self-test",action="store_true")
    args=a.parse_args()
    if args.self_test:self_test();return
    reports={};hashes={}
    for k in ("curve","credit","m2","vix"):
        reports[k],hashes[k]=read(getattr(args,k),k)
    curve=admit_curve(reports["curve"],"rebuilt")
    credit=binary_states(reports["credit"],"rebuilt_widening","rebuilt_eligible")
    m2=binary_states(reports["m2"],"deceleration","eligible")
    vix=binary_states(reports["vix"],"high_vix","eligible")
    # VIX is regenerated only in runner; no states exported.
    raw=retrieve();h=hashlib.sha256(raw).hexdigest()
    if h!=json.loads((ROOT/"data/fin01-monthly-downside.json").read_text())["source"]["sha256"]:
        raise ValueError("Market digest mismatch")
    values,_=parse(raw)
    book,meta=capture("employ")
    try:
        if meta["sha256"]!=json.loads((ROOT/"data/mac01-realtime-employment.json").read_text())["source_sha256"]:
            raise ValueError("Employment digest mismatch")
        panel,_=parse_employ(book)
        employment={t:employ(panel,t-1) for t in sorted(set(curve)&set(credit)&set(m2))}
    finally:book.close()
    hashes.update({"market":h,"employment":meta["sha256"]})
    print(json.dumps({"status":"EXPLORATORY_NO_FORECAST_ISSUANCE","source_hashes":hashes,
        "source_counts":{"curve":len(curve),"credit":len(credit),"m2":len(m2),"vix":len(vix),"employment_on_non_vix_intersection":len(employment)},
        "variants":{"primary":evaluate(values,[curve,credit,vix,m2],employment),
                    "exclude_vix":evaluate(values,[curve,credit,m2],employment)},
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
