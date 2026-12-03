#!/usr/bin/env python3
"""FIN-SECTOR-01 source admission; no return statistics or individual values exported."""
import argparse,csv,hashlib,io,json,re,zipfile
from datetime import datetime,timezone
from decimal import Decimal
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,urlopen

PAGE="https://mba.tuck.dartmouth.edu/pages/faculty/Ken.french/data_library_202412_archive.html"
NAMES=("NoDur","Durbl","Manuf","Enrgy","Chems","BusEq","Telcm","Utils","Shops","Hlth","Money","Other")
FIRST,LAST=1979*12,2024*12+11
MAX=10_000_000

class Links(HTMLParser):
    def __init__(self):super().__init__();self.urls=set()
    def handle_starttag(self,tag,attrs):
        href=dict(attrs).get("href")
        if tag=="a" and href:
            url=urljoin(PAGE,href)
            p=urlsplit(url)
            if p.scheme=="https" and p.netloc=="mba.tuck.dartmouth.edu" and p.path.lower().endswith("/ftp_202412/12_industry_portfolios_csv.zip"):
                self.urls.add(url)

def get(url):
    p=urlsplit(url)
    if p.scheme!="https" or p.netloc!="mba.tuck.dartmouth.edu":raise ValueError("Nonofficial host")
    with urlopen(Request(url,headers={"User-Agent":"IDEA-LAB-institutional-source-census/1.0"}),timeout=60) as f:
        if f.url!=url:raise ValueError("Unexpected redirect")
        raw=f.read(MAX+1)
    if not raw or len(raw)>MAX:raise ValueError("Invalid source size")
    return raw

def locate(raw):
    parser=Links();parser.feed(raw.decode("utf-8",errors="strict"))
    if len(parser.urls)!=1:raise ValueError("Missing or ambiguous official archive link")
    return next(iter(parser.urls))

def month(s):
    y,m=int(s[:4]),int(s[4:])
    if not 1<=m<=12:raise ValueError("Invalid month")
    return y*12+m-1

def parse(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        items=z.infolist()
        if sum(x.file_size for x in items)>40_000_000 or any(x.filename.startswith("/") or ".." in x.filename.split("/") for x in items):
            raise ValueError("Unsafe ZIP")
        files=[x for x in items if x.filename.lower().endswith(".csv")]
        if len(files)!=1:raise ValueError("Expected one CSV")
        member=files[0].filename
        text=z.read(files[0]).decode("utf-8-sig")
    out={};seen=set();section=False;header=False;prior=-1
    for row in csv.reader(io.StringIO(text)):
        cells=[x.strip() for x in row]
        if not section:
            if cells and re.fullmatch(r"Average Value Weighted Returns\s*--\s*Monthly",cells[0],re.I):
                section=True
            continue
        if not header:
            if not any(cells):continue
            if tuple(cells)!=("",*NAMES):raise ValueError("Unexpected sector header")
            header=True;continue
        if not cells or not re.fullmatch(r"[0-9]{6}",cells[0]):
            if seen:break
            continue
        if len(cells)!=13:raise ValueError("Wrong number of sector returns")
        t=month(cells[0])
        if t<=prior:raise ValueError("Duplicate or unordered month")
        prior=t;seen.add(t)
        if t<FIRST:continue
        if t>LAST:raise ValueError("Unexpected archive extension")
        v=[Decimal(x)/100 for x in cells[1:]]
        if any(not x.is_finite() or x in (Decimal("-.9999"),Decimal("-9.99")) or x<=-1 for x in v):
            raise ValueError("Missing or invalid sector return")
        out[t]=tuple(float(x) for x in v)
    if not header or set(out)!=set(range(FIRST,LAST+1)) or min(seen)!=1926*12+6:
        raise ValueError("Incomplete monthly value-weighted section")
    return out,{"csv_member":member,"sector_names":list(NAMES),"archive_months":len(seen),"admitted_months":len(out),"first_admitted":"1979-01","last_admitted":"2024-12"}

def capture():
    page=get(PAGE);url=locate(page);raw=get(url)
    data,meta=parse(raw)
    return data,{"url":url,"page_url":PAGE,"page_sha256":hashlib.sha256(page).hexdigest(),
        "sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),**meta}

def self_test():
    assert month("202412")==LAST
    u="ftp_202412/12_Industry_Portfolios_CSV.zip"
    assert locate(f'<a href="{u}">CSV</a>'.encode()).endswith(u)
    text="Average Value Weighted Returns -- Monthly\n,"+",".join(NAMES)+"\n"
    text+="192607,"+",".join(["0"]*12)+"\n"
    for t in range(FIRST,LAST+1):
        text+=f"{t//12:04d}{t%12+1:02d},"+",".join(["1"]*12)+"\n"
    def zipped(s):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr("test.csv",s)
        return b.getvalue()
    assert len(parse(zipped(text))[0])==552
    try:parse(zipped(text.replace("197901,1","197901,-99.99")))
    except ValueError:pass
    else:raise AssertionError("Missing value admitted")
    print("Source link, monthly section, coverage and missing-value tests passed")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    _,meta=capture()
    print(json.dumps({"status":"SECTOR_SOURCE_CENSUS_ONLY","observed_utc":datetime.now(timezone.utc).isoformat(),
        "source":meta,"new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__=="__main__":main()
