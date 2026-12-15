# -*- coding: utf-8 -*-
"""E44 statistics (standard library). Definitions of E27 analyze.py: nearest-rank p50 / p99, growth = ratio of the
p50 at the largest and smallest axis value, and least-squares slope of log10 p50 on log10 axis value (value 0 left out).

  python -B analyze.py --out main                     statistics of one run
  python -B analyze.py --compare main repro           reproduction with the tolerances of 01_B07 3-10"""
import argparse
import csv
import gzip
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from bench import checks  # noqa: E402

STATS = ["min_ns", "p50_ns", "mean_ns", "p99_ns", "max_ns"]
COLS = ["part", "op", "mode", "lambda", "rev0", "object", "n_bytes", "z_items", "n_per_batch", "n"] + STATS + \
    ["loop_overhead_p50_ns", "kt3_ok", "status"]


def wcsv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def rcsv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def growth(rows, key, axis):
    g = {}
    for x in rows:
        g.setdefault(tuple(x[k] for k in key), []).append(x)
    out = []
    for k, xs in g.items():
        xs.sort(key=lambda x: int(x[axis]))
        pts = [(math.log10(int(x[axis])), math.log10(x["p50_ns"])) for x in xs if int(x[axis]) > 0]
        slope = ""
        if len(pts) >= 2:
            mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / sum((p[0] - mx) ** 2 for p in pts)
        out.append(dict(zip(key, k), axis=axis, points=len(pts), ratio_p50=xs[-1]["p50_ns"] / xs[0]["p50_ns"],
                        slope_loglog=slope))
    return out


def us(x, col):
    return x[col] / 1000 if x else ""


def encodings(raw, cfg):
    """(encoding, [(role, object, signed at epoch K, signings per epoch on average)])."""
    lk = "B%d" % cfg["O"]["K"]
    enc = [("chain", [("cert", "EC", 1, 1)]), ("e", [("list", lk, 1, 1)])]
    for f in raw["fmap"]:
        enc.append(("f_" + f["config"], [("delta", f["delta"], 1, 1), ("base_of_delta", f["base_of_delta"], 0, 0),
                   ("latest_base", f["latest_base"], f["K_is_base_epoch"], 1 / f["M"] if f["M"] else 0)]))
    return enc + [("g", [("timestamp", "TS_g", 1, 1), ("snapshot", "SNAP_g", 1, 1), ("list", "LIST_g", 1, 1)])]


def analyze(out):
    with open(os.path.join(out, "raw.json"), encoding="utf-8") as fh:
        raw = json.load(fh)
    with open(os.path.join(HERE, "config.yaml"), encoding="utf-8") as fh:
        cfg = json.load(fh)
    blen = {(o["lambda"], str(o["rev0"]), o["object"]): o["body_bytes"] for o in raw.get("object_bytes", [])}
    chk, res, ctl = list(raw["checks"]), [], []
    kc1 = kt6 = True
    for it in raw["items"]:
        p = it["item"].split("|")
        with gzip.open(os.path.join(out, "samples", it["item"].replace("|", "_") + ".csv.gz"), "rt") as fh:
            rows = list(csv.DictReader(fh))
        t = [int(x["ns"]) for x in rows if x["kind"] == "op"]
        n_per = it["n_per_batch"]
        if it["mode"] == "batch":
            v = sorted(x / n_per for x in t)
            ok3, info = checks.kt3_batch(t, raw["r_ns"])
            loop = checks.nearest_rank(sorted(int(x["ns"]) / n_per for x in rows if x["kind"] == "empty"), 0.5)
        else:
            v = sorted(t)
            ok3, info = checks.kt3_single(t, raw["r_ns"], raw["read_p50_ns"])
            loop = ""
        c1 = it["kc1_pre"] and it["kc1_post"]
        kc1, kt6 = kc1 and c1, kt6 and it["gc_ok"]
        chk += [{"id": "K-C1", "when": it["item"], "value": "before and after", "pass": c1},
                {"id": "K-T6", "when": it["item"], "value": "gc off in the block", "pass": it["gc_ok"]}]
        s = dict(zip(STATS, (v[0], checks.nearest_rank(v, 0.5), sum(v) / len(v), checks.nearest_rank(v, 0.99), v[-1])))
        if p[0] == "K":
            ctl.append(s["p50_ns"])
            continue
        chk.append({"id": "K-T3", "when": it["item"], "value": json.dumps(info), "pass": ok3})
        o = p[0] == "O"
        res.append(dict(s, part=p[0], op=p[1], mode=it["mode"], **{
            "lambda": p[2] if o else "", "rev0": p[3] if o else "", "object": p[4] if o else "",
            "n_bytes": blen[(p[2], p[3], p[4])] if o else int(p[2]), "z_items": it["z_items"], "n_per_batch": n_per,
            "n": len(v), "loop_overhead_p50_ns": loop, "kt3_ok": int(ok3),
            "status": "check_fail" if not (c1 and it["gc_ok"]) else "ok" if ok3 else "resolution_fail"}))
    ok4, ratio = checks.kt4(ctl) if len(ctl) == 3 else (False, None)
    chk.append({"id": "K-T4", "when": "K1,K2,K3", "value": "ratio=%s" % ratio, "pass": ok4})
    ops = [(part, op) for part in ("Z", "O") for op in cfg[part]["ops"]]
    res.sort(key=lambda x: (ops.index((x["part"], x["op"])), int(x["lambda"] or 0), int(x["rev0"] or 0),
                            0 if x["part"] == "O" else x["n_bytes"], x["object"]))
    wcsv(os.path.join(out, "results.csv"), COLS, res)
    wcsv(os.path.join(out, "checks.csv"), ["id", "when", "value", "pass"], [dict(c, **{"pass": int(c["pass"])}) for c in chk])
    use = [x for x in res if x["status"] == "ok"]
    wcsv(os.path.join(out, "fig_size.csv"), ["op", "n_bytes", "p50_us", "p99_us"],
         [{"op": x["op"], "n_bytes": x["n_bytes"], "p50_us": us(x, "p50_ns"), "p99_us": us(x, "p99_ns")}
          for x in use if x["part"] == "Z"])
    gk = ["part", "op", "lambda", "object"]
    wcsv(os.path.join(out, "growth.csv"), gk + ["axis", "points", "ratio_p50", "slope_loglog"],
         growth([x for x in use if x["part"] == "Z"], gk, "n_bytes") +
         growth([x for x in use if x["part"] == "O"], gk, "rev0"))
    if raw["status"] == "completed":
        if not all(raw["reissued_at_K"]):
            raise RuntimeError("(g) list not signed again at epoch K")
        T = {(x["op"], x["lambda"], x["rev0"], x["object"]): x for x in use if x["part"] == "O"}
        summ, ep = [], []
        for lam in cfg["O"]["lambda"]:
            for r0 in map(str, cfg["O"]["rev0"]):
                for name, parts in encodings(raw, cfg):
                    tk = tm = bk = bm = 0.0               # calculated sums of measured p50 values, not measurements
                    for role, obj, at_k, per in parts:
                        s, v = T.get(("sign_obj", lam, r0, obj)), T.get(("verify_obj", lam, r0, obj))
                        b, x = blen[(lam, r0, obj)], (us(s, "p50_ns") if s else math.nan)
                        summ.append({"lambda": lam, "rev0": r0, "encoding": name, "role": role, "object": obj,
                                     "body_bytes": b, "sign_p50_us": us(s, "p50_ns"), "sign_p99_us": us(s, "p99_ns"),
                                     "verify_p50_us": us(v, "p50_ns"), "verify_p99_us": us(v, "p99_ns")})
                        if at_k:
                            tk, bk = tk + x, bk + b
                        if per:
                            tm, bm = tm + per * x, bm + per * b
                    ep.append({"lambda": lam, "rev0": r0, "encoding": name, "calc_sign_us_epoch_K": tk,
                               "calc_sign_us_mean_epoch": tm, "body_bytes_epoch_K": bk, "body_bytes_mean_epoch": bm})
        wcsv(os.path.join(out, "summary.csv"), list(summ[0]), summ)
        wcsv(os.path.join(out, "epoch_sign_calc.csv"), list(ep[0]), ep)
    fixed = all(c["pass"] for c in raw["checks"])
    verdict = "failed_run" if raw["status"] != "completed" else "harness_invalid" if not (kc1 and fixed) else \
        "invalid_KT4_or_KT6" if not (ok4 and kt6) else "valid"
    miss = set(cfg["order"]) - {it["item"] for it in raw["items"]}
    text = "verdict=%s\nsmoke=%s\nK-T4 ratio=%s\nplanned=%d measured=%d missing=%d resolution_fail=%d check_fail=%d\n" % (
        verdict, raw["smoke"], ratio, len(cfg["order"]), len(res), len(miss),
        sum(x["status"] == "resolution_fail" for x in res), sum(x["status"] == "check_fail" for x in res))
    with open(os.path.join(out, "validity.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(text, end="")
    return 0 if verdict == "valid" else 1


def shape(s):
    return "" if s == "" else "flat" if abs(float(s)) < 0.1 else "grows" if float(s) > 0 else "falls"


def compare(a, b):
    key = ["part", "op", "lambda", "rev0", "object", "n_bytes"]
    A, B = ({tuple(x[k] for k in key): x for x in rcsv(os.path.join(d, "results.csv"))} for d in (a, b))
    rows = []
    for k, x in A.items():
        y = B.get(k)
        for s, tol, ab in (("min_ns", .15, 20), ("p50_ns", .15, 20), ("mean_ns", .15, 20), ("p99_ns", .5, 0)):
            p, q = float(x[s]), float(y[s]) if y else math.nan
            rows.append(dict(zip(key, k), stat=s, original=p, repeat=q, ratio=q / p,
                             within=int(abs(q / p - 1) <= tol or abs(q - p) <= ab)))
    gk = ["part", "op", "lambda", "object", "axis"]
    GA, GB = ({tuple(x[k] for k in gk): x for x in rcsv(os.path.join(d, "growth.csv"))} for d in (a, b))
    gr = []
    for k in sorted(set(GA) | set(GB)):
        ca, cb = (shape(g[k]["slope_loglog"]) if k in g else "missing" for g in (GA, GB))
        gr.append(dict(zip(gk, k), original=ca, repeat=cb, same=int(ca == cb)))
    wcsv(os.path.join(b, "compare.csv"), key + ["stat", "original", "repeat", "ratio", "within"], rows)
    wcsv(os.path.join(b, "compare_growth.csv"), gk + ["original", "repeat", "same"], gr)
    same = set(A) == set(B) and all(g["same"] for g in gr)
    nin = sum(r["within"] for r in rows)
    print("inputs original %d repeat %d; statistics within tolerance %d of %d; growth class same %d of %d" % (
        len(A), len(B), nin, len(rows), sum(g["same"] for g in gr), len(gr)))
    print("result:", "different" if not same else "reproduced" if nin == len(rows) else "partly reproduced")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="main")
    ap.add_argument("--compare", nargs=2)
    a = ap.parse_args()
    sys.exit(compare(*a.compare) if a.compare else analyze(a.out))
