#!/usr/bin/env python3
"""FIN-FACTOR-02 issue 200: source-only census, no performance statistics."""
import argparse,csv,hashlib,io,json,re,zipfile
from decimal import Decimal
from datetime import datetime,timezone
from html.parser import HTMLParser
from urllib.parse import urljoin
import census_fin_factor01 as source
import experiment_fin01_monthly_downside as market

MOM_URL="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp_202412/F-F_Momentum_Factor_CSV.zip"
FF3_PIN="fc9e41cc3b66c62fa8f565a01fb4c8c0d7962c777303c46b8ab7102190b98ea2"
FIRST=1990*12+4
LAST=2024*12+11

class Links(HTMLParser):
    def __init__(self):super().__init__();self.urls=set()
    def handle_starttag(self,tag,attrs):
        href=dict(attrs).get("href")
        if tag=="a" and href:
            u=urljoin(source.PAGE,href)
            if u.lower()==MOM_URL.lower():self.urls.add(u)

def locate(page):
    p=Links();p.feed(page.decode("utf-8"))
    if len(p.urls)!=1:raise ValueError("Missing or ambiguous official Mom link")
    return next(iter(p.urls))

def parse_mom(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files=[x for x in z.infolist() if x.filename.lower().endswith(".csv")]
        if len(files)!=1 or files[0].file_size>10_000_000:raise ValueError("Unexpected Mom ZIP")
        member=files[0].filename;text=z.read(files[0]).decode("utf-8-sig")
    out={};header=False;prior=-1
    for row in csv.reader(io.StringIO(text)):
        c=[x.strip() for x in row]
        if not header:
            if [x.lower() for x in c]==["","mom"]:header=True
            continue
        if not c or not re.fullmatch(r"[0-9]{6}",c[0]):
            if out:break
            continue
        t=source.month(c[0])
        if len(c)!=2 or t<=prior or t>LAST:raise ValueError("Invalid Mom calendar")
        v=Decimal(c[1])/100
        if not v.is_finite() or v in (Decimal("-.9999"),Decimal("-9.99")) or v<=-1:
            raise ValueError("Invalid Mom return")
        out[t]=float(v);prior=t
    if not out or set(out)!=set(range(min(out),LAST+1)) or min(out)>FIRST:raise ValueError("Incomplete Mom coverage")
    return out,member

def capture():
    page=source.get(source.PAGE);url=locate(page);raw=source.get(url)
    mom,member=parse_mom(raw)
    ff=market.retrieve();h=hashlib.sha256(ff).hexdigest()
    if h!=FF3_PIN:raise ValueError("FF3 frozen digest mismatch")
    mv,fmember=market.parse(ff)
    factors={}
    with zipfile.ZipFile(io.BytesIO(ff)) as z:
        for row in csv.reader(io.StringIO(z.read(fmember).decode("utf-8-sig"))):
            if len(row)!=5 or not re.fullmatch(r"[0-9]{6}",row[0].strip()):continue
            t=source.month(row[0].strip());v=[Decimal(x.strip())/100 for x in row[1:]]
            if t in factors or t not in mv or any(not x.is_finite() or x in (Decimal("-.9999"),Decimal("-9.99")) for x in v) or float(v[0]+v[3])!=mv[t]:
                raise ValueError("Invalid FF3 row")
            factors[t]=tuple(float(x) for x in v[:3])
    if set(factors)!=set(mv) or not set(range(FIRST,LAST+1))<=set(factors)&set(mom):
        raise ValueError("Incomplete factor alignment")
    aligned={t:(*factors[t],mom[t]) for t in range(FIRST,LAST+1)}
    meta={"mom":{"url":url,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"csv_member":member,"months":len(mom)},
          "ff3":{"sha256":h,"bytes":len(ff),"csv_member":fmember},
          "page_url":source.PAGE,"page_sha256":hashlib.sha256(page).hexdigest(),"aligned_months":len(aligned)}
    return aligned,meta

def self_test():
    assert locate(f'<a href="{MOM_URL}">CSV</a>'.encode())==MOM_URL
    text=",Mom\n"+"\n".join(f"{t//12:04d}{t%12+1:02d},1.0" for t in range(FIRST,LAST+1))
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:z.writestr("test.csv",text)
    assert len(parse_mom(b.getvalue())[0])==416
    print("Mom source identity, header and exact monthly coverage tests passed")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test()
    else:
        _,meta=capture()
        print(json.dumps({"status":"FACTOR02_SOURCE_CENSUS_ONLY","observed_utc":datetime.now(timezone.utc).isoformat(),
           "sources":meta,"outcome_statistics_computed":False,"new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))
