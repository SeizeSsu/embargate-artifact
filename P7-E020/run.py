#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E020 (B06 4절, 지적 13): load realism -- non-exponential call gaps, simultaneous revocations, scale and rates.

Registration: 연구/P7_MCP도구신선도/01_B06_사전등록.md v1.2 (commit e04f33e1) 0절 + 4절 (4-A, 4-B, 4-C).
  A  cumulative (sims/sim_e020a.py = P7-E013 run.py + load variants + (b+) R-TUF port):
       {P_fix, e, a, a_cache, b_plus, c1, c2, d} x E013 18 cells x seeds 1-200 x W0-W3 = 115,200
       R1: W0 P_fix / e rows = P7-E013 results.csv (bytes); W0 a / a_cache / c1 / c2 / d G01-G16 E003-format rows =
           P7-E003 results.csv (bytes). R2: W0 b_plus G01-G16 values = P7-E011b rtuf (source E003).
  B  chained mirror (sims/sim_e020b.py = P7-E018 sim_e018 + the same generator block):
       {P_fix, e} x 18 cells x W1-W3 x seeds 1-200 = 21,600 (+ W0 7,200 for R3: = P7-E018 part S values)
       checks: gen_workload sha256 per (cell, seed, variant) equal in A and B; (e) values equal in A and B.
  C  scale / rate one-variable sweep (sims/sim_e020c.py = P7-E005 run.py + P_fix + n_updates per cell):
       {P_fix, P, a_cache, b_plus(spec), c1, c2, d} x 11 cells x seeds 1-100 = 7,700
       regression: existing methods in the E005 sigma-0 cells = P7-E005 results.csv rows (bytes).
Logical integer ticks only. Wall-clock time stamps in log.txt are bookkeeping and enter no metric.
Usage: python -B run.py --config config.yaml   (Python 3.10, numpy for the bootstrap; run make_sims.py first)
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = None
M = {}
DEC_MAP = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"), "reject": ("REJECT", "timeout")}


# ----------------------------------------------------------------- helpers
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
    spec = importlib.util.spec_from_file_location("p7e020_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cfgA_of(cfg):
    return {"workload": cfg["workload"], "warmup_end": cfg["warmup_end"], "verdict": cfg["verdict"],
            "rho": cfg["rho"], "grid": cfg["partA"]["grid"], "diag_cells": cfg["partA"]["diag_cells"]}


def build_cells_C(cfg):
    """B06 4-C: base point + one variable at a time; cell ids from config (E005 ids for the E005 sigma-0 cells)."""
    C = cfg["partC"]
    W = cfg["workload"]
    common = {"T": W["T"], "warm": cfg["warmup_end"], "Delta": cfg["verdict"]["Delta"], "rho": cfg["rho"],
              "burst_size": C["burst_size"]}
    base = dict(common); base.update(C["base"])
    cells, meta = {"C00": base}, {"C00": ("base", "base")}
    for var, vals in C["axes"]:
        for val in vals:
            if val == C["base"][var]:
                continue
            cid = C["cell_ids"]["%s=%s" % (var, val)]
            cp = dict(base); cp[var] = val
            cells[cid] = cp
            meta[cid] = (var, val)
    return cells, meta


def init_worker(cfg):
    global CFG
    CFG = cfg
    F = cfg["files"]
    M["A"] = load_mod("a", F["sim_e020a"], F["sim_e020a_sha256"])
    M["B"] = load_mod("b", F["sim_e020b"], F["sim_e020b_sha256"])
    M["C"] = load_mod("c", F["sim_e020c"], F["sim_e020c_sha256"])
    M["cellsA"] = M["A"].build_cells_A(cfgA_of(cfg))
    M["cellA_by_name"] = {c: (s, cp) for (s, c), cp in M["cellsA"].items()}
    M["cellsC"], M["metaC"] = build_cells_C(cfg)
    M["cellsC_keyed"] = {("e005", c): cp for c, cp in M["cellsC"].items()}


def q_near(vals, q):
    """B06 0절: nearest rank, index max(0, ceil(q n) - 1) of the sorted values; None if empty."""
    if not vals:
        return None
    v = sorted(vals)
    return v[max(0, math.ceil(q * len(v)) - 1)]


def wl_sha(wl):
    """B06 0절 (W8): sha256 of json.dumps(wl, sort_keys=True, separators=(',', ':')) in UTF-8."""
    return sha_bytes(json.dumps(wl, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def realized(calls, L, T):
    """Realised calls per (host, epoch [kL, (k+1)L)), all ticks of [0, T) (README 구현 선택 E20-03)."""
    nE = sum(1 for k in range(0, T // L + 2) if k * L < T)
    cnt = []
    tot = 0
    for lst in calls:
        row = [0] * nE
        for (t, _x) in lst:
            row[t // L] += 1
        tot += len(lst)
        cnt.extend(row)
    return {"wl_calls_total": tot, "host_epochs": len(cnt), "calls_per_host_epoch_mean": tot / len(cnt),
            "calls_per_host_epoch_min": min(cnt), "calls_per_host_epoch_max": max(cnt)}


def attempts2(fn):
    """B06 0절: first attempt = reported value; on error one retry with the same input, kept separate."""
    errs = []
    try:
        return "ok", 1, fn(), errs
    except Exception:
        errs.append(traceback.format_exc())
    try:
        return "first_fail_retry_ok", 2, fn(), errs
    except Exception:
        errs.append(traceback.format_exc())
        return "first_fail_retry_fail", 2, None, errs


# ----------------------------------------------------------------- part A
def task_A(t):
    wv, setname, cell, method, seed, bvar = t
    mod = M["A"]
    cp = M["cellsA"][(setname, cell)]
    W = CFG["workload"]

    def once():
        on = bvar != "spec"
        mod.RTUF = on                       # P7-E011 switch (b+ only); spec = E013 statement path
        mod.TS_EXPIRY = on                  # P7-E008e switch (b+ only)
        wl = mod.gen_workload(seed, W, cp["g"], wv, cp["L"])
        cp2 = dict(cp); cp2["t_o"] = None
        sim = mod.Sim(method, cp2, wl, seed)
        res = sim.run()
        return wl, sim, res
    status, att, got, errs = attempts2(once)
    row = {"part": "A", "variant": wv, "set": setname, "cell": cell, "L": cp["L"], "d": cp["d"], "g": cp["g"],
           "r": cp["r"], "p_late": cp["p_late"], "late_max_mult": cp["late_max_mult"], "dist": cp["dist"],
           "method": method, "bplus_variant": bvar if method == "b_plus" else "", "seed": seed,
           "status": status, "attempts": att}
    reg = {}
    if got is not None:
        wl, sim, res = got
        for k in M["A"].RES_COLS[13:]:
            row[k] = res[k]
        full = res["q_total"] + res["v_total"]
        row["n3_full_count"] = full
        row["n3_core_count"] = full - res["v_toolsig"]
        if method == "b_plus":
            row["ts_expired_all"] = getattr(sim, "_ts_expired_all", 0)
            for k in ("rtuf_reuse_ts", "rtuf_reuse_snap", "rtuf_reuse_ts_all", "rtuf_reuse_snap_all"):
                row[k] = res.get("_x_" + k, "")
        row.update(realized(wl["calls"], cp["L"], cp["T"]))
        row["wl_sha256"] = wl_sha(wl)
        if wv == "W0" and status == "ok":
            res2 = dict(res); res2["status"] = "ok"; res2["attempts"] = 1; res2["_t_o"] = None
            r = (setname, cell, method, seed, res2, [])
            if method in ("P_fix", "e"):
                reg["e013_line"] = mod.results_line(M["cellsA"], r)
            if setname == "grid" and method in ("a", "a_cache", "c1", "c2", "d"):
                reg["e003_line"] = mod.csv_line(mod.result_row(M["cellsA"], r))
    return row, reg, errs


# ----------------------------------------------------------------- part B (copies of P7-E018 run.py helpers)
def per_call(sim):
    """= P7-E018 run.py per_call."""
    pc = {}
    for h in range(len(sim.calls)):
        for idx, c in enumerate(sim.calls[h]):
            verdict, reason = DEC_MAP[c["dec"]]
            pc[(h, idx)] = {"first": "DEFER" if c.get("entered_hold") else verdict, "final": verdict,
                            "reason": reason, "at": c["at"], "call_t": c["t"], "v": c["v"]}
    return pc


def catchup_stats(ranges, calls, n_hosts):
    """= P7-E018 run.py catchup_stats (K-2..K-4): chain = next range sent at the apply tick of the previous one."""
    lens, chains = [], []
    nhost = 0
    for h in range(n_hosts):
        iv = sorted(ranges[h])
        if iv:
            nhost += 1
        cur = None
        for s, a in iv:
            lens.append(a - s)
            if cur is not None and s == cur[1]:
                cur[1] = a
            else:
                if cur is not None:
                    chains.append(cur[1] - cur[0])
                cur = [s, a]
        if cur is not None:
            chains.append(cur[1] - cur[0])
    held_cu = held_cu_to = 0
    for (h, t, held, at, final, reason) in calls:
        if not held or not ranges[h]:
            continue
        if any(t <= a and at >= s for s, a in ranges[h]):
            held_cu += 1
            if final == "REJECT" and reason == "timeout":
                held_cu_to += 1
    return {"range_all": len(lens), "range_hosts": nhost, "range_lens": lens, "chain_lens": chains,
            "held_in_cu": held_cu, "held_in_cu_timeout": held_cu_to}


B_BASE = ["calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "held", "N1_run", "n1_events",
          "q_total", "v_total", "wrongful_rev_blocks", "revoked_allowed", "q_cert", "q_crl", "v_cert", "v_crl"]
B_CU = ["catchup_queries", "catchup_certs", "range_all", "range_hosts", "range_lens", "chain_lens", "held_in_cu",
        "held_in_cu_timeout", "req_c1_warm", "req_c2_warm", "req_c3_warm", "req_c4_warm", "req_c5_warm", "req_other",
        "epochs"]
R3_COLS = B_BASE + B_CU + ["wl_sha256"]     # compared with P7-E018 part S (bytes columns are not computed here)


def chain_cp(cp):
    return {"L": cp["L"], "d": cp["d"], "r": cp["r"], "p_late": cp["p_late"], "dist": cp["dist"],
            "Delta": cp["Delta"], "rho": cp["rho"], "T": cp["T"], "warm": cp["warm"], "g": cp["g"],
            "late_max_mult": cp["late_max_mult"], "crn": False}


def task_B(t):
    wv, cell, method, seed = t
    mod = M["B"]
    _s, cp = M["cellA_by_name"][cell]
    W = CFG["workload"]
    ccp = chain_cp(cp)

    def once():
        wl = mod.gen_workload(seed, W, cp["g"], wv, cp["L"])
        sim = mod.ObsSim(method, ccp, wl, seed)      # ObsSim.cbytes stays None: no byte metric in E020
        out = sim.run()
        return wl, sim, out
    status, att, got, errs = attempts2(once)
    row = {"part": "B", "variant": wv, "cell": cell, "cell_e018": CFG["partB"]["cells18"][cell], "L": cp["L"],
           "d": cp["d"], "g": cp["g"], "r": cp["r"], "p_late": cp["p_late"], "late_max_mult": cp["late_max_mult"],
           "method": method, "seed": seed, "status": status, "attempts": att}
    if got is not None:
        wl, sim, out = got
        for k in B_BASE:
            row[k] = out[k]
        row["v_toolsig"] = out["v_toolsig"]
        row["catchup_queries"] = out.get("catchup_queries", 0)
        row["catchup_certs"] = out.get("catchup_certs", 0)
        warm = sim.warm
        for c in (1, 2, 3, 4, 5):
            row["req_c%d_warm" % c] = sum(1 for x in sim.x_req if x[1] == c and x[2] >= warm)
        row["req_other"] = sum(1 for x in sim.x_req if x[1] == 0)
        row["epochs"] = sum(1 for k in range(0, sim.T // sim.L + 1) if warm <= k * sim.L < sim.T)
        pc = per_call(sim)
        calls = [(h, v["call_t"], v["first"] == "DEFER", v["at"], v["final"], v["reason"]) for (h, _i), v in pc.items()]
        st = catchup_stats([[tuple(iv) for iv in sim.x_range[h]] for h in range(mod.N_HOSTS)], calls, mod.N_HOSTS)
        row.update({"range_all": st["range_all"], "range_hosts": st["range_hosts"],
                    "range_lens": ";".join(map(str, st["range_lens"])),
                    "chain_lens": ";".join(map(str, st["chain_lens"])),
                    "held_in_cu": st["held_in_cu"], "held_in_cu_timeout": st["held_in_cu_timeout"]})
        full = out["q_total"] + out["v_total"]
        row["n3_full_count"] = full
        row["n3_core_count"] = full - out["v_toolsig"]
        row.update(realized(wl["calls"], cp["L"], cp["T"]))
        row["wl_sha256"] = wl_sha(wl)
    return row, {}, errs


# ----------------------------------------------------------------- part C
def task_C(t):
    cell, method, seed = t
    mod = M["C"]
    cp = M["cellsC"][cell]
    W = CFG["workload"]
    fmt = CFG["partC"]["skew_seed_format"]

    def once():
        wl = mod.gen_workload(seed, W, cp)
        theta = mod.host_offsets(seed, cp, fmt)
        res = mod.Sim(method, cp, wl, seed, theta).run()
        return wl, theta, res
    status, att, got, errs = attempts2(once)
    var, val = M["metaC"][cell]
    row = {"part": "C", "variant": "W0", "cell": cell, "var": var, "val": val, "servers": cp["servers"],
           "tools_per_server": cp["tools_per_server"], "hosts": cp["hosts"], "n_revocations": cp["n_revocations"],
           "burst": cp["burst"], "n_updates": cp["n_updates"], "L": cp["L"], "d": cp["d"], "g": cp["g"], "r": cp["r"],
           "p_late": cp["p_late"], "method": method, "seed": seed, "status": status, "attempts": att}
    reg = {}
    if got is not None:
        wl, theta, res = got
        for k in mod.RES_COLS[13:]:
            row[k] = res[k]
        row["catchup_queries"] = res["catchup_queries"]
        row["catchup_certs"] = res["catchup_certs"]
        full = res["q_total"] + res["v_total"]
        row["n3_full_count"] = full
        row["n3_core_count"] = full - res["v_toolsig"]
        row.update(realized(wl["calls"], cp["L"], cp["T"]))
        if status == "ok" and cell in CFG["partC"]["e005_cells"] and method in CFG["partC"]["existing_methods"]:
            res2 = dict(res); res2["status"] = "ok"; res2["attempts"] = 1; res2["_x_theta"] = theta
            reg["e005_line"] = mod.csv_line(mod.result_row_e5(M["cellsC_keyed"], M["metaC"],
                                                              ("e005", cell, method, seed, res2, [])))
    return row, reg, errs


def dispatch(t):
    part = t[0]
    if part == "A":
        return task_A(t[1:])
    if part == "B":
        return task_B(t[1:])
    return task_C(t[1:])


# ----------------------------------------------------------------- output helpers
def fmt(x, nd=6):
    if x is None:
        return ""
    if isinstance(x, float):
        return ("%." + str(nd) + "g") % x
    return x


def write_csv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow([fmt(r.get(c, "")) if isinstance(r.get(c, ""), float) else r.get(c, "") for c in cols])


class Logger:
    def __init__(self, path):
        self.fh = open(path, "w", encoding="utf-8", newline="\n")
        try:
            sys.stdout.reconfigure(errors="backslashreplace")
        except Exception:
            pass

    def __call__(self, msg):
        print(msg, flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


def read_lines(path):
    with open(path, "rb") as fh:
        return fh.read().decode("utf-8").splitlines(keepends=True)


# ----------------------------------------------------------------- summary
def summarise(rows, Delta, nominal_gap=None):
    ok = [r for r in rows if r["status"] == "ok"]
    s = {"runs_planned": len(rows), "runs_ok": len(ok),
         "first_fail_retry_ok": sum(1 for r in rows if r["status"] == "first_fail_retry_ok"),
         "first_fail_retry_fail": sum(1 for r in rows if r["status"] == "first_fail_retry_fail")}
    if not ok:
        return s

    def n(k):
        return sum(int(r[k]) for r in ok)
    n1r = [int(r["N1_run"]) for r in ok]
    n1e = [int(x) for r in ok for x in str(r["n1_events"]).split(";") if x != ""]
    calls = n("calls")
    he = sum(int(r["host_epochs"]) for r in ok)
    s.update({"N1": max(n1r), "N1_run_p50": q_near(n1r, 0.5), "N1_run_p95": q_near(n1r, 0.95),
              "N1_event_p50": q_near(n1e, 0.5), "N1_event_p95": q_near(n1e, 0.95),
              "runs_N1_gt_Delta": sum(1 for x in n1r if x > Delta),
              "N2_num": n("normal_err"), "N2_den": n("normal"),
              "N2": n("normal_err") / n("normal") if n("normal") else None,
              "N2_block": n("normal_err_block"), "N2_timeout": n("normal_err_timeout"),
              "N2_late_allow": n("normal_err") - n("normal_err_block") - n("normal_err_timeout"),
              "N3_full": 1000.0 * n("n3_full_count") / calls if calls else None,
              "N3_core": 1000.0 * n("n3_core_count") / calls if calls else None,
              "calls": calls, "held": n("held"), "wrongful_rev_blocks": n("wrongful_rev_blocks"),
              "revoked_allowed": n("revoked_allowed"),
              "wl_calls_total": n("wl_calls_total"),
              "calls_per_host_epoch_mean": n("wl_calls_total") / he if he else None,
              "calls_per_host_epoch_min": min(int(r["calls_per_host_epoch_min"]) for r in ok),
              "calls_per_host_epoch_max": max(int(r["calls_per_host_epoch_max"]) for r in ok)})
    if nominal_gap:
        s["calls_per_host_epoch_nominal"] = ok[0]["L"] / nominal_gap
    if ok[0]["part"] == "B":
        rl = [int(x) for r in ok for x in str(r["range_lens"]).split(";") if x != ""]
        cl = [int(x) for r in ok for x in str(r["chain_lens"]).split(";") if x != ""]
        s.update({"range_total": n("range_all"), "range_per_run": n("range_all") / len(ok),
                  "runs_with_range": sum(1 for r in ok if int(r["range_all"]) > 0),
                  "run_hosts_with_range": n("range_hosts"),
                  "recovery_n": len(rl), "recovery_p50": q_near(rl, 0.5), "recovery_p95": q_near(rl, 0.95),
                  "recovery_max": max(rl) if rl else None,
                  "chain_n": len(cl), "chain_p50": q_near(cl, 0.5), "chain_p95": q_near(cl, 0.95),
                  "chain_max": max(cl) if cl else None,
                  "held_in_catchup": n("held_in_cu"), "held_in_catchup_timeout": n("held_in_cu_timeout")})
    if ok[0]["part"] in ("A", "C"):
        s["catchup_queries"] = n("catchup_queries") if "catchup_queries" in ok[0] else "NA"
    if ok[0].get("method") == "b_plus" and ok[0]["part"] == "A":
        s["ts_expired_all"] = n("ts_expired_all")
        s["runs_with_ts_expired"] = sum(1 for r in ok if int(r["ts_expired_all"]) > 0)
        for k in ("rtuf_reuse_ts", "rtuf_reuse_snap"):
            s[k] = sum(int(r[k]) for r in ok if r.get(k, "") != "")
    return s


SUM_COLS = ["part", "model", "variant", "cell", "cell_e018", "var", "val", "L", "d", "g", "r", "p_late", "late_max_mult",
            "servers", "tools_per_server", "hosts", "n_revocations", "burst", "n_updates", "method", "method_label",
            "c_choice", "runs_planned", "runs_ok", "first_fail_retry_ok", "first_fail_retry_fail",
            "N1", "N1_run_p50", "N1_run_p95", "N1_event_p50", "N1_event_p95", "runs_N1_gt_Delta",
            "N2", "N2_num", "N2_den", "N2_block", "N2_timeout", "N2_late_allow", "N3_full", "N3_core", "calls", "held",
            "wrongful_rev_blocks", "revoked_allowed", "wl_calls_total", "calls_per_host_epoch_mean",
            "calls_per_host_epoch_min", "calls_per_host_epoch_max", "calls_per_host_epoch_nominal",
            "range_total", "range_per_run", "runs_with_range", "run_hosts_with_range", "recovery_n", "recovery_p50",
            "recovery_p95", "recovery_max", "chain_n", "chain_p50", "chain_p95", "chain_max", "held_in_catchup",
            "held_in_catchup_timeout", "catchup_queries", "ts_expired_all", "runs_with_ts_expired", "rtuf_reuse_ts",
            "rtuf_reuse_snap"]

CMP_COLS = ["part", "comparison", "cell", "variant_X", "model_X", "method_X", "variant_Y", "model_Y", "method_Y",
            "c_chosen", "n_pairs", "N1_X", "N1_Y", "N1_diff",
            "N2_X", "N2_Y", "N2_diff", "N2_diff_lo", "N2_diff_hi", "N2_line",
            "N3full_X", "N3full_Y", "N3full_rel", "N3full_rel_lo", "N3full_rel_hi", "N3full_line", "N3full_absdiff",
            "N3core_X", "N3core_Y", "N3core_rel", "N3core_rel_lo", "N3core_rel_hi", "N3core_line", "N3core_absdiff",
            "note"]


def three(lo, hi, eps):
    """B06 0절 비교 문장 3단계."""
    if lo > eps or hi < -eps:
        return "다르다"
    if lo >= -eps and hi <= eps:
        return "작다(동등 범위 안)"
    return "미결정"


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=None)
    ap.add_argument("--parts", default="A,B,C")
    ap.add_argument("--seeds", default=None, help="smoke only: comma list overriding both seed lists")
    ap.add_argument("--smoke", action="store_true", help="smoke only: regressions by key, no stop")
    ap.add_argument("--workers", type=int, default=None)
    args = ap.parse_args()
    cfg_path = args.config if os.path.isabs(args.config) else os.path.join(HERE, args.config)
    cfg = load_config(cfg_path)
    if args.seeds:
        s = [int(x) for x in args.seeds.split(",")]
        cfg["seeds_AB"] = s
        cfg["seeds_C"] = s
    out = args.out or HERE
    os.makedirs(out, exist_ok=True)
    log = Logger(os.path.join(out, "log.txt"))
    try:
        _main(cfg, cfg_path, out, args, log)
    except SystemExit:
        raise
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        raise
    finally:
        log("P7-E020 end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))


def _main(cfg, cfg_path, out, args, log):
    import numpy as np
    log("P7-E020 start %s (wall-clock bookkeeping only; not used by any metric or verdict)"
        % datetime.now().isoformat(timespec="seconds"))
    log("run.py sha256 %s" % sha_file(os.path.abspath(__file__)))
    log("config.yaml sha256 %s" % sha_file(cfg_path))
    log("python %s | numpy %s" % (sys.version.replace("\n", " "), np.__version__))
    if args.seeds or args.smoke:
        log("SMOKE: seeds %s parts %s (not a registered run; numbers discarded)" % (args.seeds, args.parts))
    F, I = cfg["files"], cfg["inputs"]
    for k in ("orig_E013_run", "sim_e018", "orig_E005_run", "sim_e020a", "sim_e020b", "sim_e020c", "e011_sim_e003"):
        got = sha_file(P(F[k]))
        log("file %s sha256 %s (config %s)" % (F[k], got, F[k + "_sha256"]))
        if got != F[k + "_sha256"]:
            log("STOP: sha256 mismatch for %s" % F[k])
            sys.exit(3)
    got = sha_file(P(F["sim_e018_original"]))
    log("original %s sha256 %s (copy %s) -> %s" % (F["sim_e018_original"], got, F["sim_e018_sha256"],
                                                    "same" if got == F["sim_e018_sha256"] else "DIFF"))
    ref = {}
    for k in ("e013_results", "e003_results", "e011b_results", "e018_results", "e005_results"):
        b = open(P(I[k]), "rb").read()
        got = sha_bytes(b)
        log("input %s sha256 %s (config %s)" % (I[k], got, I[k + "_sha256"]))
        if got != I[k + "_sha256"]:
            log("STOP: input sha256 mismatch")
            sys.exit(3)
        ref[k] = b.decode("utf-8").splitlines(keepends=True)
    init_worker(cfg)
    parts = args.parts.split(",")
    Delta = cfg["verdict"]["Delta"]
    sAB, sC = cfg["seeds_AB"], cfg["seeds_C"]
    workers = args.workers or cfg["workers"]
    log("workers %d" % workers)
    pool = Pool(workers, initializer=init_worker, initargs=(cfg,))

    nfail = {"first_fail": 0, "retry_ok": 0, "retry_fail": 0}

    def run_batch(tasks, label):
        res = []
        for i, (row, reg, errs) in enumerate(pool.imap_unordered(dispatch, tasks, chunksize=8)):
            res.append((row, reg))
            for e in errs:
                log("ERROR %s %s %s %s seed %s attempt-failure:\n%s"
                    % (row["part"], row["variant"], row["cell"], row["method"], row["seed"], e))
            if row["status"] != "ok":
                nfail["first_fail"] += 1
                nfail["retry_ok" if row["status"] == "first_fail_retry_ok" else "retry_fail"] += 1
            if (i + 1) % 10000 == 0:
                log("%s progress %d/%d (%s)" % (label, i + 1, len(tasks), datetime.now().isoformat(timespec="seconds")))
        log("%s done %d runs (%s)" % (label, len(tasks), datetime.now().isoformat(timespec="seconds")))
        return res

    status = {"run_id": "P7-E020", "smoke": bool(args.seeds or args.smoke), "parts": parts}
    regrows = []
    A_rows, B_rows, C_rows = [], [], []
    cellsA = M["cellsA"]
    orderA = sorted(cellsA, key=lambda k: ({"grid": 0, "diag": 1}[k[0]], k[1]))
    cell_names = [c for (_s, c) in orderA]
    PA = cfg["partA"]

    # ================================================================ part A
    if "A" in parts:
        bvar = PA["bplus_variant"]
        ph1 = [("A", "W0", s, c, m, sd, bvar if m == "b_plus" else "-") for (s, c) in orderA for m in PA["methods"]
               for sd in sAB]
        res1 = run_batch(ph1, "A phase1 (W0)")
        # ---- R1
        e13 = {}
        for ln in ref["e013_results"][1:]:
            f = next(csv.reader([ln]))
            if f[len(M["A"].RES_COLS)] == "A" and f[8] in ("P_fix", "e"):
                e13[(f[1], f[8], int(f[10]))] = ln
        e03 = {}
        for ln in ref["e003_results"][1:]:
            f = next(csv.reader([ln]))
            if f[0] == "grid" and f[8] in ("a", "a_cache", "c", "d"):
                m = f[9] if f[8] == "c" else f[8]
                e03[(f[1], m, int(f[10]))] = ln
        seedset = set(sAB)
        r1a = [(k, ln) for k, ln in sorted(e13.items(), key=lambda kv: (cell_names.index(kv[0][0]),
                                                                          ["P_fix", "e"].index(kv[0][1]), kv[0][2]))
               if k[2] in seedset]
        r1b = [(k, ln) for k, ln in sorted(e03.items(), key=lambda kv: (kv[0][0], ["a", "a_cache", "c1", "c2", "d"]
                                                                          .index(kv[0][1]), kv[0][2]))
               if k[2] in seedset]
        mine13 = {(r["cell"], r["method"], r["seed"]): g["e013_line"] for r, g in res1 if "e013_line" in g}
        mine03 = {(r["cell"], r["method"], r["seed"]): g["e003_line"] for r, g in res1 if "e003_line" in g}
        n13 = sum(1 for k, ln in r1a if mine13.get(k) == ln)
        n03 = sum(1 for k, ln in r1b if mine03.get(k) == ln)
        for k, ln in r1a:
            regrows.append({"check": "R1_E013", "part": "A", "variant": "W0", "cell": k[0], "method": k[1], "seed": k[2],
                            "equal": int(mine13.get(k) == ln)})
        for k, ln in r1b:
            regrows.append({"check": "R1_E003", "part": "A", "variant": "W0", "cell": k[0], "method": k[1], "seed": k[2],
                            "equal": int(mine03.get(k) == ln)})
        blk13 = "".join(ln for _k, ln in r1a) == "".join(mine13.get(k, "") for k, _ln in r1a)
        blk03 = "".join(ln for _k, ln in r1b) == "".join(mine03.get(k, "") for k, _ln in r1b)
        exp13 = len(cell_names) * 2 * len(sAB)
        exp03 = 16 * 5 * len(sAB)
        r1_ok = (n13 == len(r1a) == exp13 == len(mine13) and n03 == len(r1b) == exp03 == len(mine03)
                 and blk13 and blk03)
        log("R1 (A W0 vs E013 P_fix/e rows): %d/%d rows byte-identical (expected %d), concatenated %s | "
            "(A W0 vs E003 a/a_cache/c1/c2/d G01-G16, E003 50-column rows): %d/%d (expected %d), concatenated %s -> %s"
            % (n13, len(r1a), exp13, "same" if blk13 else "DIFF", n03, len(r1b), exp03, "same" if blk03 else "DIFF",
               "PASS" if r1_ok else "FAIL"))
        status["R1"] = {"e013_rows": len(r1a), "e013_identical": n13, "e013_block_same": blk13, "e003_rows": len(r1b),
                        "e003_identical": n03, "e003_block_same": blk03, "pass": r1_ok}
        if not r1_ok and not status["smoke"]:
            log("STOP: R1 failed -> part A invalid (B06 4-A); nothing further is run")
            json.dump(status, open(os.path.join(out, "status.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            write_csv(os.path.join(out, "regression.csv"), ["check", "part", "variant", "cell", "method", "seed", "equal"],
                      regrows)
            sys.exit(2)
        # ---- R2
        hdr = next(csv.reader([ref["e011b_results"][0]]))
        ix = {c: i for i, c in enumerate(hdr)}
        cmpc = M["A"].RES_COLS[13:] + ["ts_expired_all", "rtuf_reuse_ts", "rtuf_reuse_snap", "rtuf_reuse_ts_all",
                                       "rtuf_reuse_snap_all"]
        e11 = {}
        for ln in ref["e011b_results"][1:]:
            f = next(csv.reader([ln]))
            if f[ix["source"]] == "E003" and f[ix["variant"]] == "rtuf" and f[ix["method"]] == "b_plus":
                e11[(f[ix["cell"]], int(f[ix["seed"]]))] = [f[ix[c]] for c in cmpc]
        mineb = {(r["cell"], r["seed"]): [str(r.get(c, "")) for c in cmpc] for r, _g in res1
                 if r["method"] == "b_plus" and r["set"] == "grid" and r["status"] == "ok"}
        keys2 = sorted(k for k in e11 if k[1] in seedset)
        n2 = 0
        for k in keys2:
            eq = int(mineb.get(k) == e11[k])
            n2 += eq
            regrows.append({"check": "R2_E011b_rtuf", "part": "A", "variant": "W0", "cell": k[0], "method": "b_plus",
                            "seed": k[1], "equal": eq})
        r2_ok = n2 == len(keys2) == 16 * len(sAB) == len(mineb)
        log("R2 (A W0 b_plus G01-G16 vs E011b E003 rtuf, columns %s): %d/%d runs equal (expected %d) -> %s"
            % ("calls..ev_windows + ts_expired_all + rtuf_reuse_*", n2, len(keys2), 16 * len(sAB),
               "PASS" if r2_ok else "FAIL"))
        status["R2"] = {"runs": len(keys2), "equal": n2, "pass": r2_ok}
        if not r2_ok and not status["smoke"]:
            bvar = "spec"
            log("R2 failed -> (b+) column rerun as the E013 statement variant: '%s' (B06 4-A)" % PA["bplus_fallback_label"])
            res1 = [x for x in res1 if x[0]["method"] != "b_plus"]
            res1 += run_batch([("A", "W0", s, c, "b_plus", sd, "spec") for (s, c) in orderA for sd in sAB],
                              "A phase1 b_plus spec")
        status["A_bplus_variant"] = bvar
        status["A_bplus_label"] = PA["bplus_label"] if bvar == "rtuf" else PA["bplus_fallback_label"]
        ph2 = [("A", wv, s, c, m, sd, bvar if m == "b_plus" else "-") for wv in PA["variants"][1:] for (s, c) in orderA
               for m in PA["methods"] for sd in sAB]
        res2 = run_batch(ph2, "A phase2 (W1-W3)")
        A_rows = [r for r, _g in res1 + res2]
        # internal: same workload across methods for one (variant, cell, seed)
        wlA = {}
        bad = 0
        for r in A_rows:
            if r["status"] != "ok":
                continue
            k = (r["variant"], r["cell"], r["seed"])
            if k in wlA and wlA[k] != r["wl_sha256"]:
                bad += 1
            wlA.setdefault(k, r["wl_sha256"])
        log("A internal: gen_workload sha256 equal across the 8 methods for every (variant, cell, seed): %s (%d differ)"
            % (bad == 0, bad))
        status["A_wl_same_across_methods"] = bad == 0

    # ================================================================ part B
    if "B" in parts:
        PB = cfg["partB"]
        ph0 = [("B", PB["regression_variant"], c, m, sd) for c in cell_names for m in PB["methods"] for sd in sAB]
        resB0 = run_batch(ph0, "B phase0 (W0, R3)")
        hdr = next(csv.reader([ref["e018_results"][0]]))
        ix = {c: i for i, c in enumerate(hdr)}
        inv = {v: k for k, v in PB["cells18"].items()}
        e18 = {}
        for ln in ref["e018_results"][1:]:
            f = next(csv.reader([ln]))
            if f[ix["part"]] == "S" and f[ix["model"]] == "chain" and f[ix["delay"]] == "seq" \
                    and f[ix["cell"]] in inv and f[ix["method"]] in PB["methods"]:
                e18[(inv[f[ix["cell"]]], f[ix["method"]], int(f[ix["seed"]]))] = [f[ix[c]] for c in R3_COLS]
        mine = {(r["cell"], r["method"], r["seed"]): [str(r.get(c, "")) for c in R3_COLS] for r, _g in resB0
                if r["status"] == "ok"}
        keys3 = sorted(k for k in e18 if k[2] in set(sAB))
        n3 = 0
        for k in keys3:
            eq = int(mine.get(k) == e18[k])
            n3 += eq
            regrows.append({"check": "R3_E018_S", "part": "B", "variant": "W0", "cell": k[0], "method": k[1],
                            "seed": k[2], "equal": eq})
        r3_ok = n3 == len(keys3) == len(cell_names) * 2 * len(sAB) == len(mine)
        log("R3 (B W0 P_fix/e vs E018 part S chain seq, %d columns incl. wl_sha256): %d/%d runs equal (expected %d) -> %s"
            % (len(R3_COLS), n3, len(keys3), len(cell_names) * 2 * len(sAB), "PASS" if r3_ok else "FAIL"))
        status["R3"] = {"runs": len(keys3), "equal": n3, "pass": r3_ok}
        if not r3_ok and not status["smoke"]:
            log("R3 failed -> part B invalid (harness); part B W1-W3 not run")
            status["B_invalid"] = True
        else:
            ph = [("B", wv, c, m, sd) for wv in PB["variants"] for c in cell_names for m in PB["methods"] for sd in sAB]
            resB = run_batch(ph, "B phase1 (W1-W3)")
            B_rows = [r for r, _g in resB0 + resB]
        if A_rows and B_rows:
            ak = {(r["variant"], r["cell"], r["seed"]): r["wl_sha256"] for r in A_rows if r["status"] == "ok"}
            ekeys = ["N1_run", "n1_events", "calls", "normal", "normal_err", "held", "q_total", "v_total"]
            ae = {(r["variant"], r["cell"], r["seed"]): [str(r[k]) for k in ekeys] for r in A_rows
                  if r["status"] == "ok" and r["method"] == "e"}
            nw = nwe = ne = nee = 0
            for r in B_rows:
                if r["status"] != "ok":
                    continue
                k = (r["variant"], r["cell"], r["seed"])
                nw += 1
                eq = int(ak.get(k) == r["wl_sha256"])
                nwe += eq
                if r["method"] == "e":
                    ne += 1
                    eqe = int(ae.get(k) == [str(r[x]) for x in ekeys])
                    nee += eqe
                    regrows.append({"check": "B_e_equals_A_e", "part": "B", "variant": r["variant"], "cell": r["cell"],
                                    "method": "e", "seed": r["seed"], "equal": eqe})
                regrows.append({"check": "B_wl_sha_equals_A", "part": "B", "variant": r["variant"], "cell": r["cell"],
                                "method": r["method"], "seed": r["seed"], "equal": eq})
            bw_ok = nw == nwe and nw > 0
            be_ok = ne == nee and ne > 0
            log("B input check: gen_workload sha256 B = A for %d/%d B runs -> %s | (e) values B = A (%s) for %d/%d -> %s"
                % (nwe, nw, "PASS" if bw_ok else "FAIL", ",".join(ekeys), nee, ne, "PASS" if be_ok else "FAIL"))
            status["B_wl_sha_equals_A"] = {"runs": nw, "equal": nwe, "pass": bw_ok}
            status["B_e_equals_A"] = {"runs": ne, "equal": nee, "pass": be_ok}
            if not bw_ok and not status["smoke"]:
                status["B_invalid"] = True
                log("B input sha256 check failed -> part B invalid (B06 4-B)")

    # ================================================================ part C
    if "C" in parts:
        PC = cfg["partC"]
        cellsC = M["cellsC"]
        orderC = sorted(cellsC)
        log("C cells %d: %s" % (len(orderC), json.dumps({c: M["metaC"][c] for c in orderC})))
        log("C note: %s" % PC["registered_count_note"])
        phC = [("C", c, m, sd) for c in orderC for m in PC["methods"] for sd in sC]
        resC = run_batch(phC, "C")
        C_rows = [r for r, _g in resC]
        e5 = {}
        for ln in ref["e005_results"][1:]:
            f = next(csv.reader([ln]))
            if f[1] in PC["e005_cells"]:
                m = f[9] if f[8] == "c" else f[8]
                e5[(f[1], m, int(f[10]))] = ln
        mine5 = {(r["cell"], r["method"], r["seed"]): g["e005_line"] for r, g in resC if "e005_line" in g}
        keys5 = sorted((k for k in e5 if k[2] in set(sC) and k[1] in PC["existing_methods"]),
                       key=lambda k: (k[0], PC["existing_methods"].index(k[1]), k[2]))
        n5 = 0
        for k in keys5:
            eq = int(mine5.get(k) == e5[k])
            n5 += eq
            regrows.append({"check": "C_E005", "part": "C", "variant": "W0", "cell": k[0], "method": k[1], "seed": k[2],
                            "equal": eq})
        blk5 = "".join(e5[k] for k in keys5) == "".join(mine5.get(k, "") for k in keys5)
        exp5 = len(PC["e005_cells"]) * len(PC["existing_methods"]) * len(sC)
        c_ok = n5 == len(keys5) == exp5 == len(mine5) and blk5
        log("C regression (existing methods, E005 sigma-0 cells %s vs E005 results.csv rows): %d/%d byte-identical "
            "(expected %d), concatenated %s -> %s" % (",".join(PC["e005_cells"]), n5, len(keys5), exp5,
                                                      "same" if blk5 else "DIFF", "PASS" if c_ok else "FAIL"))
        status["C_regression"] = {"rows": len(keys5), "equal": n5, "block_same": blk5, "pass": c_ok}
        if not c_ok and not status["smoke"]:
            status["C_invalid"] = True
    pool.close()
    pool.join()

    # ================================================================ write results
    VALS = M["A"].RES_COLS[13:]
    A_COLS = ["part", "variant", "set", "cell", "L", "d", "g", "r", "p_late", "late_max_mult", "dist", "method",
              "bplus_variant", "seed", "status", "attempts"] + VALS + \
             ["n3_full_count", "n3_core_count", "ts_expired_all", "rtuf_reuse_ts", "rtuf_reuse_snap", "rtuf_reuse_ts_all",
              "rtuf_reuse_snap_all", "wl_calls_total", "host_epochs", "calls_per_host_epoch_mean",
              "calls_per_host_epoch_min", "calls_per_host_epoch_max", "wl_sha256"]
    B_COLS = ["part", "variant", "cell", "cell_e018", "L", "d", "g", "r", "p_late", "late_max_mult", "method", "seed",
              "status", "attempts"] + B_BASE + ["v_toolsig"] + B_CU + \
             ["n3_full_count", "n3_core_count", "wl_calls_total", "host_epochs", "calls_per_host_epoch_mean",
              "calls_per_host_epoch_min", "calls_per_host_epoch_max", "wl_sha256"]
    C_COLS = ["part", "variant", "cell", "var", "val", "servers", "tools_per_server", "hosts", "n_revocations", "burst",
              "n_updates", "L", "d", "g", "r", "p_late", "method", "seed", "status", "attempts"] + VALS + \
             ["catchup_queries", "catchup_certs", "n3_full_count", "n3_core_count", "wl_calls_total", "host_epochs",
              "calls_per_host_epoch_mean", "calls_per_host_epoch_min", "calls_per_host_epoch_max"]
    mA = PA["methods"]
    vA = PA["variants"]
    A_rows.sort(key=lambda r: (vA.index(r["variant"]), cell_names.index(r["cell"]), mA.index(r["method"]), r["seed"]))
    B_rows.sort(key=lambda r: (vA.index(r["variant"]), cell_names.index(r["cell"]), r["method"] != "P_fix", r["seed"]))
    C_rows.sort(key=lambda r: (r["cell"], cfg["partC"]["methods"].index(r["method"]), r["seed"]))
    if A_rows:
        write_csv(os.path.join(out, "results.csv"), A_COLS, A_rows)
    if B_rows:
        write_csv(os.path.join(out, "results_partB.csv"), B_COLS, B_rows)
    if C_rows:
        write_csv(os.path.join(out, "results_partC.csv"), C_COLS, C_rows)
    write_csv(os.path.join(out, "regression.csv"), ["check", "part", "variant", "cell", "method", "seed", "equal"],
              regrows)
    log("results: A %d rows (results.csv) · B %d rows (results_partB.csv) · C %d rows (results_partC.csv)"
        % (len(A_rows), len(B_rows), len(C_rows)))

    # ================================================================ summary
    groups = {}
    for r in A_rows + B_rows + C_rows:
        groups.setdefault((r["part"], r["variant"], r["cell"], r["method"]), []).append(r)
    S = {}
    labels = {"P_fix": "P_fix (CallGate)", "e": "(e)", "a": "(a)", "a_cache": "(a')", "c1": "(c1)", "c2": "(c2)",
              "d": "(d)", "P": "P (E005 variant)"}
    for key, rows in groups.items():
        part, wv, cell, m = key
        r0 = rows[0]
        s = summarise(rows, Delta, nominal_gap=r0["g"])
        s.update({"part": part, "model": "cumulative" if part == "A" else "chained", "variant": wv, "cell": cell,
                  "method": m})
        for k in ("cell_e018", "var", "val", "L", "d", "g", "r", "p_late", "late_max_mult", "servers", "tools_per_server",
                  "hosts", "n_revocations", "burst", "n_updates"):
            if k in r0:
                s[k] = r0[k]
        if m == "b_plus":
            s["method_label"] = status.get("A_bplus_label", "") if part == "A" else cfg["partC"]["bplus_label"]
        else:
            s["method_label"] = labels.get(m, m)
        S[key] = s
    # (c) choice rule (B06 4-A): smaller N3-full, then smaller N2, then (c2)
    for (part, wv, cell, m), s in list(S.items()):
        if m != "c1":
            continue
        s2 = S.get((part, wv, cell, "c2"))
        if s2 is None or "N3_full" not in s or "N3_full" not in s2:
            continue
        if s["N3_full"] < s2["N3_full"] or (s["N3_full"] == s2["N3_full"] and s["N2"] < s2["N2"]):
            ch = "c1"
        else:
            ch = "c2"
        s["c_choice"] = int(ch == "c1")
        s2["c_choice"] = int(ch == "c2")

    def sort_key(k):
        part, wv, cell, m = k
        po = "ABC".index(part)
        co = cell_names.index(cell) if part in ("A", "B") else sorted(M["cellsC"]).index(cell)
        ml = mA if part != "C" else cfg["partC"]["methods"]
        return (po, vA.index(wv), co, ml.index(m))
    skeys = sorted(S, key=sort_key)
    write_csv(os.path.join(out, "summary.csv"), SUM_COLS, [S[k] for k in skeys])
    log("summary.csv %d rows" % len(skeys))

    # ================================================================ bootstrap comparisons (B06 0절)
    BS = cfg["bootstrap"]
    e2, e3 = cfg["eps2"], cfg["eps3"]
    mats = {}

    def matrix(n):
        if n not in mats:
            brng = random.Random(BS["seed"])
            Cm = np.zeros((BS["resamples"], n), dtype=np.float64)
            for b in range(BS["resamples"]):
                for _ in range(n):
                    Cm[b, brng.randrange(n)] += 1
            mats[n] = Cm
        return mats[n]
    byrun = {}
    for r in A_rows + B_rows + C_rows:
        byrun[(r["part"], r["variant"], r["cell"], r["method"], r["seed"])] = r

    def vecs(part, wv, cell, m, seeds):
        out_ = {}
        okv = np.zeros(len(seeds))
        cols = {"err": "normal_err", "nor": "normal", "full": "n3_full_count", "core": "n3_core_count", "calls": "calls"}
        arr = {k: np.zeros(len(seeds)) for k in cols}
        n1 = {}
        for i, sd in enumerate(seeds):
            r = byrun.get((part, wv, cell, m, sd))
            if r is None or r["status"] != "ok":
                continue
            okv[i] = 1
            for k, c in cols.items():
                arr[k][i] = float(r[c])
            n1[i] = int(r["N1_run"])
        out_.update(arr)
        out_["ok"] = okv
        out_["n1"] = n1
        return out_

    cmp_rows = []

    def compare(part, kind, cell, X, Y, seeds, c_chosen=""):
        """X, Y = (part, variant, cell, method); differences X - Y (N2), X / Y - 1 (N3)."""
        vx, vy = vecs(*X, seeds), vecs(*Y, seeds)
        mask = vx["ok"] * vy["ok"]
        Cm = matrix(len(seeds))
        row = {"part": part, "comparison": kind, "cell": cell, "variant_X": X[1], "model_X": X[0],
               "method_X": X[3], "variant_Y": Y[1], "model_Y": Y[0], "method_Y": Y[3], "c_chosen": c_chosen,
               "n_pairs": int(mask.sum()), "note": "개별 CI, 탐색적, 다중 비교 보정 없음 (B06 0절)"}
        if mask.sum() == 0:
            cmp_rows.append(row)
            return
        n1x = max(v for i, v in vx["n1"].items() if mask[i]) if vx["n1"] else None
        n1y = max(v for i, v in vy["n1"].items() if mask[i]) if vy["n1"] else None
        row.update({"N1_X": n1x, "N1_Y": n1y, "N1_diff": (n1x - n1y) if n1x is not None and n1y is not None else None})
        sx = {k: float((vx[k] * mask).sum()) for k in ("err", "nor", "full", "core", "calls")}
        sy = {k: float((vy[k] * mask).sum()) for k in ("err", "nor", "full", "core", "calls")}
        bx = {k: Cm @ (vx[k] * mask) for k in ("err", "nor", "full", "core", "calls")}
        by = {k: Cm @ (vy[k] * mask) for k in ("err", "nor", "full", "core", "calls")}
        with np.errstate(divide="ignore", invalid="ignore"):
            if sx["nor"] and sy["nor"]:
                n2x, n2y = sx["err"] / sx["nor"], sy["err"] / sy["nor"]
                d = bx["err"] / bx["nor"] - by["err"] / by["nor"]
                lo, hi = np.percentile(d, [2.5, 97.5])
                row.update({"N2_X": n2x, "N2_Y": n2y, "N2_diff": n2x - n2y, "N2_diff_lo": float(lo),
                            "N2_diff_hi": float(hi), "N2_line": three(float(lo), float(hi), e2)})
            for acc, key in (("full", "N3full"), ("core", "N3core")):
                if not (sx["calls"] and sy["calls"]):
                    continue
                a3 = 1000.0 * sx[acc] / sx["calls"]
                b3 = 1000.0 * sy[acc] / sy["calls"]
                row.update({key + "_X": a3, key + "_Y": b3, key + "_absdiff": a3 - b3})
                if b3 == 0:
                    row[key + "_line"] = "기준 0"
                    continue
                rr = (bx[acc] / bx["calls"]) / (by[acc] / by["calls"]) - 1.0
                lo, hi = np.percentile(rr, [2.5, 97.5])
                row.update({key + "_rel": a3 / b3 - 1.0, key + "_rel_lo": float(lo), key + "_rel_hi": float(hi),
                            key + "_line": three(float(lo), float(hi), e3)})
        cmp_rows.append(row)

    def chosen(part, wv, cell, m):
        s = S.get((part, wv, cell, m), {})
        return s.get("c_choice", "") if m in ("c1", "c2") else ""
    if A_rows:
        for cell in cell_names:
            for m in mA:
                for wv in vA[1:]:
                    compare("A", "variant_minus_W0", cell, ("A", wv, cell, m), ("A", "W0", cell, m), sAB)
            for wv in vA:
                for B in PA["baselines"]:
                    compare("A", "baseline_vs_Pfix", cell, ("A", wv, cell, B), ("A", wv, cell, "P_fix"), sAB,
                            chosen("A", wv, cell, B))
    if B_rows:
        for cell in cell_names:
            for wv in vA:
                for m in cfg["partB"]["methods"]:
                    if A_rows:
                        compare("B", "chain_minus_cum", cell, ("B", wv, cell, m), ("A", wv, cell, m), sAB)
                if A_rows:
                    for B in PA["baselines"]:
                        if B == "e":
                            continue
                        compare("B", "baselineA_vs_chainPfix", cell, ("A", wv, cell, B), ("B", wv, cell, "P_fix"), sAB,
                                chosen("A", wv, cell, B))
                    compare("B", "baselineA_vs_chainPfix", cell, ("B", wv, cell, "e"), ("B", wv, cell, "P_fix"), sAB)
            for m in cfg["partB"]["methods"]:
                for wv in vA[1:]:
                    compare("B", "variant_minus_W0", cell, ("B", wv, cell, m), ("B", "W0", cell, m), sAB)
    if C_rows:
        for cell in sorted(M["cellsC"]):
            for B in cfg["partC"]["baselines"]:
                compare("C", "baseline_vs_Pfix", cell, ("C", "W0", cell, B), ("C", "W0", cell, "P_fix"), sC,
                        chosen("C", "W0", cell, B))
    write_csv(os.path.join(out, "compare.csv"), CMP_COLS, cmp_rows)
    log("compare.csv %d rows (individual CIs, exploratory, no multiple-comparison correction)" % len(cmp_rows))

    # ================================================================ expected properties, alarm
    exp_rows = []
    alarms = []
    for k in skeys:
        s = S[k]
        part, wv, cell, m = k
        if "N1" not in s:
            continue
        if m == "P_fix":
            if s["N1"] > Delta:
                alarms.append((part, wv, cell, s["N1"]))
            if float(s["p_late"]) == 0:
                b = s["L"] + s["d"]
                exp_rows.append({"part": part, "variant": wv, "cell": cell, "method": m,
                                 "property": "P_fix N1 < L + d (p_late 0)", "value": s["N1"], "bound": b,
                                 "holds": int(s["N1"] < b)})
        if m not in ("c1", "d"):
            exp_rows.append({"part": part, "variant": wv, "cell": cell, "method": m,
                             "property": "wrongful_rev_blocks = 0 (methods other than (c1), (d))",
                             "value": s["wrongful_rev_blocks"], "bound": 0, "holds": int(s["wrongful_rev_blocks"] == 0)})
    write_csv(os.path.join(out, "expected.csv"), ["part", "variant", "cell", "method", "property", "value", "bound",
                                                  "holds"], exp_rows)
    nexp_fail = sum(1 for e in exp_rows if not e["holds"])
    log("expected properties (results, not harness checks): %d rows, %d do not hold" % (len(exp_rows), nexp_fail))
    for e in exp_rows:
        if not e["holds"]:
            log("  not holding: %s %s %s %s %s value %s bound %s" % (e["part"], e["variant"], e["cell"], e["method"],
                                                                     e["property"], e["value"], e["bound"]))
    log("ALARM P_fix N1 > Delta: %s" % (alarms if alarms else "none"))

    # ================================================================ figure data
    fig = [{"part": k[0], "variant": k[1], "cell": k[2], "method": k[3], "N1": S[k].get("N1", ""),
            "N2": S[k].get("N2", ""), "N3full": S[k].get("N3_full", ""), "N3core": S[k].get("N3_core", ""),
            "held": S[k].get("held", ""), "callsHE": S[k].get("calls_per_host_epoch_mean", "")}
           for k in skeys if k[0] in ("A", "B")]
    write_csv(os.path.join(out, "fig_load.csv"), ["part", "variant", "cell", "method", "N1", "N2", "N3full", "N3core",
                                                  "held", "callsHE"], fig)
    figc = [{"cell": k[2], "axis": S[k].get("var", ""), "value": S[k].get("val", ""), "method": k[3],
             "N1": S[k].get("N1", ""), "N2": S[k].get("N2", ""), "N3full": S[k].get("N3_full", ""),
             "N3core": S[k].get("N3_core", ""), "held": S[k].get("held", "")} for k in skeys if k[0] == "C"]
    write_csv(os.path.join(out, "fig_scale.csv"), ["cell", "axis", "value", "method", "N1", "N2", "N3full", "N3core",
                                                   "held"], figc)

    # ================================================================ status + report
    status.update({"runs": {"A": len(A_rows), "B": len(B_rows), "C": len(C_rows)},
                   "first_attempt_failures": nfail["first_fail"], "retry_ok": nfail["retry_ok"],
                   "retry_fail": nfail["retry_fail"], "excluded": 0,
                   "expected_rows": len(exp_rows), "expected_not_holding": nexp_fail,
                   "alarm_Pfix_N1_gt_Delta": [list(a) for a in alarms]})
    with open(os.path.join(out, "status.json"), "w", encoding="utf-8") as fh:
        json.dump(status, fh, ensure_ascii=False, indent=1)
    write_report(cfg, status, S, skeys, cmp_rows, exp_rows, alarms, cell_names, out)
    log("attempt failures %d (retry ok %d, retry fail %d) · excluded 0"
        % (nfail["first_fail"], nfail["retry_ok"], nfail["retry_fail"]))


def write_report(cfg, status, S, skeys, cmp_rows, exp_rows, alarms, cell_names, out):
    """report.md generated from computed values (no hand-written numbers)."""
    def f(x, nd=4):
        if x is None or x == "":
            return "—"
        if isinstance(x, float):
            return ("%." + str(nd) + "g") % x
        return str(x)
    L = []
    L.append("# P7-E020 보고 (run.py가 생성 — 손으로 적은 수치 없음)\n")
    L.append("근거: `01_B06_사전등록.md` v1.2 0절 · 4절. 출처 파일: `summary.csv` · `compare.csv` · `expected.csv` · "
             "`regression.csv` · `status.json`. 모든 칸별 CI는 개별 구간이고 탐색적이다(다중 비교 보정 없음).\n")
    L.append("- 경보(P_fix N1 > Δ): %s" % ("; ".join("%s %s %s N1 %s" % a for a in alarms) if alarms else "없음"))
    L.append("- 캡션 고정: A = 누적형 인증서 모형(cumulative-certificate simulation) · B · C = 사슬형(chained-certificate "
             "simulation). B부 표의 기준선 열은 A부 값이다(기준선은 에폭 인증서를 쓰지 않고, 지연 난수가 방식 · 호스트별 "
             "독립 열이다).")
    L.append("- 원고 문장 규칙(등록): 지수 간격은 설계 선택이고, 대안 분포 2종 · 동시 철회 · 규모 · 율에서 본 값은 이 표다. "
             "W1 · W2가 실제 트래픽을 대표한다고 쓰지 않는다.\n")
    L.append("## ① 하네스 확인\n")
    for k in ("R1", "R2", "R3", "B_wl_sha_equals_A", "B_e_equals_A", "C_regression", "A_wl_same_across_methods"):
        if k in status:
            L.append("- %s: `%s`" % (k, json.dumps(status[k], ensure_ascii=False)))
    L.append("- A부 (b⁺) 열 이름: %s" % status.get("A_bplus_label", "—"))
    L.append("- C부 (b⁺) 열 이름: %s" % cfg["partC"]["bplus_label"])
    L.append("- C부 칸 수 주: %s\n" % cfg["partC"]["registered_count_note"])
    L.append("## ② 기대 성질(결과)\n")
    nf = [e for e in exp_rows if not e["holds"]]
    L.append("- %d행 중 성립하지 않음 %d행" % (len(exp_rows), len(nf)))
    for e in nf:
        L.append("  - %s %s %s %s: %s (값 %s, 경계 %s)" % (e["part"], e["variant"], e["cell"], e["method"], e["property"],
                                                       e["value"], e["bound"]))
    L.append("")
    L.append("## ③ A부 · B부 칸 × 방식 × 변형 (N1 최댓값 · N2 · N3-full · N3-core · 보류 · 실현 호출/호스트·에폭 평균 [최소, 최대])\n")
    L.append("| 부 | 변형 | 칸 | 방식 | N1 | N1 실행 p95 | N2 | N2 차단·시간초과·늦은허용 | N3-full | N3-core | 보류 | 호출/호스트·에폭 | 범위 요청/실행 | 회복 p50·p95·max |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for k in skeys:
        if k[0] not in ("A", "B"):
            continue
        s = S[k]
        if "N1" not in s:
            L.append("| %s | %s | %s | %s | 결과 없음 (%s) |||||||||||" % (k[0], k[1], k[2], k[3],
                                                                    json.dumps({x: s.get(x) for x in ("runs_ok",
                                                                                "first_fail_retry_ok", "first_fail_retry_fail")})))
            continue
        rng = "%s [%s, %s]" % (f(s["calls_per_host_epoch_mean"]), s["calls_per_host_epoch_min"], s["calls_per_host_epoch_max"])
        cu = f(s.get("range_per_run")) if k[0] == "B" else "해당 없음"
        rec = ("%s·%s·%s" % (f(s.get("recovery_p50")), f(s.get("recovery_p95")), f(s.get("recovery_max")))
               if k[0] == "B" else "해당 없음")
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s·%s·%s | %s | %s | %s | %s | %s | %s |"
                 % (k[0], k[1], k[2], s.get("method_label", k[3]), s["N1"], s["N1_run_p95"], f(s["N2"]), s["N2_block"],
                    s["N2_timeout"], s["N2_late_allow"], f(s["N3_full"]), f(s["N3_core"]), s["held"], rng, cu, rec))
    L.append("")
    L.append("## ④ C부 축별 (사슬형, 시드 1–100)\n")
    L.append("| 칸 | 축 = 값 | 방식 | N1 | N2 | N3-full | N3-core | 보류 | 호출/호스트·에폭 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for k in skeys:
        if k[0] != "C":
            continue
        s = S[k]
        if "N1" not in s:
            L.append("| %s | %s=%s | %s | 결과 없음 ||||||" % (k[2], s.get("var"), s.get("val"), k[3]))
            continue
        L.append("| %s | %s=%s | %s | %s | %s | %s | %s | %s | %s [%s, %s] |"
                 % (k[2], s["var"], s["val"], s.get("method_label", k[3]), s["N1"], f(s["N2"]), f(s["N3_full"]),
                    f(s["N3_core"]), s["held"], f(s["calls_per_host_epoch_mean"]), s["calls_per_host_epoch_min"],
                    s["calls_per_host_epoch_max"]))
    L.append("")
    L.append("## ⑤ 비교 줄 집계 (0절 3단계, 행 전부는 `compare.csv`)\n")
    tally = {}
    for r in cmp_rows:
        for met in ("N2_line", "N3full_line", "N3core_line"):
            v = r.get(met)
            if v:
                key = (r["part"], r["comparison"], met)
                tally.setdefault(key, {}).setdefault(v, 0)
                tally[key][v] += 1
    L.append("| 부 | 비교 | 지표 | 다르다 | 작다(동등 범위 안) | 미결정 | 기준 0 |")
    L.append("|---|---|---|---|---|---|---|")
    for key in sorted(tally):
        t = tally[key]
        L.append("| %s | %s | %s | %d | %d | %d | %d |" % (key[0], key[1], key[2], t.get("다르다", 0),
                                                          t.get("작다(동등 범위 안)", 0), t.get("미결정", 0), t.get("기준 0", 0)))
    nz = [r for r in cmp_rows if r.get("N1_diff") not in (None, "", 0)]
    L.append("\n- N1 차가 0이 아닌 비교 행: %d / %d (값은 `compare.csv` N1_diff)" % (len(nz), len(cmp_rows)))
    L.append("\n## ⑥ 회계\n")
    L.append("- 실행: A %s · B %s · C %s" % (status["runs"]["A"], status["runs"]["B"], status["runs"]["C"]))
    L.append("- 첫 시도 실패 %s (재시도 완료 %s · 재시도 실패 %s) · 제외 0"
             % (status["first_attempt_failures"], status["retry_ok"], status["retry_fail"]))
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
