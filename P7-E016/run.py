#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E016: P_fix reference model = catch-up simulator (decision P7-36 = A; 02_설계.md 8절 P7-E016 row, commit c995ff65).

sims/sim_e016.py = P7-E015/sims/sim_e004b.py (E004b catch-up model) + P_fix (E13-01) + e (E12-01) (README E16-02).
The implementation is NOT re-run: its per-call verdicts and counts are read from the P7-E015 K8 event logs
(parts/*/logs/*.jsonl.gz, read only) with code/evlog.py (byte copy of the E015 module), and compared call by call
with sim_e016 on the same script (README E16-01..E16-11, fixed before the run).

Usage: python -B run.py --config config.yaml   (writes log.txt and all outputs into this folder)
Logical integer ticks only; wall-clock timestamps in log.txt are bookkeeping and never enter a result.
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import csv  # noqa: E402
import gzip  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
import evlog  # noqa: E402

CNT = evlog.Q_COMPONENTS + evlog.V_COMPONENTS + ["catchup_queries", "catchup_certs"]
OTHER_CMP = ["N1_run", "calls", "normal", "normal_err", "held", "wrongful_rev_blocks", "revoked_allowed"]
DEC_MAP = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"), "reject": ("REJECT", "timeout")}
METRICS = ["calls", "normal", "normal_err", "normal_err_timeout", "held", "wrongful_rev_blocks", "revoked_allowed",
           "N1_run", "n1_events", "q_total", "v_total"] + CNT + ["reject_timeout_all", "hold_len_max_all",
                                                                 "catchup_events_all"]
# columns of E015 results.csv re-derived from the log (impl_eq_e015, E16-03)
E15_RES_CHECK = ["calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "upd_normal", "upd_err",
                 "sib_normal", "sib_err", "revoked_calls", "revoked_allowed", "N1_run", "n1_events", "q_total",
                 "v_total"] + CNT + ["held", "wrongful_rev_blocks", "local_verifications", "forward_ok",
                                     "forward_err", "log_sha256", "catchup_events_all", "reject_timeout_all",
                                     "hold_len_max_all"]
AGR_BASE = ["mode", "cell", "method", "seed", "status", "script_equal", "n_calls", "match_calls", "mismatch_calls",
            "mismatch_first", "mismatch_final", "mismatch_reason", "mismatch_time"] + \
    ["d_" + c for c in CNT] + ["count_diff_abs"] + ["d_" + c for c in OTHER_CMP] + \
    ["sim_N1_run", "sim_q_total", "sim_v_total", "sim_normal_err"]
AGR_X = ["impl_reject_timeout_all", "sim_reject_timeout_all", "d_reject_timeout_all",
         "sim_hold_len_max_all", "d_hold_len_max_all", "sim_held", "sim_N1_events"]
AGR_COLS = AGR_BASE + AGR_X + ["impl_catchup_events_all", "sim_catchup_events_all", "d_catchup_events_all",
                               "other_diff_abs", "any_diff", "e14_equal", "e015_log_equal_direct",
                               "e015_mismatch_calls_vs_e014sim"]
R2_COLS = [c for c in AGR_BASE] + AGR_X        # E16-06 R2 (log_equal_direct is not in AGR_BASE)
RES_COLS = ["mode", "cell", "late_max_mult", "method", "seed", "status", "attempts", "script_equal", "log_sha256",
            "impl_eq_e015"] + ["impl_" + c for c in METRICS] + ["sim_" + c for c in METRICS]
DET_COLS = ["mode", "cell", "method", "seed", "host", "idx", "call_t", "impl_first", "impl_final", "impl_reason",
            "impl_at", "sim_first", "sim_final", "sim_reason", "sim_at"]
REG_COLS = ["check", "cell", "method", "runs", "runs_equal", "first_diff"]

_MODS = {}
CFG = None


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    with open(p, "rb") as fh:
        return sha_bytes(fh.read())


def load_sim(key):
    if key in _MODS:
        return _MODS[key]
    S = CFG["simulators"]
    path = os.path.join(HERE, S[key])
    got = sha_file(path)
    if got != S[key + "_sha256"]:
        raise RuntimeError("simulator %s sha256 %s != config %s" % (path, got, S[key + "_sha256"]))
    spec = importlib.util.spec_from_file_location("p7e016_sim_" + key, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.RTUF = True
    mod.RTUF_CLAUSE2 = True
    if key != "e014":
        class CountSim(mod.Sim):
            """Observer only (E16-04): counts catch-up range requests and missing certs at all ticks."""
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                self.x_cu_all = 0

            def accept_cert(self, now, h, k):
                r = super().accept_cert(now, h, k)
                if r:
                    self.x_cu_all += 1
                return r
        mod.CountSim = CountSim
    _MODS[key] = mod
    return mod


def cp_of(cell, consts, e014=False):
    cp = {"L": cell["L"], "d": cell["d"], "r": cell["r"], "p_late": cell["p_late"], "dist": cell["dist"],
          "Delta": consts["Delta"], "rho": consts["rho"], "T": consts["T"], "warm": consts["warm"], "g": cell["g"],
          "late_max_mult": cell["late_max_mult"]}
    if e014:
        cp["t_o"] = None; cp["W"] = 0
    return cp


def sim_run(key, method, cell, seed):
    mod = load_sim(key)
    W = CFG["workload"]; consts = CFG["consts"]
    wl = mod.gen_workload(seed, W, cell["g"])
    cls = mod.Sim if key == "e014" else mod.CountSim
    sim = cls(method, cp_of(cell, consts, key == "e014"), wl, seed)
    out = sim.run()
    if key == "e014":
        out["catchup_queries"] = 0; out["catchup_certs"] = 0
    per_call = {}
    raw = {}
    for h in range(len(sim.calls)):
        for idx, c in enumerate(sim.calls[h]):
            verdict, reason = DEC_MAP[c["dec"]]
            per_call[(h, idx)] = {"first": "DEFER" if c.get("entered_hold") else verdict, "final": verdict,
                                  "reason": reason, "at": c["at"], "call_t": c["t"]}
            raw[(h, idx)] = (c["t"], c["x"], c["v"], c["dec"], c["reason"], c["at"], bool(c.get("entered_hold")))
    out["sim_catchup_events_all"] = getattr(sim, "x_cu_all", 0)
    return wl, out, per_call, raw, sim


def script_equal(rows, wl, sim):
    impl_calls = {}
    for r in rows:
        if r["ev"] == "call":
            impl_calls[(r["host"], r["idx"])] = (r["call_t"], r["x"], r["v"])
    sim_calls = {(h, i): (c["t"], c["x"], c["v"]) for h in range(len(sim.calls)) for i, c in enumerate(sim.calls[h])}
    impl_rev = sorted((r["t"], r["v"]) for r in rows if r["ev"] == "judge" and r["kind"] == "REVOKE_DEF")
    sim_rev = sorted((rv["tau"], rv["v"]) for rv in wl["revs"])
    return impl_calls == sim_calls and impl_rev == sim_rev


def compare(mode, cell_id, method, seed, impl_rows, sim_out, sim_calls, scr_eq, n_rev, consts):
    """P7-E015 run.py compare() (= P7-E008 E8-19), without the host-log projection column."""
    met, first, final, calls = evlog.metrics(impl_rows, consts["warm"], consts["Delta"], n_rev)
    a = {"mode": mode, "cell": cell_id, "method": method, "seed": seed, "status": "ok",
         "script_equal": scr_eq, "n_calls": len(sim_calls)}
    mm = {"first": 0, "final": 0, "reason": 0, "time": 0}
    match = 0
    det = []
    keys = set(sim_calls) | set(final)
    for k in sorted(keys):
        s = sim_calls.get(k)
        f = final.get(k)
        if s is None or f is None:
            mm["final"] += 1
            det.append({"mode": mode, "cell": cell_id, "method": method, "seed": seed, "host": k[0], "idx": k[1],
                        "impl_final": "MISSING" if f is None else f["verdict"],
                        "sim_final": "MISSING" if s is None else s["final"]})
            continue
        mine = (first[k]["verdict"], f["verdict"], f["reason"], f["t"])
        theirs = (s["first"], s["final"], s["reason"], s["at"])
        if mine == theirs:
            match += 1
            continue
        for i, nm in enumerate(("first", "final", "reason", "time")):
            if mine[i] != theirs[i]:
                mm[nm] += 1
        det.append({"mode": mode, "cell": cell_id, "method": method, "seed": seed, "host": k[0], "idx": k[1],
                    "call_t": calls[k]["call_t"], "impl_first": mine[0], "impl_final": mine[1], "impl_reason": mine[2],
                    "impl_at": mine[3], "sim_first": theirs[0], "sim_final": theirs[1], "sim_reason": theirs[2],
                    "sim_at": theirs[3]})
    a["match_calls"] = match
    a["mismatch_calls"] = len(keys) - match
    for nm in mm:
        a["mismatch_" + nm] = mm[nm]
    tot = 0
    for c in CNT:
        dv = met[c] - sim_out[c]
        a["d_" + c] = dv
        tot += abs(dv)
    a["count_diff_abs"] = tot
    for c in OTHER_CMP:
        a["d_" + c] = met[c] - sim_out[c]
    a["sim_N1_run"] = sim_out["N1_run"]; a["sim_q_total"] = sim_out["q_total"]; a["sim_v_total"] = sim_out["v_total"]
    a["sim_normal_err"] = sim_out["normal_err"]
    return met, a, det, first, final, calls


def extras(impl_rows, first, final, calls, sim_calls):
    """P7-E015 extras(): REJECT_TIMEOUT and hold-length maxima, impl from the log, sim from per-call fields."""
    x = {}
    x["catchup_events_all"] = sum(1 for r in impl_rows if r["ev"] == "catchup" and r["what"] == "query")
    to = [k for k, f in final.items() if f["verdict"] == "REJECT" and f["reason"] == "timeout"]
    x["reject_timeout_all"] = len(to)
    x["hold_len_max_all"] = max([final[k]["t"] - calls[k]["call_t"] for k in final
                                 if first[k]["verdict"] == "DEFER"] or [0])
    s = {}
    s["reject_timeout_all"] = sum(1 for v in sim_calls.values() if v["final"] == "REJECT" and v["reason"] == "timeout")
    s["hold_len_max_all"] = max([v["at"] - v["call_t"] for v in sim_calls.values() if v["first"] == "DEFER"] or [0])
    return x, s


def read_bundle(e15dir, relpath, sha_index):
    path = os.path.join(e15dir, relpath)
    with open(path, "rb") as fh:
        data = fh.read()
    want = sha_index.get(relpath.replace("\\", "/"))
    if want is None or sha_bytes(data) != want:
        raise RuntimeError("bundle %s sha256 %s != E015 logs_sha256.txt %s" % (relpath, sha_bytes(data), want))
    text = gzip.decompress(data).decode("utf-8")
    runs = []
    cur = None
    for line in text.splitlines(keepends=True):
        d = json.loads(line)
        if d.get("ev") == "run":
            cur = {"hdr": d, "lines": []}
            runs.append(cur)
        else:
            cur["lines"].append(line)
    outl = []
    for r in runs:
        b = "".join(r["lines"]).encode("utf-8")
        if sha_bytes(b) != r["hdr"]["log_sha256"]:
            raise RuntimeError("run log sha256 mismatch in %s seed %s" % (relpath, r["hdr"]["seed"]))
        outl.append((r["hdr"], [json.loads(x) for x in r["lines"]], r["hdr"]["log_sha256"]))
    return outl


def s(v):
    return "" if v is None else str(v)


# ---------------------------------------------------------------- worker tasks
def init_worker(cfg):
    global CFG
    CFG = cfg


def task_bundle(args):
    """One E015 log bundle (mode, cell, method): compare every run with sim_e016 (E16-01, E16-04) or, for
    method P, rebuild the E015 agreement row (R2, E16-06)."""
    mode, cell_id, method, relpath, sha_index, e15res, e15agr = args
    cfg = CFG
    cell = cfg["cells"][cell_id]
    consts = cfg["consts"]
    n_rev = cfg["workload"]["n_revocations"]
    out = {"results": [], "agreement": [], "details": [], "r2": [], "log": []}
    runs = read_bundle(os.path.join(HERE, cfg["e015"]["dir"]), relpath, sha_index)
    for hdr, rows, lsha in runs:
        seed = hdr["seed"]
        assert (hdr["mode"], hdr["cell"], hdr["method"]) == (mode, cell_id, method), hdr
        key = (mode, cell_id, method, str(seed))
        attempts = 0
        res = None
        while attempts < 2 and res is None:       # E16-11: same input once more
            attempts += 1
            try:
                wl, so, sc, raw, sim = sim_run("e016", method, cell, seed)
                se = script_equal(rows, wl, sim)
                met, a, det, first, final, calls = compare(mode, cell_id, method, seed, rows, so, sc, se, n_rev, consts)
                x, sx = extras(rows, first, final, calls, sc)
                res = (wl, so, sc, raw, se, met, a, det, x, sx)
            except Exception:
                out["log"].append("ERROR %s %s %s seed %s attempt %d\n%s" % (mode, cell_id, method, seed, attempts,
                                                                             traceback.format_exc()))
        if res is None:
            out["results"].append({"mode": mode, "cell": cell_id, "method": method, "seed": seed,
                                   "status": "missing", "attempts": attempts})
            out["agreement"].append({"mode": mode, "cell": cell_id, "method": method, "seed": seed, "status": "missing"})
            continue
        wl, so, sc, raw, se, met, a, det, x, sx = res
        a["impl_reject_timeout_all"] = x["reject_timeout_all"]
        a["sim_reject_timeout_all"] = sx["reject_timeout_all"]
        a["d_reject_timeout_all"] = x["reject_timeout_all"] - sx["reject_timeout_all"]
        a["sim_hold_len_max_all"] = sx["hold_len_max_all"]
        a["d_hold_len_max_all"] = x["hold_len_max_all"] - sx["hold_len_max_all"]
        a["sim_held"] = so["held"]
        a["sim_N1_events"] = so["n1_events"]
        if method == cfg["regression_r2_method"]:
            e = e15agr[key]
            diff = [c for c in R2_COLS if s(a.get(c)) != e.get(c, "")]
            out["r2"].append({"cell": cell_id, "seed": seed, "equal": not diff, "diff": ";".join(diff)})
            continue
        a["impl_catchup_events_all"] = x["catchup_events_all"]
        a["sim_catchup_events_all"] = so["sim_catchup_events_all"]
        a["d_catchup_events_all"] = x["catchup_events_all"] - so["sim_catchup_events_all"]
        a["other_diff_abs"] = sum(abs(a["d_" + c]) for c in OTHER_CMP)
        a["any_diff"] = bool(a["mismatch_calls"] or a["count_diff_abs"] or a["other_diff_abs"] or not se)
        if method == "e":       # E16-07 cross-check with the E014 simulator's (e)
            _wl, so14, _sc, raw14, _sim = sim_run("e014", "e", cell, seed)
            ok = raw14 == raw and all(so14[c] == so[c] for c in evlog.Q_COMPONENTS + evlog.V_COMPONENTS + OTHER_CMP
                                      + ["n1_events", "q_total", "v_total"])
            a["e14_equal"] = ok
        else:
            a["e14_equal"] = ""
        e = e15agr[key]
        a["e015_log_equal_direct"] = e.get("log_equal_direct", "")
        a["e015_mismatch_calls_vs_e014sim"] = e.get("mismatch_calls", "")
        out["agreement"].append(a)
        out["details"].extend(det)
        r = {"mode": mode, "cell": cell_id, "late_max_mult": cell["late_max_mult"], "method": method, "seed": seed,
             "status": "ok", "attempts": attempts, "script_equal": se, "log_sha256": lsha}
        met2 = dict(met); met2.update(x)
        so2 = dict(so); so2.update(sx); so2["catchup_events_all"] = so["sim_catchup_events_all"]
        for c in METRICS:
            r["impl_" + c] = met2[c]
            r["sim_" + c] = so2[c]
        er = e15res[key]
        chk = dict(met2); chk["log_sha256"] = lsha
        r["impl_eq_e015"] = all(s(chk[c]) == er.get(c, "") for c in E15_RES_CHECK)
        out["results"].append(r)
    return (mode, cell_id, method), out


def task_r1(args):
    """R1 (E16-06): sim_e016 = sim_e004b for an existing method, one cell, seeds 1-30."""
    cell_id, method = args
    cell = CFG["cells"][cell_id]
    eq = 0
    first_diff = ""
    for seed in CFG["seeds"]:
        _w1, o1, _p1, r1, _s1 = sim_run("e016", method, cell, seed)
        _w0, o0, _p0, r0, _s0 = sim_run("e004b", method, cell, seed)
        o1 = {k: v for k, v in o1.items()}
        o0 = {k: v for k, v in o0.items()}
        j1 = json.dumps(o1, sort_keys=True, default=str)
        j0 = json.dumps(o0, sort_keys=True, default=str)
        if j1 == j0 and r1 == r0:
            eq += 1
        elif not first_diff:
            first_diff = "seed %d" % seed
    return {"check": "R1", "cell": cell_id, "method": method, "runs": len(CFG["seeds"]), "runs_equal": eq,
            "first_diff": first_diff}


# ---------------------------------------------------------------- main
def csv_text(cols, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([r.get(c, "") for c in cols])
    return buf.getvalue()


def write_text(name, text):
    with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


class Logger:
    def __init__(self, path):
        self.fh = open(path, "w", encoding="utf-8", newline="\n")

    def __call__(self, msg):
        print(msg, flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


def main():
    global CFG
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    args = ap.parse_args()
    log = Logger(os.path.join(HERE, "log.txt"))
    log("P7-E016 start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    try:
        _main(args, log)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E016 end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E016 end %s" % datetime.now().isoformat(timespec="seconds"))


def _main(args, log):
    global CFG
    cfgp = os.path.join(HERE, args.config)
    cfg = load_config(cfgp)
    CFG = cfg
    log("config %s sha256 %s; python %s" % (args.config, sha_file(cfgp), sys.version.split()[0]))
    log("run.py sha256 %s" % sha_file(os.path.abspath(__file__)))
    for k in ("e016", "e004b", "e014"):
        load_sim(k)
        log("simulator %s %s sha256 %s (checked)" % (k, cfg["simulators"][k], cfg["simulators"][k + "_sha256"]))
    E = cfg["e015"]
    e15 = os.path.normpath(os.path.join(HERE, E["dir"]))
    for k in ("results", "agreement", "logs_sha256"):
        got = sha_file(os.path.join(e15, E[k]))
        want = E[k + "_sha256"]
        if got != want:
            raise RuntimeError("E015 %s sha256 %s != config %s" % (E[k], got, want))
        log("E015 %s sha256 %s (checked)" % (E[k], got))
    sha_index = {}
    with open(os.path.join(e15, E["logs_sha256"]), encoding="utf-8") as fh:
        for ln in fh:
            if ln.strip():
                h, p = ln.split(None, 1)
                sha_index[p.strip()] = h
    k4 = lambda r: (r["mode"], r["cell"], r["method"], r["seed"])  # noqa: E731
    e15res = {k4(r): r for r in read_csv(os.path.join(e15, E["results"]))}
    e15agr = {k4(r): r for r in read_csv(os.path.join(e15, E["agreement"]))}

    tasks = []
    for mode in E["mode_order"]:
        b = E["bundles"][mode]
        for cell_id in b["cells"]:
            for method in cfg["compare_methods"]:
                d = b["dir"].format(cell=cell_id, method=method)
                rel = "%s/logs/%s_%s.jsonl.gz" % (d, cell_id, method)
                sub = lambda D: {k: v for k, v in D.items() if k[0] == mode and k[1] == cell_id and k[2] == method}  # noqa: E731
                tasks.append((mode, cell_id, method, rel, sha_index, sub(e15res), sub(e15agr)))
    for cell_id in E["bundles"]["direct"]["cells"]:
        m = cfg["regression_r2_method"]
        rel = "parts/direct__%s/logs/%s_%s.jsonl.gz" % (cell_id, cell_id, m)
        sub = {k: v for k, v in e15agr.items() if k[0] == "direct" and k[1] == cell_id and k[2] == m}
        tasks.append(("direct", cell_id, m, rel, sha_index, {}, sub))
    r1_tasks = [(c, m) for c in cfg["cells"] for m in cfg["regression_r1_methods"]]
    log("tasks: %d log bundles (P_fix / e compare + P regression R2), %d R1 (cell, method) jobs; workers %d"
        % (len(tasks), len(r1_tasks), cfg["workers"]))

    with Pool(cfg["workers"], initializer=init_worker, initargs=(cfg,)) as pool:
        bres = pool.map(task_bundle, tasks, chunksize=1)
        r1 = pool.map(task_r1, r1_tasks, chunksize=1)

    corder = {c: i for i, c in enumerate(cfg["cells"])}
    morder = {m: i for i, m in enumerate(cfg["compare_methods"])}
    mo = {m: i for i, m in enumerate(E["mode_order"])}
    results, agreement, details, r2 = [], [], [], []
    for (mode, cell_id, method), o in bres:
        for line in o["log"]:
            log(line)
        results += o["results"]; agreement += o["agreement"]; details += o["details"]
        r2 += [dict(x, cell=cell_id) for x in o["r2"]]
    key = lambda r: (mo[r["mode"]], morder[r["method"]], corder[r["cell"]], int(r["seed"]))  # noqa: E731
    results.sort(key=key); agreement.sort(key=key)
    details.sort(key=lambda r: key(r) + (int(r["host"]), int(r["idx"])))
    write_text("results.csv", csv_text(RES_COLS, results))
    write_text("agreement.csv", csv_text(AGR_COLS, agreement))
    write_text("agreement_detail.csv", csv_text(DET_COLS, details))
    log("results.csv %d rows · agreement.csv %d rows · agreement_detail.csv %d rows"
        % (len(results), len(agreement), len(details)))

    # regression
    reg = sorted(r1, key=lambda r: (corder[r["cell"]], cfg["regression_r1_methods"].index(r["method"])))
    for c in cfg["cells"]:
        rr = [x for x in r2 if x["cell"] == c]
        diffs = sorted({d for x in rr if not x["equal"] for d in x["diff"].split(";")})
        reg.append({"check": "R2", "cell": c, "method": "P", "runs": len(rr), "runs_equal": sum(1 for x in rr if x["equal"]),
                    "first_diff": ";".join(diffs)})
    write_text("regression.csv", csv_text(REG_COLS, reg))
    r1_ok = all(r["runs_equal"] == r["runs"] for r in reg if r["check"] == "R1")
    r2_rows = [r for r in reg if r["check"] == "R2"]
    r2_ok = all(r["runs_equal"] == r["runs"] == len(cfg["seeds"]) for r in r2_rows)
    log("regression R1 %s (%d/%d jobs equal) · R2 %s (%d/%d runs equal)" % (
        r1_ok, sum(1 for r in reg if r["check"] == "R1" and r["runs_equal"] == r["runs"]),
        sum(1 for r in reg if r["check"] == "R1"), r2_ok, sum(r["runs_equal"] for r in r2_rows),
        sum(r["runs"] for r in r2_rows)))

    # summary
    summ = []
    groups = {}
    for r, a in zip(results, agreement):
        assert k4(r) == k4(a)
        groups.setdefault((r["mode"], r["cell"], r["method"]), []).append((r, a))
    for (mode, cell_id, method), rows in sorted(groups.items(), key=lambda kv: (mo[kv[0][0]], morder[kv[0][2]], corder[kv[0][1]])):
        ok = [(r, a) for r, a in rows if r["status"] == "ok"]
        n = lambda k: sum(int(r[k]) for r, _a in ok)  # noqa: E731
        na = lambda k: sum(abs(int(a[k])) for _r, a in ok)  # noqa: E731
        calls = n("impl_calls") if ok else 0
        cc = na("n_calls")
        mt = sum(int(a["match_calls"]) for _r, a in ok)
        sq = n("sim_q_total") + n("sim_v_total"); scl = n("sim_calls")
        summ.append({
            "mode": mode, "cell": cell_id, "late_max_mult": cfg["cells"][cell_id]["late_max_mult"], "method": method,
            "runs": len(rows), "runs_ok": len(ok), "runs_missing": len(rows) - len(ok),
            "runs_script_equal": sum(1 for r, _a in ok if r["script_equal"] is True),
            "runs_impl_eq_e015": sum(1 for r, _a in ok if r["impl_eq_e015"] is True),
            "calls_compared": cc, "calls_matched": mt, "calls_mismatched": cc - mt,
            "verdict_agreement": ("%.6f" % (mt / cc)) if cc else "",
            "count_diff_abs_sum": na("count_diff_abs"), "n1_diff_abs_sum": na("d_N1_run"),
            "other_diff_abs_sum": na("other_diff_abs"), "catchup_events_diff_abs_sum": na("d_catchup_events_all"),
            "runs_any_diff": sum(1 for _r, a in ok if a["any_diff"]),
            "impl_N1_max": max([int(r["impl_N1_run"]) for r, _a in ok] or [-1]),
            "sim_N1_max": max([int(r["sim_N1_run"]) for r, _a in ok] or [-1]),
            "impl_N2": ("%.6f" % (n("impl_normal_err") / n("impl_normal"))) if ok and n("impl_normal") else "",
            "sim_N2": ("%.6f" % (n("sim_normal_err") / n("sim_normal"))) if ok and n("sim_normal") else "",
            "sim_N3_full_per1000": ("%.4f" % (sq / scl * 1000)) if scl else "",
            "impl_catchup_events_all": n("impl_catchup_events_all"), "sim_catchup_events_all": n("sim_catchup_events_all"),
            "impl_held": n("impl_held"), "sim_held": n("sim_held"),
            "runs_with_catchup_impl": sum(1 for r, _a in ok if int(r["impl_catchup_events_all"]) > 0),
            "runs_e14_equal": sum(1 for _r, a in ok if a["e14_equal"] is True) if method == "e" else "",
            "e015_calls_mismatched_vs_e014sim": sum(int(a["e015_mismatch_calls_vs_e014sim"]) for _r, a in ok),
        })
    scols = list(summ[0].keys())
    write_text("summary.csv", csv_text(scols, summ))
    log("summary.csv %d rows" % len(summ))

    # E16-08 bootstrap P_fix vs e (simulator values, direct mode seeds 1-30)
    import numpy as np
    BS = cfg["bootstrap"]
    seeds = sorted(cfg["seeds"]); nS = len(seeds); sidx = {sd: i for i, sd in enumerate(seeds)}
    brng = random.Random(BS["seed"])
    C = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            C[b, brng.randrange(nS)] += 1
    runs = {(r["cell"], r["method"], int(r["seed"])): r for r in results
            if r["mode"] == BS["mode"] and r["status"] == "ok"}
    cmp_rows = []

    def ci(x):
        lo, hi = np.percentile(x, [BS["ci_low_pct"], BS["ci_high_pct"]])
        return float(lo), float(hi)
    for c in cfg["cells"]:
        st = {}
        for m in ("P_fix", "e"):
            arr = np.zeros((nS, 4), dtype=np.int64); n1 = np.zeros(nS, dtype=np.int64)
            for sd in seeds:
                x = runs[(c, m, sd)]
                arr[sidx[sd]] = [int(x["sim_normal_err"]), int(x["sim_normal"]),
                                 int(x["sim_q_total"]) + int(x["sim_v_total"]), int(x["sim_calls"])]
                n1[sidx[sd]] = int(x["sim_N1_run"])
            Sm = C @ arr
            tot = arr.sum(axis=0)
            st[m] = {"N1": int(n1.max()), "N2": tot[0] / tot[1], "N3": 1000.0 * tot[2] / tot[3],
                     "bN1": np.where(C > 0, n1[None, :], -1).max(axis=1),
                     "bN2": Sm[:, 0] / Sm[:, 1], "bN3": 1000.0 * Sm[:, 2] / Sm[:, 3]}
        p, e = st["P_fix"], st["e"]
        n1lo, n1hi = ci(p["bN1"] - e["bN1"])
        d2lo, d2hi = ci(p["bN2"] - e["bN2"])
        r3lo, r3hi = ci(p["bN3"] / e["bN3"] - 1.0)
        a3lo, a3hi = ci(p["bN3"] - e["bN3"])
        cmp_rows.append({
            "cell": c, "late_max_mult": cfg["cells"][c]["late_max_mult"], "source": "sim_e016 catch-up, direct script, seeds 1-30",
            "N1_Pfix": p["N1"], "N1_e": e["N1"], "N1_diff": p["N1"] - e["N1"], "N1_diff_lo": n1lo, "N1_diff_hi": n1hi,
            "N2_Pfix": "%.6f" % p["N2"], "N2_e": "%.6f" % e["N2"], "N2_diff": "%.6f" % (p["N2"] - e["N2"]),
            "N2_diff_lo": "%.6f" % d2lo, "N2_diff_hi": "%.6f" % d2hi,
            "N2_lo_gt_eps2": int(d2lo > BS["eps2"]), "N2_hi_lt_minus_eps2": int(d2hi < -BS["eps2"]),
            "N3_Pfix": "%.4f" % p["N3"], "N3_e": "%.4f" % e["N3"], "N3_diff": "%.4f" % (p["N3"] - e["N3"]),
            "N3_diff_lo": "%.4f" % a3lo, "N3_diff_hi": "%.4f" % a3hi,
            "N3_rel": "%.6f" % (p["N3"] / e["N3"] - 1.0), "N3_rel_lo": "%.6f" % r3lo, "N3_rel_hi": "%.6f" % r3hi,
            "N3_rel_lo_gt_eps3": int(r3lo > BS["eps3"]), "N3_rel_hi_lt_minus_eps3": int(r3hi < -BS["eps3"]),
        })
    write_text("compare_Pfix_vs_e.csv", csv_text(list(cmp_rows[0].keys()), cmp_rows))
    log("compare_Pfix_vs_e.csv %d rows (bootstrap %d resamples, seed %d)" % (len(cmp_rows), BS["resamples"], BS["seed"]))

    # verdict (E16-05)
    crit = cfg["criterion_method"]
    pr = [(r, a) for r, a in zip(results, agreement) if r["method"] == crit]
    missing = sum(1 for r, _a in pr if r["status"] != "ok")
    okp = [(r, a) for r, a in pr if r["status"] == "ok"]
    cc = sum(int(a["n_calls"]) for _r, a in okp); mt = sum(int(a["match_calls"]) for _r, a in okp)
    cd = sum(int(a["count_diff_abs"]) for _r, a in okp); n1d = sum(abs(int(a["d_N1_run"])) for _r, a in okp)
    od = sum(int(a["other_diff_abs"]) for _r, a in okp)
    nse = sum(1 for r, _a in okp if r["script_equal"] is not True)
    rad = sum(1 for _r, a in okp if a["any_diff"])
    s1 = missing == 0 and cc == mt and cd == 0 and n1d == 0 and od == 0 and nse == 0
    if not (r1_ok and r2_ok):
        res_line = "INVALID (regression failed)"
    elif s1:
        res_line = "SUCCESS"
    else:
        res_line = "NOT MET (S1)"
    L = ["# P7-E016 verdict (generated by run.py from agreement.csv / regression.csv / compare_Pfix_vs_e.csv)", "",
         "**Result: %s**" % res_line, "",
         "## S1 — P_fix implementation (E015 logs) = catch-up simulator P_fix", "",
         "- runs %d (missing %d) · calls compared %d · matched %d (%s) · count diff abs sum %d · N1 diff abs sum %d · "
         "other value diff abs sum %d · runs not script_equal %d · runs with any difference %d · S1 = %s" % (
             len(pr), missing, cc, mt, ("%.6f" % (mt / cc)) if cc else "", cd, n1d, od, nse, rad, s1), "",
         "| mode | cell | runs | calls | matched | agreement | count diff | N1 diff | catch-up impl/sim | runs any diff |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for x in summ:
        if x["method"] == crit:
            L.append("| %s | %s | %d | %d | %d | %s | %d | %d | %d/%d | %d |" % (
                x["mode"], x["cell"], x["runs_ok"], x["calls_compared"], x["calls_matched"], x["verdict_agreement"],
                x["count_diff_abs_sum"], x["n1_diff_abs_sum"], x["impl_catchup_events_all"], x["sim_catchup_events_all"],
                x["runs_any_diff"]))
    L += ["", "## Regression (E16-06)", "",
          "- R1 sim_e016 = sim_e004b for P, P_od, a, b_plus, c2, d (7 cells x seeds 1-30): %s (%d/%d jobs)" % (
              r1_ok, sum(1 for r in reg if r["check"] == "R1" and r["runs_equal"] == r["runs"]),
              sum(1 for r in reg if r["check"] == "R1")),
          "- R2 rebuilt E015 direct P agreement rows equal: %s (%d/%d runs)" % (
              r2_ok, sum(r["runs_equal"] for r in r2_rows), sum(r["runs"] for r in r2_rows)), "",
          "## (e) implementation vs catch-up simulator (record only, E16-07)", ""]
    er = [(r, a) for r, a in zip(results, agreement) if r["method"] == "e" and r["status"] == "ok"]
    ecc = sum(int(a["n_calls"]) for _r, a in er); emt = sum(int(a["match_calls"]) for _r, a in er)
    L.append("- runs %d · calls %d · matched %d · count diff %d · N1 diff %d · runs any diff %d · runs e14_equal %d" % (
        len(er), ecc, emt, sum(int(a["count_diff_abs"]) for _r, a in er), sum(abs(int(a["d_N1_run"])) for _r, a in er),
        sum(1 for _r, a in er if a["any_diff"]), sum(1 for _r, a in er if a["e14_equal"] is True)))
    L += ["", "## Extra report — catch-up P_fix minus (e), simulator, direct script seeds 1-30 (not a verdict, E16-08)", "",
          "| cell | N1 P_fix | N1 e | diff [95% CI] | N2 diff [95% CI] | N3 rel [95% CI] |", "|---|---|---|---|---|---|"]
    for x in cmp_rows:
        L.append("| %s | %d | %d | %d [%g, %g] | %s [%s, %s] | %s [%s, %s] |" % (
            x["cell"], x["N1_Pfix"], x["N1_e"], x["N1_diff"], x["N1_diff_lo"], x["N1_diff_hi"], x["N2_diff"],
            x["N2_diff_lo"], x["N2_diff_hi"], x["N3_rel"], x["N3_rel_lo"], x["N3_rel_hi"]))
    write_text("verdict.md", "\n".join(L) + "\n")
    log("verdict: %s · S1 %s · R1 %s · R2 %s" % (res_line, s1, r1_ok, r2_ok))


if __name__ == "__main__":
    main()
