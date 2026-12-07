#!/usr/bin/env python3
"""MAC-03A fixed matched incremental employment information experiment."""
import json,math
from pathlib import Path
from collections import Counter
import experiment_mac02c_availability_aware as gdp
import experiment_mac01_realtime_employment as emp
from experiment_mac02_real_gdp import quarter,end_vintage,qname
ROOT=Path(__file__).resolve().parents[1]
FIRST=quarter(1970,2)
LAST=quarter(2024,4)
EMP_SHA="2c12e798f5665982d7eccdb180aee3d73b77f95e1d4c642abc542ea35898b519"
MODELS=("global","recent","gdp_only","employment_only","combined","original_gdp_joint")

def key(g,e,q):
    return (*gdp.feature(g,q,gdp.select_vintage(g,q)),*emp.features(e,end_vintage(q-1)))

def conditional(train,key,predicate,prior):
    group=[y for k,y in train if predicate(k,key)]
    if not group:return prior,0
    return (sum(group)+12*prior)/(len(group)+12),len(group)

def predict(train,k):
    if len(train)<40:raise ValueError("Insufficient matched training")
    y=[z for _,z in train]
    recent=(sum(y[-40:])+1)/42
    g,n_g=conditional(train,k,lambda a,b:a[:2]==b[:2],recent)
    e,n_e=conditional(train,k,lambda a,b:a[2:]==b[2:],recent)
    c,n_c=conditional(train,k,lambda a,b:a==b,g)
    return dict(zip(MODELS[:-1],[(sum(y)+1)/(len(y)+2),recent,g,e,c])),{"gdp":n_g,"employment":n_e,"joint":n_c}

def forecast(g,e,q):
    train=[(key(g,e,o),gdp.target(g,o)) for o in range(FIRST,q-2)]
    if gdp.resolution(q-3)>=end_vintage(q-1) or gdp.resolution(q-2)<=end_vintage(q-1):
        raise ValueError("Temporal convention mismatch")
    p,s=predict(train,key(g,e,q))
    p["original_gdp_joint"]=gdp.forecast(g,q)["joint"]
    return p,s

def summary(rows):
    n=len(rows)
    if not n:raise ValueError("Empty evaluation")
    models={}
    for m in MODELS:
        p=[x[m] for _,_,x,_ in rows];y=[z for _,z,_,_ in rows]
        if not all(0<a<1 for a in p):raise ValueError("Invalid probability")
        models[m]={"brier":sum((a-b)**2 for a,b in zip(p,y))/n,
            "log_loss":sum(-math.log(a) if b else -math.log1p(-a) for a,b in zip(p,y))/n,
            "mean_probability":sum(p)/n}
    for model in models.values():
        for ref in ("global","recent","gdp_only"):
            model["brier_skill_vs_"+ref]=1-model["brier"]/models[ref]["brier"]
    support={k:{"min":min(s[k] for _,_,_,s in rows),"max":max(s[k] for _,_,_,s in rows),
                "mean":sum(s[k] for _,_,_,s in rows)/n,"zero_count":sum(s[k]==0 for _,_,_,s in rows)}
             for k in ("gdp","employment","joint")}
    return {"n":n,"positives":sum(z for _,z,_,_ in rows),"models":models,"conditional_support":support}

def evaluate(g,e):
    rows=[]
    for q in range(quarter(1990,1),LAST+1):
        p,s=forecast(g,e,q);rows.append((q,gdp.target(g,q),p,s))
    report=summary(rows)
    report["periods"]={f"{a}-{b}":summary([row for row in rows if a<=row[0]//4<=b]) for a,b in [(1990,2004),(2005,2014),(2015,2024)]}
    report["years"]={str(y):summary([row for row in rows if row[0]//4==y]) for y in range(1990,2025)}
    return report

def run():
    frozen=json.loads((ROOT/"data/mac02c-availability-aware.json").read_text())
    if gdp.run()!=frozen:raise ValueError("Original GDP benchmark changed")
    gbook,gmeta=emp.capture("routput")
    try:
        if gmeta["sha256"]!=gdp.SHA or gmeta["bytes"]!=701567:raise ValueError("GDP source identity changed")
        vintages={v for q in range(gdp.FIRST,LAST+1) for v in (*range(end_vintage(q-1)-2,end_vintage(q-1)+1),gdp.resolution(q))}
        g,gs=gdp.parse_gdp(gbook,required=vintages)
    finally:gbook.close()
    ebook,emeta=emp.capture("employ")
    try:
        if emeta["sha256"]!=EMP_SHA or emeta["bytes"]!=2244441:raise ValueError("Employment source identity changed")
        e,es=emp.parse_employ(ebook,last=end_vintage(LAST-1))
    finally:ebook.close()
    for q in range(FIRST,LAST+1):key(g,e,q);gdp.target(g,q)
    report=evaluate(g,e)
    if report["n"]!=frozen["results"]["n"] or report["positives"]!=frozen["results"]["positives"] or report["models"]["original_gdp_joint"]["brier"]!=frozen["results"]["models"]["joint"]["brier"]:
        raise ValueError("Matched target or original comparator changed")
    return {"status":"RETROSPECTIVE_MATCHED_INCREMENTAL_NOT_PROSPECTIVE","source_sha256":{"gdp":gdp.SHA,"employment":EMP_SHA},
            "structures":{"gdp":gs,"employment":es},"training_first":"1970Q2","primary_model":"combined",
            "primary_reference":"gdp_only","original_gdp_reproduced":True,"results":report,
            "new_forecasts":0,"modified_forecasts":0}
if __name__=="__main__":
    print("MAC03_GDP_EMPLOYMENT_BEGIN",flush=True)
    report=run()
    print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
    print("MAC03_GDP_EMPLOYMENT_END",flush=True)
