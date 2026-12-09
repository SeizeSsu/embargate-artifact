#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E022 part C (01_B06 v1.2 6절): chained-certificate simulator sim_e018 + E12-09 loss branches +
range-request loss rule (sims/sim_e022c.py, built by make_sim_e022c.py), 18 cells (part A 10 + part I 8)
x {P_fix, e} x seeds 1-200 = 7,200 runs, sequential delays (CRN off).
Harness checks (6절 회귀): C-R1 W = 0 cells = the same cells run with the unmodified sims/sim_e018.py
(no outage code), row bytes; C-R2 part C (e) = part A/I (e) of this run folder's results.csv, same key.
Comparisons: chained vs cumulative P_fix (paired seeds, 0절 3 steps), chained vs the W = 0 cell (same windows).
Simulation only; the chained outage is a simulator result, not implementation behaviour (6절 caption).
Usage: python make_sim_e022c.py && python run_partC.py --config config.yaml"""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import random
import sys
import traceback
from datetime import datetime
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run as E22                      # noqa: E402  (cumulative E022 driver helpers; no side effects on import)
import numpy as np                     # noqa: E402


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SIMC = load_mod("sim_e022c", os.path.join(HERE, "sims", "sim_e022c.py"))
SIM0 = load_mod("sim_e018_copy", os.path.join(HERE, "sims", "sim_e018.py"))
CATS = E22.CATS
HCATS = E22.HCATS


class CObs(SIMC.ObsSim):
    """E022 part C observer on top of the E018 observer: E022 window / recovery / hold metrics (same code as the
    cumulative part) + catch-up frequency, range-request lengths, chain lengths, lost range requests."""

    def run(self):
        out = super().run()
        iv = self._iv
        Delta = self.Delta
        out["_e22_iv"] = list(iv)
        out["_e22_win"] = E22.win_counts(self.calls, iv, Delta)
        if iv:
            e_last = iv[-1][1]
            per = []; miss = 0
            for h in range(SIMC.N_HOSTS):
                best = None
                for c in self.calls[h]:
                    if c["dec"] == "allow" and e_last <= c["at"] <= self.T:
                        if best is None or c["at"] < best:
                            best = c["at"]
                if best is None:
                    miss += 1
                else:
                    per.append(best - e_last)
            out["_e22_rec_max"] = max(per) if per else None
            out["_e22_rec_missing"] = miss
        else:
            out["_e22_rec_max"] = None; out["_e22_rec_missing"] = None
        hh = {k: {} for k in HCATS}
        for h in range(SIMC.N_HOSTS):
            for c in self.calls[h]:
                if c["t"] >= self.warm and c.get("entered_hold"):
                    k = E22.call_cat(c["t"], iv, Delta)
                    hl = c["at"] - c["t"]
                    hh[k][hl] = hh[k].get(hl, 0) + 1
        out["_e22_hold"] = hh
        out["_e22_pw"] = {pid: E22.win_counts(self.calls, piv, Delta) for (pid, piv) in self._partners}
        # catch-up (all ticks): range requests, (run, host) with >= 1, lengths send->apply, chains, lost
        lens = []; chains = []; hosts_cu = 0; n_req = 0; n_unapplied = 0
        for h in range(SIMC.N_HOSTS):
            rr = self.x_range[h]
            if rr:
                hosts_cu += 1
            n_req += len(rr)
            cur = None
            for (s, a) in rr:
                if a is None:
                    n_unapplied += 1
                    if cur is not None:
                        chains.append(cur[1] - cur[0]); cur = None
                    continue
                lens.append(a - s)
                if cur is not None and s == cur[1]:
                    cur[1] = a                       # chained: new request sent at the previous apply tick
                else:
                    if cur is not None:
                        chains.append(cur[1] - cur[0])
                    cur = [s, a]
            if cur is not None:
                chains.append(cur[1] - cur[0])
        out["_c_range_req"] = n_req
        out["_c_hosts_cu"] = hosts_cu
        out["_c_range_unapplied"] = n_unapplied
        out["_c_range_lost"] = self.cu_lost
        out["_c_lost_in_cu"] = self.lost_in_cu
        out["_c_lens"] = lens
        out["_c_chains"] = chains
        return out


def run_task_c(task):
    setname, cell, method, seed, cp, W, partner_specs, plain = task
    attempts = 0
    errs = []
    while attempts < 2:
        attempts += 1
        try:
            wl = SIMC.gen_workload(seed, W, cp["g"])
            cp2 = dict(cp)
            ob = cp["outage_rng"]
            cp2["t_o"] = random.Random(seed * ob["mul"] + ob["add"]).randint(ob["lo"], ob["hi"])
            cp2["_iv"] = E22.intervals_for(cp, cp2["t_o"], cp["T"])
            cp2["crn"] = False
            if plain:                                   # C-R1: unmodified sim_e018 (no outage code at all)
                wl0 = SIM0.gen_workload(seed, W, cp["g"])
                res = SIM0.Sim(method, cp2, wl0, seed).run()
            else:
                sim = CObs(method, cp2, wl, seed)
                sim._partners = [(pid, E22.intervals_for(pcp, cp2["t_o"], cp["T"])) for (pid, pcp) in partner_specs]
                res = sim.run()
            res["attempts"] = attempts
            res["status"] = "ok"
            res["_t_o"] = cp2["t_o"]
            return (setname, cell, method, seed, res, errs, plain)
        except Exception:
            errs.append(traceback.format_exc())
    return (setname, cell, method, seed, {"status": "missing", "attempts": attempts}, errs, plain)


C_RCOLS = ["range_req", "hosts_with_catchup", "range_unapplied", "range_lost", "lost_during_catchup",
           "range_len_max", "chain_len_max"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=None)
    ap.add_argument("--seeds", default=None)
    ap.add_argument("--procs", type=int, default=8)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    cfg_path = args.config if os.path.isabs(args.config) else os.path.join(HERE, args.config)
    cfg = E22.load_config(cfg_path)
    if args.seeds:
        cfg["seeds"] = [int(s) for s in args.seeds.split(",")]
    out = args.out or HERE
    os.makedirs(out, exist_ok=True)
    logf = open(os.path.join(out, "log_partC.txt"), "w", encoding="utf-8")
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass

    def log(msg):
        print(msg, flush=True)
        logf.write(msg + "\n")
        logf.flush()
    try:
        _main(cfg, cfg_path, out, args, log)
    except SystemExit:
        raise
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        raise
    finally:
        log("P7-E022 part C end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
        logf.close()


def _main(cfg, cfg_path, out, args, log):
    def sha_f(p):
        with open(p, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    log("P7-E022 part C start %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    log("run_partC.py sha256 %s" % sha_f(os.path.abspath(__file__)))
    log("run.py sha256 %s" % sha_f(os.path.join(HERE, "run.py")))
    log("make_sim_e022c.py sha256 %s" % sha_f(os.path.join(HERE, "make_sim_e022c.py")))
    log("sims/sim_e018.py (copy) sha256 %s" % sha_f(os.path.join(HERE, "sims", "sim_e018.py")))
    src = os.path.normpath(os.path.join(HERE, "..", "P7-E018", "sims", "sim_e018.py"))
    log("P7-E018/sims/sim_e018.py (source, now) sha256 %s" % (sha_f(src) if os.path.exists(src) else "absent"))
    log("sims/sim_e022c.py sha256 %s" % sha_f(os.path.join(HERE, "sims", "sim_e022c.py")))
    log("config.yaml sha256 %s" % sha_f(cfg_path))
    log("python %s; numpy %s" % (sys.version.replace("\n", " "), np.__version__))

    cells = E22.build_cells_e022(cfg)
    for k in cells:                      # sim_e018 base cp keys
        cells[k]["crn"] = False
    seeds = cfg["seeds"]
    methods = cfg["partC"]["methods"]
    W = cfg["workload"]
    ordered = sorted(cells, key=lambda k: (E22.SET_ORDER[k[0]], k[1]))
    tasks = [(s, c, m, sd, cells[(s, c)], W, E22.partners_of(cells, (s, c)), False)
             for (s, c) in ordered for m in methods for sd in seeds]
    w0keys = [k for k in ordered if cells[k]["iv_kind"] == "single" and cells[k]["W"] == 0]
    tasks_r1 = [(s, c, m, sd, cells[(s, c)], W, [], True) for (s, c) in w0keys for m in methods for sd in seeds]
    log("part C cells %d; methods %s; seeds %d; planned runs %d; C-R1 plain sim_e018 runs %d; processes %d"
        % (len(ordered), ",".join(methods), len(seeds), len(tasks), len(tasks_r1), args.procs))
    res = []; res_r1 = []
    with Pool(args.procs) as pool:
        for i, r in enumerate(pool.imap_unordered(run_task_c, tasks + tasks_r1, chunksize=4)):
            for e in r[5]:
                log("ERROR %s %s %s seed %d plain=%s attempt-failure:\n%s" % (r[0], r[1], r[2], r[3], r[6], e))
            (res_r1 if r[6] else res).append(r[:6])
            if (i + 1) % 2000 == 0:
                log("progress %d/%d" % (i + 1, len(tasks) + len(tasks_r1)))
    E22.sort_results(res); E22.sort_results(res_r1)

    acct = {}
    for r in res:
        a = acct.setdefault((r[1], r[2]), {"planned": 0, "ok1": 0, "fail1": 0, "retry_ok": 0})
        a["planned"] += 1
        if r[4]["status"] == "ok" and r[4]["attempts"] == 1:
            a["ok1"] += 1
        else:
            a["fail1"] += 1
            a["retry_ok"] += int(r[4]["status"] == "ok")
    main_res = [r for r in res if r[4]["status"] == "ok" and r[4]["attempts"] == 1]

    def rowb(r):
        return SIMC.csv_line(SIMC.result_row_b(cells, r))

    # ---- C-R1: W = 0 cells, loss-enabled sim (no interval) = unmodified sim_e018, row bytes (RES_COLS_B)
    plain = {(r[1], r[2], r[3]): SIM0.csv_line(SIM0.result_row_b(cells, r)) for r in res_r1}
    r1_rows = []; r1_same = 0
    for r in res:
        if (r[1], r[2], r[3]) in plain:
            same = int(plain[(r[1], r[2], r[3])] == rowb(r))
            r1_same += same
            r1_rows.append(["C-R1", r[1], r[2], r[3], same])
    r1_ok = r1_same == len(plain) == len(r1_rows) and len(plain) > 0
    log("C-R1 (W=0 cells, part C sim = unmodified sim_e018, RES_COLS_B row bytes): %d / %d -> %s"
        % (r1_same, len(plain), "PASS" if r1_ok else "FAIL"))
    # ---- C-R2: part C (e) = cumulative part A/I (e), same key (RES_COLS fields except 'set'; E003 format)
    cum = {}
    with open(os.path.join(HERE, "results.csv"), encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh)
        hdr = next(rd)
        nres = len(SIMC.RES_COLS)
        for f in rd:
            cum[(f[1], f[8], f[10])] = f
    r2_same = 0; r2_n = 0
    for r in res:
        if r[2] != "e":
            continue
        r2_n += 1
        mine = next(csv.reader([SIMC.csv_line(SIMC.result_row(cells, r))]))
        ref = cum.get((r[1], "e", str(r[3])))
        same = int(ref is not None and ref[1:nres] == mine[1:nres])
        r2_same += same
        r1_rows.append(["C-R2", r[1], r[2], r[3], same])
    r2_ok = r2_same == r2_n and r2_n > 0
    log("C-R2 (part C (e) = cumulative part A/I (e), RES_COLS fields 2..%d): %d / %d -> %s"
        % (nres, r2_same, r2_n, "PASS" if r2_ok else "FAIL"))
    with open(os.path.join(out, "regression_partC.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "cell", "method", "seed", "identical"])
        for rr in r1_rows:
            w.writerow(rr)
    if not (r1_ok and r2_ok):
        log("HARNESS INVALID (0절): part C regression failed -- part C values must not be used")

    # ---- results_partC.csv
    with open(os.path.join(out, "results_partC.csv"), "w", newline="", encoding="utf-8") as fh:
        fh.write(SIMC.csv_line(SIMC.RES_COLS_B + ["W", "t_o"] + E22.E22_RCOLS + C_RCOLS))
        for r in res:
            cp = cells[(r[0], r[1])]
            rr = r[4]
            extra = [cp["W"], rr.get("_t_o", "")] + E22.e22_cols(cells, r)
            if rr["status"] == "ok":
                extra += [rr["_c_range_req"], rr["_c_hosts_cu"], rr["_c_range_unapplied"], rr["_c_range_lost"],
                          rr["_c_lost_in_cu"], max(rr["_c_lens"]) if rr["_c_lens"] else "",
                          max(rr["_c_chains"]) if rr["_c_chains"] else ""]
            else:
                extra += [""] * len(C_RCOLS)
            fh.write(rowb(r)[:-2] + "," + SIMC.csv_line(extra))

    # ---- summary_partC.csv (E013 summary code + E022 columns + catch-up)
    for r in main_res:                       # summarise_e013 needs the E012 extra keys
        rr = r[4]
        rr.setdefault("_x_items", 0); rr.setdefault("_x_epochs", 0)
        rr.setdefault("_x_out_normal", 0); rr.setdefault("_x_out_err", 0)
        rr.setdefault("_x_first_allow_max", None); rr.setdefault("_x_first_allow_missing", 0)
    A_cells, set_of, s13 = E22.summarise_e013(cells, main_res, methods)
    s22 = E22.summarise_e022(cells, main_res, methods, set_of)
    agg = {}
    for r in main_res:
        a = agg.setdefault((r[1], r[2]), {"req": 0, "hosts": 0, "runs_cu": 0, "lost": 0, "unapp": 0, "lic": 0,
                                          "lens": [], "chains": []})
        rr = r[4]
        a["req"] += rr["_c_range_req"]; a["hosts"] += rr["_c_hosts_cu"]; a["runs_cu"] += int(rr["_c_range_req"] > 0)
        a["lost"] += rr["_c_range_lost"]; a["unapp"] += rr["_c_range_unapplied"]; a["lic"] += rr["_c_lost_in_cu"]
        a["lens"] += rr["_c_lens"]; a["chains"] += rr["_c_chains"]
    skip = {"N2_out", "N2_out_num", "N2_out_den", "first_allow_mean", "first_allow_p95", "first_allow_max",
            "first_allow_runs", "first_allow_missing_hosts", "items_per_epoch", "items_sum", "epochs"}
    s_cols = [c for c in E22.E13_SCOLS if c not in skip]
    cu_cols = ["range_req_per_run", "range_req_total", "run_host_with_catchup", "runs_with_catchup",
               "range_lost", "range_unapplied", "lost_during_catchup", "range_len_n", "range_len_p50",
               "range_len_p95", "range_len_max", "chain_n", "chain_len_p50", "chain_len_p95", "chain_len_max"]
    with open(os.path.join(out, "summary_partC.csv"), "w", newline="", encoding="utf-8") as fh:
        fh.write(SIMC.csv_line(["model"] + s_cols + E22.E22_SCOLS + cu_cols))
        for c in A_cells:
            for m in methods:
                row = dict(s13[(c, m)]); row["part"] = "C"
                e = dict(s22.get((c, m), {}))
                a = acct.get((c, m), {"planned": 0, "ok1": 0, "fail1": 0, "retry_ok": 0})
                e["planned_runs"] = a["planned"]; e["first_attempt_ok"] = a["ok1"]
                e["first_attempt_failed"] = a["fail1"]; e["retry_ok"] = a["retry_ok"]; e["not_run"] = 0
                g = agg.get((c, m), {"req": 0, "hosts": 0, "runs_cu": 0, "lost": 0, "unapp": 0, "lic": 0,
                                     "lens": [], "chains": []})
                nr = a["ok1"]
                cu = [g["req"] / nr if nr else "", g["req"], g["hosts"], g["runs_cu"], g["lost"], g["unapp"], g["lic"],
                      len(g["lens"]), E22.nr_quant(g["lens"], 0.5), E22.nr_quant(g["lens"], 0.95),
                      max(g["lens"]) if g["lens"] else "", len(g["chains"]), E22.nr_quant(g["chains"], 0.5),
                      E22.nr_quant(g["chains"], 0.95), max(g["chains"]) if g["chains"] else ""]
                fh.write(SIMC.csv_line(["chained-sim"] + [row[k] for k in s_cols] +
                                       [e.get(k, "") for k in E22.E22_SCOLS] + cu))

    # ---- comparisons (0절): chained P_fix vs cumulative P_fix; chained vs W = 0 cell (same windows)
    Bc = cfg["bootstrap"]
    n = len(seeds)
    sidx = {s: i for i, s in enumerate(seeds)}
    C = E22.boot_matrix(n, Bc["resamples"], Bc["seed"])
    pl, ph = Bc["ci_low_pct"], Bc["ci_high_pct"]
    eps2, eps3 = cfg["verdict"]["eps2"], cfg["verdict"]["eps3"]
    runs = {(r[1], r[2], r[3]): r[4] for r in main_res}
    ci_ = {h: i for i, h in enumerate(hdr)}

    def cum_get(cid, m, s, col):
        f = cum.get((cid, m, str(s)))
        return int(f[ci_[col]]) if f is not None and f[ci_[col]] != "" else None

    def vecC(cid, m, fn):
        v = np.zeros(n, dtype=np.int64)
        for s in seeds:
            rr = runs.get((cid, m, s))
            if rr is None:
                return None
            v[sidx[s]] = fn(rr)
        return v

    def vecK(cid, m, col):
        v = np.zeros(n, dtype=np.int64)
        for s in seeds:
            x = cum_get(cid, m, s, col)
            if x is None:
                return None
            v[sidx[s]] = x
        return v
    rows = []
    hdrc = ["comparison", "cell", "g", "W_or_w", "P_iv", "metric", "x", "y", "x_value", "y_value", "diff", "ci_lo",
            "ci_hi", "eps", "class", "resamples_dropped"]
    for c in A_cells:
        cp = cells[(set_of[c], c)]
        for m in methods:
            pairs = [("N2_" + cc, (lambda rr, cc=cc: rr["_e22_win"][cc + "_err"]),
                      (lambda rr, cc=cc: rr["_e22_win"][cc + "_den"]), "w_" + cc + "_err", "w_" + cc + "_den")
                     for cc in CATS] + [("N2", lambda rr: rr["normal_err"], lambda rr: rr["normal"], "normal_err", "normal")]
            for (mn, fn, fd, kn, kd) in pairs:
                nx, dx = vecC(c, m, fn), vecC(c, m, fd)
                ny, dy = vecK(c, m, kn), vecK(c, m, kd)
                base = ["chained_vs_cumulative", c, cp["g"], cp["W"], cp["P_iv"] or "", mn, m + "@chained", m + "@cumulative"]
                if nx is None or ny is None:
                    rows.append(base + [""] * 6 + ["정의 안 됨(결측 시드)", ""]); continue
                if dx.sum() == 0 or dy.sum() == 0:
                    rows.append(base + [""] * 5 + [eps2, "정의 안 됨(분모 0)", ""]); continue
                xv, yv = nx.sum() / dx.sum(), ny.sum() / dy.sum()
                lo, hi, drop = E22.ratio_diff_ci(C, nx, dx, ny, dy, pl, ph)
                rows.append(base + [xv, yv, xv - yv, lo, hi, eps2, E22.classify(lo, hi, eps2), drop])
            nx, dx = vecC(c, m, lambda rr: rr["q_total"] + rr["v_total"]), vecC(c, m, lambda rr: rr["calls"])
            nyq, nyv, dy = vecK(c, m, "q_total"), vecK(c, m, "v_total"), vecK(c, m, "calls")
            base = ["chained_vs_cumulative", c, cp["g"], cp["W"], cp["P_iv"] or "", "N3_full_rel", m + "@chained", m + "@cumulative"]
            if nx is not None and nyq is not None:
                ny = nyq + nyv
                xv, yv = 1000.0 * nx.sum() / dx.sum(), 1000.0 * ny.sum() / dy.sum()
                if yv == 0:
                    rows.append(base + [xv, yv, xv - yv, "", "", eps3, "기준 0(절대 차만)", ""])
                else:
                    lo, hi, drop = E22.rel_ci(C, nx, dx, ny, dy, pl, ph)
                    rows.append(base + [xv, yv, xv / yv - 1.0, lo, hi, eps3, E22.classify(lo, hi, eps3), drop])
                n1x = max(runs[(c, m, s)]["N1_run"] for s in seeds)
                n1y = max(cum_get(c, m, s, "N1_run") for s in seeds)
                rows.append(base[:5] + ["N1", m + "@chained", m + "@cumulative", n1x, n1y, n1x - n1y, "", "", "",
                                        "N1 결정적 최댓값(CI 없음)", ""])
    w0 = {cells[k]["g"]: k[1] for k in cells if cells[k]["iv_kind"] == "single" and cells[k]["W"] == 0}
    for c in A_cells:
        cp = cells[(set_of[c], c)]
        if cp["iv_kind"] == "single" and cp["W"] == 0:
            continue
        c0 = w0[cp["g"]]
        for m in methods:
            for cc in CATS:
                nx = vecC(c, m, lambda rr, cc=cc: rr["_e22_win"][cc + "_err"])
                dx = vecC(c, m, lambda rr, cc=cc: rr["_e22_win"][cc + "_den"])
                ny = vecC(c0, m, lambda rr, cc=cc, c=c: rr["_e22_pw"][c][cc + "_err"])
                dy = vecC(c0, m, lambda rr, cc=cc, c=c: rr["_e22_pw"][c][cc + "_den"])
                base = ["chained_vs_W0_same_windows", c, cp["g"], cp["W"], cp["P_iv"] or "", "N2_" + cc, m, m + "@" + c0]
                if nx is None or ny is None:
                    rows.append(base + [""] * 6 + ["정의 안 됨(결측 시드)", ""]); continue
                if dx.sum() == 0 or dy.sum() == 0:
                    rows.append(base + [""] * 5 + [eps2, "정의 안 됨(분모 0)", ""]); continue
                xv, yv = nx.sum() / dx.sum(), ny.sum() / dy.sum()
                lo, hi, drop = E22.ratio_diff_ci(C, nx, dx, ny, dy, pl, ph)
                rows.append(base + [xv, yv, xv - yv, lo, hi, eps2, E22.classify(lo, hi, eps2), drop])
    with open(os.path.join(out, "compare_partC.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(hdrc)
        for rr in rows:
            w.writerow(rr)
    log("compare_partC.csv rows %d (individual CIs, exploratory -- 0절)" % len(rows))

    # ---- expected properties (results): W = 0 cells P_fix N1 < L + d, (e) wrongful revocation blocks 0
    Lpd = cfg["verdict"]["L_plus_d"]; Delta = cfg["verdict"]["Delta"]
    inv = []
    for c in A_cells:
        cp = cells[(set_of[c], c)]
        is_w0 = cp["iv_kind"] == "single" and cp["W"] == 0
        for m in methods:
            s = s13[(c, m)]
            if m == "P_fix":
                inv.append(["N1 < L+d" + (" (expected, W=0)" if is_w0 else " (reference)"), c, m, s["N1"], Lpd,
                            int(s["N1"] < Lpd), int(is_w0)])
            inv.append(["wrongful revocation blocks = 0" + (" (expected (e), W=0)" if (is_w0 and m == "e") else " (reference)"),
                        c, m, s["wrongful_rev_blocks"], 0, int(s["wrongful_rev_blocks"] == 0), int(is_w0 and m == "e")])
            inv.append(["N1 <= Delta (reference)", c, m, s["N1"], Delta, int(s["N1"] <= Delta), 0])
    with open(os.path.join(out, "expected_partC.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["property", "cell", "method", "value", "bound", "holds", "registered_expectation"])
        for rr in inv:
            w.writerow(rr)
    reg_exp = [rr for rr in inv if rr[6] == 1]
    alarm = [(c, s13[(c, "P_fix")]["N1"]) for c in A_cells if s13[(c, "P_fix")]["N1"] > Delta]
    log("expected properties (registered, W=0 cells): %d / %d hold" % (sum(rr[5] for rr in reg_exp), len(reg_exp)))
    log("part C P_fix N1 > Delta cells: %s" % (alarm if alarm else "none"))
    tot = {k: sum(a[k] for a in acct.values()) for k in ("planned", "ok1", "fail1", "retry_ok")}
    log("ACCOUNTING part C: planned %d, first-attempt ok %d, first-attempt failed %d, retry ok %d, not run 0"
        % (tot["planned"], tot["ok1"], tot["fail1"], tot["retry_ok"]))
    with open(os.path.join(out, "status_partC.json"), "w", encoding="utf-8") as fh:
        json.dump({"run_id": "P7-E022", "part": "C", "C_R1": "PASS" if r1_ok else "FAIL", "C_R1_rows": [r1_same, len(plain)],
                   "C_R2": "PASS" if r2_ok else "FAIL", "C_R2_rows": [r2_same, r2_n], "accounting": tot,
                   "expected_registered_hold": [sum(rr[5] for rr in reg_exp), len(reg_exp)],
                   "P_fix_N1_over_Delta": alarm}, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
