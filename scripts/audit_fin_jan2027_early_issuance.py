#!/usr/bin/env python3
"""Verify frozen early January forecast and recorded public publication evidence."""
import hashlib,json,math
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]
FILE="data/forecast-fin-jan2027-early.json"
SHA="bc3f6fe1f9ee28731edf7dd8f1b989957121c0643ddf4a5f7786e1ac58f15fd7"
def run():
    raw=(ROOT/FILE).read_bytes();d=json.loads(raw)
    m=json.loads((ROOT/"data/forecast-fin-jan2027-early-manifest.json").read_bytes())
    if hashlib.sha256(raw).hexdigest()!=SHA or m["candidate_sha256"]!=SHA or m["candidate_file"]!=FILE:
        raise ValueError("Frozen candidate changed")
    expected={"status":"ISSUED_EXPERIMENTAL_UNRESOLVED","repository_visibility":"public","independently_notarized":False,
        "outcomes_resolved":0,"demonstrated_predictive_skill":False,"protocol_issue":208,
        "candidate_run_id":"47515131051","candidate_job_id":"145658856787",
        "candidate_run_head":"2fe740f7a19496d56616e993e46da1bcb346a5d2",
        "successful_public_run_updated_at_utc":"2026-12-05T11:34:20Z",
        "first_document_commit":"3592adbe17ae4024e3ae78a09f5caeb6db81b8bc",
        "document_published_at_utc":"2026-12-05T11:43:24Z","publication_deadline_utc":"2027-01-01T00:00:00Z"}
    if any(m[k]!=v for k,v in expected.items()):raise ValueError("Publication evidence changed")
    a,b,c=[datetime.fromisoformat(m[k].replace("Z","+00:00")) for k in ("successful_public_run_updated_at_utc","document_published_at_utc","publication_deadline_utc")]
    if not a<=b<c or d["publication_deadline_utc"]!=m["publication_deadline_utc"]:
        raise ValueError("Publication chronology invalid")
    if (d["target_month"],d["feature_last_month"],d["feature_lag_months"],d["previous_forecasts_modified"],d["outcomes_resolved"])!=("2027-01","2026-09",4,0,0):
        raise ValueError("Candidate scope changed")
    if not d["december_replay_passed"] or d["demonstrated_lag4_skill"]:raise ValueError("Unsupported scientific status")
    p=d["downside"]["probabilities"];v=d["volatility"]["variance_forecasts"];s=d["volatility"]["monthly_volatility_forecasts"]
    if set(p)!={"global","recent","normal_vol","vol_regime","joint_regime"} or set(v)!={"global","trailing12","last_month","ewma94","har_proxy"} or set(v)!=set(s):
        raise ValueError("Missing models")
    if not all(0<x<1 for x in p.values()) or not all(math.isclose(math.sqrt(v[k]),s[k],rel_tol=0,abs_tol=1e-12) for k in v):
        raise ValueError("Invalid probabilities or units")
    print("FIN-JAN2027 early immutable candidate verified",SHA)
if __name__=="__main__":run()
