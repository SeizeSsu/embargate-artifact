"""P7-E028 — 1,000-call count re-aggregation over scale axes (B07 v1, 4절). No new simulation.

Inputs (read only): P7-E020 results_partC.csv (part C, 11 cells x 7 methods x seeds 1-100) and
P7-E018 results.csv (parts S, C, I; delay seq; methods P_fix, e). Standard library only.

Outputs: per_run.csv, by_cell.csv, by_axis.csv, fig_count.csv, checks.csv, log.txt.
Reproduce: python -I run.py --config config.yaml
"""
import argparse
import csv
import hashlib
import json
import math
import os
import random
import sys
import time
from collections import defaultdict, OrderedDict
from datetime import datetime
from multiprocessing import Pool
from operator import itemgetter

HERE = os.path.dirname(os.path.abspath(__file__))
NA = "NA"


# ----------------------------------------------------------------- helpers
def load_json_cfg(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def P(rel):
    return os.path.normpath(os.path.join(HERE, rel))


def q_near(vals, q):
    """Nearest rank: index max(0, ceil(q n) - 1) of the sorted values (B06 0절)."""
    if not vals:
        return None
    v = sorted(vals)
    return v[max(0, math.ceil(q * len(v)) - 1)]


def out_val(x):
    if x is None:
        return NA
    if isinstance(x, float):
        return repr(x)
    return x


class Logger:
    def __init__(self, path):
        self.fh = open(path, "w", encoding="utf-8", newline="\n")
        try:
            sys.stdout.reconfigure(errors="backslashreplace")
        except Exception:
            pass

    def __call__(self, msg):
        line = "[%s] %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
        print(line, flush=True)
        self.fh.write(line + "\n")
        self.fh.flush()


def write_csv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([out_val(r.get(c)) for c in cols])


# ----------------------------------------------------------------- bootstrap (worker side)
_MAT = {}


def boot_matrix(n, B):
    """10,000 x n resampling matrix from a fresh random.Random(20261111); row = n draws of randrange(n)."""
    key = (n, B)
    if key not in _MAT:
        rng = random.Random(20261111)
        rows = []
        for _ in range(B):
            rows.append(itemgetter(*[rng.randrange(n) for _ in range(n)]))
        _MAT[key] = rows
    return _MAT[key]


def boot_task(t):
    """t = (group_key, n, B, {metric: (num_list, den_list, scale)}) -> (group_key, {metric: (lo, hi)})."""
    gkey, n, B, mets = t
    mat = boot_matrix(n, B)
    den_cache = {}
    res = {}
    for m, (num, den, scale) in mets.items():
        dk = id(den)
        if dk not in den_cache:
            if n == 1:
                den_cache[dk] = [float(den[0])] * B
            else:
                den_cache[dk] = [math.fsum(g(den)) for g in mat]
        dsum = den_cache[dk]
        if n == 1:
            nsum = [float(num[0])] * B
        else:
            nsum = [math.fsum(g(num)) for g in mat]
        vals = [scale * a / b for a, b in zip(nsum, dsum) if b]
        if len(vals) < B:
            res[m] = (None, None)
        else:
            res[m] = (q_near(vals, 0.025), q_near(vals, 0.975))
    return gkey, res


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    args = ap.parse_args()
    cfg = load_json_cfg(P(args.config))
    log = Logger(P("log.txt"))
    t0 = time.time()
    log("P7-E028 start · run.py sha256 %s · config sha256 %s" % (sha_file(P("run.py")), sha_file(P(args.config))))
    log("python %s · registration: %s" % (sys.version.split()[0], cfg["registration"]))
    random.seed(cfg["seed_for_code"])  # no other randomness than the bootstrap Random(20261111) instances
    try:
        rc = run(cfg, log)
    except Exception:
        import traceback
        log("FAILED\n" + traceback.format_exc())
        rc = 1
    log("end · %.1f s · exit %d" % (time.time() - t0, rc))
    return rc


def run(cfg, log):
    checks = []

    def chk(check, source, key, expected, observed, ok, note="", rel=None):
        checks.append({"check": check, "source": source, "key": key, "expected": expected, "observed": observed,
                       "rel_diff": rel, "pass": int(bool(ok)), "note": note})

    # ---- H-1 start
    INP = cfg["inputs"]
    for name, d in INP.items():
        got = sha_file(P(d["path"]))
        chk("H-1 start sha256", name, d["path"], d["sha256"], got, got == d["sha256"])
        log("H-1 start %s %s %s" % (name, got[:12], "ok" if got == d["sha256"] else "MISMATCH"))
    bad_h1 = {c["source"] for c in checks if c["check"] == "H-1 start sha256" and not c["pass"]}
    if bad_h1:
        log("H-1 start mismatch: %s -> those inputs invalid" % sorted(bad_h1))

    e20cfg = load_json_cfg(P(INP["E020_config"]["path"]))
    e18cfg = load_json_cfg(P(INP["E018_config"]["path"]))
    T20, W20 = e20cfg["workload"]["T"], e20cfg["warmup_end"]
    T18, W18 = e18cfg["consts"]["T"], e18cfg["consts"]["warm"]
    log("E020 T=%d warm=%d · E018 T=%d warm=%d" % (T20, W20, T18, W18))

    per_run = []
    groups = OrderedDict()   # (source, part, cell, method) -> dict(meta, rows)

    def add(rec, raw):
        k = (rec["source"], rec["part"], rec["cell"], rec["method"])
        g = groups.get(k)
        if g is None:
            g = groups[k] = {"meta": {c: rec[c] for c in ("source", "part", "cell", "axis", "axis_value", "method")},
                             "rows": []}
        g["rows"].append((rec, raw))
        per_run.append(rec)

    def div(a, b, s=1.0):
        return s * a / b if b else None

    # ---- E020 part C
    if not ({"E020_partC", "E020_summary", "E020_config"} & bad_h1):
        F = cfg["filters"]["E020_C"]
        with open(P(INP["E020_partC"]["path"]), encoding="utf-8", newline="") as fh:
            rows = [r for r in csv.DictReader(fh)]
        n_all = len(rows)
        rows = [r for r in rows if all(r[k] in v for k, v in F.items())]
        chk("H-3 rows after filter", "E020_partC", "part C W0 ok attempts=1", cfg["planned_rows"]["E020_C"], len(rows),
            len(rows) == cfg["planned_rows"]["E020_C"], "file rows %d" % n_all)
        log("E020 C rows %d of %d after filter" % (len(rows), n_all))
        certm = set(cfg["E020_cert_methods"])
        for r in rows:
            calls = int(r["calls"]); L = int(r["L"]); H = int(r["hosts"])
            E_w = sum(1 for k in range(0, T20 // L + 1) if W20 <= k * L < T20)
            raw = {"calls": calls, "q": int(r["q_total"]), "v": int(r["v_total"]), "n3": int(r["n3_full_count"]),
                   "rng": int(r["catchup_queries"]), "bytes": None, "epochs": None,
                   "c1": None, "c2": None, "c3": None, "c45": None}
            if raw["n3"] != raw["q"] + raw["v"]:
                chk("n3_full_count = q_total + v_total", "E020_partC", "%s/%s/%s" % (r["cell"], r["method"], r["seed"]),
                    raw["q"] + raw["v"], raw["n3"], False)
            rec = {"source": "E020", "part": "C", "cell": r["cell"], "axis": r["var"], "axis_value": r["val"],
                   "method": r["method"], "seed": int(r["seed"]), "calls": calls,
                   "req_per1000": div(raw["q"], calls, 1000.0), "ver_per1000": div(raw["v"], calls, 1000.0),
                   "n3_per1000": div(raw["n3"], calls, 1000.0), "range_per1000": div(raw["rng"], calls, 1000.0),
                   "bytes_per1000": None, "bytes_per_epoch": None,
                   "excess_req": (int(r["q_cert"]) - H * E_w) if r["method"] in certm else None}
            add(rec, raw)

    # ---- E018 parts S, C, I
    e18_late = {}
    if not ({"E018_results", "E018_summary", "E018_config"} & bad_h1):
        with open(P(INP["E018_summary"]["path"]), encoding="utf-8", newline="") as fh:
            s18 = list(csv.DictReader(fh))
        grp = cfg["E018_summary_group"]
        for s in s18:
            if s["group"] == grp["S"] and s["method"] == "P_fix":
                e18_late[s["cell"]] = (float(s["p_late"]) > 0, s["late_max_mult"])
        nl = sum(1 for v in e18_late.values() if v[0]); ns = sum(1 for v in e18_late.values() if not v[0])
        chk("E018 cell classes (p_late>0 late x4 mult / p_late=0 sync)", "E018_summary", "48 cells", "40 late + 8 sync",
            "%d late + %d sync" % (nl, ns), nl == 40 and ns == 8)
        F = cfg["filters"]["E018"]
        with open(P(INP["E018_results"]["path"]), encoding="utf-8", newline="") as fh:
            rows = [r for r in csv.DictReader(fh)]
        n_all = len(rows)
        rows = [r for r in rows if all(r[k] in v for k, v in F.items())]
        for part in ("S", "C", "I"):
            n = sum(1 for r in rows if r["part"] == part)
            chk("H-3 rows after filter", "E018_results", "part %s seq P_fix,e ok attempt=1" % part,
                cfg["planned_rows"]["E018_" + part], n, n == cfg["planned_rows"]["E018_" + part], "file rows %d" % n_all)
            log("E018 part %s rows %d" % (part, n))
        H18 = cfg["E018_hosts"]
        certm = set(cfg["E018_cert_methods"])
        bound = {p: [0, 0] for p in cfg["E018_bound_parts"]}
        for r in rows:
            calls = int(r["calls"])
            late, mult = e18_late[r["cell"]]
            if float(mult) != float(r["late_max_mult"]):  # summary prints %.6f, results print the raw value
                chk("late_max_mult results = summary", "E018_results", r["cell"], mult, r["late_max_mult"], False)
            c = {i: int(r["req_c%d_warm" % i]) for i in (1, 2, 3, 4, 5)}
            raw = {"calls": calls, "q": int(r["q_total"]), "v": int(r["v_total"]),
                   "n3": int(r["q_total"]) + int(r["v_total"]), "rng": c[3], "bytes": int(r["bytes_warm"]),
                   "epochs": int(r["epochs"]), "c1": c[1], "c2": c[2], "c3": c[3], "c45": c[4] + c[5]}
            rec = {"source": "E018", "part": r["part"], "cell": r["cell"], "axis": "late_max_mult",
                   "axis_value": r["late_max_mult"] if late else "sync", "method": r["method"],
                   "seed": int(r["seed"]), "calls": calls,
                   "req_per1000": div(raw["q"], calls, 1000.0), "ver_per1000": div(raw["v"], calls, 1000.0),
                   "n3_per1000": div(raw["n3"], calls, 1000.0), "range_per1000": div(raw["rng"], calls, 1000.0),
                   "bytes_per1000": div(raw["bytes"], calls, 1000.0),
                   "bytes_per_epoch": div(raw["bytes"], raw["epochs"]),
                   "excess_req": (raw["q"] - c[1]) if r["method"] in certm else None}
            add(rec, raw)
            if r["part"] in bound and r["method"] == "P_fix":
                bound[r["part"]][0] += 1
                bound[r["part"]][1] += int(c[1] == H18 * raw["epochs"])
        for p, (n, eq) in bound.items():
            chk("4-4 req_c1_warm = hosts*epochs (P_fix)", "E018_results", "part %s" % p, n, eq, n == eq,
                "runs not equal = %d" % (n - eq))
            log("4-4 part %s P_fix runs %d · req_c1_warm = 10*epochs in %d · not equal %d" % (p, n, eq, n - eq))

    # ---- by_cell: seed-basis min/mean/max + pooled + bootstrap CI
    METS = [("req_per1000", "q", "calls", 1000.0), ("ver_per1000", "v", "calls", 1000.0),
            ("n3_per1000", "n3", "calls", 1000.0), ("range_per1000", "rng", "calls", 1000.0),
            ("bytes_per1000", "bytes", "calls", 1000.0), ("bytes_per_epoch", "bytes", "epochs", 1.0),
            ("req_c1_per1000", "c1", "calls", 1000.0), ("req_c2_per1000", "c2", "calls", 1000.0),
            ("req_c3_per1000", "c3", "calls", 1000.0), ("req_c45_per1000", "c45", "calls", 1000.0)]
    RUNCOL = {"req_per1000", "ver_per1000", "n3_per1000", "range_per1000", "bytes_per1000", "bytes_per_epoch"}
    B = cfg["bootstrap"]["B"]
    by_cell = OrderedDict()
    tasks = []
    for k, g in groups.items():
        rows = sorted(g["rows"], key=lambda x: x[0]["seed"])
        seeds = [x[0]["seed"] for x in rows]
        if len(set(seeds)) != len(seeds):
            chk("unique seeds per cell", k[0], "/".join(k[1:]), len(seeds), len(set(seeds)), False)
        out = dict(g["meta"]); out["n_seeds"] = len(rows)
        bm = {}
        for m, nk, dk, sc in METS:
            if rows[0][1][nk] is None:
                for suf in ("min", "mean", "max", "pooled", "ci_lo", "ci_hi"):
                    out["%s_%s" % (m, suf)] = None
                continue
            if m in RUNCOL:
                vals = [x[0][m] for x in rows if x[0][m] is not None]
            else:
                vals = [div(x[1][nk], x[1][dk], sc) for x in rows if x[1][dk]]
            out[m + "_min"] = min(vals) if vals else None
            out[m + "_mean"] = math.fsum(vals) / len(vals) if vals else None
            out[m + "_max"] = max(vals) if vals else None
            num = [x[1][nk] for x in rows]; den = [x[1][dk] for x in rows]
            out[m + "_pooled"] = div(sum(num), sum(den), sc)
            bm[m] = (num, den, sc)
        ex = [x[0]["excess_req"] for x in rows if x[0]["excess_req"] is not None]
        out["excess_req_min"] = min(ex) if ex else None
        out["excess_req_mean"] = math.fsum(ex) / len(ex) if ex else None
        out["excess_req_max"] = max(ex) if ex else None
        for suf in ("pooled", "ci_lo", "ci_hi"):
            out["excess_req_" + suf] = None
        by_cell[k] = out
        # share the denominator list object between metrics so the worker sums it once
        dens = {}
        for m in bm:
            num, den, sc = bm[m]
            key = tuple(den)
            if key not in dens:
                dens[key] = den
            bm[m] = (num, dens[key], sc)
        tasks.append((k, len(rows), B, bm))
    log("groups %d · bootstrap B=%d · workers %d" % (len(tasks), B, cfg["workers"]))
    tb = time.time()
    with Pool(cfg["workers"]) as pool:
        for i, (k, res) in enumerate(pool.imap_unordered(boot_task, tasks, chunksize=1)):
            for m, (lo, hi) in res.items():
                by_cell[k][m + "_ci_lo"] = lo
                by_cell[k][m + "_ci_hi"] = hi
            if (i + 1) % 50 == 0:
                log("bootstrap %d/%d groups (%.0f s)" % (i + 1, len(tasks), time.time() - tb))
    log("bootstrap done %.0f s" % (time.time() - tb))

    # ---- H-2: pooled N3 (and E018 req/bytes) = original summary.csv
    tol = cfg["h2_rel_tol"]

    def h2(source, key, col, mine, ref_str, fmt):
        if ref_str in ("", None) or mine is None:
            chk("H-2 strict rel<=%g" % tol, source, key + " " + col, ref_str, out_val(mine), False, "missing value")
            return
        ref = float(ref_str)
        rel = abs(mine - ref) / abs(ref) if ref else abs(mine - ref)
        chk("H-2 strict rel<=%g" % tol, source, key + " " + col, ref_str, repr(mine), rel <= tol, "", rel)
        mine_s = fmt % mine
        chk("H-2f printed-format equality (diagnostic, not registered)", source, key + " " + col, ref_str, mine_s,
            mine_s == ref_str, "format %s = source writer" % fmt, rel)

    if any(k[0] == "E020" for k in by_cell):
        with open(P(INP["E020_summary"]["path"]), encoding="utf-8", newline="") as fh:
            s20 = {(s["cell"], s["method"]): s for s in csv.DictReader(fh) if s["part"] == "C" and s["variant"] == "W0"}
        for k, o in by_cell.items():
            if k[0] != "E020":
                continue
            s = s20.get((k[2], k[3]))
            if s is None:
                chk("H-2 key present", "E020_summary", "%s/%s" % (k[2], k[3]), "row", "none", False)
                continue
            h2("E020_summary", "C/%s/%s" % (k[2], k[3]), "N3_full", o["n3_per1000_pooled"], s["N3_full"], "%.6g")
            if str(s["calls"]) != str(sum(x[1]["calls"] for x in groups[k]["rows"])):
                chk("calls sum = summary calls", "E020_summary", "C/%s/%s" % (k[2], k[3]), s["calls"],
                    sum(x[1]["calls"] for x in groups[k]["rows"]), False)
    if any(k[0] == "E018" for k in by_cell):
        grp = cfg["E018_summary_group"]
        with open(P(INP["E018_summary"]["path"]), encoding="utf-8", newline="") as fh:
            s18 = {(s["group"], s["cell"], s["method"]): s for s in csv.DictReader(fh)}
        for k, o in by_cell.items():
            if k[0] != "E018":
                continue
            s = s18.get((grp[k[1]], k[2], k[3]))
            key = "%s/%s/%s" % (k[1], k[2], k[3])
            if s is None:
                chk("H-2 key present", "E018_summary", key, "row", "none", False)
                continue
            h2("E018_summary", key, "N3_full_per1000", o["n3_per1000_pooled"], s["N3_full_per1000"], "%.6f")
            h2("E018_summary", key, "req_total_per1000", o["req_per1000_pooled"], s["req_total_per1000"], "%.6f")
            h2("E018_summary", key, "bytes_per1000", o["bytes_per1000_pooled"], s["bytes_per1000"], "%.6f")
            h2("E018_summary", key, "bytes_per_epoch", o["bytes_per_epoch_pooled"], s["bytes_per_epoch"], "%.6f")
            if s.get("req_total_eq_q_total") != "1":
                chk("summary req_total_eq_q_total = 1", "E018_summary", key, "1", s.get("req_total_eq_q_total"), False)

    # ---- by_axis (E018, cell basis over pooled values)
    AXM = [m for m, _a, _b, _c in METS]
    by_axis = []
    agg = OrderedDict()
    for k, o in by_cell.items():
        if k[0] != "E018":
            continue
        lg = "sync" if o["axis_value"] == "sync" else "late_m" + o["axis_value"]
        agg.setdefault((k[1], lg, k[3]), []).append(o)
    for (part, lg, meth), lst in sorted(agg.items(), key=lambda x: (x[0][0], x[0][2], x[0][1])):
        row = {"part": part, "late_group": lg, "method": meth, "n_cells": len(lst)}
        for m in AXM:
            v = [o[m + "_pooled"] for o in lst if o.get(m + "_pooled") is not None]
            row[m + "_cellmin"] = min(v) if v else None
            row[m + "_cellmean"] = math.fsum(v) / len(v) if v else None
            row[m + "_cellmax"] = max(v) if v else None
        by_axis.append(row)

    # ---- fig_count (E020 C, P_fix, seed basis)
    fig = []
    for cell in cfg["E020_cells"]:
        o = by_cell.get(("E020", "C", cell, cfg["fig_method"]))
        if o is None:
            continue
        for series, m in (("req", "req_per1000"), ("ver", "ver_per1000")):
            fig.append({"cell": cell, "axis": o["axis"], "axis_value": o["axis_value"], "series": series,
                        "min": o[m + "_min"], "mean": o[m + "_mean"], "max": o[m + "_max"]})

    # ---- H-1 end
    for name, d in INP.items():
        got = sha_file(P(d["path"]))
        chk("H-1 end sha256", name, d["path"], d["sha256"], got, got == d["sha256"])

    # ---- write
    order = {"E020": 0, "E018": 1}
    pcol = ["source", "part", "cell", "axis", "axis_value", "method", "seed", "calls", "req_per1000", "ver_per1000",
            "n3_per1000", "range_per1000", "bytes_per1000", "bytes_per_epoch", "excess_req"]
    per_run.sort(key=lambda r: (order[r["source"]], r["part"], r["cell"], r["method"], r["seed"]))
    write_csv(P("per_run.csv"), pcol, per_run)
    ccol = ["source", "part", "cell", "axis", "axis_value", "method", "n_seeds"]
    for m in AXM + ["excess_req"]:
        ccol += ["%s_%s" % (m, s) for s in ("min", "mean", "max", "pooled", "ci_lo", "ci_hi")]
    cells = sorted(by_cell.values(), key=lambda o: (order[o["source"]], o["part"], o["cell"], o["method"]))
    write_csv(P("by_cell.csv"), ccol, cells)
    acol = ["part", "late_group", "method"]
    for m in AXM:
        acol += ["%s_cellmin" % m, "%s_cellmean" % m, "%s_cellmax" % m]
    acol += ["n_cells"]
    write_csv(P("by_axis.csv"), acol, by_axis)
    write_csv(P("fig_count.csv"), ["cell", "axis", "axis_value", "series", "min", "mean", "max"], fig)
    write_csv(P("checks.csv"), ["check", "source", "key", "expected", "observed", "rel_diff", "pass", "note"], checks)
    log("wrote per_run.csv %d · by_cell.csv %d · by_axis.csv %d · fig_count.csv %d · checks.csv %d rows"
        % (len(per_run), len(cells), len(by_axis), len(fig), len(checks)))

    # ---- check summary lines
    tally = OrderedDict()
    for c in checks:
        t = tally.setdefault(c["check"], [0, 0])
        t[0] += 1; t[1] += c["pass"]
    for name, (n, ok) in tally.items():
        log("check %-60s pass %d / %d" % (name, ok, n))
    fails = [c for c in checks if not c["pass"] and c["check"].startswith("H-2 strict")]
    if fails:
        worst = max(fails, key=lambda c: c["rel_diff"] or 0)
        log("H-2 strict failures %d · max rel_diff %r at %s %s" % (len(fails), worst["rel_diff"], worst["source"], worst["key"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
