#!/usr/bin/env python3
"""FIN-MAC-01 matched incremental employment information test."""
import hashlib,json,math,sys
from pathlib import Path
from experiment_fin01_monthly_downside import retrieve,parse,month_index,label
from experiment_fin01_publication_lag import features as price_features,lag_predict
from experiment_mac01_realtime_employment import capture,parse_employ,features as employment_features

ROOT=Path(__file__).resolve().parents[1]
FIRST=month_index("197002")
MODELS=("global","recent","price","employment","combined","original_price_joint")

def key_at(values,panel,t):
    # Previous month's vintage only; both feature histories end t-3.
    return price_features(values,t,3)[1]+employment_features(panel,t-1)

def matched(values,keys,t):
    hist=[label(values[j]) for j in range(FIRST,t-2)]
    if len(hist)<120: raise ValueError("Insufficient eligible history")
    recent=(sum(hist[-120:])+1)/122
    key=keys[t]
    groups=[[],[],[]]
    for j in range(FIRST,t-2):
        k=keys[j];y=label(values[j])
        for ok,g in zip((k[:2]==key[:2],k[2:]==key[2:],k==key),groups):
            if ok:g.append(y)
    return dict(zip(MODELS[:5],[(sum(hist)+1)/(len(hist)+2),recent,
                                *[(sum(g)+24*recent)/(len(g)+24) for g in groups]]))

def summary(rows):
    if not rows: raise ValueError("Empty evaluation")
    n=len(rows);out={}
    for m in MODELS:
        q=[p[m] for _,_,p in rows];y=[y for _,y,_ in rows]
        if not all(0<a<1 for a in q): raise ValueError("Invalid probability")
        out[m]={"brier":sum((a-b)**2 for a,b in zip(q,y))/n,
                "log_loss":sum(-math.log(a) if b else -math.log1p(-a) for a,b in zip(q,y))/n,
                "mean_probability":sum(q)/n}
    for model in out.values():
        for ref in ("price","global","recent","original_price_joint"):
            model["brier_skill_vs_"+ref]=1-model["brier"]/out[ref]["brier"]
            model["log_loss_gain_vs_"+ref]=out[ref]["log_loss"]-model["log_loss"]
    return {"n":n,"positives":sum(y for _,y,_ in rows),"models":out}

def evaluate(values,panel):
    last=month_index("202412")
    keys={t:key_at(values,panel,t) for t in range(FIRST,last+1)}
    rows=[]
    for t in range(month_index("199001"),last+1):
        p=matched(values,keys,t)
        p["original_price_joint"]=lag_predict(values,t,3)["joint_regime"]
        rows.append((t,label(values[t]),p))
    report=summary(rows)
    report["periods"]={f"{a}-{b}":summary([row for row in rows if a<=row[0]//12<=b]) for a,b in [(1990,2004),(2005,2014),(2015,2024)]}
    report["years"]={str(y):summary([row for row in rows if row[0]//12==y]) for y in range(1990,2025)}
    return report

def run():
    fin=json.loads((ROOT/"data/fin01-monthly-downside.json").read_text())
    mac=json.loads((ROOT/"data/mac01-realtime-employment.json").read_text())
    raw=retrieve();h=hashlib.sha256(raw).hexdigest()
    if h!=fin["source"]["sha256"]: raise ValueError("Frozen price archive changed")
    values,_=parse(raw)
    book,meta=capture("employ")
    try:
        if meta["sha256"]!=mac["source_sha256"]: raise ValueError("Frozen employment archive changed")
        panel,_=parse_employ(book)
        result=evaluate(values,panel)
    finally: book.close()
    return {"status":"EXPLORATORY_MATCHED_MACRO_FINANCE_REVISED_MARKET_SOURCE",
            "source_hashes":{"market":h,"employment":meta["sha256"]},
            "target":"US_BROAD_MARKET_MONTHLY_TOTAL_RETURN_LE_MINUS_5_PERCENT",
            "financial_feature_lag":3,"employment_vintage_lag":1,"employment_feature_lag":3,
            "primary_model":"combined","primary_reference":"price",
            "results":result,"new_forecasts":0,"modified_forecasts":0}

if __name__=="__main__":
    print("FIN_MAC01_BEGIN",flush=True)
    report=run()
    if "--check" in sys.argv and report!=json.loads((ROOT/"data/fin-mac-employment-bridge.json").read_text()):
        raise ValueError("Frozen bridge report changed")
    print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
    print("FIN_MAC01_END",flush=True)
