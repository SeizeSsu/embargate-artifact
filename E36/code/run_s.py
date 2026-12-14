# -*- coding: utf-8 -*-
"""E36 part S: steady state, |Rev_0| sweep in the chained-certificate simulator (01_B10_사전등록.md v1, 3-1, 4-1,
4-5, 5, 6, 7-1). sim_e018.py byte copy + E36-1 subclass (sims/sim_e036.py). Per-run metric code = E18 run.py
functions (byte copy, loaded read-only): chain_cp, per_call, sim_metrics, wl_sha.

Grid: 48 cells x {P_fix, e} x |Rev_0| {0, 10^3, 10^4, 10^5} x delay model {seq, crn} x seeds 1-200 = 153,600 runs.
Checks (5절): R-36-S, I-36-1, I-36-2, I-36-3, 결정성 점검 (seeds 1-20, second pass). Verdict H15 (6절). Paired bootstrap (6절).
Usage (system Python 3.10 + numpy): python -B run_s.py --config config.yaml --out out/S
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common36 as C  # noqa: E402

CFG = None
M = {}


def P(rel):
    return os.path.normpath(os.path.join(HERE, rel))


def load_mod(name, rel, sha):
    path = P(rel)
    if sha is not None:
        got = C.sha_file(path)
        if got != sha:
            raise RuntimeError("%s sha256 %s != config %s" % (path, got, sha))
    spec = importlib.util.spec_from_file_location("p7e036_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def init_worker(cfg):
    global CFG
    CFG = cfg
    random.seed(cfg["global_random_seed"])
    F = cfg["S"]["files"]
    M["sim"] = load_mod("sim_e018", F["sim_e018"], F["sim_e018_sha256"])
    M["cum"] = load_mod("cum_e018", F["cum_e018"], F["cum_e018_sha256"])
    M["canon"] = load_mod("canon", F["canon"], F["canon_sha256"])
    M["r18"] = load_mod("e018_run", F["e018_run"], F["e018_run_sha256"])
    M["s36"] = load_mod("sim_e036", F["sim_e036"], None)
    M["sim"].ObsSim.cbytes = staticmethod(M["canon"].cbytes)          # as E18 run.py init_worker
    PE, PH, _PJ = C.pre_tables(M["canon"].cbytes, max(cfg["rev0"]))
    M["PE"], M["PH"] = PE, PH
    M["cls"] = M["s36"].make_class(M["sim"], M["canon"].cbytes, PE, PH)
    cfg14 = C.load_config(P(F["e014_config"]))
    cells, _o = M["cum"].build_cells_E14(cfg14)
    M["cell_by_name"] = {c: cp for (s, c), cp in cells.items()}
    M["W"] = C.load_config(P(F["e018_config"]))["workload"]


RES_HEAD = ["part", "model", "delay", "cell", "late_max_mult", "method", "seed", "rev0", "status", "attempt"]
E18_METRIC = None          # filled from the E18 run.py RES_COLS (columns after 'attempt')
NEW_COLS = ["ver_bytes_warm", "ver_n_warm", "ver_n_eq_v_total", "bytes_ec0_warm", "n_ec0_warm", "i36_2_ok",
            "i36_2_pred_bytes_warm"]


def ec0(key):
    return (key[0] in ("c", "r")) and key[1] == 0


def key_len(sim, key, cbytes):
    """Prediction for I-36-2 (4-1 table): length of the response with key at sim.rev0, from the rev0 = 0 run's objects."""
    if key[0] == "c":
        obj = sim._cert_obj(key[1])
    elif key[0] == "r":
        obj = {"certs": [sim._cert_obj(j) for j in range(key[1], key[2] + 1)]}
    else:
        k = key[1]
        obj = {"body": {"k": k, "issued": k * sim.L, "expires": k * sim.L + sim.L + sim.d,
                        "revoked": [sim.HASH] * len(sim.ecrls[k])}, "sig": sim.SIG}
    return len(cbytes(obj)) + sim._pre_delta(key)


def run_one(cell, method, seed, delay, rev0):
    cp = M["cell_by_name"][cell]
    wl = M["sim"].gen_workload(seed, M["W"], cp["g"])
    c = M["r18"].chain_cp(cp, delay == "crn")
    c["rev0"] = rev0
    s = M["cls"](method, c, wl, seed)
    out = s.run()
    if len(s.x_keys) != len(s.x_req):
        raise RuntimeError("x_keys not aligned with x_req")
    pc = M["r18"].per_call(s)
    rr = M["r18"].sim_metrics("chain", out, s, pc)
    warm = s.warm
    rr.update({"part": "S", "model": "chain", "delay": delay, "cell": cell, "late_max_mult": cp["late_max_mult"],
               "method": method, "seed": seed, "rev0": rev0, "wl_sha256": M["r18"].wl_sha(wl),
               "ver_bytes_warm": s.ver_bytes, "ver_n_warm": s.ver_n,
               "ver_n_eq_v_total": int(s.ver_n == out["v_total"]),
               "bytes_ec0_warm": sum(x[3] for x, k in zip(s.x_req, s.x_keys) if x[2] >= warm and ec0(k)),
               "n_ec0_warm": sum(1 for x, k in zip(s.x_req, s.x_keys) if x[2] >= warm and ec0(k))})
    return rr, s


def task(args):
    cell, method, delay, seeds = args
    cols = RES_HEAD + M["r18"].RES_COLS[9:] + NEW_COLS
    rows, logs = [], []
    cb = M["canon"].cbytes
    for seed in seeds:
        s0 = None
        for rev0 in CFG["rev0"]:
            got = None
            for attempt in (1, 2):
                try:
                    rr, s = run_one(cell, method, seed, delay, rev0)
                    rr["status"] = "ok" if attempt == 1 else "retry_ok"
                    rr["attempt"] = attempt
                    got = (rr, s)
                    break
                except Exception:
                    logs.append("ERROR S %s %s %s seed %d rev0 %d attempt %d\n%s" % (
                        cell, method, delay, seed, rev0, attempt, traceback.format_exc()))
                    rows.append([cell, method, delay, seed, rev0, "first_fail" if attempt == 1 else "retry_fail",
                                 {"part": "S", "model": "chain", "delay": delay, "cell": cell, "method": method,
                                  "seed": seed, "rev0": rev0, "status": "first_fail" if attempt == 1 else "retry_fail",
                                  "attempt": attempt}])
            if got is None:
                continue
            rr, s = got
            if rev0 == 0:
                s0 = s
                rr["i36_2_ok"] = ""; rr["i36_2_pred_bytes_warm"] = ""
            elif s0 is not None:
                s0.rev0 = rev0
                pred = sum(key_len(s0, k, cb) for x, k in zip(s0.x_req, s0.x_keys) if x[2] >= s0.warm)
                rr["i36_2_pred_bytes_warm"] = pred
                ok = pred == rr["bytes_warm"]
                for cc in (1, 2, 3, 4, 5):         # per response kind (4-1: 'bytes per kind')
                    pk = sum(key_len(s0, k, cb) for x, k in zip(s0.x_req, s0.x_keys) if x[2] >= s0.warm and x[1] == cc)
                    ok = ok and pk == rr["bytes_c%d_warm" % cc]
                s0.rev0 = 0
                rr["i36_2_ok"] = int(ok)
            rows.append([cell, method, delay, seed, rev0, rr["status"], rr])
    # serialise to column order
    out = []
    for cell_, m_, d_, sd, r0, st, rr in rows:
        out.append(["" if rr.get(c) is None else str(rr.get(c, "")) for c in cols])
    return (cell, method, delay), out, logs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--seeds_to", type=int, default=None, help="smoke tests only")
    args = ap.parse_args()
    cfg = C.load_config(P(args.config))
    out = P(args.out)
    os.makedirs(out, exist_ok=True)
    log = C.Logger(os.path.join(out, "log.txt"), "w")
    t0 = time.time()
    log("P7-E036 part S start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    try:
        import numpy as np
        log("python %s numpy %s · run_s.py sha256 %s · sim_e036.py sha256 %s · config sha256 %s" % (
            sys.version.split()[0], np.__version__, C.sha_file(__file__), C.sha_file(P(cfg["S"]["files"]["sim_e036"])),
            C.sha_file(P(args.config))))
        F = cfg["S"]["files"]
        for k in sorted(F):
            if k.endswith("_sha256") or k == "sim_e036":
                continue
            got = C.sha_file(P(F[k]))
            log("file %s %s sha256 %s %s" % (k, F[k], got, "ok" if got == F[k + "_sha256"] else "MISMATCH"))
            if got != F[k + "_sha256"]:
                raise RuntimeError("sha256 mismatch " + k)
        init_worker(cfg)
        cols = RES_HEAD + M["r18"].RES_COLS[9:] + NEW_COLS
        S = cfg["S"]
        cells = C.load_config(P(F["e018_config"]))["cells48"]
        s_to = args.seeds_to or S["seeds_to"]
        seeds = list(range(S["seeds_from"], s_to + 1))
        # pre-table (4-1 (나)) record
        tab = [{"rev0": r, "sum_len_entry": M["PE"][r], "sum_len_hash": M["PH"][r]} for r in cfg["rev0"]]
        C.write_text(os.path.join(out, "pre_table.csv"), C.csv_text(["rev0", "sum_len_entry", "sum_len_hash"], tab))
        jobs = [(c, m, dl, seeds) for c in cells for m in S["methods"] for dl in S["delays"]]
        d36_seeds = [s for s in seeds if s <= S["d36_seeds_to"]]
        jobs2 = [(c, m, dl, d36_seeds) for c in cells for m in S["methods"] for dl in S["delays"]]
        res, res2, errs = {}, {}, []
        with Pool(args.workers or cfg["workers"], initializer=init_worker, initargs=(cfg,)) as pool:
            n = 0
            for key, rows, logs in pool.imap_unordered(task, jobs):
                res[key] = rows; errs += logs; n += 1
                if n % 16 == 0 or n == len(jobs):
                    log("pass 1: %d/%d tasks (%.0f s)" % (n, len(jobs), time.time() - t0))
            n = 0
            for key, rows, logs in pool.imap_unordered(task, jobs2):
                res2[key] = rows; errs += logs; n += 1
            log("pass 2 (결정성 점검, seeds 1-%d): %d tasks (%.0f s)" % (S["d36_seeds_to"], n, time.time() - t0))
        for e in errs:
            log(e)
        ordered = [r for j in jobs for r in res[(j[0], j[1], j[2])]]
        C.write_text(os.path.join(out, "results.csv"), C.csv_text_rows(cols, ordered))
        ordered2 = [r for j in jobs2 for r in res2[(j[0], j[1], j[2])]]
        C.write_text(os.path.join(out, "results_pass2_d36.csv"), C.csv_text_rows(cols, ordered2))
        log("results.csv rows %d · results_pass2_d36.csv rows %d" % (len(ordered), len(ordered2)))
        import analyse_s
        analyse_s.analyse(cfg, out, cols, ordered, ordered2, cells, seeds, M["cell_by_name"], log, P)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E036 part S end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E036 part S end %s (elapsed %.0f s, bookkeeping)" % (datetime.now().isoformat(timespec="seconds"),
                                                                 time.time() - t0))


if __name__ == "__main__":
    main()
