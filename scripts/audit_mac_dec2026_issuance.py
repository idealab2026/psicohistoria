#!/usr/bin/env python3
"""Verify frozen macro candidate and issuance metadata offline."""
import hashlib,json
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]
FILE="data/forecast-mac-dec2026-feb2027.json"
SHA="f487a801232d44d706709b245a003be4e3aa2f1aee01c05e281785d2990ffed1"
def run():
    raw=(ROOT/FILE).read_bytes()
    d=json.loads(raw)
    m=json.loads((ROOT/"data/forecast-mac-dec2026-feb2027-manifest.json").read_bytes())
    if hashlib.sha256(raw).hexdigest()!=SHA or m["candidate_sha256"]!=SHA:
        raise ValueError("Frozen candidate changed")
    if m["candidate_file"]!=FILE or m["protocol_commit"]!=d["protocol_commit"]:
        raise ValueError("Manifest mismatch")
    if m["status"]!="ISSUED_EXPERIMENTAL_UNRESOLVED" or m["repository_visibility"]!="public" or m["independently_notarized"] or m["outcomes_resolved"]!=0 or m["demonstrated_predictive_skill"]:
        raise ValueError("Unsupported issuance state")
    expected={"first_document_commit":"12dfa704117120b88aec9bf3b6b6a56b93c5e7f8","candidate_run_id":"46265979734","candidate_job_id":"141355929274","candidate_run_head":"55edb7ab95c8d77c03fcd52aa6c2ab1876bf6a01","first_public_candidate_at_utc":"2026-11-29T13:15:06Z","document_published_at_utc":"2026-11-29T13:16:21Z"}
    if any(m[k]!=v for k,v in expected.items()):raise ValueError("Evidence changed")
    deadline=datetime.fromisoformat(d["publication_deadline_utc"].replace("Z","+00:00"))
    a,b=[datetime.fromisoformat(m[k].replace("Z","+00:00")) for k in ("first_public_candidate_at_utc","document_published_at_utc")]
    if not a<=b<deadline or m["publication_deadline_utc"]!=d["publication_deadline_utc"]:
        raise ValueError("Publication chronology invalid")
    if d["resolution_vintage"]!="2027-04" or d["target_start"]!="2026-12-01" or d["target_end"]!="2027-02-28" or d["previous_forecasts_modified"]!=0:
        raise ValueError("Candidate scope changed")
    print("MAC-DEC2026-FEB2027 immutable candidate verified",SHA)
if __name__=="__main__":run()
