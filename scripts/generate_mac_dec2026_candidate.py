#!/usr/bin/env python3
"""MAC-DEC2026-FEB2027 candidate; no outcome access or issuance attestation."""
import hashlib,json
from datetime import datetime,timezone
from experiment_mac01_realtime_employment import capture,parse_employ,month,MODELS
from experiment_mac01_fully_future import forecast

SOURCE_SHA="2c12e798f5665982d7eccdb180aee3d73b77f95e1d4c642abc542ea35898b519"
SOURCE_BYTES=2244441
DEADLINE=datetime(2026,12,1,tzinfo=timezone.utc)
ORIGIN=month(2026,11)

def check_source(meta,now):
    if now.tzinfo is None or now>=DEADLINE:
        raise ValueError("Candidate deadline passed")
    if meta["sha256"]!=SOURCE_SHA or meta["bytes"]!=SOURCE_BYTES:
        raise ValueError("Exact source identity changed")

def build(panel,meta,now):
    check_source(meta,now)
    p=forecast(panel,ORIGIN)
    if set(p)!=set(MODELS) or not all(0<x<1 for x in p.values()):
        raise ValueError("Invalid probability")
    return {"schema":"idealab.psico.mac_dec2026_feb2027.candidate.v1",
            "status":"CANDIDATE_REQUIRES_PUBLICATION_EVIDENCE",
            "endpoint":"PAYROLL_NET_CONTRACTION_NEXT_THREE_WHOLE_MONTHS",
            "origin_vintage":"2026-11","feature_last_month":"2026-09",
            "training_last_origin":"2026-05","training_last_resolution_vintage":"2026-10",
            "target_start":"2026-12-01","target_end":"2027-02-28",
            "resolution_vintage":"2027-04","comparison_months":["2026-11","2027-02"],
            "publication_deadline_utc":"2026-12-01T00:00:00Z",
            "primary_model":"joint","primary_reference":"recent","secondary_model":"momentum",
            "probabilities":{k:round(p[k],12) for k in MODELS},
            "source":{"url":meta["url"],"sha256":SOURCE_SHA,"bytes":SOURCE_BYTES},
            "protocol_commit":"2fcf19c24c5d8b72bdd37f92d83894f85fe3cefa",
            "outcomes_resolved":0,"demonstrated_predictive_skill":False,
            "previous_forecasts_modified":0}

def canonical(d):
    return (json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()

def main():
    book,meta=capture("employ")
    try:
        check_source(meta,datetime.now(timezone.utc))
        panel,structure=parse_employ(book,last=ORIGIN)
        if structure["last_vintage"]!="2026-11" or max(panel)!=ORIGIN:
            raise ValueError("Unexpected vintage cutoff")
        d=build(panel,meta,datetime.now(timezone.utc))
    finally: book.close()
    raw=canonical(d)
    if datetime.now(timezone.utc)>=DEADLINE:raise ValueError("Candidate deadline passed")
    print("MAC_DEC2026_CANDIDATE_BEGIN",flush=True)
    print(raw.decode().rstrip("\n"))
    print("MAC_DEC2026_CANDIDATE_END",flush=True)
    print("MAC_DEC2026_SHA256="+hashlib.sha256(raw).hexdigest())
if __name__=="__main__":main()
