#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E032 (B08a): POST HOC sensitivity analysis of P7-E029 -- one more epoch certificate after T.

Registration: 연구/P7_MCP도구신선도/01_B08a_사후민감도.md v1 (commit 61a8cad7) 2절 D-1 · 3절 · 4절; #ND-6a = A.
This is NOT a preregistered analysis and produces NO verdict. The registered H11 verdict stays with P7-E029.

Only change against P7-E029: sims/sim_e032.py = sim_e029.py with the sign loop (374) and the chained periodic-fetch
loop (379) bounded by T + L instead of T. Everything else (cells, methods, seeds, constants, workload, metrics,
bootstrap, eps) is P7-E029. The part-S runner, row format, summary, bootstrap, paired comparison and invariant code
below are copied from ../P7-E029/run.py (sha256 88caf8f9c59b...). Part Q, R1, R2, R3 are not run (B08a 3절).

Steps (single process, fixed order):
  V-1  string diff sim_e032.py vs ../P7-E029/sims/sim_e029.py == lines 374, 379 only
  I-1  add_evasion(offset 1) of sim_e032 == add_evasion of sim_e018 (byte copy), seeds 1-200
  S    9 cells x 14 methods x seeds 1-200
  V-2  calls · ev_calls · revoked_calls equal to P7-E029 results.csv on every (cell, method, seed)
  V-3  rows of (c1) · (c2) · (d) byte-identical to P7-E029 results.csv
  A    summary · CI · compare_EF · invariants I-2..I-6 (V-4) · V-5 · tables J-1 · J-2 · E032-diff · classification
Usage: python -B run.py --config config.yaml      (Python 3.10.11 + numpy 2.2.6; no install)
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


# ----------------------------------------------------------------- helpers (P7-E029 run.py)
def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    with open(p, "rb") as fh:
        return sha_bytes(fh.read())


def P(rel):
    return os.path.normpath(os.path.join(HERE, rel))


def load_mod(name, rel, sha):
    path = P(rel)
    got = sha_file(path)
    if got != sha:
        raise RuntimeError("%s sha256 %s != config %s" % (path, got, sha))
    spec = importlib.util.spec_from_file_location("p7e032_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def q_near(vals, q):
    if not vals:
        return None
    v = sorted(vals)
    return v[max(0, math.ceil(q * len(v)) - 1)]


class Logger:
    def __init__(self, path):
        self.fh = open(path, "w", encoding="utf-8", newline="\n")

    def __call__(self, msg):
        try:
            print(msg, flush=True)
        except UnicodeEncodeError:
            print(msg.encode("ascii", "backslashreplace").decode("ascii"), flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


E6_Q = ["q_cert", "q_status", "q_ts", "q_snap", "q_targets", "q_crl", "q_pp"]
E6_V = ["v_cert", "v_status", "v_ts", "v_snap", "v_targets", "v_crl", "v_pp", "v_toolsig"]

# ----------------------------------------------------------------- part S (P7-E029 run.py, unchanged)
CERT_METHODS = ("P", "P_fix", "e", "EF_M1", "EF_M2r", "EF_M2a", "EF_M2mr", "EF_M2ma", "EF_M1_M2r", "EF_M1_M2mr")
RES_HEAD = ["part", "cell", "nd", "offset", "L", "d", "g", "r", "p_late", "dist", "method", "seed", "status", "attempts"]
RES_MET = ["calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "upd_normal", "upd_err",
           "sib_normal", "sib_err", "revoked_calls", "revoked_allowed", "N1_run", "n1_events", "q_total", "v_total",
           "messages"] + E6_Q + E6_V + \
          ["held", "wrongful_rev_blocks", "ev_calls", "ev_allowed", "ev_window_run", "ev_windows", "catchup_queries",
           "catchup_certs", "q_normal", "q_err", "nq_normal", "nq_err", "q_normal_noev", "q_err_noev", "nd_allow_after",
           "m2hold_q_n", "m2hold_nq_n", "m2hold_q_lens", "m2hold_nq_lens", "v_toolsig_init"]
RES_COLS = RES_HEAD + RES_MET


def run_one(mod, method, cp, W, seed, offset, evasion=True):
    wl = mod.gen_workload(seed, W, cp["g"])
    if evasion:
        wl = mod.add_evasion(wl, offset)
    mod.RTUF = (method == "b_plus")
    try:
        out = mod.Sim(method, cp, wl, seed).run()
    finally:
        mod.RTUF = False
    return out


def res_row(part, cell, cp, method, seed, status, attempts, out):
    row = {"part": part, "cell": cell, "nd": cp["nd"], "offset": cp["offset"], "L": cp["L"], "d": cp["d"],
           "g": cp["g"], "r": cp["r"], "p_late": cp["p_late"], "dist": cp["dist"], "method": method, "seed": seed,
           "status": status, "attempts": attempts}
    if out is not None:
        for k in RES_MET:
            if k == "v_toolsig_init":
                row[k] = out["_x_v_toolsig_init"]
            elif k == "nd_allow_after" and method not in CERT_METHODS:
                row[k] = "NA"
            else:
                row[k] = out[k]
    return row


def write_csv(out, name, cols, rows, crlf=False):
    with open(os.path.join(out, name), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\r\n" if crlf else "\n")
        w.writerow(cols)
        for r in rows:
            if isinstance(r, dict):
                w.writerow(["" if r.get(c) is None else r.get(c, "") for c in cols])
            else:
                w.writerow(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=None, help="output directory (default: this folder)")
    ap.add_argument("--seeds", default=None, help="smoke only: comma list overriding config seeds")
    args = ap.parse_args()
    out = os.path.abspath(args.out) if args.out else HERE
    os.makedirs(out, exist_ok=True)
    log = Logger(os.path.join(out, "log.txt"))
    log("P7-E032 start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    try:
        _main(args, out, log)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E032 end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E032 end %s" % datetime.now().isoformat(timespec="seconds"))


def _main(args, out, log):
    import numpy as np
    cfgp = P(args.config)
    cfg = load_config(cfgp)
    smoke = args.seeds is not None
    if smoke:
        cfg["seeds"] = [int(s) for s in args.seeds.split(",")]
        log("SMOKE: seeds overridden by --seeds %s (not a design run)" % args.seeds)
    seeds = cfg["seeds"]
    log("config %s sha256 %s · run.py sha256 %s · python %s · numpy %s" % (
        args.config, sha_file(cfgp), sha_file(os.path.abspath(__file__)), sys.version.split()[0], np.__version__))
    log("POST HOC sensitivity analysis (B08a). No verdict is produced; the registered H11 verdict is P7-E029's.")
    F, I = cfg["files"], cfg["inputs"]
    bad = []
    for k in list(F) + list(I):
        D = F if k in F else I
        if k.endswith("_sha256"):
            continue
        got = sha_file(P(D[k]))
        ok = got == D[k + "_sha256"]
        log("file %s %s sha256 %s (config %s) %s" % (k, D[k], got, D[k + "_sha256"], "OK" if ok else "MISMATCH"))
        if not ok:
            bad.append(k)
    if bad:
        raise RuntimeError("fixed-file sha256 mismatch: %s" % bad)

    # ---------------- V-1: diff of the simulator = lines 374 and 379 only
    with open(P(F["sim_e032"]), "rb") as fh:
        la = fh.read().split(b"\n")
    with open(P(I["e029_sim"]), "rb") as fh:
        lb = fh.read().split(b"\n")
    diff_lines = [i + 1 for i in range(max(len(la), len(lb)))
                  if (la[i] if i < len(la) else None) != (lb[i] if i < len(lb) else None)]
    v1_ok = len(la) == len(lb) and diff_lines == cfg["v1_changed_lines"] and all(
        b"P7-E032 (B08a D-1)" in la[i - 1] and la[i - 1].lstrip().startswith(b"while k * L < T + L:")
        and lb[i - 1].strip() == b"while k * L < T:" for i in diff_lines)
    log("V-1 sim_e032.py vs P7-E029 sim_e029.py: lines %d / %d, differing lines %s -> %s" % (
        len(la), len(lb), diff_lines, "PASS" if v1_ok else "FAIL"))
    for i in diff_lines:
        log("V-1   line %d: E029 %r -> E032 %r" % (i, lb[i - 1].decode("utf-8"), la[i - 1].decode("utf-8")))

    sim = load_mod("sim_e032", F["sim_e032"], F["sim_e032_sha256"])
    orig = load_mod("sim_e018", F["sim_e018"], F["sim_e018_sha256"])
    canon = load_mod("canon", F["canon"], F["canon_sha256"])
    sim.ObsSim.cbytes = staticmethod(canon.cbytes)
    W = cfg["workload"]
    C = cfg["consts"]
    inv = []

    # ---------------- I-1 (part of V-4)
    i1_eq = 0
    for s in seeds:
        wl = orig.gen_workload(s, W, cfg["main_cell"]["g"])
        a = json.dumps(orig.add_evasion(wl), sort_keys=True)
        b = json.dumps(sim.add_evasion(sim.gen_workload(s, W, cfg["main_cell"]["g"]), 1), sort_keys=True)
        i1_eq += int(a == b)
    inv.append(("I-1", "seeds %d-%d g %d" % (seeds[0], seeds[-1], cfg["main_cell"]["g"]), i1_eq, len(seeds),
                i1_eq == len(seeds)))
    log("I-1 add_evasion(offset 1) == original: %d/%d seeds" % (i1_eq, len(seeds)))

    # ---------------- part S
    cells = []
    for ce in cfg["cells"]:
        cp = {"L": C["L"], "d": C["d"], "g": C["g"], "r": ce["r"], "p_late": C["p_late"], "dist": C["dist"],
              "Delta": C["Delta"], "rho": C["rho"], "T": C["T"], "warm": C["warm"],
              "late_max_mult": C["late_max_mult"], "nd": ce["nd"], "offset": ce["offset"]}
        cells.append((ce["cell"], ce["kind"], cp))
    methods = cfg["methods"]
    rows = []
    results = {}
    n_first_fail = n_retry_ok = n_missing = 0
    total = len(cells) * len(methods) * len(seeds)
    done = 0
    log("part S: %d cells x %d methods x %d seeds = %d runs" % (len(cells), len(methods), len(seeds), total))
    for (cid, kind, cp) in cells:
        for method in methods:
            for s in seeds:
                got = None
                for attempt in (1, 2):
                    try:
                        o = run_one(sim, method, cp, W, s, cp["offset"])
                        got = (o, attempt)
                        break
                    except Exception:
                        log("ERROR S %s %s seed %d attempt %d\n%s" % (cid, method, s, attempt, traceback.format_exc()))
                        rows.append(res_row("S", cid, cp, method, s, "first_fail" if attempt == 1 else "retry_fail",
                                            attempt, None))
                        if attempt == 1:
                            n_first_fail += 1
                if got is None:
                    n_missing += 1
                    results[(cid, method, s)] = None
                else:
                    o, attempt = got
                    o["status"] = "ok" if attempt == 1 else "retry_ok"
                    o["attempts"] = attempt
                    n_retry_ok += int(attempt == 2)
                    rows.append(res_row("S", cid, cp, method, s, o["status"], attempt, o))
                    results[(cid, method, s)] = o
                done += 1
                if done % 2000 == 0 or done == total:
                    log("part S progress %d/%d (%s, wall clock bookkeeping only)" % (
                        done, total, datetime.now().isoformat(timespec="seconds")))
    write_csv(out, "results.csv", RES_COLS, rows)
    log("results.csv rows %d · first-attempt failures %d · retry ok %d · missing %d" % (
        len(rows), n_first_fail, n_retry_ok, n_missing))

    # ---------------- V-2 / V-3 against P7-E029 results.csv
    def keyed_lines(path):
        with open(path, encoding="utf-8", newline="") as fh:
            txt = fh.read()
        lines = txt.split("\n")
        hdr = lines[0]
        d = {}
        for ln in lines[1:]:
            if not ln:
                continue
            f = next(csv.reader([ln]))
            d[(f[1], f[10], int(f[11]))] = (ln, f)
        return hdr, d
    hdr29, e29 = keyed_lines(P(I["e029_results"]))
    hdr32, e32 = keyed_lines(os.path.join(out, "results.csv"))
    hdr_ok = hdr29 == hdr32
    cols = hdr32.split(",")
    vcols = [cols.index(c) for c in cfg["v2_columns"]]
    v2_n = v2_eq = v3_n = v3_eq = 0
    vrows = []
    for (cid, kind, cp) in cells:
        for m in methods:
            for s in seeds:
                a, b = e29.get((cid, m, s)), e32.get((cid, m, s))
                eq2 = int(a is not None and b is not None and all(a[1][j] == b[1][j] for j in vcols))
                v2_n += 1; v2_eq += eq2
                eq3 = ""
                if m in cfg["v3_methods"]:
                    eq3 = int(a is not None and b is not None and a[0] == b[0])
                    v3_n += 1; v3_eq += eq3
                if not eq2 or eq3 == 0:
                    vrows.append([cid, m, s, eq2, eq3])
    v2_ok = hdr_ok and v2_n == v2_eq and v2_n == total
    v3_ok = hdr_ok and v3_n == v3_eq and v3_n == len(cells) * len(cfg["v3_methods"]) * len(seeds)
    log("V-2 calls · ev_calls · revoked_calls == P7-E029 (header same %s): %d/%d -> %s" % (
        hdr_ok, v2_eq, v2_n, "PASS" if v2_ok else "FAIL"))
    log("V-3 rows of %s byte-identical to P7-E029: %d/%d -> %s" % (
        cfg["v3_methods"], v3_eq, v3_n, "PASS" if v3_ok else "FAIL"))
    write_csv(out, "v23_mismatch.csv", ["cell", "method", "seed", "v2_equal", "v3_equal"], vrows)

    analyse(cfg, out, log, cells, methods, seeds, results, rows, inv, np, v1_ok, v2_ok, v3_ok, n_first_fail,
            n_retry_ok, n_missing, smoke, (v2_eq, v2_n), (v3_eq, v3_n))


def fnum(x):
    if x is None or x == "" or x == "NA":
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def analyse(cfg, out, log, cells, methods, seeds, results, rows, inv, np, v1_ok, v2_ok, v3_ok, n_first_fail,
            n_retry_ok, n_missing, partial, v2c, v3c):
    C = cfg["consts"]
    Lpd = C["L"] + C["d"]
    e2, e3 = cfg["eps2"], cfg["eps3"]
    sidx = {s: i for i, s in enumerate(seeds)}

    def ratio(a, b):
        return a / b if b else None

    # ---------------- summary (P7-E029 run.py, unchanged)
    summ = {}
    per = {}
    for (cid, kind, cp) in cells:
        for m in methods:
            outs = [results[(cid, m, s)] for s in seeds]
            ok = [o for o in outs if o is not None]
            S = {"cell": cid, "kind": kind, "nd": cp["nd"], "offset": cp["offset"], "r": cp["r"], "method": m,
                 "runs_planned": len(seeds), "runs_ok": len(ok), "runs_missing": len(outs) - len(ok)}
            if ok:
                n = lambda k: sum(o[k] for o in ok)  # noqa: E731
                evw = [int(x) for o in ok for x in o["ev_windows"].split(";") if x != ""]
                n1e = [int(x) for o in ok for x in o["n1_events"].split(";") if x != ""]
                hq = [int(x) for o in ok for x in o["m2hold_q_lens"].split(";") if x != ""]
                hn = [int(x) for o in ok for x in o["m2hold_nq_lens"].split(";") if x != ""]
                calls = n("calls")
                full = n("q_total") + n("v_total")
                S.update({
                    "ND_calls": n("ev_calls"), "ND_allow": n("ev_allowed"),
                    "ND_win": max(o["ev_window_run"] for o in ok),
                    "ND_win_event_p50": q_near(evw, 0.5), "ND_win_event_p95": q_near(evw, 0.95),
                    "ND_allow_after": n("nd_allow_after") if m in CERT_METHODS else "NA",
                    "N1": max(o["N1_run"] for o in ok), "N1_event_p50": q_near(n1e, 0.5),
                    "N1_event_p95": q_near(n1e, 0.95), "L_plus_d": Lpd,
                    "N2": ratio(n("normal_err"), n("normal")), "N2_num": n("normal_err"), "N2_den": n("normal"),
                    "N2_q": ratio(n("q_err"), n("q_normal")), "N2_q_num": n("q_err"), "N2_q_den": n("q_normal"),
                    "N2_q_normal": ratio(n("q_err_noev"), n("q_normal_noev")), "N2_q_normal_num": n("q_err_noev"),
                    "N2_q_normal_den": n("q_normal_noev"),
                    "N2_nq": ratio(n("nq_err"), n("nq_normal")), "N2_nq_num": n("nq_err"), "N2_nq_den": n("nq_normal"),
                    "N2_block": n("normal_err_block"), "N2_timeout": n("normal_err_timeout"),
                    "hold_m2_q_n": len(hq), "hold_m2_q_p50": q_near(hq, 0.5), "hold_m2_q_p95": q_near(hq, 0.95),
                    "hold_m2_q_max": max(hq) if hq else None,
                    "hold_m2_nq_n": len(hn), "hold_m2_nq_p50": q_near(hn, 0.5), "hold_m2_nq_p95": q_near(hn, 0.95),
                    "hold_m2_nq_max": max(hn) if hn else None,
                    "N3_full": 1000.0 * full / calls if calls else None,
                    "N3_core": 1000.0 * (full - n("v_toolsig")) / calls if calls else None,
                    "calls": calls, "held": n("held"), "wrongful_rev_blocks": n("wrongful_rev_blocks"),
                    "revoked_calls": n("revoked_calls"), "revoked_allowed": n("revoked_allowed"),
                    "catchup_queries": n("catchup_queries"), "catchup_certs": n("catchup_certs")})
            summ[(cid, m)] = S
            if len(ok) == len(seeds):
                arr = np.zeros((len(seeds), 12), dtype=np.int64)
                for s in seeds:
                    o = results[(cid, m, s)]
                    full = o["q_total"] + o["v_total"]
                    arr[sidx[s]] = [o["ev_allowed"], o["normal_err"], o["normal"], o["q_err"], o["q_normal"],
                                    o["q_err_noev"], o["q_normal_noev"], o["nq_err"], o["nq_normal"], full,
                                    full - o["v_toolsig"], o["calls"]]
                per[(cid, m)] = arr
    SCOLS = ["cell", "kind", "nd", "offset", "r", "method", "runs_planned", "runs_ok", "runs_missing",
             "ND_calls", "ND_allow", "ND_win", "ND_win_event_p50", "ND_win_event_p95", "ND_allow_after", "N1",
             "N1_event_p50", "N1_event_p95", "L_plus_d", "N2", "N2_num", "N2_den", "N2_q", "N2_q_num", "N2_q_den",
             "N2_q_normal", "N2_q_normal_num", "N2_q_normal_den", "N2_nq", "N2_nq_num", "N2_nq_den", "N2_block",
             "N2_timeout", "hold_m2_q_n", "hold_m2_q_p50", "hold_m2_q_p95", "hold_m2_q_max", "hold_m2_nq_n",
             "hold_m2_nq_p50", "hold_m2_nq_p95", "hold_m2_nq_max", "N3_full", "N3_core", "calls", "held",
             "wrongful_rev_blocks", "revoked_calls", "revoked_allowed", "catchup_queries", "catchup_certs"]
    write_csv(out, "summary.csv", SCOLS, [summ[(cid, m)] for (cid, _k, _c) in cells for m in methods])

    # ---------------- bootstrap (P7-E029 run.py, unchanged)
    BS = cfg["bootstrap"]
    brng = random.Random(BS["seed"])
    nS = len(seeds)
    Cm = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            Cm[b, brng.randrange(nS)] += 1

    def div(a, b):
        a = a.astype(float); b = b.astype(float)
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(b > 0, a / np.where(b > 0, b, 1.0), np.nan)
    boot = {}
    for k, arr in per.items():
        Sm = Cm @ arr
        boot[k] = {"ND_allow": Sm[:, 0].astype(float), "N2": div(Sm[:, 1], Sm[:, 2]), "N2_q": div(Sm[:, 3], Sm[:, 4]),
                   "N2_q_normal": div(Sm[:, 5], Sm[:, 6]), "N2_nq": div(Sm[:, 7], Sm[:, 8]),
                   "N3_full": 1000.0 * div(Sm[:, 9], Sm[:, 11]), "N3_core": 1000.0 * div(Sm[:, 10], Sm[:, 11])}
    BMET = ["ND_allow", "N2", "N2_q", "N2_q_normal", "N2_nq", "N3_full", "N3_core"]

    def ci(x):
        nn = int(np.isnan(x).sum())
        if nn == len(x):
            return None, None, nn
        lo, hi = np.nanpercentile(x, [BS["ci_low_pct"], BS["ci_high_pct"]])
        return float(lo), float(hi), nn
    ci_rows = []
    for (cid, _k, _c) in cells:
        for m in methods:
            for met in BMET:
                if (cid, m) in boot:
                    lo, hi, nn = ci(boot[(cid, m)][met])
                else:
                    lo, hi, nn = None, None, ""
                ci_rows.append([cid, m, met, summ[(cid, m)].get(met), lo, hi, nn])
    write_csv(out, "ci.csv", ["cell", "method", "metric", "point", "ci_lo", "ci_hi", "resamples_undefined"], ci_rows)

    # ---------------- paired comparison with EF (P7-E029 run.py, unchanged)
    cmp_rows = []
    cmp = {}
    for (cid, _k, _c) in cells:
        for m in methods:
            if m == "P_fix" or (cid, m) not in boot or (cid, "P_fix") not in boot:
                continue
            bm, bf = boot[(cid, m)], boot[(cid, "P_fix")]
            sm, sf = summ[(cid, m)], summ[(cid, "P_fix")]
            for met in BMET:
                if met in ("N3_full", "N3_core"):
                    pt = sm[met] / sf[met] - 1.0
                    lo, hi, nn = ci(bm[met] / bf[met] - 1.0)
                    eps = e3; kind = "relative"
                else:
                    a, b = sm[met], sf[met]
                    pt = None if a is None or b is None else a - b
                    lo, hi, nn = ci(bm[met] - bf[met])
                    eps = e2 if met.startswith("N2") else None; kind = "absolute"
                if eps is None or lo is None:
                    claim = "report only" if eps is None else "undefined"
                elif lo > eps:
                    claim = "larger than EF"
                elif hi < -eps:
                    claim = "smaller than EF"
                else:
                    claim = "not distinguished"
                row = [cid, m, met, kind, pt, lo, hi, eps if eps is not None else "", claim]
                cmp_rows.append(row)
                cmp[(cid, m, met)] = row
    write_csv(out, "compare_EF.csv", ["cell", "method", "metric", "diff_kind", "point_method_minus_EF", "ci_lo",
                                      "ci_hi", "eps", "claim"], cmp_rows)

    # ---------------- invariants I-2..I-6 (V-4; P7-E029 run.py, unchanged; P0-2 not rerun)
    rowmap = {}
    for r in rows:
        if r["status"] in ("ok", "retry_ok"):
            rowmap[(r["cell"], r["method"], r["seed"])] = r
    drop = {"cell", "nd", "method"}
    ncmp = [c for c in RES_COLS if c not in drop]

    def same(a, b):
        return a is not None and b is not None and all(str(a[c]) == str(b[c]) for c in ncmp)
    non_m1 = [m for m in methods if not m.startswith("EF_M1")]
    for (cid, kind, cp) in cells:
        if kind == "main" and cp["nd"] == "c":
            cx = cid[:-1] + "x"
            for m in non_m1:
                k = sum(1 for s in seeds if same(rowmap.get((cid, m, s)), rowmap.get((cx, m, s))))
                inv.append(("I-2", "%s vs %s / %s" % (cid, cx, m), k, len(seeds), k == len(seeds)))
        if cp["nd"] == "x":
            for a, b in (("EF_M1", "P_fix"), ("EF_M1_M2r", "EF_M2r"), ("EF_M1_M2mr", "EF_M2mr")):
                k = sum(1 for s in seeds if same(rowmap.get((cid, a, s)), rowmap.get((cid, b, s))))
                inv.append(("I-3", "%s / %s = %s" % (cid, a, b), k, len(seeds), k == len(seeds)))
        if kind == "main":
            for m in cfg["i4_methods"]:
                v = summ[(cid, m)].get("N1")
                inv.append(("I-4", "%s / %s N1" % (cid, m), v, Lpd, v is not None and v < Lpd))
        for m in methods:
            if m in ("c1", "d"):
                continue
            v = summ[(cid, m)].get("wrongful_rev_blocks")
            inv.append(("I-5", "%s / %s wrongful_rev_blocks" % (cid, m), v, 0, v == 0))
        for m in ("EF_M2r", "EF_M2mr"):
            v = summ[(cid, m)].get("ND_allow_after")
            inv.append(("I-6", "%s / %s ND_allow_after" % (cid, m), v, 0, v == 0))
    info = []
    for (cid, kind, cp) in cells:
        if kind == "main":
            for m in ("P", "e"):
                info.append(("I-4 info (not in the 8-method check)", "%s / %s N1" % (cid, m), summ[(cid, m)].get("N1"),
                             Lpd, summ[(cid, m)].get("N1") is not None and summ[(cid, m)].get("N1") < Lpd))
        for m in ("EF_M1_M2r", "EF_M1_M2mr"):
            info.append(("I-6 info", "%s / %s ND_allow_after" % (cid, m), summ[(cid, m)].get("ND_allow_after"), 0,
                         summ[(cid, m)].get("ND_allow_after") == 0))
    write_csv(out, "invariants.csv", ["check", "where", "value", "bound", "pass"],
              [list(x[:4]) + [int(bool(x[4]))] for x in inv] + [list(x[:4]) + [int(bool(x[4]))] for x in info])
    inv_fail = [x for x in inv if not x[4]]
    v4_ok = not inv_fail
    log("V-4 invariants I-1..I-6: %d checks, %d fail (+ %d information rows) -> %s" % (
        len(inv), len(inv_fail), len(info), "PASS" if v4_ok else "FAIL"))
    for x in inv_fail[:50]:
        log("INVARIANT FAIL %s" % (x,))
    v5_ok = n_missing == 0 and all(summ[k]["runs_missing"] == 0 for k in summ)
    log("V-5 missing %d · first-attempt failures %d · retry ok %d -> %s" % (
        n_missing, n_first_fail, n_retry_ok, "PASS" if v5_ok else "FAIL"))

    # ---------------- P7-E029 reference values (read only)
    I = cfg["inputs"]
    with open(P(I["e029_summary"]), encoding="utf-8", newline="") as fh:
        s29 = {(r["cell"], r["method"]): r for r in csv.DictReader(fh)}
    with open(P(I["e029_compare"]), encoding="utf-8", newline="") as fh:
        c29 = {(r["cell"], r["method"], r["metric"]): r for r in csv.DictReader(fh)}
    with open(os.path.join(out, "summary.csv"), encoding="utf-8", newline="") as fh:
        s32 = {(r["cell"], r["method"]): r for r in csv.DictReader(fh)}
    with open(os.path.join(out, "compare_EF.csv"), encoding="utf-8", newline="") as fh:
        c32 = {(r["cell"], r["method"], r["metric"]): r for r in csv.DictReader(fh)}
    main_c = [cid for (cid, k, cp) in cells if k == "main"]

    # ---------------- table J-1 (B08a 4-2): N2_nq - N2_nq(EF), E029 vs E032, main cells
    J1 = ["cell", "method", "N2_nq_EF_E029", "N2_nq_EF_E032", "diff_E029", "diff_ci_lo_E029", "diff_ci_hi_E029",
          "claim_E029", "diff_E032", "diff_ci_lo_E032", "diff_ci_hi_E032", "claim_E032"]
    j1 = []
    for c in main_c:
        for m in cfg["j_methods"]:
            a, b = c29[(c, m, "N2_nq")], c32[(c, m, "N2_nq")]
            j1.append([c, m, s29[(c, "P_fix")]["N2_nq"], s32[(c, "P_fix")]["N2_nq"],
                       a["point_method_minus_EF"], a["ci_lo"], a["ci_hi"], a["claim"],
                       b["point_method_minus_EF"], b["ci_lo"], b["ci_hi"], b["claim"]])
    write_csv(out, "table_J1.csv", J1, j1)

    # ---------------- table J-2 (B08a 4-2): auxiliary metrics, E029 vs E032 side by side (all 9 cells)
    J2M = ["N2", "N2_q", "N2_q_normal", "hold_m2_nq_n", "hold_m2_nq_p50", "hold_m2_nq_p95", "hold_m2_nq_max",
           "hold_m2_q_n", "hold_m2_q_p50", "hold_m2_q_p95", "hold_m2_q_max"]
    J2 = ["cell", "method"] + [x for mt in J2M for x in (mt + "_E029", mt + "_E032")]
    j2 = []
    for (cid, _k, _c) in cells:
        for m in cfg["j_methods"]:
            j2.append([cid, m] + [x for mt in J2M for x in (s29[(cid, m)][mt], s32[(cid, m)][mt])])
    write_csv(out, "table_J2.csv", J2, j2)

    # ---------------- table E032-diff (B08a 4-2): every summary.csv metric, 9 cells x 14 methods
    DM = SCOLS[6:]
    dd = []
    n_changed = 0
    for (cid, _k, _c) in cells:
        for m in methods:
            for mt in DM:
                a, b = s29[(cid, m)][mt], s32[(cid, m)][mt]
                fa, fb = fnum(a), fnum(b)
                ch = int(a != b)
                n_changed += ch
                dd.append([cid, m, mt, a, b, (fb - fa) if (fa is not None and fb is not None) else "", ch])
    write_csv(out, "table_E032_diff.csv", ["cell", "method", "metric", "E029", "E032", "E032_minus_E029", "changed"], dd)
    log("table_E032_diff.csv: %d (cell, method, metric) rows, %d changed" % (len(dd), n_changed))

    # ---------------- H11 formula applied to E032 values (observation, not a verdict)
    h11 = []
    for c in main_c:
        for m in cfg["h11_methods"]:
            a, b = summ[(c, m)].get("N2_nq"), summ[(c, "P_fix")].get("N2_nq")
            d = None if a is None or b is None else a - b
            h11.append({"cell": c, "method": m, "N2_nq": a, "N2_nq_EF": b, "diff": d,
                        "observation": "undefined" if d is None else
                        ("would exceed eps2" if abs(d) > e2 else "would not exceed eps2")})

    # ---------------- classification (B08a 4-3, fixed before the run)
    frac = cfg["class_threshold_fraction"]
    cl = []
    for c in main_c:
        for m in cfg["class_methods"]:
            d29 = fnum(c29[(c, m, "N2_nq")]["point_method_minus_EF"])
            d32 = fnum(c32[(c, m, "N2_nq")]["point_method_minus_EF"])
            lab = "confirmed" if d32 <= frac * d29 else "not confirmed"
            cl.append({"cell": c, "method": m, "delta_E029": d29, "delta_E032": d32, "half_delta_E029": frac * d29,
                       "label": lab})
    labs = set(x["label"] for x in cl)
    overall = ("end-of-horizon effect confirmed" if labs == {"confirmed"} else
               "end-of-horizon effect not confirmed" if labs == {"not confirmed"} else "mixed")
    per_method = {m: sorted(set(x["label"] for x in cl if x["method"] == m)) for m in cfg["class_methods"]}

    valid = v1_ok and v2_ok and v3_ok and v4_ok and v5_ok and not partial
    reasons = [n for n, ok in (("V-1", v1_ok), ("V-2", v2_ok), ("V-3", v3_ok), ("V-4", v4_ok), ("V-5", v5_ok))
               if not ok] + (["smoke / partial run"] if partial else [])
    oj = {"run_id": cfg["run_id"], "nature": "POST HOC sensitivity analysis; observation only, no verdict; the registered "
          "H11 verdict is P7-E029's and is not changed", "prereg": cfg["prereg"], "valid": valid,
          "invalid_reasons": reasons,
          "checks": {"V-1": v1_ok, "V-2": {"pass": v2_ok, "equal": v2c[0], "rows": v2c[1]},
                     "V-3": {"pass": v3_ok, "equal": v3c[0], "rows": v3c[1]},
                     "V-4": {"pass": v4_ok, "checks": len(inv), "failures": len(inv_fail)}, "V-5": v5_ok,
                     "V-6": "determinism rerun outside this process (README, v6_determinism.txt)"},
          "classification_rule": "per (main cell, method in %s): confirmed if delta_E032 <= %s * delta_E029; overall = "
                                 "confirmed / not confirmed if all agree, else mixed" % (cfg["class_methods"], frac),
          "classification_overall": overall, "classification_by_method": per_method, "classification_cells": cl,
          "H11_formula_applied_to_E032": {"rule": "|N2_nq(M2 variant) - N2_nq(EF)| > eps2 = %s" % e2, "cells": h11,
                                           "max_abs_diff": max((abs(x["diff"]) for x in h11 if x["diff"] is not None),
                                                               default=None)},
          "accounting": {"runs_planned_S": len(cells) * len(methods) * len(seeds), "first_attempt_failures": n_first_fail,
                         "retry_ok": n_retry_ok, "missing": n_missing, "excluded": 0},
          "e032_diff_changed_rows": n_changed, "bootstrap": cfg["bootstrap"], "eps2": e2, "eps3": e3}
    with open(os.path.join(out, "observation.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(oj, fh, ensure_ascii=False, indent=1)
    log("valid %s %s" % (valid, reasons))
    log("classification (B08a 4-3): %s · by method %s" % (overall, per_method))
    for x in cl:
        log("  %s %s delta E029 %s · E032 %s · half E029 %s -> %s" % (
            x["cell"], x["method"], x["delta_E029"], x["delta_E032"], x["half_delta_E029"], x["label"]))
    log("H11 formula on E032 values (observation): max |diff| %s; %s" % (
        oj["H11_formula_applied_to_E032"]["max_abs_diff"],
        sorted(set(x["observation"] for x in h11))))
    log("analysis done: summary.csv %d rows, ci.csv %d, compare_EF.csv %d, table_J1 %d, table_J2 %d, E032_diff %d" % (
        len(summ), len(ci_rows), len(cmp_rows), len(j1), len(j2), len(dd)))


if __name__ == "__main__":
    main()
