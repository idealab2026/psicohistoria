#!/usr/bin/env python3
"""FIN-FACTOR-01 source-only census, no portfolio performance inspection."""
import argparse,csv,hashlib,io,json,re,zipfile
from datetime import datetime,timezone
from decimal import Decimal
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,urlopen

PAGE="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library_202412_archive.html"
URL="https://mba.tuck.dartmouth.edu/pages/faculty/Ken.french/ftp_202412/25_Portfolios_ME_Prior_12_2_CSV.zip"
FIRST,LAST=1979*12,2024*12+11
MAX=10_000_000

class Links(HTMLParser):
    def __init__(self):super().__init__();self.urls=set()
    def handle_starttag(self,tag,attrs):
        href=dict(attrs).get("href")
        if tag=="a" and href:
            u=urljoin(PAGE,href)
            if u.lower()==URL.lower():self.urls.add(u)

def get(url):
    p=urlsplit(url)
    if p.scheme!="https" or p.netloc!="mba.tuck.dartmouth.edu":raise ValueError("Nonofficial host")
    with urlopen(Request(url,headers={"User-Agent":"IDEA-LAB-institutional-source-census/1.0"}),timeout=60) as f:
        if f.url!=url:raise ValueError("Unexpected redirect")
        raw=f.read(MAX+1)
    if not raw or len(raw)>MAX:raise ValueError("Invalid source size")
    return raw

def locate(raw):
    p=Links();p.feed(raw.decode("utf-8"))
    if len(p.urls)!=1:raise ValueError("Missing or ambiguous official archive link")
    return next(iter(p.urls))

def month(s):
    y,m=int(s[:4]),int(s[4:])
    if not 1<=m<=12:raise ValueError("Invalid month")
    return y*12+m-1

def identity(s):
    # Explicit labels; first/last size and momentum quintiles may be named rather than numbered.
    c=" ".join(s.upper().split())
    m=re.fullmatch(r"(SMALL|BIG|ME[ ]*[1-5])\s+(LOPRIOR|HIPRIOR|PRIOR[ ]*[1-5])",c)
    if not m:raise ValueError("Unknown portfolio identity: "+c)
    a,b=m.groups()
    return (1 if a=="SMALL" else 5 if a=="BIG" else int(a[-1]),
            1 if b=="LOPRIOR" else 5 if b=="HIPRIOR" else int(b[-1]))

def parse(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=z.infolist()
        if sum(x.file_size for x in members)>40_000_000 or any(x.filename.startswith("/") or ".." in x.filename.split("/") for x in members):
            raise ValueError("Unsafe ZIP")
        files=[x for x in members if x.filename.lower().endswith(".csv")]
        if len(files)!=1:raise ValueError("Expected one CSV")
        member=files[0].filename;text=z.read(files[0]).decode("utf-8-sig")
    out={};seen=set();section=False;ids=None;labels=None;prior=-1
    expected=[(i,j) for i in range(1,6) for j in range(1,6)]
    for row in csv.reader(io.StringIO(text)):
        c=[x.strip() for x in row]
        if not section:
            if c and re.fullmatch(r"Average Value Weighted Returns\s*--\s*Monthly",c[0],re.I):section=True
            continue
        if ids is None:
            if not any(c):continue
            if len(c)!=26 or c[0]!="":raise ValueError("Invalid header")
            labels=c[1:];ids=[identity(x) for x in labels]
            if sorted(ids)!=expected:raise ValueError("Incomplete portfolio grid")
            order=[ids.index(x) for x in expected]
            continue
        if not c or not re.fullmatch(r"[0-9]{6}",c[0]):
            if seen:break
            continue
        t=month(c[0])
        if t<=prior or len(c)!=26:raise ValueError("Invalid row or calendar")
        prior=t;seen.add(t)
        if t<FIRST:continue
        if t>LAST:raise ValueError("Archive exceeds expected cutoff")
        v=[Decimal(x)/100 for x in c[1:]]
        if any(not x.is_finite() or x in (Decimal("-.9999"),Decimal("-9.99")) or x<=-1 for x in v):
            raise ValueError("Invalid return")
        out[t]=tuple(float(v[i]) for i in order)
    if ids is None or set(out)!=set(range(FIRST,LAST+1)) or not seen or set(seen)!=set(range(min(seen),LAST+1)):
        raise ValueError("Incomplete coverage")
    return out,{"csv_member":member,"original_header":labels,"canonical_grid":[list(x) for x in expected],
                "archive_months":len(seen),"admitted_months":len(out),"first_admitted":"1979-01","last_admitted":"2024-12"}

def capture():
    page=get(PAGE);url=locate(page);raw=get(url)
    values,meta=parse(raw)
    return values,{"url":url,"page_url":PAGE,"page_sha256":hashlib.sha256(page).hexdigest(),
                   "sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),**meta}

def self_test():
    assert identity("SMALL LoPRIOR")== (1,1)
    assert identity("ME3 PRIOR4")== (3,4)
    assert identity("BIG HiPRIOR")== (5,5)
    assert locate(f'<a href="{URL}">CSV</a>'.encode())==URL
    labels=[f"ME{i} PRIOR{j}" for i in range(1,6) for j in range(1,6)]
    text="Average Value Weighted Returns -- Monthly\n,"+",".join(labels)+"\n"
    for t in range(FIRST,LAST+1):text+=f"{t//12:04d}{t%12+1:02d},"+",".join(["1"]*25)+"\n"
    def zipped(s):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr("test.csv",s)
        return b.getvalue()
    assert len(parse(zipped(text))[0])==552
    try:parse(zipped(text.replace("197901,1","197901,-99.99")))
    except ValueError:pass
    else:raise AssertionError("Missing return admitted")
    print("Official source link, exact grid, calendar and missing-return tests passed")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test()
    else:
        _,meta=capture()
        print(json.dumps({"status":"FACTOR_SOURCE_CENSUS_ONLY","observed_utc":datetime.now(timezone.utc).isoformat(),
            "source":meta,"outcome_statistics_computed":False,"new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))
