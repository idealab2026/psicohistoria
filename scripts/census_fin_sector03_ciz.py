#!/usr/bin/env python3
"""FIN-SECTOR-03 source-only admission; no extension outcomes exported."""
import argparse,csv,hashlib,io,json,math,re,statistics,zipfile
from datetime import datetime,timezone
from decimal import Decimal
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
import census_fin_sector01 as old
import experiment_fin_sector01_momentum as model

PAGE="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html"
FILES={"sector":"12_industry_portfolios_csv.zip","market":"f-f_research_data_factors_csv.zip"}
END=2026*12+8

class Links(HTMLParser):
    def __init__(self):super().__init__();self.urls={k:set() for k in FILES};self.parts=[]
    def handle_data(self,data):self.parts.append(data)
    def handle_starttag(self,tag,attrs):
        href=dict(attrs).get("href")
        if tag!="a" or not href:return
        u=urljoin(PAGE,href);p=urlsplit(u)
        if p.scheme!="https" or p.netloc!="mba.tuck.dartmouth.edu":return
        for k,name in FILES.items():
            if p.path.lower().endswith("/ftp/"+name):self.urls[k].add(u)

def locate(page,require_provenance=True):
    p=Links();p.feed(page.decode("utf-8"))
    words=" ".join(" ".join(p.parts).lower().split())
    if require_provenance and not re.search(r"beginning with the january 2025 data release,? we use the new stock and indexes flat file format 2\.0\s*\(ciz\) files to generate us research returns",words):
        raise ValueError("Missing official live-page CIZ provenance statement")
    if any(len(v)!=1 for v in p.urls.values()):raise ValueError("Missing or ambiguous live source links")
    return {k:next(iter(v)) for k,v in p.urls.items()}

def csv_text(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        items=z.infolist()
        if sum(x.file_size for x in items)>40_000_000 or any(x.filename.startswith("/") or ".." in x.filename.split("/") for x in items):
            raise ValueError("Unsafe ZIP")
        files=[x for x in items if x.filename.lower().endswith(".csv")]
        if len(files)!=1:raise ValueError("Expected one CSV")
        return z.read(files[0]).decode("utf-8-sig"),files[0].filename

def parse(raw,kind):
    text,member=csv_text(raw)
    csv_ciz_marker="CIZ" in text[:2000].upper()
    expected=("",*old.NAMES) if kind=="sector" else ("","Mkt-RF","SMB","HML","RF")
    started=False;section=kind=="market";rows={};seen=set();prior=-1
    for row in csv.reader(io.StringIO(text)):
        c=tuple(x.strip() for x in row)
        if not section:
            if c and re.fullmatch(r"Average Value Weighted Returns\s*--\s*Monthly",c[0],re.I):section=True
            continue
        if not started:
            if c==expected:started=True
            continue
        if not c or not re.fullmatch(r"[0-9]{6}",c[0]):
            if seen:break
            continue
        t=old.month(c[0])
        if t<=prior or len(c)!=len(expected):raise ValueError("Invalid source calendar or fields")
        prior=t;seen.add(t)
        if t<old.FIRST or t>END:continue
        v=[Decimal(x)/100 for x in c[1:]]
        if any(not x.is_finite() or x in (Decimal("-.9999"),Decimal("-9.99")) or x<=-1 for x in v):
            raise ValueError("Invalid source value")
        rows[t]=tuple(float(x) for x in v) if kind=="sector" else (float(v[0]+v[3]),float(v[3]))
    if set(rows)!=set(range(old.FIRST,END+1)) or min(seen)!=1926*12+6:
        raise ValueError("Incomplete fixed source coverage")
    return rows,{"csv_member":member,"csv_preamble_mentions_ciz":csv_ciz_marker,"last_available_month":f"{prior//12:04d}-{prior%12+1:02d}",
                 "admitted_months":len(rows),"first_admitted":"1979-01","last_admitted":"2026-09"}

def capture():
    page=old.get(PAGE);urls=locate(page);data={};meta={}
    for k,u in urls.items():
        raw=old.get(u);data[k],info=parse(raw,k)
        meta[k]={"url":u,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),**info}
    return data,{"official_live_page_ciz_statement_verified":True,"page_url":PAGE,"page_sha256":hashlib.sha256(page).hexdigest(),**meta}

def bridge(a,b):
    months=range(model.FIRST,model.LAST+1)
    delta=[abs(x-y) for t in months for x,y in zip(a[t],b[t])]
    changed=0;distance=[]
    for t in months:
        wa=model.select(model.scores(a,t,12));wb=model.select(model.scores(b,t,12))
        d=math.fsum(abs(x-y) for x,y in zip(wa,wb))
        distance.append(d);changed+=d>1e-12
    return {"overlap_months":len(months),"cells":len(delta),"mean_abs_return_difference":statistics.mean(delta),
            "max_abs_return_difference":max(delta),"months_with_different_top3_weights":changed,
            "mean_l1_weight_difference":statistics.mean(distance)}

def self_test():
    from unittest.mock import patch
    b={t:(.01,)*12 for t in range(old.FIRST,old.LAST+1)}
    assert bridge(b,b)["months_with_different_top3_weights"]==0
    links=b'<a href="ftp/12_Industry_Portfolios_CSV.zip">A</a><a href="ftp/F-F_Research_Data_Factors_CSV.zip">B</a>'
    statement=b'Beginning with the January 2025 data release, we use the new Stock and Indexes Flat File Format 2.0 (CIZ) files to generate US research returns.'
    assert locate(statement+links)["sector"].endswith("12_Industry_Portfolios_CSV.zip")
    try:locate(links)
    except ValueError:pass
    else:raise AssertionError("Missing provenance accepted")
    print("Source link and identical-bridge tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    values,meta=capture();fiz,fiz_meta=old.capture()
    if fiz_meta["sha256"]!=model.PIN:raise ValueError("Frozen FIZ digest mismatch")
    print(json.dumps({"status":"CIZ_SOURCE_CENSUS_ONLY","observed_utc":datetime.now(timezone.utc).isoformat(),
        "sources":meta,"fiz_sha256":model.PIN,"overlap_diagnostic":bridge(fiz,values["sector"]),
        "extension_outcome_statistics_computed":False,"new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
