#!/usr/bin/env python3
"""Verify frozen volatility forecast and publication evidence."""
import hashlib,json,math
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]
FILE="data/forecast-fin-vol-dec2026.json"
SHA="a6ed3a9b38099b98b5d137aa60de48a123d580e499f0ed24afbe5e0cbefc75b2"
def run():
    raw=(ROOT/FILE).read_bytes();d=json.loads(raw)
    m=json.loads((ROOT/"data/forecast-fin-vol-dec2026-manifest.json").read_bytes())
    if hashlib.sha256(raw).hexdigest()!=SHA or m["candidate_sha256"]!=SHA:
        raise ValueError("Frozen candidate changed")
    if m["candidate_file"]!=FILE or m["protocol_commit"]!=d["protocol_commit"]:
        raise ValueError("Manifest mismatch")
    if m["status"]!="ISSUED_EXPERIMENTAL_UNRESOLVED" or m["repository_visibility"]!="public" or m["independently_notarized"] or m["outcomes_resolved"]!=0 or m["demonstrated_predictive_skill"]:
        raise ValueError("Unsupported issuance state")
    expected={"first_document_commit":"3f55b5754da511c8ae04e8b200b462b1d7b58512","candidate_run_id":"46267979483","candidate_job_id":"141362164435","candidate_run_head":"fc2c8c522c5150a4a2bf4cf0b37e7cdcb8162bbe","first_public_candidate_at_utc":"2026-11-29T13:34:37Z","document_published_at_utc":"2026-11-29T14:10:04Z"}
    if any(m[k]!=v for k,v in expected.items()):raise ValueError("Evidence changed")
    deadline=datetime.fromisoformat(d["publication_deadline_utc"].replace("Z","+00:00"))
    a,b=[datetime.fromisoformat(m[k].replace("Z","+00:00")) for k in ("first_public_candidate_at_utc","document_published_at_utc")]
    if not a<=b<deadline or m["publication_deadline_utc"]!=d["publication_deadline_utc"]:
        raise ValueError("Publication chronology invalid")
    if d["feature_lag_months"]!=3 or d["feature_last_month"]!="2026-09" or d["target_start"]!="2026-12-01" or d["target_end"]!="2026-12-31" or d["previous_forecasts_modified"]!=0:
        raise ValueError("Candidate scope changed")
    models={"har_proxy","trailing12","global","ewma94","last_month"}
    if set(d["variance_forecasts"])!=models or set(d["monthly_volatility_forecasts"])!=models:
        raise ValueError("Forecast model mismatch")
    for k in models:
        if not math.isclose(math.sqrt(d["variance_forecasts"][k]),d["monthly_volatility_forecasts"][k],rel_tol=0,abs_tol=1e-12):
            raise ValueError("Forecast units inconsistent")
    print("FIN-VOL-DEC2026 immutable candidate verified",SHA)
if __name__=="__main__":run()
