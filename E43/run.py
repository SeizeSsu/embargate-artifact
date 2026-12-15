#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E43: host tool-call timeout vs failure rate of legitimate calls (01_B13_사전등록.md 4-4절).

Logical re-execution of E18 part S (48 cells x {P_fix, e} x seeds 1-200, sequential delays) with an observer.
  --regress-only : runs everything, compares the existing columns with E018 results.csv byte by byte (R-43-1) and
                   checks the observer (one record per legitimate call). Writes no N2_host value.
  (default)      : repeats R-43-1 and writes the N2_host tables. Needs config n2_host_rule = "union" or "sum".
Usage: python -B run.py --config config.yaml [--regress-only]
"""
import sys
sys.dont_write_bytecode = True
import argparse  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import random  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
G = {}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def init(cfg):
    e18 = load("e018run", os.path.join(HERE, cfg["e018_dir"], "run.py"))
    e18.init_worker(e18.load_config(os.path.join(HERE, cfg["e018_dir"], "config.yaml")))
    obs = load("e043obs", os.path.join(HERE, "code", "e043obs.py"))
    G.update(cfg=cfg, e18=e18, obs=obs, cls=obs.make_observer(e18.M["chain"].ObsSim))


def one(cell, method, seed):
    e18 = G["e18"]; mod = e18.M["chain"]; cfg = G["cfg"]
    random.seed(seed)                                  # the simulator uses its own Random(s) and Random(s*1000+host)
    _s, cp = e18.M["cell_by_name"][cell]
    wl = mod.gen_workload(seed, e18.CFG["workload"], cp["g"])
    sim = G["cls"](method, e18.chain_cp(cp, False), wl, seed)
    out = sim.run()
    r = e18.sim_metrics("chain", out, sim, e18.per_call(sim))
    r.update({"part": "S", "model": "chain", "delay": "seq", "cell": cell, "late_max_mult": cp["late_max_mult"],
              "method": method, "seed": seed, "status": "ok", "attempt": 1, "wl_sha256": e18.wl_sha(wl)})
    line = e18.csv_text(e18.RES_COLS, [r]).split("\n")[1]
    obs_ok = int(len(sim.y_hold) == out["normal"] and sum(e for _h, e in sim.y_hold) == out["normal_err"])
    return line, obs_ok, G["obs"].hold_counts(sim.y_hold, cfg["taus"] + [cfg["tau_identity"]]), out


def task(args):
    cell, method = args
    rows, errs = [], []
    for seed in G["cfg"]["seeds"]:
        for attempt in (1, 2):
            try:
                line, ok, hc, out = one(cell, method, seed)
                rows.append({"cell": cell, "method": method, "seed": seed, "attempt": attempt, "line": line,
                             "obs_ok": ok, "normal": out["normal"], "normal_err": out["normal_err"], **hc})
                break
            except Exception:
                errs.append("ERROR %s %s seed %d attempt %d\n%s" % (cell, method, seed, attempt, traceback.format_exc()))
    return rows, errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--regress-only", action="store_true")
    ap.add_argument("--outdir", default=".")
    a = ap.parse_args()
    od = os.path.join(HERE, a.outdir)
    os.makedirs(od, exist_ok=True)
    fh = open(os.path.join(od, "log_regress.txt" if a.regress_only else "log.txt"), "w", encoding="utf-8", newline="\n")

    def log(s):
        print(s, flush=True); fh.write(s + "\n"); fh.flush()
    try:
        return body(a, od, log)
    except Exception:
        log("FAILED\n" + traceback.format_exc())
        return 1
    finally:
        log("end %s" % datetime.now().isoformat(timespec="seconds"))
        fh.close()


def body(a, od, log):
    t0 = time.time()
    log("P7-E043 %s start %s" % ("R-43-1 pre-check" if a.regress_only else "main run",
                                datetime.now().isoformat(timespec="seconds")))
    boot = load("e018run0", os.path.join(HERE, "..", "E18", "run.py"))
    cfg = boot.load_config(os.path.join(HERE, a.config))
    log("python %s · %s" % (platform.python_version(), platform.platform()))
    for f in (a.config, "run.py", "code/e043obs.py"):
        log("file %s sha256 %s" % (f, boot.sha_file(os.path.join(HERE, f))))
    for rel, sha in cfg["inputs_sha256"].items():
        got = boot.sha_file(os.path.join(HERE, rel))
        log("input %s sha256 %s" % (rel, got))
        if got != sha:
            raise RuntimeError("sha256 mismatch: " + rel)
    rule = cfg["n2_host_rule"]
    if not a.regress_only and rule not in ("union", "sum"):
        raise RuntimeError("n2_host_rule is not set: the registration does not say whether a call that the base metric "
                           "already counts is counted once or twice. No main run.")
    init(cfg)
    cells, methods, seeds = G["e18"].CFG["cells48"], cfg["methods"], cfg["seeds"]
    with open(os.path.join(HERE, cfg["e018_dir"], "results.csv"), encoding="utf-8", newline="") as f:
        lines = f.read().split("\n")
    header = G["e18"].csv_text(G["e18"].RES_COLS, []).rstrip("\n")
    ref = {}
    for ln in lines[1:]:
        p = ln.split(",", 7)
        if p[0] == "S" and p[5] in methods:
            ref[(p[3], p[5], int(p[6]))] = ln
    jobs = [(c, m) for c in cells for m in methods]
    planned = len(jobs) * len(seeds)
    log("planned runs %d = %d cells x %d methods x %d seeds · E018 part S reference rows %d" % (
        planned, len(cells), len(methods), len(seeds), len(ref)))
    with Pool(cfg["workers"], initializer=init, initargs=(cfg,)) as pool:
        res = pool.map(task, jobs, chunksize=1)
    rows = [r for rr, _e in res for r in rr]
    errs = [e for _r, ee in res for e in ee]
    for e in errs:
        log(e)
    first = sum(r["attempt"] == 1 for r in rows)
    retry = sum(r["attempt"] == 2 for r in rows)
    log("accounting: planned %d · first attempt ok %d · first attempt failed %d · retry ok %d · missing %d · excluded 0" % (
        planned, first, planned - first, retry, planned - len(rows)))
    eq = [int(ref.get((r["cell"], r["method"], r["seed"])) == r["line"]) for r in rows]
    W = lambda name, cols, rr: open(os.path.join(od, name), "w", encoding="utf-8", newline="\n").write(  # noqa: E731
        G["e18"].csv_text(cols, rr))
    W("regression_R43.csv", ["cell", "method", "seed", "byte_equal", "observer_ok"],
      [{**r, "byte_equal": e, "observer_ok": r["obs_ok"]} for r, e in zip(rows, eq)])
    nobs = sum(r["obs_ok"] for r in rows)
    ok = lines[0] == header and sum(eq) == planned == len(ref) and not errs
    log("R-43-1 header equal %s · rows byte-equal %d/%d · missing reference rows %d -> %s" % (
        lines[0] == header, sum(eq), planned, planned - len(ref), "PASS" if ok else "FAIL"))
    log("observer self-check (one record per legitimate call, error sum = normal_err) %d/%d" % (nobs, planned))
    if not ok or nobs != planned:
        log("INVALID: stop, no metric written")
        return 1
    if a.regress_only:
        log("pre-check only: no N2_host value computed · wall %.1f s" % (time.time() - t0))
        return 0

    taus = cfg["taus"]
    ext = ["hold_gt_%d" % t for t in taus] + ["hold_gt_and_err_%d" % t for t in taus]
    rtxt = [header + "," + ",".join(ext)] + [r["line"] + "," + ",".join(str(r[k]) for k in ext) for r in rows]
    with open(os.path.join(od, "results.csv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(rtxt) + "\n")

    def num(r, t):
        return r["hold_gt_%d" % t] + r["normal_err"] - (r["hold_gt_and_err_%d" % t] if rule == "union" else 0)
    ti = cfg["tau_identity"]
    bad = sum(num(r, ti) != r["normal_err"] for r in rows)
    summ, fig = [], []
    for c, m in jobs:
        rr = [r for r in rows if (r["cell"], r["method"]) == (c, m)]
        den = sum(r["normal"] for r in rr); err = sum(r["normal_err"] for r in rr)
        fr = {"cell": c, "method": m, "N2": "%.6f" % (err / den)}
        for t in taus:
            n = sum(num(r, t) for r in rr)
            summ.append({"cell": c, "method": m, "tau": t, "runs": len(rr), "normal": den, "normal_err": err,
                         "hold_gt_tau": sum(r["hold_gt_%d" % t] for r in rr),
                         "hold_gt_tau_and_err": sum(r["hold_gt_and_err_%d" % t] for r in rr),
                         "N2_host_num": n, "N2_host": "%.6f" % (n / den), "N2": "%.6f" % (err / den)})
            fr["N2_host_%d" % t] = "%.6f" % (n / den)
        fig.append(fr)
    W("summary.csv", list(summ[0]), summ)
    W("fig_n2host.csv", list(fig[0]), fig)
    log("I-43-1 runs with N2_host(%d) != N2: %d -> %s" % (ti, bad, "PASS" if bad == 0 else "FAIL"))
    log("n2_host_rule %s · wall %.1f s" % (rule, time.time() - t0))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
