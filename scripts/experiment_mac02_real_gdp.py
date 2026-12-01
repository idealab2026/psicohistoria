#!/usr/bin/env python3
"""MAC-02A fixed quarterly real GDP contraction forecast benchmark."""
import json,math,re
from datetime import datetime,date
from experiment_mac01_realtime_employment import capture,month,name

SHA="0e56c98420f66bb9b317665fe64d7fcbacf93dc2fa770c9e17ab491f57a1757f"
MODELS=("global","recent","negative","slowing","joint")

def quarter(y,q):
    if not 1<=q<=4:raise ValueError("Invalid quarter")
    return 4*y+q-1

def end_vintage(q):
    y,k=divmod(q,4)
    return month(y,3*(k+1))

def vintage_header(x):
    if not isinstance(x,str):return None
    m=re.fullmatch(r"ROUTPUT(\d{2}|\d{4})[ :_-]*M[ :_-]*(\d{1,2})",x.strip(),re.I)
    if not m:return None
    y=int(m[1])
    if len(m[1])==2:y+=1900 if y>=65 else 2000
    if not 1965<=y<=2026:raise ValueError("Unregistered vintage year")
    return month(y,int(m[2]))

def observation(x):
    if isinstance(x,(datetime,date)):
        return quarter(x.year,(x.month-1)//3+1)
    m=re.fullmatch(r"(\d{4})[ :/_-]*Q[ :/_-]*([1-4])",str(x).strip(),re.I)
    if not m:raise ValueError("Unrecognized quarterly observation date")
    return quarter(int(m[1]),int(m[2]))

def parse_gdp(book,required=None):
    found=[]
    for ws in book.worksheets:
        for i,row in enumerate(ws.iter_rows(min_row=1,max_row=10,values_only=True),1):
            cols={j:v for j,x in enumerate(row) if (v:=vintage_header(x)) is not None}
            if len(cols)>=100:found.append((ws,i,cols))
    if len(found)!=1:raise ValueError("Missing or ambiguous monthly GDP vintage header")
    ws,header,cols=found[0]
    if len(set(cols.values()))!=len(cols):raise ValueError("Duplicate vintage")
    first,last=end_vintage(quarter(1969,4)),end_vintage(quarter(2025,1))
    if required is None:required=set(range(first,last+1,3))
    if not required<=set(cols.values()):raise ValueError("Missing required quarter-end vintage")
    selected={j:v for j,v in cols.items() if v in required}
    panel={v:{} for v in selected.values()}
    for row in ws.iter_rows(min_row=header+1,values_only=True):
        if not row or all(x is None for x in row):continue
        if row[0] is None:raise ValueError("Unlabelled nonempty observation")
        q=observation(row[0])
        for j,v in selected.items():
            if end_vintage(q)>v:continue
            x=row[j] if j<len(row) else None
            if x is None or x in ("","NA","N/A",".","#N/A"):continue
            if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<=0:
                raise ValueError("Invalid GDP level")
            if q in panel[v]:raise ValueError("Duplicate observation")
            panel[v][q]=float(x)
    return panel,{"header_row":header,"vintage_columns":len(cols),"first_vintage":name(min(cols.values())),
        "last_vintage":name(max(cols.values())),"selected_columns":len(selected)}

def qname(q):
    y,k=divmod(q,4)
    return f"{y:04d}Q{k+1}"

def coverage(panel):
    first=quarter(1970,1);last=quarter(2024,4)
    missing_features=[];missing_resolution=[]
    for q in range(first,last+1):
        v=end_vintage(q-1)
        for t in (q-2,q-3,q-6):
            if t not in panel[v]:
                missing_features.append({"target_quarter":qname(q),"vintage":name(v),"missing_observation":qname(t)})
        v=end_vintage(q+1)
        for t in (q,q-1):
            if t not in panel[v]:
                missing_resolution.append({"target_quarter":qname(q),"vintage":name(v),"missing_observation":qname(t)})
    return {"target_quarters_checked":last-first+1,"missing_features":missing_features,
            "missing_resolution":missing_resolution}

def features(panel,q):
    x=panel[end_vintage(q-1)];end=q-2
    g1=x[end]/x[end-1]-1;g4=x[end]/x[end-4]-1
    return int(g1<0),int(g1<g4/4)

def target(panel,q):
    x=panel[end_vintage(q+1)]
    return int(x[q]<x[q-1])

def predict(train,key):
    if len(train)<40:raise ValueError("Insufficient resolved history")
    y=[z for _,z in train];recent=(sum(y[-40:])+1)/42
    groups=[[z for k,z in train if cond(k)] for cond in
        (lambda k:k[0]==key[0],lambda k:k[1]==key[1],lambda k:k==key)]
    return dict(zip(MODELS,[(sum(y)+1)/(len(y)+2),recent,
        *[(sum(g)+12*recent)/(len(g)+12) for g in groups]]))

def forecast(panel,q):
    # q-2 resolves at q-1 (same origin month), deliberately excluded.
    train=[(features(panel,o),target(panel,o)) for o in range(quarter(1970,1),q-2)]
    return predict(train,features(panel,q))

def summary(rows):
    n=len(rows)
    if not n:raise ValueError("Empty evaluation")
    models={}
    for m in MODELS:
        p=[x[m] for _,_,x in rows];y=[z for _,z,_ in rows]
        if not all(0<a<1 for a in p):raise ValueError("Invalid probability")
        models[m]={"brier":sum((a-b)**2 for a,b in zip(p,y))/n,
            "log_loss":sum(-math.log(a) if b else -math.log1p(-a) for a,b in zip(p,y))/n,
            "mean_probability":sum(p)/n}
    for model in models.values():
        for ref in ("global","recent"):
            model["brier_skill_vs_"+ref]=1-model["brier"]/models[ref]["brier"]
    return {"n":n,"positives":sum(z for _,z,_ in rows),"models":models}

def evaluate(panel):
    rows=[(q,target(panel,q),forecast(panel,q)) for q in range(quarter(1990,1),quarter(2024,4)+1)]
    report=summary(rows)
    report["periods"]={f"{a}-{b}":summary([row for row in rows if a<=row[0]//4<=b]) for a,b in [(1990,2004),(2005,2014),(2015,2024)]}
    report["years"]={str(y):summary([row for row in rows if row[0]//4==y]) for y in range(1990,2025)}
    return report

def run():
    book,meta=capture("routput")
    try:
        if meta["sha256"]!=SHA or meta["bytes"]!=701567:raise ValueError("Frozen GDP source changed")
        print("MAC02_SCHEMA_BEGIN",flush=True)
        print(json.dumps({**meta,"header_candidates":[{"sheet":ws.title,"first_header_cells":[str(x) for x in next(ws.iter_rows(min_row=1,max_row=1,values_only=True))[:5]]} for ws in book.worksheets]},sort_keys=True))
        print("MAC02_SCHEMA_END",flush=True)
        panel,structure=parse_gdp(book)
        audit=coverage(panel)
        print("MAC02_COVERAGE_BEGIN",flush=True)
        print(json.dumps(audit,sort_keys=True,indent=2))
        print("MAC02_COVERAGE_END",flush=True)
        if audit["missing_features"] or audit["missing_resolution"]:
            raise ValueError("Preregistered complete coverage requirement failed; no scoring")
        results=evaluate(panel)
    finally:book.close()
    return {"status":"RETROSPECTIVE_REALTIME_VINTAGE_RECONSTRUCTION_NOT_PROSPECTIVE",
        "source_sha256":SHA,"source_bytes":701567,"structure":structure,
        "endpoint":"QUARTERLY_REAL_GDP_CONTRACTION_FIXED_NEXT_QUARTER_END_VINTAGE",
        "primary_model":"joint","primary_reference":"recent",
        "results":results,"new_forecasts":0,"modified_forecasts":0}

if __name__=="__main__":
    print("MAC02_GDP_BEGIN",flush=True)
    print(json.dumps(run(),sort_keys=True,indent=2,allow_nan=False))
    print("MAC02_GDP_END",flush=True)
