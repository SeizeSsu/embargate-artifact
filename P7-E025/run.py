"""P7-E025 -- re-aggregation of existing results (01_B06_사전등록.md v1.2, 0절 · 9절; 지적 15 · 18 · T2).

No simulation and no new runs. Inputs (read-only): P7-E013 / P7-E014 results.csv + summary.csv,
P7-E016 results.csv + summary.csv, P7-E018 results.csv (parts S and I) + summary.csv.

  A  N1 distribution per (cell, method): run unit and event unit median · mean · P95 · P99 · max;
     event P95 · P99 with a seed-cluster bootstrap 95% interval.
  B  seed-count sensitivity, n in {30, 50, 100, 200}: (i) seeds 1-n (+ bootstrap CI of N2, N3 with a new
     Random(20261111) matrix per n), (ii) 200 subsets without replacement from Random(20261121).
     E013 and E018 part S, 18 cells, P_fix and (e). N1 max, N2, N3 point values.
  C  N2 cause split from P7-E013 columns.
  D  old-number arrival / monotonicity: not available in the logs; catch-up counts only.
  Harness check: input sha256 and recomputed values = original summary.csv values.

Logical counts only. No wall-clock metric (wall-clock times in log.txt are bookkeeping).
"""
import argparse
import csv
import hashlib
import json
import math
import os
import random
import sys
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


# ----------------------------------------------------------------- utilities
def load_config(path):
    with open(path, encoding="utf-8") as fh:
        txt = "\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith("#"))
    return json.loads(txt)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def write_csv(path, cols, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([fmt(r.get(c, "")) for c in cols])


def fmt(x):
    if x is None:
        return ""
    if isinstance(x, (float, np.floating)):
        if math.isnan(x):
            return "nan"
        return "%.6f" % x
    if isinstance(x, np.integer):
        return int(x)
    return x


def q_near(vals, q):
    """B06 0절 52행: sorted values, index max(0, ceil(q n) - 1); None if empty."""
    if not vals:
        return None
    v = sorted(vals)
    return v[max(0, math.ceil(q * len(v)) - 1)]


class Logger:
    def __init__(self, path):
        self.fh = open(path, "w", encoding="utf-8", newline="\n")

    def __call__(self, msg):
        line = str(msg)
        print(line, flush=True)
        self.fh.write(line + "\n")
        self.fh.flush()


def boot_matrix(n, seed, B):
    """0절 43행: Random(seed); B rows; each row draws randrange(n) n times -> count matrix (B x n)."""
    rng = random.Random(seed)
    C = np.zeros((B, n), dtype=np.int32)
    for b in range(B):
        row = C[b]
        for _ in range(n):
            row[rng.randrange(n)] += 1
    return C


def ok_row(r, att_col):
    """0절 58-59행: main values = status ok first attempts; attempts 2 + ok = first-fail + retry, excluded."""
    return r["status"] == "ok" and str(r[att_col]) == "1"


def events_of(r):
    return [int(x) for x in str(r["n1_events"]).split(";") if x != ""]


# ----------------------------------------------------------------- A. N1 distribution
def event_boot_quantiles(seed_events, C, qs):
    """Seed-cluster bootstrap of the nearest-rank event quantile.
    seed_events[i] = event values of seed index i. Each resample pools the events of the drawn seeds
    (with multiplicity) and takes the 0절 nearest-rank quantile."""
    vals, sidx = [], []
    for i, evs in enumerate(seed_events):
        for x in evs:
            vals.append(x)
            sidx.append(i)
    if not vals:
        return {q: None for q in qs}
    order = np.argsort(np.array(vals), kind="stable")
    v = np.array(vals, dtype=np.int64)[order]
    s = np.array(sidx, dtype=np.int64)[order]
    W = C[:, s]
    cum = np.cumsum(W, axis=1, dtype=np.int64)
    N = cum[:, -1]
    out = {}
    for q in qs:
        r = np.maximum(0, np.ceil(q * N.astype(np.float64)).astype(np.int64) - 1)
        idx = np.argmax(cum >= (r + 1)[:, None], axis=1)
        out[q] = v[idx]
    return out


def n1_dist(groups, mats, cfg, dataset):
    """groups: {(part, cell, method): [rows sorted by seed]}; returns A rows."""
    BS = cfg["bootstrap"]
    out = []
    for (part, cell, method), rows in groups.items():
        seeds = [int(r["seed"]) for r in rows]
        n = len(seeds)
        C = mats[n]
        n1r = [int(r["N1_run"]) for r in rows]
        seed_events = [events_of(r) for r in rows]
        ev = [x for e in seed_events for x in e]
        bq = event_boot_quantiles(seed_events, C, cfg["A"]["event_boot_q"])
        row = {"dataset": dataset, "part": part, "cell": cell, "method": method, "n_runs": n,
               "seed_min": min(seeds), "seed_max": max(seeds),
               "run_median": q_near(n1r, 0.5), "run_mean": sum(n1r) / n, "run_p95": q_near(n1r, 0.95),
               "run_p99": q_near(n1r, 0.99), "run_max": max(n1r),
               "n_events": len(ev),
               "event_median": q_near(ev, 0.5), "event_mean": (sum(ev) / len(ev)) if ev else None,
               "event_p95": q_near(ev, 0.95), "event_p99": q_near(ev, 0.99), "event_max": max(ev) if ev else None,
               "boot_resamples": C.shape[0], "boot_seed": BS["seed"], "boot_n_seed": n}
        for q, tag in ((0.95, "p95"), (0.99, "p99")):
            arr = bq[q]
            if arr is None:
                row["event_%s_ci_lo" % tag] = None
                row["event_%s_ci_hi" % tag] = None
            else:
                lo, hi = np.percentile(arr, BS["pct"])
                row["event_%s_ci_lo" % tag] = float(lo)
                row["event_%s_ci_hi" % tag] = float(hi)
        out.append(row)
    return out


A_COLS = ["dataset", "part", "cell", "method", "n_runs", "seed_min", "seed_max",
          "run_median", "run_mean", "run_p95", "run_p99", "run_max",
          "n_events", "event_median", "event_mean", "event_p95", "event_p95_ci_lo", "event_p95_ci_hi",
          "event_p99", "event_p99_ci_lo", "event_p99_ci_hi", "event_max",
          "boot_resamples", "boot_seed", "boot_n_seed"]


# ----------------------------------------------------------------- B. seed-count sensitivity
def b_vectors(rows):
    """Per seed (sorted by seed): N1_run, normal_err, normal, q_total + v_total, calls."""
    d = {int(r["seed"]): r for r in rows}
    return d


def point(d, seeds):
    n1 = max(int(d[s]["N1_run"]) for s in seeds)
    en = sum(int(d[s]["normal_err"]) for s in seeds)
    nd = sum(int(d[s]["normal"]) for s in seeds)
    qn = sum(int(d[s]["q_total"]) + int(d[s]["v_total"]) for s in seeds)
    cl = sum(int(d[s]["calls"]) for s in seeds)
    return {"N1": n1, "N2_num": en, "N2_den": nd, "N2": (en / nd) if nd else None,
            "N3_num": qn, "calls": cl, "N3": (1000.0 * qn / cl) if cl else None}


def ratio_ci(C, num, den, scale, pct):
    rn = C.astype(np.int64) @ num
    rd = C.astype(np.int64) @ den
    if np.any(rd == 0):
        return None, None, int(np.sum(rd == 0))
    r = scale * rn / rd
    lo, hi = np.percentile(r, pct)
    return float(lo), float(hi), 0


# ----------------------------------------------------------------- harness: recompute original summaries
def e12_summary_values(rows, L, Delta, with_extra):
    """Same formulas as P7-E013 run.py summarise() 1078-1160 (E012 analyse); str() of Python values."""
    ok = [r for r in rows if r["status"] == "ok"]
    s = lambda k: sum(int(r[k]) for r in ok)  # noqa: E731
    ev = sorted(x for r in ok for x in events_of(r))
    calls = s("calls")

    def ratio(x, y):
        return (x / y) if y else ""
    v = {"seeds_ok": len(ok), "seeds_missing": len(rows) - len(ok),
         "N1": max([int(r["N1_run"]) for r in ok] or [0]),
         "N1_event_p50": ev[(len(ev) - 1) // 2] if ev else "",
         "N1_event_p95": ev[max(0, math.ceil(0.95 * len(ev)) - 1)] if ev else "",
         "N1_event_mean": (sum(ev) / len(ev)) if ev else "",
         "N2": ratio(s("normal_err"), s("normal")), "N2_num": s("normal_err"), "N2_den": s("normal"),
         "N2_upd": ratio(s("upd_err"), s("upd_normal")), "N2_upd_den": s("upd_normal"),
         "N2_sib": ratio(s("sib_err"), s("sib_normal")), "N2_sib_den": s("sib_normal"),
         "N2_block": s("normal_err_block"), "N2_timeout": s("normal_err_timeout"),
         "N3_full": (1000.0 * (s("q_total") + s("v_total")) / calls) if calls else "",
         "N3_core": (1000.0 * (s("q_total") + s("v_total") - s("v_toolsig")) / calls) if calls else "",
         "calls": calls, "held": s("held"), "wrongful_rev_blocks": s("wrongful_rev_blocks"),
         "revoked_calls": s("revoked_calls"), "revoked_allowed": s("revoked_allowed")}
    if with_extra:
        v["runs_N1_gt_Delta"] = sum(1 for r in ok if int(r["N1_run"]) > Delta)
        v["runs_N1_gt_L"] = sum(1 for r in ok if int(r["N1_run"]) > L)
    return {k: str(x) for k, x in v.items()}


def e16_summary_values(rows):
    """Same formulas as P7-E016 run.py 481-505 (only columns derivable from results.csv)."""
    ok = [r for r in rows if r["status"] == "ok"]
    n = lambda k: sum(int(r[k]) for r in ok)  # noqa: E731
    sq = n("sim_q_total") + n("sim_v_total")
    scl = n("sim_calls")
    v = {"runs": len(rows), "runs_ok": len(ok), "runs_missing": len(rows) - len(ok),
         "impl_N1_max": max([int(r["impl_N1_run"]) for r in ok] or [-1]),
         "sim_N1_max": max([int(r["sim_N1_run"]) for r in ok] or [-1]),
         "impl_N2": ("%.6f" % (n("impl_normal_err") / n("impl_normal"))) if ok and n("impl_normal") else "",
         "sim_N2": ("%.6f" % (n("sim_normal_err") / n("sim_normal"))) if ok and n("sim_normal") else "",
         "sim_N3_full_per1000": ("%.4f" % (sq / scl * 1000)) if scl else "",
         "impl_catchup_events_all": n("impl_catchup_events_all"), "sim_catchup_events_all": n("sim_catchup_events_all"),
         "impl_held": n("impl_held"), "sim_held": n("sim_held"),
         "runs_with_catchup_impl": sum(1 for r in ok if int(r["impl_catchup_events_all"]) > 0)}
    return {k: str(x) for k, x in v.items()}


def e18_summary_values(rows, Delta):
    """Same formulas as P7-E018 run.py summarise() 597-642 (columns used here), fmt = '%.6f' floats."""
    ok = [r for r in rows if r["status"] == "ok"]
    n = lambda k: sum(int(r[k]) for r in ok)  # noqa: E731
    n1r = [int(r["N1_run"]) for r in ok]
    n1e = [x for r in ok for x in events_of(r)]
    calls = n("calls")
    v = {"runs_ok": len(ok), "N1": max(n1r), "N1_run_p50": q_near(n1r, 0.5), "N1_run_p95": q_near(n1r, 0.95),
         "N1_event_p50": q_near(n1e, 0.5), "N1_event_p95": q_near(n1e, 0.95),
         "runs_N1_gt_Delta": sum(1 for x in n1r if x > Delta),
         "N2_num": n("normal_err"), "N2_den": n("normal"),
         "N2": n("normal_err") / n("normal") if n("normal") else None,
         "N2_block": n("normal_err_block"), "N2_timeout": n("normal_err_timeout"),
         "N2_late_allow": n("normal_err") - n("normal_err_block") - n("normal_err_timeout"),
         "N3_full_per1000": 1000.0 * (n("q_total") + n("v_total")) / calls if calls else None,
         "calls": calls, "held": n("held"), "wrongful_rev_blocks": n("wrongful_rev_blocks"),
         "range_total": n("range_all"), "runs_with_range": sum(1 for r in ok if int(r["range_all"]) > 0),
         "run_hosts_with_range": n("range_hosts")}
    out = {}
    for k, x in v.items():
        if x is None:
            out[k] = ""
        elif isinstance(x, float):
            out[k] = "%.6f" % x
        else:
            out[k] = str(x)
    return out


def compare_vals(source, key, orig_row, rec, hrows, stats):
    for col, rv in rec.items():
        st = stats.setdefault(source, {"compared": 0, "equal": 0, "orig_empty": 0, "orig_missing_col": 0})
        if col not in orig_row:
            st["orig_missing_col"] += 1
            continue
        ov = orig_row[col]
        if ov == "":
            st["orig_empty"] += 1
            eq = (rv == "")
        else:
            eq = (ov == rv)
        st["compared"] += 1
        st["equal"] += int(eq)
        hrows.append({"source": source, "key": key, "column": col, "original": ov, "recomputed": rv, "equal": int(eq)})


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.yaml"))
    ap.add_argument("--base", default=None, help="folder that holds P7-E0xx input folders (default: parent of run.py folder)")
    ap.add_argument("--out", default=HERE)
    args = ap.parse_args()
    cfg = load_config(args.config)
    base = args.base or os.path.dirname(HERE)
    out = args.out
    os.makedirs(out, exist_ok=True)
    log = Logger(os.path.join(out, "log.txt"))
    log("P7-E025 start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    log("python %s · numpy %s" % (sys.version.split()[0], np.__version__))
    random.seed(cfg["bootstrap"]["seed"])
    np.random.seed(cfg["bootstrap"]["seed"])
    with open(os.path.abspath(__file__), "rb") as fh:
        log("run.py sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    log("config sha256 %s" % sha256_file(args.config))
    Delta = cfg["consts"]["Delta"]
    BS = cfg["bootstrap"]

    # ---- harness 1: input sha256
    sha_rows = []
    sha_ok = True
    for name, spec in cfg["inputs"].items():
        p = os.path.join(base, spec["path"])
        h = sha256_file(p)
        eq = h.startswith(spec["sha256"].lower())
        sha_ok &= eq
        sha_rows.append({"input": name, "path": spec["path"], "sha256": h, "expected_prefix": spec["sha256"],
                         "expected_kind": spec["kind"], "equal": int(eq)})
        log("input %-13s %s expected %s (%s) -> %s" % (name, h, spec["sha256"], spec["kind"], "OK" if eq else "MISMATCH"))
    write_csv(os.path.join(out, "input_sha256.csv"),
              ["input", "path", "sha256", "expected_prefix", "expected_kind", "equal"], sha_rows)
    if not sha_ok:
        log("HARNESS INVALID: input sha256 mismatch -> stop (0절 55행). No values computed.")
        log("P7-E025 end %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(2)

    P = lambda k: os.path.join(base, cfg["inputs"][k]["path"])  # noqa: E731
    R13 = read_csv(P("e013_results"))
    S13 = read_csv(P("e013_summary"))
    R14 = read_csv(P("e014_results"))
    S14 = read_csv(P("e014_summary"))
    R16 = read_csv(P("e016_results"))
    S16 = read_csv(P("e016_summary"))
    R18 = read_csv(P("e018_results"))
    S18 = read_csv(P("e018_summary"))
    log("rows: E013 %d · E014 %d · E016 %d · E018 %d (S %d · I %d)" % (
        len(R13), len(R14), len(R16), len(R18),
        sum(1 for r in R18 if r["part"] == "S"), sum(1 for r in R18 if r["part"] == "I")))

    # ---- accounting of rows (0절 58-59행)
    acct = []
    for name, R, att in (("E013", R13, "attempts"), ("E014", R14, "attempts"), ("E016", R16, "attempts"),
                         ("E018_S", [r for r in R18 if r["part"] == "S"], "attempt"),
                         ("E018_I", [r for r in R18 if r["part"] == "I"], "attempt")):
        n_ok = sum(1 for r in R if ok_row(r, att))
        n_retry = sum(1 for r in R if r["status"] == "ok" and str(r[att]) != "1")
        acct.append({"input": name, "rows": len(R), "first_attempt_ok": n_ok, "ok_after_retry_excluded": n_retry,
                     "not_ok": len(R) - n_ok - n_retry})
        log("rows %s: %d · first-attempt ok %d · ok after retry (excluded) %d · not ok %d" % (
            name, len(R), n_ok, n_retry, len(R) - n_ok - n_retry))
    write_csv(os.path.join(out, "row_accounting.csv"),
              ["input", "rows", "first_attempt_ok", "ok_after_retry_excluded", "not_ok"], acct)

    # ---- groups (main values: first-attempt ok rows only)
    def group(R, part_of, att):
        g = {}
        for r in R:
            if not ok_row(r, att):
                continue
            g.setdefault((part_of(r), r["cell"], r["method"]), []).append(r)
        for k in g:
            g[k].sort(key=lambda r: int(r["seed"]))
        return g
    G13 = group(R13, lambda r: "A", "attempts")
    G14 = group(R14, lambda r: "A", "attempts")
    G18S = group([r for r in R18 if r["part"] == "S"], lambda r: "S", "attempt")
    G18I = group([r for r in R18 if r["part"] == "I"], lambda r: "I", "attempt")
    log("groups: E013 %d · E014 %d · E018 S %d · E018 I %d" % (len(G13), len(G14), len(G18S), len(G18I)))

    # ---- bootstrap matrices (0절 43행)
    mats = {}
    for n in sorted({len(v) for G in (G13, G14, G18S, G18I) for v in G.values()} | set(cfg["B"]["n_list"])):
        mats[n] = boot_matrix(n, BS["seed"], BS["resamples"])
        log("bootstrap matrix Random(%d) %d x %d built (col sums total %d)" % (BS["seed"], BS["resamples"], n,
                                                                             int(mats[n].sum())))

    # ---- A
    A_rows = []
    A_rows += n1_dist(G13, mats, cfg, "E013")
    A_rows += n1_dist(G14, mats, cfg, "E014")
    A_rows += n1_dist(G18S, mats, cfg, "E018_S")
    A_rows += n1_dist(G18I, mats, cfg, "E018_I")
    write_csv(os.path.join(out, "n1_dist.csv"), A_COLS, A_rows)
    log("A: n1_dist.csv %d rows" % len(A_rows))

    # ---- B
    Bc = cfg["B"]
    pool = list(range(Bc["seed_pool"][0], Bc["seed_pool"][1] + 1))
    srng = random.Random(Bc["subset_seed"])
    subsets = {}
    for n in Bc["n_list"]:
        subsets[n] = [sorted(srng.sample(pool, n)) for _ in range(Bc["subsets"])]
    log("B: subsets Random(%d) %s x %d" % (Bc["subset_seed"], Bc["n_list"], Bc["subsets"]))
    B_targets = []
    for c13, c18 in Bc["cells18_e013_to_e018"].items():
        for m in Bc["methods"]:
            B_targets.append(("E013", c13, c13, m, G13[("A", c13, m)]))
            B_targets.append(("E018_S", c18, c13, m, G18S[("S", c18, m)]))
    res_rows, sum_rows = [], []
    for ds, cell, c13, m, rows in B_targets:
        d = b_vectors(rows)
        assert sorted(d) == pool, (ds, cell, m)
        for n in Bc["n_list"]:
            pre = list(range(1, n + 1))
            pt = point(d, pre)
            res_rows.append(dict(dataset=ds, cell=cell, cell_e013=c13, method=m, n=n, scheme="prefix", subset_id=0,
                                 seeds_first=pre[0], seeds_last=pre[-1], **pt))
            C = mats[n]
            num2 = np.array([int(d[s]["normal_err"]) for s in pre], dtype=np.int64)
            den2 = np.array([int(d[s]["normal"]) for s in pre], dtype=np.int64)
            num3 = np.array([int(d[s]["q_total"]) + int(d[s]["v_total"]) for s in pre], dtype=np.int64)
            den3 = np.array([int(d[s]["calls"]) for s in pre], dtype=np.int64)
            lo2, hi2, z2 = ratio_ci(C, num2, den2, 1.0, BS["pct"])
            lo3, hi3, z3 = ratio_ci(C, num3, den3, 1000.0, BS["pct"])
            sub_pts = []
            for j, ss in enumerate(subsets[n], start=1):
                sp = point(d, ss)
                sub_pts.append(sp)
                res_rows.append(dict(dataset=ds, cell=cell, cell_e013=c13, method=m, n=n, scheme="subset",
                                     subset_id=j, seeds_first=ss[0], seeds_last=ss[-1], **sp))
            srow = {"dataset": ds, "cell": cell, "cell_e013": c13, "method": m, "n": n,
                    "prefix_N1": pt["N1"], "prefix_N2": pt["N2"], "prefix_N2_ci_lo": lo2, "prefix_N2_ci_hi": hi2,
                    "prefix_N2_ci_width": (hi2 - lo2) if lo2 is not None else None,
                    "prefix_N3": pt["N3"], "prefix_N3_ci_lo": lo3, "prefix_N3_ci_hi": hi3,
                    "prefix_N3_ci_width": (hi3 - lo3) if lo3 is not None else None,
                    "ci_zero_den_resamples": z2 + z3, "ci_matrix": "Random(%d) %dx%d" % (BS["seed"], BS["resamples"], n)}
            for key in ("N1", "N2", "N3"):
                arr = np.array([sp[key] for sp in sub_pts], dtype=np.float64)
                for p_, tag in zip(Bc["subset_pct"], ("p2.5", "p50", "p97.5")):
                    srow["subset_%s_%s" % (key, tag.replace(".", "_"))] = float(np.percentile(arr, p_))
            srow["subsets"] = len(sub_pts)
            sum_rows.append(srow)
    RES_COLS = ["dataset", "cell", "cell_e013", "method", "n", "scheme", "subset_id", "seeds_first", "seeds_last",
                "N1", "N2_num", "N2_den", "N2", "N3_num", "calls", "N3"]
    write_csv(os.path.join(out, "results.csv"), RES_COLS, res_rows)
    SUM_COLS = ["dataset", "cell", "cell_e013", "method", "n", "prefix_N1", "prefix_N2", "prefix_N2_ci_lo",
                "prefix_N2_ci_hi", "prefix_N2_ci_width", "prefix_N3", "prefix_N3_ci_lo", "prefix_N3_ci_hi",
                "prefix_N3_ci_width", "ci_zero_den_resamples", "ci_matrix", "subsets"] + \
               ["subset_%s_%s" % (k, t) for k in ("N1", "N2", "N3") for t in ("p2_5", "p50", "p97_5")]
    write_csv(os.path.join(out, "summary.csv"), SUM_COLS, sum_rows)
    log("B: results.csv %d rows · summary.csv %d rows" % (len(res_rows), len(sum_rows)))

    # ---- C. N2 cause split (E013)
    C_rows = []
    bad_rows = 0
    for (part, cell, m), rows in G13.items():
        sums = {c: sum(int(r[c]) for r in rows) for c in cfg["C"]["columns"]}
        mism = [r for r in rows if int(r["normal_err_block"]) + int(r["normal_err_timeout"]) != int(r["normal_err"])]
        bad_rows += len(mism)
        row = {"cell": cell, "method": m, "runs": len(rows)}
        row.update(sums)
        row["residual_err_minus_block_minus_timeout"] = sums["normal_err"] - sums["normal_err_block"] - sums["normal_err_timeout"]
        row["rows_block_plus_timeout_ne_err"] = len(mism)
        row["rows_block_plus_timeout_ne_err_seeds"] = ";".join(r["seed"] for r in mism)
        C_rows.append(row)
    C_COLS = ["cell", "method", "runs"] + cfg["C"]["columns"] + ["residual_err_minus_block_minus_timeout",
                                                                 "rows_block_plus_timeout_ne_err",
                                                                 "rows_block_plus_timeout_ne_err_seeds"]
    write_csv(os.path.join(out, "n2_causes.csv"), C_COLS, C_rows)
    cat = [
        {"category": "hold timeout (보류 시간 초과)", "source": "normal_err_timeout", "status": "measured (E013)"},
        {"category": "stale-certificate rejection (묵은 인증서 거부)", "source": "normal_err_timeout",
         "status": "same event as hold timeout (P7-E015 code/freshgate/core.py 153-154: DEFER 'fresh' -> timeout; author classification)"},
        {"category": "interference with normal update (정상 갱신 간섭)", "source": "upd_err", "status": "measured (E013)"},
        {"category": "decision-maker misjudgment (판정 주체 오판)", "source": "-", "status": "not in model (측정 안 함)"},
        {"category": "unreachable-registry rejection (불통 거부)", "source": "-", "status": "P7-E022 (not in this run)"},
        {"category": "block (차단)", "source": "normal_err_block", "status": "column as is"},
        {"category": "sibling (형제)", "source": "sib_err", "status": "column as is; overlap with upd_err not confirmed (P7-E002 README I-14)"},
        {"category": "wrongful revocation block", "source": "wrongful_rev_blocks", "status": "column as is"},
    ]
    write_csv(os.path.join(out, "n2_categories.csv"), ["category", "source", "status"], cat)
    log("C: n2_causes.csv %d rows · rows with block + timeout != normal_err: %d" % (len(C_rows), bad_rows))

    # ---- D. old-number arrival / monotonicity: not available; catch-up counts
    D_rows = []
    g16 = {}
    for r in R16:
        if ok_row(r, "attempts"):
            g16.setdefault((r["mode"], r["cell"], r["method"]), []).append(r)
    for (mode, cell, m), rows in g16.items():
        for col in cfg["D"]["e016_columns"]:
            D_rows.append({"source": "E016", "mode": mode, "cell": cell, "method": m, "runs": len(rows),
                           "column": col, "sum": sum(int(r[col]) for r in rows),
                           "runs_gt0": sum(1 for r in rows if int(r[col]) > 0),
                           "old_number_arrival": "not available", "monotonicity": "not available"})
    for ds, G in (("E018_S", G18S), ("E018_I", G18I)):
        for (part, cell, m), rows in G.items():
            for col in cfg["D"]["e018_columns"]:
                D_rows.append({"source": ds, "mode": part, "cell": cell, "method": m, "runs": len(rows),
                               "column": col, "sum": sum(int(r[col]) for r in rows),
                               "runs_gt0": sum(1 for r in rows if int(r[col]) > 0),
                               "old_number_arrival": "not available", "monotonicity": "not available"})
    D_rows.append({"source": "E013/E014", "mode": "cumulative", "cell": "all", "method": "all", "runs": "",
                   "column": "-", "sum": "", "runs_gt0": "",
                   "old_number_arrival": "not applicable (cumulative certificate, no catch-up)",
                   "monotonicity": "not available"})
    write_csv(os.path.join(out, "catchup_counts.csv"),
              ["source", "mode", "cell", "method", "runs", "column", "sum", "runs_gt0", "old_number_arrival",
               "monotonicity"], D_rows)
    log("D: catchup_counts.csv %d rows (old-number arrival: not available)" % len(D_rows))

    # ---- harness 2: recomputed values = original summary.csv
    hrows, stats = [], {}
    raw13 = {}
    for r in R13:
        raw13.setdefault((r["cell"], r["method"]), []).append(r)
    for o in S13:
        rows = raw13[(o["cell"], o["method"])]
        compare_vals("E013", "%s/%s" % (o["cell"], o["method"]), o, e12_summary_values(rows, int(o["L"]), Delta, False),
                     hrows, stats)
    raw14 = {}
    for r in R14:
        raw14.setdefault((r["cell"], r["method"]), []).append(r)
    for o in S14:
        rows = raw14[(o["cell"], o["method"])]
        compare_vals("E014", "%s/%s" % (o["cell"], o["method"]), o, e12_summary_values(rows, int(o["L"]), Delta, True),
                     hrows, stats)
    raw16 = {}
    for r in R16:
        raw16.setdefault((r["mode"], r["cell"], r["method"]), []).append(r)
    for o in S16:
        rows = raw16[(o["mode"], o["cell"], o["method"])]
        compare_vals("E016", "%s/%s/%s" % (o["mode"], o["cell"], o["method"]), o, e16_summary_values(rows), hrows, stats)
    raw18 = {}
    for r in R18:
        raw18.setdefault((r["part"], r["cell"], r["method"]), []).append(r)
    for o in S18:
        if o["group"] not in ("S_chain_sim_seq", "I_impl"):
            continue
        rows = raw18[(o["part"], o["cell"], o["method"])]
        compare_vals("E018_%s" % o["part"], "%s/%s/%s" % (o["group"], o["cell"], o["method"]), o,
                     e18_summary_values(rows, Delta), hrows, stats)
    # re-aggregated A / B values themselves against the original summary columns
    s13 = {(o["cell"], o["method"]): o for o in S13}
    s14 = {(o["cell"], o["method"]): o for o in S14}
    s18 = {(o["part"], o["cell"], o["method"]): o for o in S18 if o["group"] in ("S_chain_sim_seq", "I_impl")}
    for a in A_rows:
        if a["dataset"] in ("E013", "E014"):
            o = (s13 if a["dataset"] == "E013" else s14)[(a["cell"], a["method"])]
            rec = {"N1": str(a["run_max"]), "N1_event_p50": str(a["event_median"]), "N1_event_p95": str(a["event_p95"]),
                   "N1_event_mean": str(a["event_mean"])}
        else:
            o = s18[(a["part"], a["cell"], a["method"])]
            rec = {"N1": str(a["run_max"]), "N1_run_p50": str(a["run_median"]), "N1_run_p95": str(a["run_p95"]),
                   "N1_event_p50": str(a["event_median"]), "N1_event_p95": str(a["event_p95"])}
        compare_vals("A_" + a["dataset"], "%s/%s" % (a["cell"], a["method"]), o, rec, hrows, stats)
    for b in sum_rows:
        if b["n"] != 200:
            continue
        if b["dataset"] == "E013":
            o = s13[(b["cell"], b["method"])]
            rec = {"N1": str(b["prefix_N1"]), "N2": str(b["prefix_N2"]), "N3_full": str(b["prefix_N3"])}
        else:
            o = s18[("S", b["cell"], b["method"])]
            rec = {"N1": str(b["prefix_N1"]), "N2": "%.6f" % b["prefix_N2"], "N3_full_per1000": "%.6f" % b["prefix_N3"]}
        compare_vals("B200_" + b["dataset"], "%s/%s" % (b["cell"], b["method"]), o, rec, hrows, stats)
    write_csv(os.path.join(out, "harness_check.csv"), ["source", "key", "column", "original", "recomputed", "equal"], hrows)
    all_eq = True
    for src, st in stats.items():
        log("harness summary %-10s compared %d · equal %d · original empty %d · column absent %d" % (
            src, st["compared"], st["equal"], st["orig_empty"], st["orig_missing_col"]))
        all_eq &= st["compared"] == st["equal"]
    log("harness: input sha256 %s · recomputed = original summary %s" % ("OK" if sha_ok else "MISMATCH",
                                                                      "OK" if all_eq else "MISMATCH"))
    if not all_eq:
        log("HARNESS INVALID: recomputed value differs from original summary.csv (see harness_check.csv equal = 0)")
    log("P7-E025 end %s" % datetime.now().isoformat(timespec="seconds"))
    return 0 if all_eq else 3


if __name__ == "__main__":
    sys.exit(main())
