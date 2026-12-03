#!/usr/bin/env python3
"""FIN-SECTOR-03 issue 195: fixed revised-source extension, gated on reviewed source registry."""
import argparse,hashlib,json,math
from pathlib import Path
import census_fin_sector03_ciz as ciz
import census_fin_sector01 as fiz
import experiment_fin_sector01_momentum as s
import experiment_fin01_monthly_downside as market

ROOT=Path(__file__).resolve().parents[1]
CUT=2024*12+11
START=CUT+1
END=ciz.END
REGISTRY=ROOT/"data/fin-sector03-ciz-source.json"

def admit(meta,registry):
    if registry.get("status")!="REVIEWED_CIZ_SOURCE_CENSUS" or registry.get("extension_outcome_statistics_computed") is not False:
        raise ValueError("Missing reviewed source-only census")
    if registry.get("fiz_sha256")!=s.PIN or not meta.get("official_live_page_ciz_statement_verified"):
        raise ValueError("Source provenance mismatch")
    for k in ("sector","market"):
        for field in ("url","sha256","bytes","csv_member","admitted_months","last_admitted"):
            if meta[k][field]!=registry["sources"][k][field]:
                raise ValueError("Frozen CIZ source mismatch: "+k+" "+field)

def splice(old,new):
    return {t:(old[t] if t<=CUT else new[t]) for t in range(fiz.FIRST,END+1)}

def run_path(values,mkt,rf,cost):
    prior=s.LAST
    try:
        s.LAST=END
        return s.simulate(values,mkt,rf,cost)
    finally:s.LAST=prior

def extension(rows):
    a=[x for x in rows if START<=x[0]<=END]
    if [x[0] for x in a]!=list(range(START,END+1)):raise ValueError("Extension calendar mismatch")
    return a

def summarize(rows,diag):
    out={m:extension(v) for m,v in rows.items()}
    return {"models":{m:s.metrics(v,out["equal12"]) for m,v in out.items()},
            "diagnostics":{m:s.diagnostic(extension(v)) for m,v in diag.items()},
            "periods":{str(y):{m:s.metrics([x for x in v if x[0]//12==y],
                          [x for x in out["equal12"] if x[0]//12==y]) for m,v in out.items()} for y in (2025,2026)}}

def replay_check(rows,reference,cost):
    hist={m:[x for x in v if x[0]<=CUT] for m,v in rows.items()}
    for m in s.MODELS:
        actual=s.metrics(hist[m],hist["equal12"])
        for k,v in reference["results"][str(cost)]["models"][m].items():
            if v is None:
                if actual[k] is not None:raise ValueError("Historical replay null mismatch")
            elif abs(actual[k]-v)>1e-10:raise ValueError("Historical replay mismatch "+m+" "+k)

def self_test():
    a={t:1 for t in range(fiz.FIRST,CUT+1)}
    b={t:2 for t in range(fiz.FIRST,END+1)}
    z=splice(a,b)
    assert z[CUT]==1 and z[START]==2 and len(z)==END-fiz.FIRST+1
    assert len(extension([(t,0,0,0) for t in range(CUT,END+1)]))==21
    try:admit({}, {})
    except ValueError:pass
    else:raise AssertionError("Ungated source admitted")
    assert s.LAST==CUT
    print("Fixed extension calendar, splice boundary and source gate tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    registry=json.loads(REGISTRY.read_text())
    values,meta=ciz.capture();admit(meta,registry)
    old,oldmeta=fiz.capture()
    if oldmeta["sha256"]!=s.PIN:raise ValueError("Frozen FIZ sector digest mismatch")
    raw=market.retrieve();h=hashlib.sha256(raw).hexdigest()
    if h!=s.MARKET_PIN:raise ValueError("Frozen FIZ market digest mismatch")
    om,member=market.parse(raw);orf=s.cash_returns(raw,member,om)
    nm={t:x[0] for t,x in values["market"].items()}
    nrf={t:x[1] for t,x in values["market"].items()}
    coherent=(values["sector"],nm,nrf)
    mixed=(splice(old,values["sector"]),splice(om,nm),splice(orf,nrf))
    ref=json.loads((ROOT/"data/fin-sector01-momentum.json").read_text())
    results={}
    for cost in (0,10,25):
        results[str(cost)]={}
        for name,inputs in (("ciz_coherent",coherent),("fiz_ciz_bridge",mixed)):
            rows,diag=run_path(*inputs,cost)
            if name=="fiz_ciz_bridge":replay_check(rows,ref,cost)
            results[str(cost)][name]=summarize(rows,diag)
    print(json.dumps({"status":"RETROSPECTIVE_CIZ_EXTENSION_NOT_PROSPECTIVE",
        "source_hashes":{"fiz_sector":s.PIN,"fiz_market":h,
                         "ciz_sector":meta["sector"]["sha256"],"ciz_market":meta["market"]["sha256"]},
        "evaluation_start":"2025-01","evaluation_end":"2026-09","months":21,
        "primary_cost_bps":10,"primary_variant":"ciz_coherent","results":results,
        "inference":"NOT_PERFORMED_ONLY_TWO_CALENDAR_YEARS","new_forecasts":0,"modified_forecasts":0},
        indent=2,allow_nan=False))

if __name__=="__main__":main()
