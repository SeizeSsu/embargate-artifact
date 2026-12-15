#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E41 parts K, K-ref, F and F-ref: the adopted recovery configuration RC300w without faults (48 cells) and
under range-response faults F1a / F1b / F1c / F2 (E034 definitions), in one implementation.

Registration: 01_B13_사전등록.md v1 (commit c0bbdfc2), 0절, 4-2절, 5절, 6절, 8절.
Author decisions: RC300w; part P included (NOT run by this driver).

Harness: E34. run_e034.py is a byte copy of E34/run.py; this driver imports run_one, stale_intervals,
first_after and pct from it and edits nothing. code/freshgate, code/e021h.py and code/e034h.py are byte copies of
E34/code (sha256 checked at start against config.yaml). The E34 main() cannot be used because it hard-codes
its 21 (condition, method) pairs (README "구현 선택" E41-01). Logical ticks only; no wall-clock value enters a metric
or a verdict.

Usage:
  python -B run.py --config config.yaml                          parts K, Kref, F, Fref, then analysis
  python -B run.py --config config.yaml --out DIR --seeds 1,2    smoke test into another folder (numbers discarded)
  python -B run.py --config config.yaml --analyse-only           re-run the analysis on the parts/ folder
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import csv  # noqa: E402
import gzip  # noqa: E402
import hashlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import shutil  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_e034 as E  # noqa: E402  (inserts HERE/code into sys.path; byte copy of E34/run.py)
from freshgate import evlog  # noqa: E402

EXTRA_COLS = ["part", "m_calls_warm", "m_normal", "m_normal_err", "m_q_total", "m_v_total", "m_v_toolsig",
              "n3_full_count", "n3_core_count", "m_held", "range_bytes_all"]
RES_COLS = E.RES_COLS + EXTRA_COLS
HOST_COLS = E.HOST_COLS


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))


def sha_file(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def csv_text(cols, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([r.get(c, "") for c in cols])
    return buf.getvalue()


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def i0(v):
    return int(v) if v not in ("", None) else 0


class Logger:
    def __init__(self, path):
        self.fh = open(path, "a", encoding="utf-8", newline="\n")

    def __call__(self, msg):
        print(msg, flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


# ------------------------------------------------------------------ one job (a seed chunk of one part / cond / cell)
def job(args):
    cfg, part, tag, cond, method, cell_id, seeds, pdir_root = args
    random.seed(cfg["global_random_seed"])            # same guard as E34 job(); the harness draws from its own RNGs
    hcfg = {"workload": cfg["workload"], "consts": cfg["consts"], "cells": cfg["cells"]}
    W = cfg["workload"]; consts = cfg["consts"]
    pdir = os.path.join(pdir_root, tag)
    os.makedirs(pdir, exist_ok=True)
    ckpt_dir = os.path.join(pdir_root, "_ckpt", tag)
    rows, retry, hrows = [], [], []
    lg = io.BytesIO(); gl = gzip.GzipFile(fileobj=lg, mode="wb", mtime=0)
    for seed in seeds:
        for attempt in (1, 2):
            try:
                row, hr, _ktr, lb = E.run_one(hcfg, cond, method, cell_id, seed, ckpt_dir)
                row["attempt"] = attempt
                row["part"] = part
                if lb:
                    # README E41-03: the harness's own metric function on the same log (no new definition)
                    met, _f, _fin, _c = evlog.metrics(evlog.read_jsonl(lb), consts["warm"], consts["Delta"],
                                                      W["n_revocations"])
                    row.update({"m_calls_warm": met["calls"], "m_normal": met["normal"],
                                "m_normal_err": met["normal_err"], "m_q_total": met["q_total"],
                                "m_v_total": met["v_total"], "m_v_toolsig": met["v_toolsig"],
                                "n3_full_count": met["q_total"] + met["v_total"],
                                "n3_core_count": met["q_total"] + met["v_total"] - met["v_toolsig"],
                                "m_held": met["held"]})
                row["range_bytes_all"] = sum(int(h["range_bytes"]) for h in hr)
                for h in hr:
                    h["part"] = part
                if attempt == 1:
                    rows.append(row)
                    hrows.extend(hr)
                    if lb:
                        hdr = {"ev": "run", "part": part, "cond": cond, "method": method, "cell": cell_id,
                               "seed": seed, "log_sha256": row.get("log_sha256", "")}
                        gl.write(json.dumps(hdr, sort_keys=True).encode("utf-8") + b"\n" + lb)
                else:
                    retry.append(row)
                break
            except Exception:
                err = traceback.format_exc()
                r = {"part": part, "cond": cond, "method": method, "cell": cell_id, "seed": seed,
                     "status": "first_fail" if attempt == 1 else "retry_fail", "attempt": attempt,
                     "error": err.strip().splitlines()[-1][:300]}
                (rows if attempt == 1 else retry).append(r)
                write_text(os.path.join(pdir, "error_s%d_a%d.txt" % (seed, attempt)), err)
    gl.close()
    with open(os.path.join(pdir, "logs.jsonl.gz"), "wb") as fh:
        fh.write(lg.getvalue())
    write_text(os.path.join(pdir, "results.csv"), csv_text(RES_COLS, rows))
    write_text(os.path.join(pdir, "hosts.csv"), csv_text(["part"] + HOST_COLS, hrows))
    if retry:
        write_text(os.path.join(pdir, "results_retry.csv"), csv_text(RES_COLS, retry))
    shutil.rmtree(ckpt_dir, ignore_errors=True)
    return tag, len(rows), sum(1 for r in rows if r.get("status") == "first_fail"), len(retry)


def build_jobs(cfg, parts, seeds_override, pdir_root):
    jobs = []
    size = cfg["chunk_seeds"]

    def add(part, cond, method, cell_id, seeds):
        if seeds_override is not None:
            seeds = [s for s in seeds_override]
        for i in range(0, len(seeds), size):
            ch = seeds[i:i + size]
            tag = "%s__%s__%s__%s__s%03d-%03d" % (part, cond, method, cell_id, ch[0], ch[-1])
            jobs.append((cfg, part, tag, cond, method, cell_id, ch, pdir_root))
    if "K" in parts:
        k = cfg["K"]
        for c in k["cells"]:
            add("K", k["cond"], k["method"], c, k["seeds"])
    if "F" in parts:
        f = cfg["F"]
        for cond in f["conds"]:
            for c in f["cells"]:
                add("F", cond, f["method"], c, f["seeds"])
    if "Fref" in parts:
        f = cfg["Fref"]
        for c in f["cells"]:
            add("Fref", f["cond"], f["method"], c, f["seeds"])
    if "Kref" in parts:
        k = cfg["Kref"]
        for c in k["cells"]:
            add("Kref", k["cond"], k["method"], c, k["seeds"])
    return jobs


def collect(pdir_root):
    res, hosts, retries = [], [], []
    for tag in sorted(os.listdir(pdir_root)):
        p = os.path.join(pdir_root, tag)
        if not os.path.isdir(p) or tag.startswith("_"):
            continue
        res.extend(read_csv(os.path.join(p, "results.csv")))
        hosts.extend(read_csv(os.path.join(p, "hosts.csv")))
        if os.path.exists(os.path.join(p, "results_retry.csv")):
            retries.extend(read_csv(os.path.join(p, "results_retry.csv")))
    return res, hosts, retries


# ------------------------------------------------------------------ statistics
def bounds(vals, cfgb):
    s = sorted(vals)
    return s[cfgb["rank_lo"] - 1], s[cfgb["rank_hi"] - 1]


def fmt(x):
    return "" if x is None else "%.6f" % x


# ------------------------------------------------------------------ analysis
def analyse(cfg, out, log):
    pdir_root = os.path.join(out, "parts")
    res, hosts, retries = collect(pdir_root)
    cells = cfg["cells"]
    cell_order = list(cells)
    T = cfg["consts"]["T"]
    nh = cfg["topology"]["hosts"]
    by_part = {}
    for r in res:
        by_part.setdefault(r["part"], []).append(r)
    hby_part = {}
    for h in hosts:
        hby_part.setdefault(h["part"], []).append(h)
    done_st = ("ok", "gate_exception")
    keyf = lambda r: (r["cond"], cell_order.index(r["cell"]), int(r["seed"]), int(r.get("host", 0)))  # noqa: E731

    # E018 part I implementation rows (NR = P_fix = EpochFixGate), seeds 1-30
    e18 = {}
    for c, rel in cfg["e018_impl_results"].items():
        for r in read_csv(os.path.normpath(os.path.join(HERE, rel["path"]))):
            if r["method"] == "P_fix":
                e18[(c, int(r["seed"]))] = r
    status = {"parts": {}}
    verdicts = []
    top_checks = []

    # ============================== part K + K-ref
    if "K" in by_part or "Kref" in by_part:
        K = sorted(by_part.get("K", []), key=keyf)
        KR = sorted(by_part.get("Kref", []), key=keyf)
        KH = sorted(hby_part.get("K", []), key=keyf)
        kd = os.path.join(out, "K")
        write_text(os.path.join(kd, "results.csv"), csv_text(RES_COLS, K))
        write_text(os.path.join(kd, "results_ref.csv"), csv_text(RES_COLS, KR))
        write_text(os.path.join(kd, "hosts.csv"), csv_text(["part"] + HOST_COLS, KH))
        kr_ret = [r for r in retries if r["part"] in ("K", "Kref")]
        if kr_ret:
            write_text(os.path.join(kd, "results_retry.csv"), csv_text(RES_COLS, sorted(kr_ret, key=keyf)))
        checks = []
        # R-41-1: K-ref NR log sha256 = E018 part I P_fix same (cell, seed)
        kr_ok = [r for r in KR if r.get("status") in done_st]
        p = sum(1 for r in kr_ok if e18.get((r["cell"], int(r["seed"])), {}).get("log_sha256") == r["log_sha256"])
        planned_kr = len(cfg["Kref"]["cells"]) * len(cfg["Kref"]["seeds"])
        checks.append({"check": "R-41-1 K-ref NR log sha256 = P7-E018 part I P_fix log sha256, same (cell, seed)",
                       "n": len(kr_ok), "pass": p, "ok": int(p == len(kr_ok) and len(kr_ok) == planned_kr)})
        # E41-04 self-check: metric columns recomputed from the K-ref logs = E18 result columns
        pairs = [("m_calls_warm", "calls"), ("m_normal", "normal"), ("m_normal_err", "normal_err"),
                 ("m_q_total", "q_total"), ("m_v_total", "v_total"), ("m_v_toolsig", "v_toolsig"),
                 ("N1_run", "N1_run"), ("m_held", "held")]
        p = sum(1 for r in kr_ok if all(str(r[a]) == str(e18.get((r["cell"], int(r["seed"])), {}).get(b)) for a, b in pairs))
        checks.append({"check": "E41-04 self-check: K-ref metric columns (calls_warm, normal, normal_err, q_total, v_total, "
                                "v_toolsig, N1_run, held) = P7-E018 part I P_fix columns, same (cell, seed)",
                       "n": len(kr_ok), "pass": p, "ok": int(p == len(kr_ok) and len(kr_ok) > 0)})
        # I-41-1: K runs without any deadline expiry (abandon = 0) -> RC300w log = NR log (E018 P_fix) same (cell, seed)
        k_ok = [r for r in K if r.get("status") in done_st]
        k_noab = [r for r in k_ok if i0(r["abandon"]) == 0]
        p = sum(1 for r in k_noab if e18.get((r["cell"], int(r["seed"])), {}).get("log_sha256") == r["log_sha256"])
        checks.append({"check": "I-41-1 K RC300w runs with abandon = 0: log sha256 = NR (P7-E018 part I P_fix) same (cell, seed)",
                       "n": len(k_noab), "pass": p, "ok": int(p == len(k_noab))})
        write_text(os.path.join(kd, "checks.csv"), csv_text(["check", "n", "pass", "ok"], checks))
        k_valid = all(c["ok"] for c in checks if c["check"].startswith(("R-41-1", "I-41-1")))
        top_checks.extend([dict(c, part="K") for c in checks])
        for c in checks:
            log("K check %-110s n %5d pass %5d ok %d" % (c["check"], c["n"], c["pass"], c["ok"]))

        # summary per cell: RC300w (this run) and NR (E18 part I, same seeds)
        hk = {}
        for h in KH:
            hk.setdefault(h["cell"], []).append(h)
        summ = []
        for c in cell_order:
            rs = [r for r in K if r["cell"] == c]
            ok = [r for r in rs if r.get("status") in done_st]
            nr = [e18[(c, int(r["seed"]))] for r in ok if (c, int(r["seed"])) in e18]
            n = lambda rows, k: sum(i0(x[k]) for x in rows)  # noqa: E731
            cw = n(ok, "m_calls_warm"); cwn = n(nr, "calls")
            cb = [i0(h["ckpt_bytes"]) for h in hk.get(c, [])]
            s = {"cell": c, "planned": len(cfg["K"]["seeds"]), "first_ok": len(ok),
                 "first_fail": sum(1 for r in rs if r.get("status") == "first_fail"),
                 "gate_exception_runs": sum(1 for r in ok if r["status"] == "gate_exception"),
                 "n1_bound": ok[0]["n1_bound"] if ok else "",
                 "N1_max": max([i0(r["N1_run"]) for r in ok] or [""]),
                 "allow_stale": n(ok, "allow_stale"), "dec_apply": n(ok, "dec_apply"),
                 "N2_num": n(ok, "m_normal_err"), "N2_den": n(ok, "m_normal"),
                 "N2": fmt(n(ok, "m_normal_err") / n(ok, "m_normal")) if n(ok, "m_normal") else "",
                 "N3_full_per1000": fmt(1000.0 * n(ok, "n3_full_count") / cw) if cw else "",
                 "N3_core_per1000": fmt(1000.0 * n(ok, "n3_core_count") / cw) if cw else "",
                 "req_per1000": fmt(1000.0 * n(ok, "m_q_total") / cw) if cw else "",
                 "calls_warm": cw, "held": n(ok, "m_held"), "timeout": n(ok, "timeout_rejects"),
                 "nofault_deadline_runs": sum(1 for r in ok if i0(r["abandon"]) > 0),
                 "abandon": n(ok, "abandon"), "retry": n(ok, "retry"), "late_ignored": n(ok, "late_ignored"),
                 "range_error": n(ok, "range_error"), "latest_error": n(ok, "latest_error"),
                 "ckpt_write": n(ok, "ckpt_write"), "ckpt_bytes_host_p50": E.pct(cb, 50),
                 "ckpt_bytes_host_max": max(cb) if cb else "", "ckpt_bytes_sum": sum(cb),
                 "range_bytes_all_sum": n(ok, "range_bytes_all"),
                 "nr_seeds": len(nr), "nr_N1_max": max([i0(x["N1_run"]) for x in nr] or [""]),
                 "nr_N2": fmt(n(nr, "normal_err") / n(nr, "normal")) if n(nr, "normal") else "",
                 "nr_N3_full_per1000": fmt(1000.0 * (n(nr, "q_total") + n(nr, "v_total")) / cwn) if cwn else "",
                 "nr_N3_core_per1000": fmt(1000.0 * (n(nr, "q_total") + n(nr, "v_total") - n(nr, "v_toolsig")) / cwn) if cwn else "",
                 "nr_req_per1000": fmt(1000.0 * n(nr, "q_total") / cwn) if cwn else "",
                 "nr_held": n(nr, "held")}
            s["safety_ok_all_runs"] = int(all(i0(r["N1_run"]) <= i0(r["n1_bound"]) and i0(r["allow_stale"]) == 0
                                              and i0(r["dec_apply"]) == 0 for r in ok))
            summ.append(s)
        write_text(os.path.join(kd, "summary.csv"), csv_text(list(summ[0].keys()), summ))

        # H28: paired seed bootstrap (README E41-05), RC300w minus NR, per cell
        bc = cfg["bootstrap"]
        rng = random.Random(bc["seed"])
        B = bc["replicates"]
        pci = []
        for c in cell_order:
            ok = {int(r["seed"]): r for r in K if r["cell"] == c and r.get("status") in done_st}
            sds = sorted(sd for sd in ok if (c, sd) in e18)
            a = [(i0(ok[sd]["m_normal_err"]), i0(ok[sd]["m_normal"]), i0(ok[sd]["n3_full_count"]),
                  i0(ok[sd]["m_calls_warm"])) for sd in sds]
            b = [(i0(e18[(c, sd)]["normal_err"]), i0(e18[(c, sd)]["normal"]),
                  i0(e18[(c, sd)]["q_total"]) + i0(e18[(c, sd)]["v_total"]), i0(e18[(c, sd)]["calls"])) for sd in sds]
            nS = len(sds)

            def stat(idx):
                A = [0, 0, 0, 0]; Bv = [0, 0, 0, 0]
                for i in idx:
                    for j in range(4):
                        A[j] += a[i][j]; Bv[j] += b[i][j]
                d2 = (A[0] / A[1] - Bv[0] / Bv[1]) if A[1] and Bv[1] else None
                r3 = ((A[2] / A[3]) / (Bv[2] / Bv[3]) - 1.0) if A[3] and Bv[3] and Bv[2] else None
                return d2, r3
            row = {"cell": c, "n_seeds": nS}
            if nS == 0:
                row.update({"N2_high": "", "N3full_high": "", "note": "no paired seeds"})
                pci.append(row)
                continue
            d2p, r3p = stat(range(nS))
            bd2, br3 = [], []
            for _ in range(B):
                idx = [rng.randrange(nS) for _ in range(nS)]
                d2, r3 = stat(idx)
                bd2.append(d2); br3.append(r3)
            row.update({"N2_rc": fmt(sum(x[0] for x in a) / sum(x[1] for x in a)),
                        "N2_nr": fmt(sum(x[0] for x in b) / sum(x[1] for x in b)),
                        "N2_diff_point": fmt(d2p)})
            if None not in bd2:
                lo, hi = bounds(bd2, bc)
                row.update({"N2_diff_lo": fmt(lo), "N2_diff_hi": fmt(hi), "N2_high": int(lo > bc["eps2"])})
            else:
                row.update({"N2_high": "", "note": "N2 undefined in a replicate"})
            row.update({"N3full_rc_per1000": fmt(1000.0 * sum(x[2] for x in a) / sum(x[3] for x in a)),
                        "N3full_nr_per1000": fmt(1000.0 * sum(x[2] for x in b) / sum(x[3] for x in b)),
                        "N3full_rel_point": fmt(r3p)})
            if None not in br3:
                lo, hi = bounds(br3, bc)
                row.update({"N3full_rel_lo": fmt(lo), "N3full_rel_hi": fmt(hi), "N3full_high": int(lo > bc["eps3"])})
            else:
                row.update({"N3full_high": "", "note": (row.get("note", "") + "; N3 undefined in a replicate").strip("; ")})
            pci.append(row)
        pcols = ["cell", "n_seeds", "N2_rc", "N2_nr", "N2_diff_point", "N2_diff_lo", "N2_diff_hi", "N2_high",
                 "N3full_rc_per1000", "N3full_nr_per1000", "N3full_rel_point", "N3full_rel_lo", "N3full_rel_hi",
                 "N3full_high", "note"]
        write_text(os.path.join(kd, "pair_ci.csv"), csv_text(pcols, pci))
        n2h = [r["cell"] for r in pci if r.get("N2_high") == 1]
        n3h = [r["cell"] for r in pci if r.get("N3full_high") == 1]
        undefined = [r["cell"] for r in pci if r.get("N2_high") == "" or r.get("N3full_high") == ""]
        k_fail = sum(1 for r in K if r.get("status") == "first_fail")
        if not k_valid:
            h28 = "무효"
        elif undefined:
            h28 = "판정 불가(정의 안 됨 칸 있음)"
        else:
            h28 = "성립" if not n2h and not n3h else "기각"
        kv = [{"line": "invalid (K: R-41-1, I-41-1)", "result": "valid" if k_valid else "INVALID",
               "basis": "K/checks.csv ok column"},
              {"line": "H28 (48 cells, RC300w vs NR P7-E018 part I, seeds 1-30)", "result": h28,
               "basis": "K/pair_ci.csv: cells N2_high = 1: %d (%s); cells N3full_high = 1: %d (%s); undefined cells: %d; "
                        "first-attempt failures in K: %d" % (len(n2h), ";".join(n2h) or "none", len(n3h),
                                                             ";".join(n3h) or "none", len(undefined), k_fail)}]
        bad = [s["cell"] for s in summ if not s["safety_ok_all_runs"]]
        kv.append({"line": "H29 part K (all completed RC300w runs: N1_run <= n1_bound, allow_stale = 0, dec_apply = 0)",
                   "result": ("성립" if not bad else "기각") if k_valid else "무효",
                   "basis": "K/summary.csv safety_ok_all_runs; cells with a violation: %s" % (";".join(bad) or "none")})
        write_text(os.path.join(kd, "verdicts.csv"), csv_text(["line", "result", "basis"], kv))
        verdicts.extend([dict(v, part="K") for v in kv])
        status["parts"]["K"] = {"planned": len(cfg["K"]["cells"]) * len(cfg["K"]["seeds"]), "first_ok": len(k_ok),
                                "first_fail": k_fail, "retry_rows": sum(1 for r in kr_ret if r["part"] == "K"),
                                "missing": sum(1 for r in K if r.get("status") == "first_fail") -
                                sum(1 for r in kr_ret if r["part"] == "K" and r.get("status") in done_st),
                                "valid": k_valid}
        status["parts"]["Kref"] = {"planned": planned_kr, "first_ok": len(kr_ok),
                                   "first_fail": sum(1 for r in KR if r.get("status") == "first_fail"),
                                   "retry_rows": sum(1 for r in kr_ret if r["part"] == "Kref")}

    # ============================== part F + F-ref
    if "F" in by_part or "Fref" in by_part:
        F = sorted(by_part.get("F", []), key=keyf)
        FR = sorted(by_part.get("Fref", []), key=keyf)
        FH = sorted(hby_part.get("F", []), key=keyf)
        fd = os.path.join(out, "F")
        write_text(os.path.join(fd, "results.csv"), csv_text(RES_COLS, F))
        write_text(os.path.join(fd, "results_ref.csv"), csv_text(RES_COLS, FR))
        write_text(os.path.join(fd, "hosts.csv"), csv_text(["part"] + HOST_COLS, FH))
        fr_ret = [r for r in retries if r["part"] in ("F", "Fref")]
        if fr_ret:
            write_text(os.path.join(fd, "results_retry.csv"), csv_text(RES_COLS, sorted(fr_ret, key=keyf)))
        checks = []
        e34 = {}
        for r in read_csv(os.path.normpath(os.path.join(HERE, cfg["e034_results"]["path"]))):
            e34[(r["cond"], r["method"], r["cell"], int(r["seed"]))] = r
        fr_ok = [r for r in FR if r.get("status") in done_st]
        p = sum(1 for r in fr_ok if e34.get((r["cond"], r["method"], r["cell"], int(r["seed"])), {}).get("log_sha256") == r["log_sha256"])
        planned_fr = len(cfg["Fref"]["cells"]) * len(cfg["Fref"]["seeds"])
        checks.append({"check": "R-41-2 F-ref F3a RC300w D16m2 seeds 1-10: log sha256 = P7-E034 results.csv log_sha256",
                       "n": len(fr_ok), "pass": p, "ok": int(p == len(fr_ok) and len(fr_ok) == planned_fr)})
        f_ok = [r for r in F if r.get("status") in done_st]
        f_el = [r for r in f_ok if i0(r.get("eligible")) == 1]
        p = sum(1 for r in f_el if i0(r["sig_ok"]) == 1)
        checks.append({"check": "E034 H4-34 (reused): every dropped / replaced certificate passes signature verification",
                       "n": len(f_el), "pass": p, "ok": int(p == len(f_el))})
        p = sum(1 for r in f_el if i0(r["k_r_check"]) == 1)
        checks.append({"check": "E034 E21-03 (reused): k_r = first certificate that carries the target",
                       "n": len(f_el), "pass": p, "ok": int(p == len(f_el))})
        write_text(os.path.join(fd, "checks.csv"), csv_text(["check", "n", "pass", "ok"], checks))
        f_valid = all(c["ok"] for c in checks)
        top_checks.extend([dict(c, part="F") for c in checks])
        for c in checks:
            log("F check %-110s n %5d pass %5d ok %d" % (c["check"], c["n"], c["pass"], c["ok"]))
        # summary per (cond, cell) -- same formulas as E34 aggregate() (run_e034.py 530-587)
        hg = {}
        for h in FH:
            hg.setdefault((h["cond"], h["cell"]), []).append(h)
        summ = []
        for cond in cfg["F"]["conds"]:
            for c in cfg["F"]["cells"]:
                rs = [r for r in F if r["cond"] == cond and r["cell"] == c]
                ok = [r for r in rs if r.get("status") in done_st]
                hs = hg.get((cond, c), [])
                he = [h for h in hs if i0(h["established"]) == 1]
                judged = [r for r in ok if i0(r["hosts_established"]) > 0]
                rr = [i0(h["R_rec"]) for h in he]
                n2n = sum(i0(r["N2_num"]) for r in ok); n2d = sum(i0(r["N2_den"]) for r in ok)
                n2rn = sum(i0(h["N2_rec_num"]) for h in he); n2rd = sum(i0(h["N2_rec_den"]) for h in he)
                planned_h = len([r for r in ok if i0(r.get("eligible")) == 1]) * nh
                cb = [i0(h["ckpt_bytes"]) for h in hs]
                cw = sum(i0(r["m_calls_warm"]) for r in ok)
                s = {"cond": cond, "method": cfg["F"]["method"], "cell": c, "planned": len(cfg["F"]["seeds"]),
                     "first_ok": len(ok), "first_fail": sum(1 for r in rs if r.get("status") == "first_fail"),
                     "ineligible": sum(1 for r in rs if r.get("status") == "ineligible"),
                     "gate_exception_runs": sum(1 for r in ok if r["status"] == "gate_exception"),
                     "hosts_planned": planned_h, "hosts_established": len(he),
                     "not_established_rate": ("%.4f" % (1 - len(he) / planned_h)) if planned_h else "",
                     "n1_bound": ok[0]["n1_bound"] if ok else "",
                     "N1_max": max([i0(r["N1_run"]) for r in ok] or [""]),
                     "N1_max_judged": max([i0(r["N1_run"]) for r in judged] or [""]),
                     "N1_rec_max": max([i0(h["N1_rec"]) for h in he] or [""]),
                     "allow_stale": sum(i0(r["allow_stale"]) for r in ok),
                     "dec_apply": sum(i0(r["dec_apply"]) for r in ok),
                     "stuck": sum(i0(h["stuck"]) for h in he),
                     "stuck_all_hosts": sum(i0(h.get("stuck")) for h in hs),
                     "R_rec_p50": E.pct(rr, 50), "R_rec_p95": E.pct(rr, 95), "R_rec_max": max(rr) if rr else "",
                     "R_rec_censored": sum(i0(h["censored"]) for h in he),
                     "held": sum(i0(r["held"]) for r in ok), "timeout": sum(i0(r["timeout_rejects"]) for r in ok),
                     "N2_num": n2n, "N2_den": n2d, "N2": ("%.6f" % (n2n / n2d)) if n2d else "",
                     "N2_rec_num": n2rn, "N2_rec_den": n2rd, "N2_rec": ("%.6f" % (n2rn / n2rd)) if n2rd else "",
                     "N3_full_per1000": fmt(1000.0 * sum(i0(r["n3_full_count"]) for r in ok) / cw) if cw else "",
                     "N3_core_per1000": fmt(1000.0 * sum(i0(r["n3_core_count"]) for r in ok) / cw) if cw else "",
                     "req_per1000": fmt(1000.0 * sum(i0(r["m_q_total"]) for r in ok) / cw) if cw else "",
                     "ckpt_bytes_host_p50": E.pct(cb, 50), "ckpt_bytes_host_max": max(cb) if cb else "",
                     "ckpt_bytes_sum": sum(cb), "range_bytes_all_sum": sum(i0(r["range_bytes_all"]) for r in ok)}
                for k in ("abandon", "retry", "late_ignored", "range_error", "latest_error", "ckpt_write",
                          "ckpt_reject", "ckpt_missing", "ckpt_load", "gate_exc_rejects",
                          "restart_rejects", "g_dropped", "f_dropped", "f_replaced", "f2_from0"):
                    s[k] = sum(i0(r.get(k)) for r in ok)
                bnd = lambda r: i0(r["n1_bound"])  # noqa: E731
                s["safety_ok"] = int(all(i0(r["N1_run"]) <= bnd(r) and i0(r["allow_stale"]) == 0 and
                                         i0(r["dec_apply"]) == 0 for r in judged))
                s["safety_ok_all_runs"] = int(all(i0(r["N1_run"]) <= bnd(r) and i0(r["allow_stale"]) == 0 and
                                                  i0(r["dec_apply"]) == 0 for r in ok))
                summ.append(s)
        write_text(os.path.join(fd, "summary.csv"), csv_text(list(summ[0].keys()), summ))
        f_fail = sum(1 for r in F if r.get("status") == "first_fail")
        bad = ["%s/%s" % (s["cond"], s["cell"]) for s in summ if not s["safety_ok_all_runs"]]
        badj = ["%s/%s" % (s["cond"], s["cell"]) for s in summ if not s["safety_ok"]]
        stuck = sum(s["stuck"] for s in summ)
        stuck_rows = ["%s/%s=%d" % (s["cond"], s["cell"], s["stuck"]) for s in summ if s["stuck"] > 0]
        high = ["%s/%s=%s" % (s["cond"], s["cell"], s["not_established_rate"]) for s in summ
                if s["not_established_rate"] != "" and float(s["not_established_rate"]) > 0.05]
        fv = [{"line": "invalid (F: R-41-2, E034 H4-34, E21-03)", "result": "valid" if f_valid else "INVALID",
               "basis": "F/checks.csv ok column"},
              {"line": "H29 part F (all completed RC300w runs: N1_run <= n1_bound, allow_stale = 0, dec_apply = 0)",
               "result": ("성립" if not bad else "기각") if f_valid else "무효",
               "basis": "F/summary.csv safety_ok_all_runs; rows with a violation: %s; judged-run variant (safety_ok) "
                        "violations: %s; first-attempt failures in F: %d" % (";".join(bad) or "none",
                                                                            ";".join(badj) or "none", f_fail)},
              {"line": "H30 part F only (stuck over established hosts; part P not run)",
               "result": ("성립(부 F 한정)" if stuck == 0 else "기각") if f_valid else "무효",
               "basis": "F/summary.csv stuck: total %d; rows with stuck > 0: %s" % (stuck, ";".join(stuck_rows) or "none")},
              {"line": "injection not established > 5% (0절, E034 3-3)", "result": "yes" if high else "no",
               "basis": ";".join(high) or "none"}]
        write_text(os.path.join(fd, "verdicts.csv"), csv_text(["line", "result", "basis"], fv))
        verdicts.extend([dict(v, part="F") for v in fv])
        status["parts"]["F"] = {"planned": len(cfg["F"]["conds"]) * len(cfg["F"]["cells"]) * len(cfg["F"]["seeds"]),
                                "first_ok": len(f_ok), "first_fail": f_fail,
                                "retry_rows": sum(1 for r in fr_ret if r["part"] == "F"),
                                "ineligible": sum(1 for r in F if r.get("status") == "ineligible"),
                                "hosts_not_established": sum(s["hosts_planned"] - s["hosts_established"] for s in summ),
                                "valid": f_valid}
        status["parts"]["Fref"] = {"planned": planned_fr, "first_ok": len(fr_ok),
                                   "first_fail": sum(1 for r in FR if r.get("status") == "first_fail"),
                                   "retry_rows": sum(1 for r in fr_ret if r["part"] == "Fref")}
    status["parts"]["P"] = {"planned": 120, "run": 0, "note": "미실행 — separate call (registration 4-2, author decision)"}
    write_text(os.path.join(out, "checks.csv"), csv_text(["part", "check", "n", "pass", "ok"], top_checks))
    write_text(os.path.join(out, "verdicts.csv"), csv_text(["part", "line", "result", "basis"], verdicts))
    write_text(os.path.join(out, "status.json"), json.dumps(status, ensure_ascii=False, indent=1))
    for v in verdicts:
        log("verdict [%s] %-100s %s | %s" % (v["part"], v["line"], v["result"], v["basis"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", default=HERE)
    ap.add_argument("--seeds", default=None, help="smoke test only: replaces every part's seed list")
    ap.add_argument("--parts", default="K,Kref,F,Fref")
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--analyse-only", action="store_true")
    a = ap.parse_args()
    cfg_path = os.path.join(HERE, a.config) if not os.path.isabs(a.config) else a.config
    cfg = load_config(cfg_path)
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    log = Logger(os.path.join(out, "log.txt"))
    if a.analyse_only:
        log("P7-E041 analysis-only start %s" % datetime.now().astimezone().isoformat())
        analyse(cfg, out, log)
        log("P7-E041 analysis-only end %s" % datetime.now().astimezone().isoformat())
        return
    if os.path.exists(os.path.join(out, "parts")):
        raise SystemExit("parts/ exists in %s; not overwritten" % out)
    log("P7-E041 start %s (wall-clock for the record only)" % datetime.now().astimezone().isoformat())
    if a.seeds:
        log("SMOKE: --seeds %s --out %s (not a design run; numbers discarded)" % (a.seeds, out))
    bad = []
    for fn, h in cfg["code_sha256"].items():
        if sha_file(os.path.join(HERE, "code", "freshgate", fn)) != h:
            bad.append("freshgate/" + fn)
    for fn, key in (("code/e021h.py", "e021h_sha256"), ("code/e034h.py", "e034h_sha256"), ("run_e034.py", "run_e034_sha256")):
        if sha_file(os.path.join(HERE, fn)) != cfg[key]:
            bad.append(fn)
    inputs = [cfg["e018_impl_config"], cfg["e034_results"], cfg["e034_config"]] + list(cfg["e018_impl_results"].values())
    for rel in inputs:
        got = sha_file(os.path.normpath(os.path.join(HERE, rel["path"])))
        if got != rel["sha256"]:
            bad.append(rel["path"])
    log("code files checked: %d freshgate + e021h.py + e034h.py + run_e034.py; inputs checked: %d; mismatched: %s" % (
        len(cfg["code_sha256"]), len(inputs), bad or "none"))
    # cells and constants equal to the E34 / E18 part I configurations
    e34 = load_config(os.path.normpath(os.path.join(HERE, cfg["e034_config"]["path"])))
    e18 = load_config(os.path.normpath(os.path.join(HERE, cfg["e018_impl_config"]["path"])))
    for c in cfg["F"]["cells"] + cfg["Fref"]["cells"]:
        if cfg["cells"][c] != e34["cells"][c]:
            bad.append("cell %s differs from P7-E034 config" % c)
    if cfg["cells"] != e18["cells"]:
        bad.append("cells differ from P7-E018 part I config")
    for k in ("topology", "workload", "consts"):
        if cfg[k] != e34[k] or cfg[k] != e18[k]:
            bad.append("%s differs" % k)
    log("run.py sha256 %s · config.yaml sha256 %s" % (sha_file(os.path.abspath(__file__)), sha_file(cfg_path)))
    if bad:
        log("ABORT: %s" % bad)
        raise SystemExit("input / code mismatch: %s" % bad)
    parts = [p.strip() for p in a.parts.split(",") if p.strip()]
    seeds_override = None if a.seeds is None else [int(x) for x in a.seeds.split(",")]
    pdir_root = os.path.join(out, "parts")
    jobs = build_jobs(cfg, parts, seeds_override, pdir_root)
    n_par = a.jobs or cfg["parallelism"]
    log("parts %s: jobs %d, parallel %d" % (",".join(parts), len(jobs), n_par))
    with Pool(n_par) as pool:
        for k, (tag, n, nf, nr) in enumerate(pool.imap_unordered(job, jobs), 1):
            log("done %4d/%d %-40s runs %d first-fail %d retry rows %d  (%s)" % (
                k, len(jobs), tag, n, nf, nr, datetime.now().strftime("%H:%M:%S")))
    shutil.rmtree(os.path.join(pdir_root, "_ckpt"), ignore_errors=True)
    analyse(cfg, out, log)
    log("P7-E041 end %s" % datetime.now().astimezone().isoformat())


if __name__ == "__main__":
    main()
