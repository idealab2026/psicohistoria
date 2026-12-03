#!/usr/bin/env python3
"""FIN-ASSET-01 source census only; never download security-level returns."""
import argparse,hashlib,json,re
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory

REPO="OpenSourceAP/CrossSection"
TAG="Data-Release-2026.10"
FILES={
    "firm_characteristics":"Firm Level Characteristics/Predictors.parquet",
    "signal_documentation":"SignalDoc.parquet",
    "portfolio_returns":"Portfolios/Full Sets OP/PredictorPortsFull.parquet",
    "long_short_returns":"Portfolios/Full Sets OP/PredictorLSretWide.parquet",
}
LIMIT=2_000_000

def validate(sha,license,files):
    if not re.fullmatch(r"[a-f0-9]{40}",sha or ""):
        raise ValueError("Missing immutable source commit")
    if license!="cc-by-4.0":
        raise ValueError("Unexpected declared license; review required")
    if set(files)!=set(FILES):raise ValueError("Missing declared source files")
    for k,v in files.items():
        if v["path"]!=FILES[k] or not isinstance(v["bytes"],int) or v["bytes"]<=0:
            raise ValueError("Invalid source metadata: "+k)
        if v["lfs_sha256"] is not None and not re.fullmatch(r"[a-f0-9]{64}",v["lfs_sha256"]):
            raise ValueError("Invalid LFS SHA")
    if files["signal_documentation"]["bytes"]>LIMIT:
        raise ValueError("Documentation exceeds download limit")

def license_evidence(revision_license,main_license,main_sha):
    if revision_license not in (None,"cc-by-4.0"):
        raise ValueError("Conflicting revision license; review required")
    if revision_license=="cc-by-4.0":
        return {"declared_license":"cc-by-4.0","revision_license":revision_license,
                "license_status":"REVISION_CARD_DECLARATION","main_card_license":main_license,"main_card_commit":main_sha}
    if main_license!="cc-by-4.0" or not re.fullmatch(r"[a-f0-9]{40}",main_sha or ""):
        raise ValueError("No verifiable main-card license")
    return {"declared_license":"cc-by-4.0","revision_license":None,
            "license_status":"MAIN_CARD_ONLY_REVISION_SPECIFIC_RIGHTS_UNRESOLVED",
            "main_card_license":main_license,"main_card_commit":main_sha}

def capture():
    from huggingface_hub import HfApi,hf_hub_download
    import pyarrow.parquet as pq
    api=HfApi(endpoint="https://huggingface.co")
    info=api.dataset_info(REPO,revision=TAG,files_metadata=True,token=False)
    sha=info.sha
    revision_license=info.card_data.get("license") if info.card_data else None
    main=api.dataset_info(REPO,revision="main",token=False)
    main_license=main.card_data.get("license") if main.card_data else None
    evidence=license_evidence(revision_license,main_license,main.sha)
    license=evidence["declared_license"]
    siblings={f.rfilename:f for f in info.siblings}
    files={}
    for k,p in FILES.items():
        f=siblings[p]
        lfs=f.lfs
        files[k]={"path":p,"bytes":f.size,"lfs_sha256":getattr(lfs,"sha256",None)}
    validate(sha,license,files)
    with TemporaryDirectory() as tmp:
        path=Path(hf_hub_download(REPO,FILES["signal_documentation"],repo_type="dataset",
                   revision=sha,token=False,local_dir=tmp))
        if path.stat().st_size!=files["signal_documentation"]["bytes"] or path.stat().st_size>LIMIT:
            raise ValueError("Documentation size mismatch")
        raw=path.read_bytes();doc_hash=hashlib.sha256(raw).hexdigest()
        expected=files["signal_documentation"]["lfs_sha256"]
        if expected and expected!=doc_hash:raise ValueError("Documentation digest mismatch")
        parquet=pq.ParquetFile(path)
        doc={"sha256":doc_hash,"rows":parquet.metadata.num_rows,
             "row_groups":parquet.metadata.num_row_groups,
             "schema":[{"name":f.name,"type":str(f.type)} for f in parquet.schema_arrow]}
        if doc["rows"]<=0:raise ValueError("Empty signal documentation")
    return {"status":"SOURCE_METADATA_ONLY_OUTCOME_NOT_ADMITTED",
        "observed_utc":datetime.now(timezone.utc).isoformat(),"repository":REPO,
        "release":TAG,"immutable_commit":sha,**evidence,
        "files":files,"signal_documentation":doc,
        "security_panel_downloaded":False,"portfolio_returns_downloaded":False,
        "individual_outcomes_admitted":False,"new_forecasts":0,"modified_forecasts":0}

def self_test():
    sha="a"*40
    files={k:{"path":p,"bytes":1,"lfs_sha256":None} for k,p in FILES.items()}
    validate(sha,"cc-by-4.0",files)
    for args in [(None,"cc-by-4.0",files),(sha,"unknown",files),(sha,"cc-by-4.0",{}),
                 (sha,"cc-by-4.0",dict(files,signal_documentation=dict(files["signal_documentation"],bytes=LIMIT+1)))]:
        try:validate(*args)
        except ValueError:pass
        else:raise AssertionError("Invalid admission passed")
    assert license_evidence(None,"cc-by-4.0",sha)["license_status"]=="MAIN_CARD_ONLY_REVISION_SPECIFIC_RIGHTS_UNRESOLVED"
    try:license_evidence("other","cc-by-4.0",sha)
    except ValueError:pass
    else:raise AssertionError("Conflicting revision license admitted")
    print("Immutable revision, license provenance, inventory and download limit tests passed")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test()
    else:print(json.dumps(capture(),indent=2,allow_nan=False))
