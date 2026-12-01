#!/usr/bin/env python3
"""MAC-01A official vintage census and employment contraction benchmark."""
import hashlib,io,json,math,re,zipfile,sys
from pathlib import Path
from datetime import datetime,date,timezone
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,urlopen

HOST="www.philadelphiafed.org"
BASE="https://"+HOST+"/surveys-and-data/real-time-data-research/"
SOURCES={"employ":"employMvMd.xlsx","ruc":"rucQvMd.xlsx","routput":"routputMvQd.xlsx"}
MAX=30_000_000
MODELS=("global","recent","momentum","slowing","joint")

def month(y,m):
    if not 1<=m<=12: raise ValueError("Invalid calendar month")
    return 12*y+m-1
def name(t):
    y,m=divmod(t,12);return f"{y:04d}-{m+1:02d}"

class Links(HTMLParser):
    def __init__(self,base): super().__init__();self.base=base;self.links=set()
    def handle_starttag(self,tag,attrs):
        href=dict(attrs).get("href")
        if tag=="a" and href: self.links.add(urljoin(self.base,href))

def get(url):
    p=urlsplit(url)
    if p.scheme!="https" or p.netloc!=HOST: raise ValueError("Nonofficial host")
    with urlopen(Request(url,headers={"User-Agent":"IDEA-LAB-institutional-science-audit/1.0"}),timeout=90) as response:
        if response.url!=url: raise ValueError("Unexpected source redirect")
        raw=response.read(MAX+1)
    if not raw or len(raw)>MAX: raise ValueError("Invalid source size")
    return raw

def open_data_workbook(raw):
    # Lazy import: model/calendar tests remain standard-library-only.
    # Core document properties are irrelevant to cell values; the official file
    # contains date-only metadata rejected by openpyxl 3.1.5. Do not rewrite bytes.
    from openpyxl.reader.excel import ExcelReader
    class DataOnlyReader(ExcelReader):
        def read_properties(self):
            pass
    reader=DataOnlyReader(io.BytesIO(raw),read_only=True,data_only=True,keep_links=False)
    reader.read()
    return reader.wb

def capture(key):
    page=BASE+key;page_bytes=get(page);parser=Links(page);parser.feed(page_bytes.decode("utf-8"))
    links=[x for x in parser.links if urlsplit(x).netloc==HOST and urlsplit(x).scheme=="https" and
           urlsplit(x).path.lower()==("/-/media/frbp/assets/surveys-and-data/real-time-data/data-files/xlsx/"+SOURCES[key]).lower()]
    if len(links)!=1: raise ValueError("Missing or ambiguous official workbook link")
    url=links[0];raw=get(url)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        items=z.infolist()
        if sum(i.file_size for i in items)>200_000_000 or any(i.filename.startswith("/") or ".." in i.filename.split("/") for i in items):
            raise ValueError("Unsafe workbook ZIP")
    book=open_data_workbook(raw)
    meta={"url":url,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),
          "page_sha256":hashlib.sha256(page_bytes).hexdigest(),
          "sheets":[{"name":s.title,"rows":s.max_row,"columns":s.max_column} for s in book.worksheets],
          "observed_at_utc":datetime.now(timezone.utc).isoformat()}
    return book,meta

def vintage_header(x):
    if not isinstance(x,str): return None
    match=re.fullmatch(r"EMPLOY(\d{2}|\d{4})[ :_-]*M[ :_-]*(\d{1,2})",x.strip(),re.I)
    if not match: return None
    y=int(match[1]);m=int(match[2])
    if len(match[1])==2: y+=1900 if y>=64 else 2000
    if not 1964<=y<=2026: raise ValueError("Unregistered vintage year")
    return month(y,m)

def observation(x):
    if isinstance(x,(datetime,date)): return month(x.year,x.month)
    s=str(x).strip()
    match=re.fullmatch(r"(\d{4})(?:[ :/_-]*M?[ :/_-]*)(\d{1,2})",s,re.I)
    if not match: raise ValueError("Unrecognized observation date")
    return month(int(match[1]),int(match[2]))

def parse_employ(book,last=None):
    found=[]
    for ws in book.worksheets:
        for i,row in enumerate(ws.iter_rows(min_row=1,max_row=10,values_only=True),1):
            headers={j:vintage_header(x) for j,x in enumerate(row)}
            cols={j:t for j,t in headers.items() if t is not None}
            if len(cols)>=100: found.append((ws,i,cols))
    if len(found)!=1: raise ValueError("Missing or ambiguous monthly vintage header")
    ws,header,cols=found[0]
    if len(set(cols.values()))!=len(cols): raise ValueError("Duplicate vintage")
    first=month(1970,1)
    if last is None: last=month(2025,4)
    if not set(range(first,last+1))<=set(cols.values()): raise ValueError("Missing required vintage")
    selected={j:t for j,t in cols.items() if first<=t<=last}
    panel={v:{} for v in selected.values()}
    for row in ws.iter_rows(min_row=header+1,values_only=True):
        if not row or all(x is None for x in row): continue
        if row[0] is None: raise ValueError("Unlabelled nonempty observation row")
        t=observation(row[0])
        for j,v in selected.items():
            if t>v-1: continue
            x=row[j] if j<len(row) else None
            if x is None or x in ("","NA","N/A",".","#N/A"): continue
            if isinstance(x,bool) or not isinstance(x,(float,int)) or not math.isfinite(x) or x<=0:
                raise ValueError("Invalid employment level")
            if t in panel[v]: raise ValueError("Duplicate observation")
            panel[v][t]=float(x)
    return panel,{"header_row":header,"vintage_columns":len(cols),"first_vintage":name(min(cols.values())),
                  "last_vintage":name(max(cols.values())),"selected_columns":len(selected)}

def features(panel,v):
    x=panel[v];end=v-2
    g3=x[end]/x[end-3]-1;g12=x[end]/x[end-12]-1
    return int(g3<0),int(g3<g12/4)

def target(panel,v):
    x=panel[v+4]
    return int(x[v+2]<x[v-1])

def predict(train,key):
    if len(train)<120: raise ValueError("Insufficient resolved history")
    y=[z for _,z in train];recent=(sum(y[-120:])+1)/122
    groups=[[z for k,z in train if cond(k)] for cond in
            (lambda k:k[0]==key[0],lambda k:k[1]==key[1],lambda k:k==key)]
    return dict(zip(MODELS,[(sum(y)+1)/(len(y)+2),recent,
                            *[(sum(g)+24*recent)/(len(g)+24) for g in groups]]))

def summary(rows):
    n=len(rows)
    if not n: raise ValueError("Empty evaluation")
    models={}
    for m in MODELS:
        p=[x[m] for _,_,x in rows];y=[z for _,z,_ in rows]
        if not all(0<q<1 for q in p): raise ValueError("Invalid probability")
        models[m]={"brier":sum((a-b)**2 for a,b in zip(p,y))/n,
                   "log_loss":sum(-math.log(a) if b else -math.log1p(-a) for a,b in zip(p,y))/n,
                   "mean_probability":sum(p)/n}
    for model in models.values():
        for ref in ("global","recent"):
            model["brier_skill_vs_"+ref]=1-model["brier"]/models[ref]["brier"]
    return {"n":n,"positives":sum(z for _,z,_ in rows),"models":models}

def evaluate(panel):
    first=month(1970,1);last=month(2024,12)
    rows=[]
    for v in range(month(1990,1),last+1):
        train=[(features(panel,o),target(panel,o)) for o in range(first,v-4)]
        rows.append((v,target(panel,v),predict(train,features(panel,v))))
    report=summary(rows)
    report["periods"]={f"{a}-{b}":summary([row for row in rows if a<=row[0]//12<=b]) for a,b in [(1990,2004),(2005,2014),(2015,2024)]}
    report["disjoint_offsets"]={str(i):summary([row for row in rows if row[0]%3==i]) for i in range(3)}
    report["years"]={str(y):summary([row for row in rows if row[0]//12==y]) for y in range(1990,2025)}
    return report

def run():
    books={};sources={}
    for key in SOURCES:
        try:
            books[key],sources[key]=capture(key)
            sources[key]["status"]="ORIGINAL_WORKBOOK_BYTES_OBSERVED"
        except (ValueError,OSError,TypeError,zipfile.BadZipFile) as exc:
            sources[key]={"status":"BLOCKED","error_type":type(exc).__name__,"reason":str(exc)[:200]}
    print("MAC01_CENSUS_BEGIN",flush=True)
    print(json.dumps(sources,sort_keys=True,indent=2,allow_nan=False))
    print("MAC01_CENSUS_END",flush=True)
    try:
        if "employ" not in books: raise ValueError("Employment source blocked")
        panel,meta=parse_employ(books["employ"])
        report={"status":"RETROSPECTIVE_REALTIME_VINTAGE_RECONSTRUCTION_NOT_PROSPECTIVE",
                "source_sha256":sources["employ"]["sha256"],"structure":meta,
                "endpoint":"PAYROLL_NET_CONTRACTION_OVER_NEXT_THREE_CALENDAR_MONTHS",
                "feature_cutoff_months":2,"resolution_vintage_lag_months":4,
                "results":evaluate(panel),"new_forecasts":0,"modified_forecasts":0}
    finally:
        for b in books.values(): b.close()
    if "--check" in sys.argv:
        frozen=json.loads((Path(__file__).resolve().parents[1]/"data/mac01-realtime-employment.json").read_text())
        if report!=frozen: raise ValueError("Frozen MAC-01A report or source changed")
    print("MAC01_EMPLOY_BEGIN",flush=True)
    print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
    print("MAC01_EMPLOY_END",flush=True)

if __name__=="__main__": run()
