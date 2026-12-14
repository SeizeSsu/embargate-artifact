# -*- coding: utf-8 -*-
"""E39 part S': re-encoding on the E36 part S workload (01_B12_사전등록.md v1, 3-2, 4, 6 R-39-S1 / R-39-S2 /
I-39-1 / I-39-2 / determinism check).

The (e) runs of E36 part S at |Rev_0| = 0 are run again (48 cells x {seq, crn} x seeds 1-200 = 19,200) through E36
run_s.py run_one (byte copy, loaded read-only) with the observation wrapper E39-2 (code/e039trace.py) put on the E36
simulator class. Every row is compared with the E36 S/results.csv row of the same key (R-39-S1). Each (e) response is
then re-encoded at |Rev_0| in {0, 10^3, 10^4, 10^5} as (e), (f1) x 12 configurations and (g1) (code/e039re.py).

Usage (system Python 3.10 + numpy, PYTHONUTF8=1): python -B run_s39.py --config config.yaml --out out/S
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
import common39 as C  # noqa: E402
import e039enc as X  # noqa: E402
import e039re as RE  # noqa: E402
import e039trace as TR  # noqa: E402

G = {}


def load_run_s(cfg):
    path = C.P(cfg["e036_dir"], "run_s.py")
    spec = importlib.util.spec_from_file_location("p7e036_run_s", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def init_worker(cfg):
    G["cfg"] = cfg
    rs = load_run_s(cfg)
    c36 = C.e036_cfg(cfg)
    rs.init_worker(c36)                                # sha256 checks of sim_e018 / cum_e018 / canon / E18 run.py
    rs.M["cls"] = TR.make_sim_trace(rs.M["cls"])       # E39-2 observation wrapper on ObsSim36
    G["rs"] = rs
    G["cols36"] = rs.RES_HEAD + rs.M["r18"].RES_COLS[9:] + rs.NEW_COLS
    G["PH"] = rs.M["PH"]
    G["cb"] = rs.M["canon"].cbytes
    G["fcs"] = [X.FConf(n, M, w) for n, M, w in cfg["f_configs"]]
    G["ih"] = len(G["cb"](X.HASH_PH))


def methods(cfg):
    return ["e"] + ["f_" + n for n, _M, _w in cfg["f_configs"]] + ["g"]


def out_cols(cfg):
    ms = methods(cfg)
    cols = ["delay", "cell", "seed", "rev0", "calls", "epochs", "req_warm", "req_c4_warm", "req_c5_warm", "t39_ambig",
            "e_bytes_c4", "e_bytes_c5"]
    for m in ms:
        cols += ["bytes_" + m, "ver_n_" + m, "ver_bytes_" + m, "peak_" + m]
    for m in ms[1:]:
        cols += ["req_multi_" + m, "i39_1_viol_" + m]
    return cols


def reencode(s, rev0_list):
    cfg = G["cfg"]
    fcs = G["fcs"]
    enc = X.Enc(G["cb"], s.L, s.d)
    E_long = s.T + s.L
    warm = s.warm
    sets = s.ecrls
    req = s.t39_req
    out = {}
    viol = {}
    multi = {}
    # I-39-1 / multi-request counts do not depend on |Rev_0|: computed once with the rev0 = 0 table
    tab0 = RE.Tables(enc, sets, 0, G["PH"], G["ih"], fcs, E_long)
    hosts = sorted(set(r[0] for r in req))
    for cf in fcs:
        sh = {h: RE.ShadowF(cf, sets) for h in hosts}
        for idx, t, pre, post in s.t39_arr:
            r = req[idx]
            sh[r[0]].on(r[3], r[4], post)
        viol["f_" + cf.name] = sum(x.viol for x in sh.values())
        multi["f_" + cf.name] = sum(cf.req_f2(r[3], r[4]) for r in req if r[2] >= warm)
    shg = {h: RE.ShadowG(tab0, sets) for h in hosts}
    for idx, t, pre, post in s.t39_arr:
        r = req[idx]
        shg[r[0]].on(r[3], r[4], post)
    viol["g"] = sum(x.viol for x in shg.values())
    multi["g"] = sum(3 if tab0.g_attach(r[3], r[4]) else 1 for r in req if r[2] >= warm)
    arr_t = {}
    for idx, t, pre, post in s.t39_arr:
        arr_t[idx] = t
    for rev0 in rev0_list:
        tab = tab0 if rev0 == 0 else RE.Tables(enc, sets, rev0, G["PH"], G["ih"], fcs, E_long)
        res = {}
        fns = [("e", lambda K, have: tab.e_resp(K))]
        for cf in fcs:
            fns.append(("f_" + cf.name, (lambda cf_: (lambda K, have: tab.f_resp(cf_, K, have)))(cf)))
        fns.append(("g", lambda K, have: tab.g_resp(K, have)))
        for m, fn in fns:
            by = 0; vn = 0; vb = 0; c4 = 0; c5 = 0
            peak = {}
            for idx, r in enumerate(req):
                h, c, ts, K, have, _a = r
                b, nobj, bb = fn(K, have)
                if ts >= warm:
                    by += b
                    peak[ts] = peak.get(ts, 0) + b
                    if c == 4:
                        c4 += b
                    else:
                        c5 += b
                if arr_t[idx] >= warm:
                    vn += nobj; vb += bb
            res[m] = (by, vn, vb, max(peak.values()) if peak else 0, c4, c5)
        out[rev0] = res
    return out, viol, multi


def task(args):
    cell, delay, seeds = args
    cfg = G["cfg"]
    rs = G["rs"]
    cols36 = G["cols36"]
    ms = methods(cfg)
    rows36, rows, logs = [], [], []
    for seed in seeds:
        got = None
        for attempt in (1, 2):
            try:
                rr, s = rs.run_one(cell, "e", seed, delay, 0)
                rr["status"] = "ok" if attempt == 1 else "retry_ok"
                rr["attempt"] = attempt
                rr["i36_2_ok"] = ""
                rr["i36_2_pred_bytes_warm"] = ""
                got = (rr, s)
                break
            except Exception:
                logs.append("ERROR S' %s %s seed %d attempt %d\n%s" % (cell, delay, seed, attempt, traceback.format_exc()))
                rows36.append(["first_fail" if attempt == 1 else "retry_fail", cell, delay, seed])
        if got is None:
            continue
        rr, s = got
        rows36.append(["" if rr.get(c) is None else str(rr.get(c, "")) for c in cols36])
        try:
            out, viol, multi = reencode(s, cfg["rev0"])
        except Exception:
            logs.append("ERROR S' re-encoding %s %s seed %d\n%s" % (cell, delay, seed, traceback.format_exc()))
            continue
        warm = s.warm
        nreq = sum(1 for r in s.t39_req if r[2] >= warm)
        n4 = sum(1 for r in s.t39_req if r[2] >= warm and r[1] == 4)
        for rev0 in cfg["rev0"]:
            res = out[rev0]
            row = [delay, cell, seed, rev0, rr["calls"], rr["epochs"], nreq, n4, nreq - n4, s.t39_ambig,
                   res["e"][4], res["e"][5]]
            for m in ms:
                by, vn, vb, pk, _c4, _c5 = res[m]
                row += [by, vn, vb, pk]
            for m in ms[1:]:
                row += [multi[m], viol[m]]
            rows.append([str(x) for x in row])
    return (cell, delay), rows36, rows, logs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--seeds_to", type=int, default=None, help="smoke tests / determinism check pass")
    args = ap.parse_args()
    cfg = C.load_config(os.path.join(HERE, args.config))
    out = os.path.join(HERE, args.out)
    os.makedirs(out, exist_ok=True)
    log = C.Logger(os.path.join(out, "log.txt"), "w")
    t0 = time.time()
    log("P7-E039 part S' start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    try:
        log("python %s · run_s39.py sha256 %s · e039trace.py %s · e039re.py %s · e039enc.py %s · config %s" % (
            sys.version.split()[0], C.sha_file(__file__), C.sha_file(os.path.join(HERE, "code", "e039trace.py")),
            C.sha_file(os.path.join(HERE, "code", "e039re.py")), C.sha_file(os.path.join(HERE, "code", "e039enc.py")),
            C.sha_file(os.path.join(HERE, args.config))))
        for f in ("run_s.py", "common36.py", "sims/sim_e036.py", "config.yaml"):
            log("E036 %s sha256 %s" % (f, C.sha_file(C.P(cfg["e036_dir"], f))))
        init_worker(cfg)
        S = cfg["S"]
        cells = C.load_config(C.P("..", "ref", "E018", "config.yaml"))["cells48"]
        s_to = args.seeds_to or S["seeds_to"]
        seeds = list(range(S["seeds_from"], s_to + 1))
        jobs = [(c, dl, seeds) for c in cells for dl in S["delays"]]
        res = {}
        errs = []
        with Pool(args.workers or cfg["workers"], initializer=init_worker, initargs=(cfg,)) as pool:
            n = 0
            for key, r36, rows, logs in pool.imap_unordered(task, jobs):
                res[key] = (r36, rows); errs += logs; n += 1
                if n % 16 == 0 or n == len(jobs):
                    log("%d/%d tasks (%.0f s)" % (n, len(jobs), time.time() - t0))
        for e in errs:
            log(e)
        r36 = [r for j in jobs for r in res[(j[0], j[1])][0]]
        rows = [r for j in jobs for r in res[(j[0], j[1])][1]]
        C.write_text(os.path.join(out, "rerun_e_rev0.csv"), C.csv_text_rows(G["cols36"], r36))
        C.write_text(os.path.join(out, "results.csv"), C.csv_text_rows(out_cols(cfg), rows))
        log("rerun_e_rev0.csv rows %d · results.csv rows %d · errors %d" % (len(r36), len(rows), len(errs)))
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E039 part S' end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E039 part S' end %s (elapsed %.0f s, bookkeeping)" % (datetime.now().isoformat(timespec="seconds"),
                                                                  time.time() - t0))


if __name__ == "__main__":
    main()
