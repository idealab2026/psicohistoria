#!/usr/bin/env python3
"""FIN-ASSET-02, issue 198: causal baseline for local reviewed security panels."""
import argparse,csv,hashlib,io,json,math,statistics
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
import audit_fin_asset01_outcome_contract as gate

def idx(s):
    d=gate.month(s);return d.year*12+d.month-1

def date(t):return datetime(t//12,t%12+1,1,tzinfo=timezone.utc)

def panel(stream):
    out=defaultdict(dict)
    for r in csv.DictReader(stream):
        if r["eligible_at_origin"]!="1":continue
        if r["outcome_status"] not in ("OBSERVED","DELISTED_RESOLVED"):
            raise ValueError("Unresolved outcome")
        out[idx(r["target_month"])][r["security_id"]]=(float(r["total_return"]),gate.ts(r["outcome_observed_utc"]))
    return out

def ranks(xs):
    ids=sorted(xs,key=xs.get);n=len(ids);out={};i=0
    while i<n:
        j=i+1
        while j<n and xs[ids[j]]==xs[ids[i]]:j+=1
        rank=(i+j-1)/2/(n-1) if n>1 else .5
        for k in ids[i:j]:out[k]=rank
        i=j
    return out

def cohort(p,t):
    # Outcome universe is fixed before feature filtering.
    all_rows=p[t];base=statistics.mean(v[0] for v in all_rows.values())
    scores={}
    for sid in all_rows:
        hist=[p.get(j,{}).get(sid) for j in range(t-14,t-2)]
        if any(v is None or v[1]>=date(t) for v in hist):continue
        scores[sid]=math.prod(1+v[0] for v in hist)-1
    x=ranks(scores)
    rows=[(sid,x[sid],int(all_rows[sid][0]>base),all_rows[sid][0]) for sid in sorted(x)]
    return {"rows":rows,"universe_n":len(all_rows),"observed":max(v[1] for v in all_rows.values())}

def fit(train):
    x=np.array([r[1] for c in train for r in c["rows"]]);y=np.array([r[2] for c in train for r in c["rows"]])
    w=np.array([1/len(c["rows"]) for c in train for r in c["rows"]])
    if len(set(y))!=2:raise ValueError("Training lacks both classes")
    a=np.column_stack([np.ones(len(x)),x])
    def objective(beta):
        z=a@beta
        loss=np.sum(w*(np.logaddexp(0,z)-y*z))+.5*beta[1]**2
        grad=a.T@(w*(expit(z)-y))+np.array([0.,beta[1]])
        return loss,grad
    opt=minimize(objective,[0.,0.],jac=True,method="BFGS",options={"gtol":1e-8,"maxiter":500})
    if not np.all(np.isfinite(opt.x)) or np.max(np.abs(objective(opt.x)[1]))>1e-6:
        raise ValueError("Optimization did not converge")
    return opt.x

def evaluate(p,start,end):
    cs={t:cohort(p,t) for t in sorted(p)}
    reports=[]
    for t in range(start,end+1):
        if t not in cs:raise ValueError("Missing target")
        train=[c for j,c in cs.items() if j<=t-3 and c["rows"] and c["observed"]<date(t)]
        c=cs[t]
        if len(train)<120 or not c["rows"] or len({r[2] for x in train for r in x["rows"]})<2:
            reports.append({"month":t,"status":"INSUFFICIENT_TRAINING_OR_FEATURES","universe_n":c["universe_n"],"eligible_n":len(c["rows"])})
            continue
        beta=fit(train)
        baseline=(1+sum(statistics.mean(r[2] for r in x["rows"]) for x in train))/(len(train)+2)
        x=np.array([r[1] for r in c["rows"]]);y=np.array([r[2] for r in c["rows"]])
        prob=np.clip(expit(beta[0]+beta[1]*x),1e-12,1-1e-12)
        def losses(q):
            return float(np.mean((q-y)**2)),float(np.mean(-y*np.log(q)-(1-y)*np.log1p(-q)))
        b,ll=losses(prob);bb,bl=losses(baseline)
        pos=prob[y==1];neg=prob[y==0]
        # Average rank AUC, O(n log n), ties count half.
        auc=None
        if len(pos) and len(neg):
            rr=ranks({i:float(v) for i,v in enumerate(prob)})
            total=sum(rr[i]*(len(prob)-1)+1 for i in range(len(prob)) if y[i]==1)
            auc=float((total-len(pos)*(len(pos)+1)/2)/(len(pos)*len(neg)))
        # Fractional selection at the top-decile boundary, minimum one security.
        k=max(1,math.ceil(len(prob)/10));cut=sorted(prob,reverse=True)[k-1]
        higher=int(sum(prob>cut));tied=int(sum(prob==cut))
        weights=[1/k if q>cut else (k-higher)/(k*tied) if q==cut else 0 for q in prob]
        returns=[r[3] for r in c["rows"]]
        active=sum(w*r for w,r in zip(weights,returns))-statistics.mean(returns)
        reports.append({"month":t,"status":"SCORED","universe_n":c["universe_n"],"eligible_n":len(c["rows"]),
            "train_months":len(train),"brier":b,"baseline_brier":bb,"log_loss":ll,"baseline_log_loss":bl,
            "auc":auc,"gross_top_decile_active":float(active)})
    return reports

def summary(rows):
    a=[r for r in rows if r["status"]=="SCORED"]
    if not a:return {"status":"NO_EVALUABLE_MONTHS","months":len(rows),"scored_months":0}
    out={k:statistics.mean(r[k] for r in a if r[k] is not None) if any(r[k] is not None for r in a) else None for k in ("brier","baseline_brier","log_loss","baseline_log_loss","auc","gross_top_decile_active")}
    return {"status":"EXPLORATORY_LOCAL_PANEL_NOT_PROSPECTIVE","months":len(rows),"scored_months":len(a),
        "eligible_security_months":sum(r["eligible_n"] for r in a),"universe_security_months":sum(r["universe_n"] for r in a),
        "brier_skill":1-out["brier"]/out["baseline_brier"] if out["baseline_brier"] else None,**out}

def self_test():
    first=2000*12
    p={t:{s:(r,date(t+1)) for s,r in (("A",.03),("B",.01),("C",-.01))} for t in range(first,first+145)}
    t=first+140
    assert cohort(p,t)["rows"][0][2]==1
    assert cohort(p,t)["rows"][1][2]==0
    a=evaluate(p,t,t)[0]
    assert a["status"]=="SCORED" and a["train_months"]>=120
    assert a["auc"]==1 and a["brier"]<a["baseline_brier"]
    p[t+1]["A"]=(10.,date(t+2))
    assert evaluate(p,t,t)[0]==a
    p[t-3]["A"]=(.03,date(t))
    assert "A" not in {r[0] for r in cohort(p,t)["rows"]}
    assert ranks({"a":1,"b":1,"c":2})=={"a":.25,"b":.25,"c":1.}
    print("Universe labels, temporal cutoff, month-weighted logistic baseline, rank ties and future invariance tests passed")

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--self-test",action="store_true");a.add_argument("--panel",type=Path);a.add_argument("--manifest",type=Path)
    a.add_argument("--protocol",type=Path);args=a.parse_args()
    if args.self_test:self_test();return
    if not all((args.panel,args.manifest,args.protocol)):raise ValueError("Local panel, reviewed manifest and frozen evaluation protocol required")
    m=json.loads(args.manifest.read_text());pr=json.loads(args.protocol.read_text())
    if pr.get("status")!="REVIEWED_FIXED_ASSET02_EVALUATION" or pr.get("panel_sha256")!=m.get("panel_sha256"):
        raise ValueError("Evaluation protocol not frozen")
    if args.panel.stat().st_size>gate.MAX or not gate.sha(m.get("panel_sha256")):raise ValueError("Invalid source size or hash")
    h=hashlib.sha256()
    with args.panel.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    if h.hexdigest()!=m["panel_sha256"]:raise ValueError("Panel digest mismatch")
    with args.panel.open(encoding="utf-8",newline="") as f:
        admitted=gate.validate(f,m,datetime.now(timezone.utc))
    if admitted["status"]!="NORMALIZED_OUTCOME_CONTRACT_PASSED":raise ValueError("Panel unresolved")
    start,end=idx(pr["evaluation_start"]),idx(pr["evaluation_end"])
    if not idx(m["first_month"])<=start<=end<=idx(m["last_month"]):raise ValueError("Evaluation outside coverage")
    with args.panel.open(encoding="utf-8",newline="") as f:p=panel(f)
    result=summary(evaluate(p,start,end))
    result.update(panel_sha256=h.hexdigest(),new_forecasts=0,modified_forecasts=0)
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=="__main__":main()
