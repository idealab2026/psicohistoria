#!/usr/bin/env python3
"""FIN-MAC-02 preregistered matched retrospective benchmark (issue 184).
Consumes full source census; never issues forecasts. Market archive is revised.
"""
import argparse
import hashlib
import json
import math
import random
from datetime import date
from pathlib import Path
from experiment_fin01_monthly_downside import retrieve, parse, label, month_index, month_name
from experiment_fin01_publication_lag import features, lag_predict

ROOT = Path(__file__).resolve().parents[1]
FIRST, LAST = month_index("200507"), month_index("202412")
MODELS = ("global", "recent", "price", "inversion", "combined", "original_price_joint")
SERIES = {"direct": ("T10Y3M",), "rebuilt": ("DGS10", "DGS3MO")}

def index(s):
    d = date.fromisoformat(s)
    if d.day != 1:
        raise ValueError("Expected first day of month")
    return d.year*12+d.month-1

def admit(census, variant):
    if census["status"] != "SOURCE_CENSUS_ONLY" or census["full"] is not True:
        raise ValueError("Requires full census")
    if census["new_forecasts"] or census["modified_forecasts"]:
        raise ValueError("Unexpected forecasts")
    rows = census["months"]
    if [index(r["target"]) for r in rows] != list(range(FIRST, LAST+1)):
        raise ValueError("Incomplete, unordered or duplicate census")
    keys = {}
    for r in rows:
        t = index(r["target"])
        cutoff = date.fromisoformat(r["cutoff"])
        if cutoff >= date.fromisoformat(r["target"]) or index(r["feature_month"]) != t-3:
            raise ValueError("Invalid temporal boundary")
        if (cutoff.year*12+cutoff.month-1) != t-1:
            raise ValueError("Wrong cutoff month")
        from calendar import monthrange
        if cutoff.day != monthrange(cutoff.year, cutoff.month)[1]:
            raise ValueError("Wrong cutoff day")
        mean, inv = r[variant+"_mean"], r[variant+"_inversion"]
        if mean is None:
            if inv is not None:
                raise ValueError("Inconsistent missing feature")
            continue
        n = r["direct_n" if variant=="direct" else "paired_n"]
        if n < 15 or not math.isfinite(mean) or type(inv) is not bool or inv != (mean <= 0):
            raise ValueError("Invalid inversion feature")
        for s in SERIES[variant]:
            e = r["series"][s]
            vintage = date.fromisoformat(e["vintage"])
            if e["status"] != "OK" or vintage > cutoff or e["nonmissing"] < n:
                raise ValueError("Ineligible vintage")
            if len(e["sha256"]) != 64 or any(c not in "0123456789abcdef" for c in e["sha256"]):
                raise ValueError("Missing source hash")
        keys[t] = int(inv)
    if len(keys) != census[variant+"_eligible"]:
        raise ValueError("Eligibility total mismatch")
    return keys

def matched(values, keys, t):
    hist = [j for j in sorted(keys) if j <= t-3]
    if t not in keys or len(hist) < 120:
        raise ValueError("Insufficient eligible history")
    y = [label(values[j]) for j in hist]
    recent = (sum(y[-120:])+1)/122
    pk = features(values, t, 3)[1]
    ik = keys[t]
    groups = [[], [], []]
    for j, target in zip(hist, y):
        p = features(values, j, 3)[1] == pk
        i = keys[j] == ik
        for match, g in zip((p,i,p and i),groups):
            if match:
                g.append(target)
    return dict(zip(MODELS, [(sum(y)+1)/(len(y)+2), recent,
        *[(sum(g)+24*recent)/(len(g)+24) for g in groups],
        lag_predict(values,t,3)["joint_regime"]]))

def summarize(rows):
    if not rows:
        return None
    out = {}
    for m in MODELS:
        out[m] = {"brier":sum((p[m]-y)**2 for _,y,p in rows)/len(rows),
                  "log_loss":sum(-math.log(p[m]) if y else -math.log1p(-p[m])
                                 for _,y,p in rows)/len(rows)}
    for m in MODELS:
        for ref in ("price","original_price_joint","global","recent"):
            den = out[ref]["brier"]
            out[m]["brier_skill_vs_"+ref] = 1-out[m]["brier"]/den if den else None
    return {"n":len(rows),"positives":sum(y for _,y,_ in rows),"models":out}

def bootstrap(rows, years, reps=20000):
    # Circular moving blocks of calendar years, paired losses, preserve within-year dates.
    by_year = {}
    for t,y,p in rows:
        by_year.setdefault(t//12, []).append(((p["combined"]-y)**2,
            (p["price"]-y)**2,(p["original_price_joint"]-y)**2))
    seq = list(range(min(by_year),max(by_year)+1))
    if len(seq) < max(5,years*2):
        return {"status":"INSUFFICIENT_YEAR_BLOCKS","calendar_years":len(seq)}
    blocks = [tuple(sum(v[i] for v in by_year.get(yr,[])) for i in range(3)) for yr in seq]
    rng = random.Random(20261201+years)
    samples = [[],[]]
    for _ in range(reps):
        draw = []
        while len(draw)<len(seq):
            start = rng.randrange(len(seq))
            draw.extend(blocks[(start+i)%len(seq)] for i in range(years))
        a,b,c = (sum(v[i] for v in draw[:len(seq)]) for i in range(3))
        if b and c:
            samples[0].append(1-a/b)
            samples[1].append(1-a/c)
    def interval(x):
        if not x:
            return None
        x.sort()
        return [x[int(.025*(len(x)-1))],x[int(.975*(len(x)-1))]]
    return {"status":"EXPLORATORY_PAIRED_BLOCK_BOOTSTRAP","calendar_years":len(seq),
            "replicates":len(samples[0]),"block_years":years,
            "vs_price":interval(samples[0]),"vs_original_price_joint":interval(samples[1])}

def evaluate(values, keys):
    rows = []
    for t in sorted(keys):
        if sum(j <= t-3 for j in keys) < 120:
            continue
        rows.append((t,label(values[t]),matched(values,keys,t)))
    if not rows:
        return {"status":"BLOCKED_INSUFFICIENT_TRAINING","eligible":len(keys)}
    result = summarize(rows)
    result["first_target"],result["last_target"] = month_name(rows[0][0]),month_name(rows[-1][0])
    result["eligible"] = len(keys)
    result["evaluation_months"] = [month_name(t) for t,_,_ in rows]
    result["periods"] = {f"{a}-{b}":summarize([row for row in rows if a<=row[0]//12<=b])
                         for a,b in [(2005,2014),(2015,2019),(2020,2024)]}
    result["uncertainty"] = {str(k):bootstrap(rows,k) for k in (1,3)}
    result["status"] = "EXPLORATORY_MATCHED_REVISED_MARKET_SOURCE"
    return result

def self_test():
    t = month_index("202412")
    vals = {j:(-.08 if j%11==0 else .015) for j in range(t-300,t+1)}
    keys = {j:j%2 for j in range(t-150,t+1)}
    p = matched(vals,keys,t)
    assert all(0<a<1 for a in p.values())
    mutated = dict(vals)
    for j in (t-2,t-1,t):
        mutated[j] = -.99
    assert matched(mutated,keys,t) == p
    k = dict(keys)
    k[t-1] = 1-k[t-1]
    k[t-2] = 1-k[t-2]
    assert matched(vals,k,t) == p
    try:
        matched(vals,{j:keys[j] for j in sorted(keys)[-120:]},t)
    except ValueError:
        pass
    else:
        raise AssertionError("Training floor bypass")
    print("Synthetic cutoff and eligibility checks passed")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("census",nargs="?")
    p.add_argument("--self-test",action="store_true")
    args = p.parse_args()
    if args.self_test:
        self_test()
        return
    if not args.census:
        p.error("Full census required")
    census_raw = Path(args.census).read_bytes()
    census = json.loads(census_raw)
    keys = {v:admit(census,v) for v in SERIES}
    market = retrieve()
    expected = json.loads((ROOT/"data/fin01-monthly-downside.json").read_text())["source"]["sha256"]
    if hashlib.sha256(market).hexdigest() != expected:
        raise ValueError("Frozen market archive changed")
    values,_ = parse(market)
    print(json.dumps({"status":"EXPLORATORY_NO_FORECAST_ISSUANCE",
        "source_census_sha256":hashlib.sha256(census_raw).hexdigest(),
        "market_sha256":expected,"variants":{v:evaluate(values,k) for v,k in keys.items()},
        "new_forecasts":0,"modified_forecasts":0},indent=2,allow_nan=False))

if __name__ == "__main__":
    main()
