#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E011: (b+) re-run with the python-tuf ngclient 7.0.1 local-reuse rule R-TUF (user decision P7-20 = A).

Design 02_설계.md v1.1 + 변경로그 2026-11-16: 8절 P7-E011 row, 6절 (b+) row, 2절 H2/H3/H4, 7절 (tolerance 0).
Interpretation items E11-01.. are fixed in README.md before the run.

Stages (one command runs all of them in order):
  sims     check the source run.py files (sha256), build the patched simulator copies sims/sim_<src>.py
           (= source run.py + the R-TUF patch below, verified byte for byte), then run every task of
           P7-E003 / P7-E004b / P7-E006 with R-TUF off (all methods: regression) and every (b+) task with
           R-TUF on. Raw run outputs -> work/<src>.pkl.            interpreter: E008 venv (stdlib only)
  e008     P7-E008 implementation (code/freshgate, read-only import) with its diag_tuf_reuse switch, direct
           mode, 4 cells x seeds 1-30, against the patched E004b simulator with R-TUF on. Variant "rtuf" adds
           R-TUF clause 2 by a wrapper in this process only (README E11-03); variant "asis" is E008 unchanged.
           -> agreement.csv, agreement_detail.csv                  interpreter: E008 venv (tuf 7.0.1)
  analyse  the source analyse() code (unchanged, from the patched copies) on (i) the R-TUF-off results and
           (ii) the same results with the (b+) runs replaced by the R-TUF-on runs -> reanalysis/<src>/{spec,rtuf}/.
           Then regression.csv, results.csv, summary.csv, verdict.md.   interpreter: Python 3.10.11 + numpy 2.2.6
Usage:
  PYTHONUTF8=1 ../P7-E008/_env/venv/Scripts/python.exe run.py --config config.yaml
  (--stage sims|e008|analyse runs one stage; --smoke SEEDS --out DIR for development only)
"""
import sys
sys.dont_write_bytecode = True      # never write __pycache__ into source folders (P7-E008 is read-only)

import argparse  # noqa: E402
import copy  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import importlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import pickle  # noqa: E402
import subprocess  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SIMDIR = os.path.join(HERE, "sims")
if SIMDIR not in sys.path:
    sys.path.insert(0, SIMDIR)
OUT = HERE

# ------------------------------------------------------------------ R-TUF patch (README E11-01..E11-06)
# Each entry: (description, original text that must occur exactly once, replacement text).
PATCH = [
    ("module switch",
     "N_HOSTS = 10\n",
     "N_HOSTS = 10\n"
     "RTUF = False    # P7-E011: R-TUF switch for (b+) (README E11-01). False = the source code path, unchanged.\n"
     "RTUF_CLAUSE2 = True    # P7-E011: clause 2 on/off (off only in the E008 diagnostic variant asis_c1, E11-03)\n"),
    ("per-run counters (class defaults; instance attributes are created on first use)",
     "class Sim:\n",
     "class Sim:\n"
     "    _rtuf_ts = 0; _rtuf_ts_all = 0; _rtuf_snap = 0; _rtuf_snap_all = 0    # P7-E011 R-TUF counters\n"),
    ("R-TUF clause 1 in arr_ts, (b+) branch",
     "            if ts_ver > host.ts_ver:\n"
     "                self.q(\"q_snap\", now)\n",
     "            if ts_ver > host.ts_ver:\n"
     "                if RTUF and tg_ver == host.targets_ver:\n"
     "                    # P7-E011 R-TUF clause 1 (README E11-01/E11-02): the snapshot named by the new timestamp\n"
     "                    # equals the local (committed) copy -> neither snapshot nor targets is downloaded.\n"
     "                    self._rtuf_commit(now, h, od, content, \"ts\")\n"
     "                    return\n"
     "                self.q(\"q_snap\", now)\n"),
    ("R-TUF clause 2 in arr_snap + commit helper",
     "    def arr_snap(self, now, h, od, content):\n"
     "        self.ver(\"v_snap\", now)\n"
     "        self.q(\"q_targets\", now)\n",
     "    def _rtuf_commit(self, now, h, od, content, stage):\n"
     "        \"\"\"P7-E011 R-TUF: finish the update cycle with the local (committed) metadata instead of downloading\n"
     "        it; commit rule = the (b+) branch of arr_targets (README E11-05). No query / verification is\n"
     "        counted for metadata that is not received (E11-04).\"\"\"\n"
     "        host = self.H[h]\n"
     "        _tv, _ts, tg_ver, tg = content\n"
     "        k = \"_rtuf_\" + stage\n"
     "        setattr(self, k + \"_all\", getattr(self, k + \"_all\") + 1)\n"
     "        if now >= self.warm:\n"
     "            setattr(self, k, getattr(self, k) + 1)\n"
     "        if _tv > host.ts_ver:\n"
     "            host.ts_ver = _tv; host.ts_sign = _ts\n"
     "            host.targets_ver = tg_ver; host.targets = tg\n"
     "        if od:\n"
     "            host.chan[\"tuf\"][0] = False\n"
     "        self.process_holds(h, now, \"tuf\" if od else None)\n"
     "\n"
     "    def arr_snap(self, now, h, od, content):\n"
     "        self.ver(\"v_snap\", now)\n"
     "        if RTUF and RTUF_CLAUSE2 and self.m == \"b_plus\" and content[2] == self.H[h].targets_ver:\n"
     "            # P7-E011 R-TUF clause 2 (README E11-03): the targets named by the snapshot equal the local copy.\n"
     "            self._rtuf_commit(now, h, od, content, \"snap\")\n"
     "            return\n"
     "        self.q(\"q_targets\", now)\n"),
    ("R-TUF counters in the run() output (keys start with '_': never written to the source CSV columns)",
     "        out[\"_x_n1_list\"] = list(self.n1)\n"
     "        return out\n",
     "        out[\"_x_n1_list\"] = list(self.n1)\n"
     "        if RTUF and self.m == \"b_plus\":    # P7-E011\n"
     "            out[\"_x_rtuf_reuse_ts\"] = self._rtuf_ts; out[\"_x_rtuf_reuse_ts_all\"] = self._rtuf_ts_all\n"
     "            out[\"_x_rtuf_reuse_snap\"] = self._rtuf_snap; out[\"_x_rtuf_reuse_snap_all\"] = self._rtuf_snap_all\n"
     "        return out\n"),
]
PATCH_HEADER = ("# P7-E011 patched copy of %s (sha256 %s). Generated by P7-E011/run.py build_sims();\n"
                "# the only changes are the R-TUF patch entries in run.py PATCH (README E11-01..E11-06).\n")


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    with open(p, "rb") as fh:
        return sha_bytes(fh.read())


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))


def patched_source(src_text, label, sha):
    out = src_text
    for desc, old, new in PATCH:
        n = out.count(old)
        if n != 1:
            raise RuntimeError("patch '%s': original text occurs %d times in %s (need 1)" % (desc, n, label))
        out = out.replace(old, new)
    return (PATCH_HEADER % (label, sha)) + out


class Logger:
    def __init__(self, path, mode="a"):
        self.fh = open(path, mode, encoding="utf-8", newline="\n")

    def __call__(self, msg):
        print(msg, flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


def src_paths(cfg, src):
    d = os.path.normpath(os.path.join(HERE, cfg["sources"][src]["dir"]))
    return d, os.path.join(d, "run.py"), os.path.join(d, "config.yaml")


def build_sims(cfg, log, write=True):
    """Check source sha256 values and (re)build sims/sim_<src>.py from them. Returns {src: sha256 of the copy}."""
    os.makedirs(SIMDIR, exist_ok=True)
    shas = {}
    for src in cfg["source_order"]:
        S = cfg["sources"][src]
        d, rp, cp = src_paths(cfg, src)
        for p, want in ((rp, S["run_py_sha256"]), (cp, S["config_sha256"]),
                        (os.path.join(d, "results.csv"), S["results_sha256"]),
                        (os.path.join(d, "results_extra.csv"), S["results_extra_sha256"])):
            if want is None:
                continue
            got = sha_file(p)
            log("source %s %s sha256 %s (expected %s)" % (src, os.path.relpath(p, HERE).replace("\\", "/"), got, want))
            if got != want:
                raise RuntimeError("STOP: source file sha256 differs from config: %s" % p)
        with open(rp, "rb") as fh:
            text = fh.read().decode("utf-8")
        new = patched_source(text, "P7-%s/run.py" % src, S["run_py_sha256"]).encode("utf-8")
        target = os.path.join(SIMDIR, S["module"] + ".py")
        if write:
            if os.path.exists(target):
                with open(target, "rb") as fh:
                    old = fh.read()
                if old != new:
                    raise RuntimeError("STOP: %s exists and differs from patch(source)" % target)
            else:
                with open(target, "wb") as fh:
                    fh.write(new)
        shas[src] = sha_bytes(new)
        log("sim copy sims/%s.py sha256 %s = header + patch(P7-%s/run.py), %d patch entries applied once each"
            % (S["module"], shas[src], src, len(PATCH)))
    return shas


# ------------------------------------------------------------------ stage: sims
def task_lists(src, mod, ocfg):
    """Return (tasks_main, tasks_reg_only, extra) exactly as the source build_tasks() builds them."""
    if src == "E003":
        p1, p2, cells = mod.build_tasks(ocfg)
        return p1 + p2, [], {"cells": cells}
    if src == "E004b":
        p1, p2, cells, regmap = mod.build_tasks(ocfg)
        return p1 + p2, [], {"cells": cells, "regmap": regmap}
    if src == "E006":
        main_t, reg_t, cells, rcells = mod.build_tasks(ocfg)
        return main_t, reg_t, {"cells": cells, "rcells": rcells}
    raise KeyError(src)


def work(item):
    """Pool worker: (src, module, rtuf, kind, task) -> (src, rtuf, kind, run_task result)."""
    src, modname, rtuf, kind, task = item
    mod = importlib.import_module(modname)
    mod.RTUF = rtuf
    try:
        return (src, rtuf, kind, mod.run_task(task))
    finally:
        mod.RTUF = False


def stage_sims(cfg, log, smoke_seeds):
    from multiprocessing import Pool
    build_sims(cfg, log)
    os.makedirs(os.path.join(OUT, "work"), exist_ok=True)
    items = []
    plan = {}
    for src in cfg["source_order"]:
        S = cfg["sources"][src]
        mod = importlib.import_module(S["module"])
        _d, _rp, cp = src_paths(cfg, src)
        ocfg = mod.load_config(cp)
        if smoke_seeds:
            ocfg["seeds"] = smoke_seeds
        main_t, reg_t, _x = task_lists(src, mod, ocfg)
        n_b = 0
        for t in main_t:
            items.append((src, S["module"], False, "main", t))
            if t[2] == cfg["rtuf_method"]:
                items.append((src, S["module"], True, "main", t))
                n_b += 1
        for t in reg_t:
            items.append((src, S["module"], False, "reg", t))
        plan[src] = {"main_tasks": len(main_t), "reg_only_tasks": len(reg_t), "bplus_rtuf_tasks": n_b}
        log("plan %s: source tasks %d (all methods, R-TUF off) + (b+) tasks with R-TUF on %d + regression-only "
            "tasks (R-TUF off) %d" % (src, len(main_t), n_b, len(reg_t)))
    log("plan total runs %d, workers %d" % (len(items), cfg["workers"]))
    store = {src: {"spec": [], "rtuf_bplus": [], "reg": []} for src in cfg["source_order"]}
    n_err = 0
    with Pool(cfg["workers"]) as pool:
        for i, (src, rtuf, kind, r) in enumerate(pool.imap_unordered(work, items, chunksize=4)):
            setname, cid, method, seed, res, errs = r
            for e in errs:
                n_err += 1
                log("ERROR %s %s %s %s seed %d rtuf %s attempt-failure:\n%s" % (src, setname, cid, method, seed, rtuf, e))
            if kind == "reg":
                store[src]["reg"].append(r)
            elif rtuf:
                store[src]["rtuf_bplus"].append(r)
            else:
                store[src]["spec"].append(r)
            if (i + 1) % 5000 == 0 or i + 1 == len(items):
                log("sims progress %d/%d (%s, wall-clock bookkeeping only)"
                    % (i + 1, len(items), datetime.now().isoformat(timespec="seconds")))
    for src in cfg["source_order"]:
        key = lambda r: (r[0], r[1], r[2], r[3])  # noqa: E731
        for k in store[src]:
            store[src][k].sort(key=key)
        miss = sum(1 for k in store[src] for r in store[src][k] if r[4]["status"] != "ok")
        log("sims %s: spec %d, rtuf_bplus %d, reg %d runs; missing %d" % (
            src, len(store[src]["spec"]), len(store[src]["rtuf_bplus"]), len(store[src]["reg"]), miss))
        with open(os.path.join(OUT, "work", "%s.pkl" % src), "wb") as fh:
            pickle.dump({"plan": plan[src], "smoke_seeds": smoke_seeds, **store[src]}, fh, protocol=4)
    log("sims attempt failures %d" % n_err)


# ------------------------------------------------------------------ stage: e008
def stage_e008(cfg, log, smoke_seeds):
    E = cfg["e008"]
    e8dir = os.path.normpath(os.path.join(HERE, E["dir"]))
    for rel, want in [("run.py", E["run_py_sha256"]), ("config.yaml", E["config_sha256"])] + sorted(E["code_sha256"].items()):
        got = sha_file(os.path.join(e8dir, rel))
        log("P7-E008 %s sha256 %s (expected %s)" % (rel, got, want))
        if got != want:
            raise RuntimeError("STOP: P7-E008 file sha256 differs: %s" % rel)
    build_sims(cfg, log)
    spec = importlib.util.spec_from_file_location("p7_e008_run", os.path.join(e8dir, "run.py"))
    e8 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(e8)            # module top level only sets paths and imports (no file writes)
    from freshgate import baselines as fb
    from freshgate.catalog import Catalog, synthetic_profile
    from freshgate.harness import run_direct
    from freshgate.script import Script
    import tuf
    log("tuf %s (python-tuf) from %s" % (tuf.__version__, os.path.dirname(tuf.__file__)))
    sim = importlib.import_module(cfg["sources"]["E004b"]["module"])
    e8cfg = e8.load_config(os.path.join(e8dir, "config.yaml"))
    W = e8cfg["workload"]; consts = e8cfg["consts"]; n_rev = W["n_revocations"]
    seeds = smoke_seeds or E["seeds"]
    orig_on_snap = fb.TufGate._on_snap

    def on_snap_rtuf(self, body, hold, tms, ts_bytes):
        """R-TUF clause 2 wrapper (README E11-03): if the targets version named by the downloaded snapshot equals
        the committed local targets, the targets file is not downloaded (ngclient Updater._load_targets)."""
        c = self.committed
        tms.update_snapshot(body)
        self.v("v_snap")
        tv = tms.snapshot.meta["targets.json"].version
        if self.reuse_local and c is not None and c["tms"].targets.version == tv:
            tms.update_targets(c["targets_bytes"])
            self._local("targets")
            self.log.ev("misc", host=self.host, what="p7e011_rtuf_targets_reuse")
            self._commit(tms, ts_bytes, body, c["targets_bytes"])
            self._end_cycle(hold)
            return
        self.q("q_targets")
        self.link.send("/tuf/%d.targets.json" % tv, None,
                       lambda b, hold=hold, tms=tms, tsb=ts_bytes, sb=body: self._on_targets(b, hold, tms, tsb, sb))

    def sim_run(cell, seed, clause2):
        cp = {"L": cell["L"], "d": cell["d"], "r": cell["r"], "p_late": cell["p_late"], "dist": cell["dist"],
              "Delta": consts["Delta"], "rho": consts["rho"], "T": consts["T"], "warm": consts["warm"], "g": cell["g"]}
        wl = sim.gen_workload(seed, W, cell["g"])
        sim.RTUF = True
        sim.RTUF_CLAUSE2 = clause2
        try:
            s = sim.Sim("b_plus", cp, wl, seed)
            out = s.run()
        finally:
            sim.RTUF = False
            sim.RTUF_CLAUSE2 = True
        per_call = {}
        for h in range(len(s.calls)):
            for idx, c in enumerate(s.calls[h]):
                verdict, reason = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"),
                                   "reject": ("REJECT", "timeout")}[c["dec"]]
                per_call[(h, idx)] = {"first": "DEFER" if c.get("entered_hold") else verdict,
                                      "final": verdict, "reason": reason, "at": c["at"]}
        return wl, out, per_call

    cols = ["variant"] + e8.AGR_COLS + ["impl_reuse_ts", "sim_reuse_ts", "impl_reuse_snap", "sim_reuse_snap",
                                        "impl_reuse_ts_all", "sim_reuse_ts_all", "impl_reuse_snap_all",
                                        "sim_reuse_snap_all", "d_reuse_ts", "d_reuse_snap",
                                        "impl_local_verifications", "impl_log_sha256"]
    rows, dets = [], []
    warm = consts["warm"]
    try:
        for variant in E["variants"]:
            fb.TufGate._on_snap = on_snap_rtuf if variant == "rtuf" else orig_on_snap
            log("e008 variant %s: TufGate._on_snap = %s; simulator R-TUF clause 2 %s" % (
                variant, "R-TUF clause-2 wrapper (this process only)" if variant == "rtuf" else "P7-E008 original",
                "off (diagnostic)" if variant == "asis_c1" else "on"))
            for cell_id in E["cells"]:
                cell = e8cfg["cells"][cell_id]
                for seed in seeds:
                    sc = Script(seed, W, cell["g"])
                    wl, sim_out, sim_calls = sim_run(cell, seed, variant != "asis_c1")
                    script_equal = sc.same_as_sim(wl)
                    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
                    impl = run_direct("b_plus", cell, consts, seed, sc, cat, tuf_reuse_local=True)
                    met, a, det = e8.compare("direct", cell_id, "b_plus", seed, impl.log.rows, sim_out, sim_calls,
                                             script_equal, n_rev, consts, None)
                    lr = impl.log.rows
                    i_ts = sum(1 for r in lr if r["ev"] == "local" and r["what"] == "snapshot" and r["t"] >= warm)
                    i_ts_all = sum(1 for r in lr if r["ev"] == "local" and r["what"] == "snapshot")
                    i_sn = sum(1 for r in lr if r["ev"] == "misc" and r.get("what") == "p7e011_rtuf_targets_reuse"
                               and r["t"] >= warm)
                    i_sn_all = sum(1 for r in lr if r["ev"] == "misc" and r.get("what") == "p7e011_rtuf_targets_reuse")
                    a = dict(a)
                    a.update({"variant": variant,
                              "impl_reuse_ts": i_ts, "sim_reuse_ts": sim_out["_x_rtuf_reuse_ts"],
                              "impl_reuse_snap": i_sn, "sim_reuse_snap": sim_out["_x_rtuf_reuse_snap"],
                              "impl_reuse_ts_all": i_ts_all, "sim_reuse_ts_all": sim_out["_x_rtuf_reuse_ts_all"],
                              "impl_reuse_snap_all": i_sn_all, "sim_reuse_snap_all": sim_out["_x_rtuf_reuse_snap_all"],
                              "impl_local_verifications": met["local_verifications"],
                              "impl_log_sha256": sha_bytes(impl.log.dumps().encode("utf-8"))})
                    a["d_reuse_ts"] = a["impl_reuse_ts"] - a["sim_reuse_ts"]
                    a["d_reuse_snap"] = a["impl_reuse_snap"] - a["sim_reuse_snap"]
                    rows.append(a)
                    for d in det:
                        d = dict(d); d["variant"] = variant
                        dets.append(d)
                sub = [r for r in rows if r["variant"] == variant and r["cell"] == cell_id]
                log("e008 %s %s b_plus runs %d calls %d mismatched %d |count diff| %d reuse(ts) impl %d sim %d "
                    "reuse(snap) impl %d sim %d" % (
                        variant, cell_id, len(sub), sum(r["n_calls"] for r in sub), sum(r["mismatch_calls"] for r in sub),
                        sum(r["count_diff_abs"] for r in sub), sum(r["impl_reuse_ts"] for r in sub),
                        sum(r["sim_reuse_ts"] for r in sub), sum(r["impl_reuse_snap"] for r in sub),
                        sum(r["sim_reuse_snap"] for r in sub)))
    finally:
        fb.TufGate._on_snap = orig_on_snap
    write_csv(os.path.join(OUT, "agreement.csv"), cols, rows)
    write_csv(os.path.join(OUT, "agreement_detail.csv"), ["variant"] + e8.DET_COLS, dets)
    log("e008 agreement rows %d, mismatch detail rows %d" % (len(rows), len(dets)))


def write_csv(path, cols, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([r.get(c, "") for c in cols])
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(buf.getvalue())


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ------------------------------------------------------------------ stage: analyse
def load_refs(ocfg, d, keys, log):
    R = ocfg["regression"]
    ref = {}
    for key in keys:
        pth = os.path.normpath(os.path.join(d, R[key]))
        with open(pth, "rb") as fh:
            b = fh.read()
        sha = sha_bytes(b)
        if sha != R[key + "_sha256"]:
            raise RuntimeError("STOP: regression input sha256 differs: %s" % pth)
        ref[key] = b.decode("utf-8").splitlines(keepends=True)
    log("  refs %s loaded (sha256 as in the source config)" % ", ".join(keys))
    return ref


def run_source_analysis(src, mod, ocfg, d, results, reg_results, spec_results, out, log):
    """The source's own analysis code, called the way its _main() calls it (README E11-08)."""
    os.makedirs(out, exist_ok=True)
    if src == "E003":
        _p1, _p2, cells = mod.build_tasks(ocfg)
        mod.analyse(ocfg, cells, results, out, log)
    elif src == "E004b":
        _p1, _p2, cells, regmap = mod.build_tasks(ocfg)
        ref = load_refs(ocfg, d, ("e003_results", "e003_results_extra", "e004_results", "e004_results_extra",
                                  "e004_summary", "e004_h4", "e004_probe_catchup"), log)
        ok = mod.regression(ocfg, cells, regmap, spec_results, ref, out, log)
        orig = mod.regression_e004
        mod.regression_e004 = lambda c, _res, ce, rf, o, lg: orig(c, copy.deepcopy(spec_results), ce, rf, o, lg)
        try:
            mod.analyse(ocfg, cells, results, out, log, ref, ok)
        finally:
            mod.regression_e004 = orig
    elif src == "E006":
        _m, _r, cells, rcells = mod.build_tasks(ocfg)
        ref = load_refs(ocfg, d, ("e002_results", "e003_results", "e003_results_extra", "e004b_results",
                                  "e004b_results_extra"), log)
        reg_ok, reg_info = mod.regression(ocfg, cells, rcells, spec_results, reg_results, ref, out, log)
        mod.analyse(ocfg, cells, results, out, log, reg_ok, reg_info)


def line_index(path):
    """results.csv / results_extra.csv lines keyed by (set, cell, method, sub, seed). Raw bytes per line."""
    with open(path, "rb") as fh:
        lines = fh.read().decode("utf-8").splitlines(keepends=True)
    hdr = next(csv.reader([lines[0]]))
    pos = [hdr.index(c) for c in ("set", "cell", "method", "sub", "seed")]
    mp = {}
    for ln in lines[1:]:
        f = next(csv.reader([ln]))
        mp[tuple(f[p] for p in pos)] = ln
    return lines[0], mp


def mlabel(key):
    return key[3] if key[3] != "-" else key[2]


def stage_analyse(cfg, log, smoke_seeds):
    import numpy as np
    log("numpy %s (bootstrap inside the source analyse() code only)" % np.__version__)
    build_sims(cfg, log)
    reg_rows = []
    res_rows = []
    summ_rows = []
    vdata = {}
    for src in cfg["source_order"]:
        S = cfg["sources"][src]
        d, _rp, cp = src_paths(cfg, src)
        mod = importlib.import_module(S["module"])
        ocfg = mod.load_config(cp)
        with open(os.path.join(OUT, "work", "%s.pkl" % src), "rb") as fh:
            data = pickle.load(fh)
        if data["smoke_seeds"] != smoke_seeds:
            raise RuntimeError("work/%s.pkl was made with seeds %r, this stage has %r" % (src, data["smoke_seeds"], smoke_seeds))
        if smoke_seeds:
            ocfg["seeds"] = smoke_seeds
        spec = data["spec"]
        rtuf_b = data["rtuf_bplus"]
        rtuf = [r for r in spec if r[2] != cfg["rtuf_method"]] + rtuf_b
        key = lambda r: (r[0], r[1], r[2], r[3])  # noqa: E731
        rtuf.sort(key=key)
        for variant, results in (("spec", spec), ("rtuf", rtuf)):
            out = os.path.join(OUT, "reanalysis", src, variant)
            lg = (lambda pfx: (lambda m: log(pfx + m)))("[%s %s] " % (src, variant))
            log("analyse %s %s: %d runs -> %s" % (src, variant, len(results), os.path.relpath(out, OUT).replace("\\", "/")))
            run_source_analysis(src, mod, ocfg, d, copy.deepcopy(results), copy.deepcopy(data["reg"]),
                                copy.deepcopy(spec), out, lg)
        # ---- regression: row level (results.csv, results_extra.csv)
        for fname in ("results.csv", "results_extra.csv"):
            op = os.path.join(d, fname)
            if not os.path.exists(op):
                continue
            ohdr, omap = line_index(op)
            for variant in ("spec", "rtuf"):
                nhdr, nmap = line_index(os.path.join(OUT, "reanalysis", src, variant, fname))
                by = {}
                for k, ln in omap.items():
                    m = mlabel(k)
                    t = by.setdefault(m, [0, 0, 0])
                    t[0] += 1
                    if k in nmap:
                        t[1] += 1
                        t[2] += int(nmap[k] == ln)
                extra_new = len(set(nmap) - set(omap))
                for m in sorted(by):
                    is_b = (m == cfg["rtuf_method"])
                    expect = "changed_allowed" if (variant == "rtuf" and is_b) else "identical"
                    ok = (by[m][1] == by[m][0] and by[m][2] == by[m][0]) if expect == "identical" else (by[m][1] == by[m][0])
                    reg_rows.append({"source": src, "file": fname, "variant": variant, "method": m,
                                     "rows_source": by[m][0], "rows_new": by[m][1], "byte_identical": by[m][2],
                                     "expect": expect, "pass": ok, "header_identical": ohdr == nhdr,
                                     "rows_only_in_new": extra_new})
        # ---- regression: file level (every source output that the source analysis code also wrote here)
        for variant in ("spec", "rtuf"):
            vd = os.path.join(OUT, "reanalysis", src, variant)
            for fname in sorted(os.listdir(vd)):
                op = os.path.join(d, fname)
                if not os.path.exists(op):
                    reg_rows.append({"source": src, "file": fname, "variant": variant, "method": "(file)",
                                     "expect": "no source file", "pass": ""})
                    continue
                same = sha_file(op) == sha_file(os.path.join(vd, fname))
                expect = "identical" if variant == "spec" else "info"
                reg_rows.append({"source": src, "file": fname, "variant": variant, "method": "(file)",
                                 "byte_identical": int(same), "expect": expect,
                                 "pass": same if expect == "identical" else ""})
        # ---- results.csv (this run): every (b+) run, both variants
        cells_all = task_lists(src, mod, ocfg)[2]["cells"]
        for variant, rr in (("spec", [r for r in spec if r[2] == cfg["rtuf_method"]]), ("rtuf", rtuf_b)):
            for (sn, cid, method, seed, res, errs) in rr:
                c = cells_all[(sn, cid)]
                row = {"source": src, "variant": variant, "set": sn, "cell": cid, "L": c["L"], "d": c["d"], "g": c["g"],
                       "r": c["r"], "p_late": c["p_late"], "dist": c["dist"], "method": method, "seed": seed,
                       "status": res["status"], "attempts": res["attempts"]}
                for k in RESULT_METRICS:
                    row[k] = res.get(k, "")
                if res["status"] == "ok":
                    row["n3_full_count"] = res["q_total"] + res["v_total"]
                    row["n3_core_count"] = res["q_total"] + res["v_total"] - res["v_toolsig"]
                    row["v_toolsig_init"] = res["_x_v_toolsig_init"]
                    for k in ("reuse_ts", "reuse_snap", "reuse_ts_all", "reuse_snap_all"):
                        row["rtuf_" + k] = res.get("_x_rtuf_" + k, "")
                    if variant == "rtuf":
                        row["local_verifications_rtuf"] = 2 * res["_x_rtuf_reuse_ts"] + res["_x_rtuf_reuse_snap"]
                res_rows.append(row)
        # ---- summary.csv (this run): (b+) rows of the two reanalysis summary.csv files side by side
        sp = {(r["set"], r["cell"]): r for r in read_csv(os.path.join(OUT, "reanalysis", src, "spec", "summary.csv"))
              if r["method"] == cfg["rtuf_method"]}
        rt = {(r["set"], r["cell"]): r for r in read_csv(os.path.join(OUT, "reanalysis", src, "rtuf", "summary.csv"))
              if r["method"] == cfg["rtuf_method"]}
        for k in sorted(sp):
            a, b = sp[k], rt[k]
            row = {"source": src, "set": k[0], "cell": k[1]}
            for c in ("L", "d", "g", "r", "p_late"):
                row[c] = a.get(c, "")
            for c in SUMMARY_METRICS:
                row[c + "_spec"] = a.get(c, "")
                row[c + "_rtuf"] = b.get(c, "")
            try:
                row["N3_full_rtuf_over_spec"] = repr(float(b["N3_full"]) / float(a["N3_full"]))
                row["N3_core_rtuf_over_spec"] = repr(float(b["N3_core"]) / float(a["N3_core"]))
            except (KeyError, ValueError, ZeroDivisionError):
                pass
            mine = [r for r in res_rows if r["source"] == src and r["variant"] == "rtuf" and r["set"] == k[0]
                    and r["cell"] == k[1] and r["status"] == "ok"]
            row["rtuf_reuse_ts_sum"] = sum(r["rtuf_reuse_ts"] for r in mine)
            row["rtuf_reuse_snap_sum"] = sum(r["rtuf_reuse_snap"] for r in mine)
            row["local_verifications_rtuf_sum"] = sum(r["local_verifications_rtuf"] for r in mine)
            summ_rows.append(row)
        vdata[src] = True
    write_csv(os.path.join(OUT, "regression.csv"), REG_COLS, reg_rows)
    write_csv(os.path.join(OUT, "results.csv"), RES_COLS, res_rows)
    scols = ["source", "set", "cell", "L", "d", "g", "r", "p_late"] + \
        [c + s for c in SUMMARY_METRICS for s in ("_spec", "_rtuf")] + \
        ["N3_full_rtuf_over_spec", "N3_core_rtuf_over_spec", "rtuf_reuse_ts_sum", "rtuf_reuse_snap_sum",
         "local_verifications_rtuf_sum"]
    write_csv(os.path.join(OUT, "summary.csv"), scols, summ_rows)
    nfail = sum(1 for r in reg_rows if r.get("pass") is False)
    log("regression rows %d, failing %d" % (len(reg_rows), nfail))
    import report
    report.write(cfg, OUT, log)


RESULT_METRICS = ["calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "upd_normal", "upd_err",
                  "sib_normal", "sib_err", "revoked_calls", "revoked_allowed", "N1_run", "n1_events", "q_total",
                  "v_total", "messages", "q_cert", "q_status", "q_ts", "q_snap", "q_targets", "q_crl", "q_pp", "v_cert",
                  "v_status", "v_ts", "v_snap", "v_targets", "v_crl", "v_pp", "v_toolsig", "held",
                  "wrongful_rev_blocks", "ev_calls", "ev_allowed", "ev_window_run", "ev_windows"]
RES_COLS = ["source", "variant", "set", "cell", "L", "d", "g", "r", "p_late", "dist", "method", "seed", "status",
            "attempts"] + RESULT_METRICS + ["n3_full_count", "n3_core_count", "v_toolsig_init", "rtuf_reuse_ts",
                                            "rtuf_reuse_snap", "rtuf_reuse_ts_all", "rtuf_reuse_snap_all",
                                            "local_verifications_rtuf"]
SUMMARY_METRICS = ["N1", "N1_event_p95", "N2", "N2_upd", "N2_sib", "N3_full", "N3_core", "N3_queries_per1000",
                   "N3_verifs_per1000", "q_ts_per1000", "q_snap_per1000", "q_targets_per1000", "ev_window_max",
                   "ev_allowed"]
REG_COLS = ["source", "file", "variant", "method", "rows_source", "rows_new", "byte_identical", "expect", "pass",
            "header_identical", "rows_only_in_new"]


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--stage", default=None, choices=["sims", "e008", "analyse"])
    ap.add_argument("--smoke", default=None, help="development only: comma list of seeds for every source and E008")
    ap.add_argument("--out", default=None, help="development only: output root")
    args = ap.parse_args()
    global OUT
    if args.out:
        OUT = os.path.abspath(args.out)
        os.makedirs(OUT, exist_ok=True)
    cfg_path = args.config if os.path.isabs(args.config) else os.path.join(HERE, args.config)
    cfg = load_config(cfg_path)
    smoke = [int(x) for x in args.smoke.split(",")] if args.smoke else None
    if args.stage is None:
        log = Logger(os.path.join(OUT, "log.txt"), "w")
        log("P7-E011 start %s (wall-clock bookkeeping only; not used by any metric or verdict)"
            % datetime.now().isoformat(timespec="seconds"))
        log("run.py sha256 %s" % sha_file(os.path.abspath(__file__)))
        log("report.py sha256 %s" % sha_file(os.path.join(HERE, "report.py")))
        log("config.yaml sha256 %s" % sha_file(cfg_path))
        if smoke:
            log("SMOKE: seeds %s, out %s (not a design run)" % (smoke, OUT))
        log.fh.close()
        interp = {"sims": sys.executable, "e008": sys.executable,
                  "analysis": os.environ.get("P7E011_ANALYSIS_PYTHON") or cfg["interpreters"]["analysis"]}
        env = dict(os.environ); env["PYTHONUTF8"] = "1"; env["PYTHONDONTWRITEBYTECODE"] = "1"
        rc = 0
        for stage, py in (("sims", interp["sims"]), ("e008", interp["e008"]), ("analyse", interp["analysis"])):
            cmd = [py, "-B", os.path.abspath(__file__), "--config", cfg_path, "--stage", stage]
            if smoke:
                cmd += ["--smoke", args.smoke]
            if args.out:
                cmd += ["--out", OUT]
            rc = subprocess.call(cmd, env=env, cwd=HERE)
            if rc != 0:
                break
        log = Logger(os.path.join(OUT, "log.txt"))
        log("P7-E011 end %s, exit %d (wall-clock bookkeeping only)" % (datetime.now().isoformat(timespec="seconds"), rc))
        sys.exit(rc)
    log = Logger(os.path.join(OUT, "log.txt"))
    log("== stage %s start %s, python %s (%s)" % (args.stage, datetime.now().isoformat(timespec="seconds"),
                                                  sys.version.replace("\n", " "), sys.executable))
    try:
        {"sims": stage_sims, "e008": stage_e008, "analyse": stage_analyse}[args.stage](cfg, log, smoke)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        raise
    finally:
        log("== stage %s end %s" % (args.stage, datetime.now().isoformat(timespec="seconds")))


if __name__ == "__main__":
    main()
