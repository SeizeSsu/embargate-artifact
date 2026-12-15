#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E41 part P: real proxy OS process restart (registration 01_B13_사전등록.md v1, 4-2 part P, P0-41-3, 5 I-41-2).

This is the only new file of part P ("driver wrapper", P0-41-3). It does not edit any existing byte:
code/freshgate (incl. proxy.py, core.py, e015.py, link.py), code/e021h.py, code/e034h.py and run_e034.py are byte
copies and are checked against config sha256 at start.

Two roles in one file:

  proxy   python -B e041proc.py proxy --gate RC300w|RC300 --omega 300 --ckpt PATH --start-tick T0 --skip-draws N
                                      --pid-file P --obs-file F --n-hosts 10
          Imports the unchanged freshgate.proxy, replaces the module-level name `make_gate_e015` (looked up by
          ProxyState.reset at call time) with a factory that returns the unchanged e034h RecoveringGate behind the
          unchanged e021h GenSched / GenLinkView wrappers (same objects as the E34 direct runs), then calls the
          unchanged freshgate.proxy.main(). A process started with T0 > 0 is the restarted proxy: the factory sets
          the logical clock to T0, advances the host's delay stream by N draws (README E41-P03), loads the RC-3
          checkpoint file (RC300w), records (T0, k_H) and wraps start() with the E34 restart() steps
          (starting flag, latest dropped periodic send re-run at T0). Observation only: counters, k_H trace,
          checkpoint load are appended to the obs file (JSON lines).

  run     python -B e041proc.py run --config P/config.yaml [--out DIR] [--seeds 1,2] [--jobs 4]
          Host side: an unmodified mcp ClientSession over stdio_client per proxy process. For every host: proxy A
          from tick 0, calls before t_f, advance to (t_f, SEND), log, kill A (TerminateProcess), calls in
          [t_f, t_f + u) are sent to the closed session, proxy B started at t_s = t_f + u, new ClientSession,
          reset, calls from t_s, log. Metrics fail_visible, R_proc (new), N1 / allow_stale / dec_apply (H29),
          stuck (H30), I-41-2.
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
import signal  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402

CODE = os.path.dirname(os.path.abspath(__file__))
RUNDIR = os.path.dirname(CODE)
if CODE not in sys.path:
    sys.path.insert(0, CODE)
if RUNDIR not in sys.path:
    sys.path.insert(1, RUNDIR)                            # run_e034.py (byte copy of E34/run.py)

import e021h  # noqa: E402
import e034h  # noqa: E402
from freshgate.core import REJECT  # noqa: E402


# ====================================================================== proxy role
class ObsFile:
    def __init__(self, path):
        self.fh = open(path, "a", encoding="utf-8", newline="\n")

    def w(self, obj):
        self.fh.write(json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n")
        self.fh.flush()


class FileTrace(list):
    def __init__(self, obs, host):
        super().__init__()
        self.obs = obs
        self.host = host

    def append(self, x):
        super().append(x)
        self.obs.w({"ev": "ktrace", "host": self.host, "t": x[0], "k": x[1]})


class FileStats(e034h.RunStats):
    """e034h.RunStats whose counters and k_H trace are also written to the obs file (observation only)."""

    def __init__(self, n_hosts, obs):
        super().__init__(n_hosts)
        self.obs = obs
        self.ktrace = [FileTrace(obs, h) for h in range(n_hosts)]

    def add(self, host, key, v=1):
        super().add(host, key, v)
        self.obs.w({"ev": "add", "host": host, "key": key, "v": v})


class FileCtl(e021h.Ctl):
    def __init__(self, n_hosts, obs):
        super().__init__(n_hosts, r3_mode=True)          # E34 E34-04: exception stop on every run
        self.obs = obs

    def on_gate_exception(self, h, exc):
        self.obs.w({"ev": "gate_exception", "host": h, "t": self.sched.now, "type": type(exc).__name__,
                    "msg": str(exc)[:300]})
        super().on_gate_exception(h, exc)


def proxy_role(a):
    with open(a.pid_file, "w", encoding="utf-8") as fh:
        fh.write(str(os.getpid()))
    obs = ObsFile(a.obs_file)
    obs.w({"ev": "start", "pid": os.getpid(), "gate": a.gate, "start_tick": a.start_tick, "skip_draws": a.skip_draws})
    stats = FileStats(a.n_hosts, obs)
    ctl = FileCtl(a.n_hosts, obs)
    import freshgate.proxy as P

    def factory(method, host, cell, consts, sched, link, log, pk):
        if method != "P_fix":
            raise ValueError("part P drives the proxy with method P_fix only, got %r" % method)
        ctl.sched = sched
        ctl.log = log
        ctl.gates = [None] * a.n_hosts
        restarted = a.start_tick > 0
        if restarted:
            sched.clock.now = a.start_tick
            for _ in range(a.skip_draws):
                link.draw_delay()
        gs = e021h.GenSched(sched, ctl, host, 0)
        view = e021h.GenLinkView(link, gs)
        g = e034h.make_gate(a.gate, host, cell, consts, gs, view, log, pk, stats, 0, a.omega, a.ckpt or None)
        ctl.gates[host] = g
        if restarted:
            loaded = g.load_ckpt() if a.gate == "RC300w" else None
            stats.ktrace[host].append((sched.now, g.k))
            obs.w({"ev": "load", "host": host, "t": sched.now, "loaded": loaded, "k": g.k})
            base_start = g.start

            def start():
                gs.starting = True
                base_start()
                gs.starting = False
                if gs.dropped is not None:
                    _t, cls, fn, args = gs.dropped
                    sched.at(sched.now, cls, gs.wrap(fn), *args)
                obs.w({"ev": "restart_start", "host": host, "t": sched.now, "start_dropped": ctl.start_dropped,
                       "rescheduled": int(gs.dropped is not None)})
            g.start = start
        base_submit = g.submit

        def submit(call):
            if ctl.halted[host]:                          # same as the E34 driver on_call()
                log.ev("verdict", host=host, idx=call.idx, verdict=REJECT, reason="gate_exception")
                ctl.gate_exc_rejects += 1
                if call.on_final is not None:
                    call.on_final(REJECT, "gate_exception")
                return
            base_submit(call)
        g.submit = submit
        return g

    P.make_gate_e015 = factory
    sys.argv = [sys.argv[0], "--servers", "5"]
    P.main()


# ====================================================================== shared helpers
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
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def read_obs(path):
    out = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if ln:
                    out.append(json.loads(ln))
    return out


def i0(v):
    return int(v) if v not in ("", None) else 0


class Logger:
    def __init__(self, path):
        self.fh = open(path, "a", encoding="utf-8", newline="\n")

    def __call__(self, msg):
        print(msg, flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


# ====================================================================== host side (one run)
RES_COLS = ["cell", "method", "seed", "status", "attempt", "eligible", "k_r", "t_f", "t_s", "u", "n1_bound",
            "hosts_established", "N1_run", "n1_events", "allow_stale", "dec_apply", "stuck_hosts",
            "calls_all", "calls_warm", "fail_num", "fail_den", "fail_visible", "downtime_calls", "inflight_at_kill",
            "conn_exc", "conn_exc_expected", "unexpected_exc", "decided_A", "decided_B", "held", "timeout_rejects",
            "ckpt_write", "ckpt_bytes", "ckpt_load", "ckpt_missing", "ckpt_reject", "I412_checked", "I412_viol",
            "abandon", "retry", "late_ignored", "range_error", "latest_error", "gate_exc", "registry_rows_equal",
            "log_rows", "log_sha256", "error"]
HOST_COLS = ["cell", "method", "seed", "host", "t_f", "t_s", "established", "queries_A", "k_last_A", "applied_A",
             "load_status", "k_loaded", "I412_checked", "I412_ok", "stale_at_start", "rec_end", "R_proc", "censored",
             "stuck", "stale_ticks", "calls_warm", "fail_num", "fail_visible", "downtime_calls", "downtime_warm",
             "inflight_at_kill", "inflight_warm", "conn_exc", "unexpected_exc", "allow_stale", "dec_apply",
             "ckpt_write", "ckpt_load", "ckpt_missing", "ckpt_reject", "abandon", "retry", "late_ignored",
             "range_error", "latest_error", "gate_exc", "start_dropped_rescheduled"]


def obs_counts(rows):
    c = {k: 0 for k in e034h.RunStats.KEYS}
    trace = []
    load = None
    gexc = 0
    resched = ""
    for r in rows:
        if r["ev"] == "add":
            c[r["key"]] += r["v"]
        elif r["ev"] == "ktrace":
            trace.append((r["t"], r["k"]))
        elif r["ev"] == "load":
            load = r
        elif r["ev"] == "gate_exception":
            gexc += 1
        elif r["ev"] == "restart_start":
            resched = r["rescheduled"]
    return c, trace, load, gexc, resched


async def host_subrun(env, py, cfg, cell, seed, method, sc, cat, h, t_f, t_s, work, guards):
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from freshgate import sched as S
    from freshgate.ctl import CALL_META, AdvanceRequest, LogRequest, ResetRequest, ctl

    payload = {"method": "P_fix", "cell": cell, "consts": cfg["consts"], "seed": seed, "host": h, "W": cfg["workload"]}
    calls = sc.calls[h]
    pre = [(i, t, x) for i, (t, x) in enumerate(calls) if t < t_f]
    down = [(i, t, x) for i, (t, x) in enumerate(calls) if t_f <= t < t_s]
    post = [(i, t, x) for i, (t, x) in enumerate(calls) if t >= t_s]
    fwd = {}
    exc_text = {}
    ckpt = os.path.join(work, "ckpt_h%d.json" % h) if method == "RC300w" else ""
    for p in (ckpt, ckpt + ".tmp"):
        if p and os.path.exists(p):
            os.remove(p)
    errf = open(os.path.join(work, "proxy_stderr_h%d.txt" % h), "a", encoding="utf-8")
    wall = {}

    def params(tag, start_tick, skip):
        pid_file = os.path.join(work, "pid_%s_h%d.txt" % (tag, h))
        obs_file = os.path.join(work, "obs_%s_h%d.jsonl" % (tag, h))
        for p in (pid_file, obs_file):
            if os.path.exists(p):
                os.remove(p)
        args = ["-B", os.path.join(CODE, "e041proc.py"), "proxy", "--gate", method, "--omega", str(cfg["omega"]),
                "--ckpt", ckpt, "--start-tick", str(start_tick), "--skip-draws", str(skip), "--pid-file", pid_file,
                "--obs-file", obs_file, "--n-hosts", str(cfg["topology"]["hosts"])]
        return StdioServerParameters(command=py, args=args, env=env), pid_file, obs_file

    async def call_task(ps, idx, name, args):
        try:
            res = await ps.call_tool(name, args, meta={CALL_META: idx})
            fwd[idx] = ("ok", bool(res.is_error))
        except Exception as exc:                          # connection error seen by the host
            fwd[idx] = ("exc", None)
            exc_text[idx] = "%s: %s" % (type(exc).__name__, str(exc)[:200])

    # ---------------- proxy A (tick 0 .. t_f)
    prmA, pidA_file, obsA_file = params("A", 0, 0)
    t0 = time.perf_counter()
    with anyio.fail_after(guards["subrun_s"]):
        async with stdio_client(prmA, errlog=errf) as (r, w):
            async with ClientSession(r, w) as ps:
                await ps.initialize()
                wall["A_up"] = time.perf_counter() - t0
                with open(pidA_file, encoding="utf-8") as fh:
                    pidA = int(fh.read().strip())
                await ctl(ps, ResetRequest, payload)
                async with anyio.create_task_group() as tg:
                    n = 0
                    for idx, t, x in pre:
                        await ctl(ps, AdvanceRequest, {"t": t, "cls": S.CALL, "n_calls": n})
                        await ps.list_tools()
                        o, name = cat.tool_identity(x)
                        tg.start_soon(call_task, ps, idx, o + "__" + name, cat.args(x))
                        n += 1
                    await ctl(ps, AdvanceRequest, {"t": t_f, "cls": S.SEND, "n_calls": n})
                    lgA = await ctl(ps, LogRequest, {})
                    finalA = {r_["idx"] for r_ in lgA["rows"] if r_["ev"] == "verdict" and r_["verdict"] != "DEFER"}
                    # README E41-P05: responses of calls the gate already decided reach the host before the kill
                    with anyio.fail_after(guards["op_s"]):
                        while any(i not in fwd for i in finalA):
                            await anyio.sleep(0.005)
                    os.kill(pidA, signal.SIGTERM)          # Windows: TerminateProcess (forced)
                    wall["A_kill"] = time.perf_counter() - t0
                    for idx, t, x in down:                 # sent while the proxy is down
                        o, name = cat.tool_identity(x)
                        tg.start_soon(call_task, ps, idx, o + "__" + name, cat.args(x))
    wall["A_closed"] = time.perf_counter() - t0
    obsA = read_obs(obsA_file)
    cA, trA, _ldA, gexcA, _r = obs_counts(obsA)
    qA = sum(1 for r_ in lgA["rows"] if r_["ev"] == "query")

    # ---------------- proxy B (tick t_s .. end)
    prmB, pidB_file, obsB_file = params("B", t_s, qA)
    with anyio.fail_after(guards["subrun_s"]):
        async with stdio_client(prmB, errlog=errf) as (r, w):
            async with ClientSession(r, w) as ps:
                await ps.initialize()
                wall["B_up"] = time.perf_counter() - t0
                await ctl(ps, ResetRequest, payload)
                async with anyio.create_task_group() as tg:
                    n = 0
                    for idx, t, x in post:
                        await ctl(ps, AdvanceRequest, {"t": t, "cls": S.CALL, "n_calls": n})
                        await ps.list_tools()
                        o, name = cat.tool_identity(x)
                        tg.start_soon(call_task, ps, idx, o + "__" + name, cat.args(x))
                        n += 1
                    await ctl(ps, AdvanceRequest, {"t": 10 ** 12, "cls": 99, "n_calls": n})
                    lgB = await ctl(ps, LogRequest, {})
    wall["B_closed"] = time.perf_counter() - t0
    errf.close()
    obsB = read_obs(obsB_file)
    cB, trB, ldB, gexcB, reschedB = obs_counts(obsB)
    return {"pre": pre, "down": down, "post": post, "fwd": fwd, "exc_text": exc_text, "lgA": lgA, "lgB": lgB,
            "cA": cA, "cB": cB, "trA": trA, "trB": trB, "ldB": ldB, "gexc": gexcA + gexcB, "reschedB": reschedB,
            "qA": qA, "qB": sum(1 for r_ in lgB["rows"] if r_["ev"] == "query"), "wall": wall,
            "obs_rows": len(obsA) + len(obsB)}


def run_one(cfg, cell_id, method, seed, work, py, env):
    import anyio
    import run_e034 as E
    from freshgate import evlog
    from freshgate.catalog import Catalog, synthetic_profile
    from freshgate.evlog import EventLog
    from freshgate.harness import labels_from_script
    from freshgate.sched import Clock
    from freshgate.script import Script

    W = cfg["workload"]; consts = cfg["consts"]; cell = cfg["cells"][cell_id]
    L, d, T, warm, u = cell["L"], cell["d"], consts["T"], consts["warm"], cfg["u"]
    sc = Script(seed, W, cell["g"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    tgt = E.pick_target(sc, L, d, T)
    bound = max(0, L + d - 0 - 2)
    row = {"cell": cell_id, "method": method, "seed": seed, "u": u, "n1_bound": bound}
    if tgt is None:
        row.update({"status": "ineligible", "eligible": 0})
        return row, [], [], b"", {}
    k_r = tgt["k_r"]
    t_f = k_r * L + 1                                     # E034 F3a rule (run_e034.py 263-264)
    t_s = t_f + u
    row.update({"eligible": 1, "k_r": k_r, "t_f": t_f, "t_s": t_s})
    os.makedirs(work, exist_ok=True)
    guards = cfg["guards"]
    subs = {}

    async def main_async():
        for h in range(sc.n_hosts):
            subs[h] = await host_subrun(env, py, cfg, cell, seed, method, sc, cat, h, t_f, t_s, work, guards)
    anyio.run(main_async)

    # ---------------- merge (README E41-P06)
    host_rows_all = []
    reg_rows = None
    reg_equal = True
    hrows = []
    errs = []
    tot = {k: 0 for k in ("allow_stale", "dec_apply", "ckpt_write", "ckpt_bytes", "ckpt_load", "ckpt_missing",
                          "ckpt_reject", "abandon", "retry", "late_ignored", "range_error", "latest_error")}
    agg = {k: 0 for k in ("calls_warm", "fail_num", "downtime_calls", "inflight_at_kill", "conn_exc",
                          "conn_exc_expected", "unexpected_exc", "decided_A", "decided_B", "gate_exc",
                          "I412_checked", "I412_viol", "stuck_hosts", "hosts_established")}
    for h in range(sc.n_hosts):
        s = subs[h]
        for lg in (s["lgA"], s["lgB"]):
            if reg_rows is None:
                reg_rows = lg["registry_rows"]
            elif reg_rows != lg["registry_rows"]:
                reg_equal = False
        rowsA = s["lgA"]["rows"]; rowsB = s["lgB"]["rows"]
        finA = {r["idx"] for r in rowsA if r["ev"] == "verdict" and r["verdict"] != "DEFER"}
        callA = {r["idx"] for r in rowsA if r["ev"] == "call"}
        inflight = sorted(callA - finA)
        finB = {r["idx"] for r in rowsB if r["ev"] == "verdict" and r["verdict"] != "DEFER"}
        callB = {r["idx"] for r in rowsB if r["ev"] == "call"}
        if callB - finB:
            raise RuntimeError("host %d: undecided calls in proxy B: %s" % (h, sorted(callB - finB)[:5]))
        drop = set(inflight)
        for r in rowsA:
            if r["ev"] in ("call", "verdict") and r.get("idx") in drop:
                continue
            host_rows_all.append(r)
        host_rows_all.extend(rowsB)
        down_idx = [i for i, _t, _x in s["down"]]
        exc_idx = {i for i, v in s["fwd"].items() if v[0] == "exc"}
        expected = set(down_idx) | set(inflight)
        unexpected = exc_idx - expected
        callt = {i: t for i, (t, _x) in enumerate(sc.calls[h])}
        warm_calls = {i for i, t in callt.items() if t >= warm}
        failset = (set(down_idx) | exc_idx) & warm_calls
        cA, cB = s["cA"], s["cB"]
        # k_H trace: proxy A applications, then (t_s, k after load / cold) and proxy B applications
        trace = list(s["trA"]) + list(s["trB"])
        k_last_A = s["trA"][-1][1] if s["trA"] else -1
        ld = s["ldB"]
        if method == "RC300w":
            if ld is None:
                load_status = "no_load_row"
            elif ld["loaded"]:
                load_status = "loaded"
            elif cB["ckpt_missing"]:
                load_status = "missing"
            elif cB["ckpt_reject"]:
                load_status = "rejected"
            else:
                load_status = "not_loaded"
            i412_checked = int(bool(s["trA"]))
            i412_ok = int(load_status == "loaded" and ld["k"] == k_last_A) if i412_checked else ""
        else:
            load_status = "cold"
            i412_checked = 0
            i412_ok = ""
        k_loaded = ld["k"] if ld is not None else ""
        iv_s = E.stale_intervals(trace, d, L, t_s, T)
        stale0 = int(bool(iv_s) and iv_s[0][0] == t_s)
        if stale0:
            rec_end = iv_s[0][1]
            R = rec_end - t_s
            cens = int(rec_end == T)
        else:
            rec_end, R, cens = t_s, 0, 0
        iv_f = E.stale_intervals(trace, d, L, t_f, T)
        fr = E.first_after(iv_f, t_f)
        stuck = int(fr is not None and fr[1] == T)
        hr = {"cell": cell_id, "method": method, "seed": seed, "host": h, "t_f": t_f, "t_s": t_s, "established": 1,
              "queries_A": s["qA"], "k_last_A": k_last_A, "applied_A": len(s["trA"]), "load_status": load_status,
              "k_loaded": k_loaded, "I412_checked": i412_checked, "I412_ok": i412_ok, "stale_at_start": stale0,
              "rec_end": rec_end, "R_proc": R, "censored": cens, "stuck": stuck,
              "stale_ticks": sum(b - a for a, b in iv_f),
              "calls_warm": len(warm_calls), "fail_num": len(failset),
              "fail_visible": ("%.6f" % (len(failset) / len(warm_calls))) if warm_calls else "",
              "downtime_calls": len(down_idx), "downtime_warm": len(set(down_idx) & warm_calls),
              "inflight_at_kill": len(inflight), "inflight_warm": len(set(inflight) & warm_calls),
              "conn_exc": len(exc_idx), "unexpected_exc": len(unexpected), "gate_exc": s["gexc"],
              "start_dropped_rescheduled": s["reschedB"]}
        for k in ("allow_stale", "dec_apply", "ckpt_write", "ckpt_load", "ckpt_missing", "ckpt_reject", "abandon",
                  "retry", "late_ignored", "range_error", "latest_error"):
            hr[k] = cA[k] + cB[k]
        for k in tot:
            tot[k] += cA[k] + cB[k]
        hrows.append(hr)
        agg["calls_warm"] += len(warm_calls); agg["fail_num"] += len(failset)
        agg["downtime_calls"] += len(down_idx); agg["inflight_at_kill"] += len(inflight)
        agg["conn_exc"] += len(exc_idx); agg["conn_exc_expected"] += len(expected)
        agg["unexpected_exc"] += len(unexpected)
        agg["decided_A"] += len(finA); agg["decided_B"] += len(finB); agg["gate_exc"] += s["gexc"]
        agg["I412_checked"] += i412_checked
        agg["I412_viol"] += int(i412_checked == 1 and i412_ok != 1)
        agg["stuck_hosts"] += stuck; agg["hosts_established"] += 1
        for i in sorted(exc_idx):
            errs.append({"cell": cell_id, "method": method, "seed": seed, "host": h, "idx": i,
                         "kind": "downtime" if i in down_idx else ("inflight" if i in inflight else "other"),
                         "exception": s["exc_text"].get(i, "")})
    # labels for call rows (as freshgate.harness.run_proxy)
    for r in host_rows_all:
        if r["ev"] == "call":
            t, x = sc.calls[r["host"]][r["idx"]]
            v = sc.version_at(x, t)
            normal, upd, sib = labels_from_script(sc, x, v, t)
            r.update({"x": x, "v": v, "normal": normal, "upd": upd, "sib": sib})
    log = EventLog(Clock())
    log.rows = list(reg_rows) + host_rows_all
    met, _first, final, _calls = evlog.metrics(log.rows, warm, consts["Delta"], W["n_revocations"])
    log_bytes = log.dumps().encode("utf-8")
    row.update({"status": "ok", "hosts_established": agg["hosts_established"], "N1_run": met["N1_run"],
                "n1_events": met["n1_events"], "allow_stale": tot["allow_stale"], "dec_apply": tot["dec_apply"],
                "stuck_hosts": agg["stuck_hosts"], "calls_all": sum(len(sc.calls[h]) for h in range(sc.n_hosts)),
                "calls_warm": agg["calls_warm"], "fail_num": agg["fail_num"], "fail_den": agg["calls_warm"],
                "fail_visible": ("%.6f" % (agg["fail_num"] / agg["calls_warm"])) if agg["calls_warm"] else "",
                "downtime_calls": agg["downtime_calls"], "inflight_at_kill": agg["inflight_at_kill"],
                "conn_exc": agg["conn_exc"], "conn_exc_expected": agg["conn_exc_expected"],
                "unexpected_exc": agg["unexpected_exc"], "decided_A": agg["decided_A"], "decided_B": agg["decided_B"],
                "held": met["held"],
                "timeout_rejects": sum(1 for f in final.values() if f["verdict"] == "REJECT" and f["reason"] == "timeout"),
                "I412_checked": agg["I412_checked"], "I412_viol": agg["I412_viol"], "gate_exc": agg["gate_exc"],
                "registry_rows_equal": int(reg_equal), "log_rows": log_bytes.count(b"\n"),
                "log_sha256": hashlib.sha256(log_bytes).hexdigest()})
    for k in ("ckpt_write", "ckpt_bytes", "ckpt_load", "ckpt_missing", "ckpt_reject", "abandon", "retry",
              "late_ignored", "range_error", "latest_error"):
        row[k] = tot[k]
    wall = {h: subs[h]["wall"] for h in subs}
    return row, hrows, errs, log_bytes, wall


def job(args):
    cfg, tag, cell_id, method, seed, pdir_root, py = args
    random.seed(cfg["global_random_seed"])
    pdir = os.path.join(pdir_root, tag)
    if os.path.exists(pdir):
        shutil.rmtree(pdir)
    os.makedirs(pdir)
    env = dict(os.environ)
    env["PYTHONPATH"] = CODE; env["PYTHONUTF8"] = "1"; env["PYTHONDONTWRITEBYTECODE"] = "1"
    rows, retry, hrows, errs, timing = [], [], [], [], []
    for attempt in (1, 2):
        work = os.path.join(pdir, "work_a%d" % attempt)
        t0 = time.perf_counter()
        try:
            row, hr, er, lb, wall = run_one(cfg, cell_id, method, seed, work, py, env)
            row["attempt"] = attempt
            if attempt == 1:
                rows.append(row); hrows.extend(hr); errs.extend(er)
                if lb:
                    with open(os.path.join(pdir, "log.jsonl.gz"), "wb") as fh:
                        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
                            gz.write(lb)
            else:
                retry.append(row)
            timing.append({"tag": tag, "attempt": attempt, "wall_s": "%.1f" % (time.perf_counter() - t0),
                           "hosts": json.dumps({str(k): {kk: round(vv, 2) for kk, vv in v.items()}
                                                for k, v in sorted(wall.items())}, sort_keys=True)})
            break
        except BaseException as exc:                     # noqa: B036 (ExceptionGroup / TimeoutError included)
            if isinstance(exc, KeyboardInterrupt):
                raise
            err = traceback.format_exc()
            r = {"cell": cell_id, "method": method, "seed": seed, "status": "first_fail" if attempt == 1 else "retry_fail",
                 "attempt": attempt, "error": err.strip().splitlines()[-1][:300]}
            (rows if attempt == 1 else retry).append(r)
            write_text(os.path.join(pdir, "error_a%d.txt" % attempt), err)
            timing.append({"tag": tag, "attempt": attempt, "wall_s": "%.1f" % (time.perf_counter() - t0), "hosts": ""})
    write_text(os.path.join(pdir, "results.csv"), csv_text(RES_COLS, rows))
    write_text(os.path.join(pdir, "hosts.csv"), csv_text(HOST_COLS, hrows))
    if retry:
        write_text(os.path.join(pdir, "results_retry.csv"), csv_text(RES_COLS, retry))
    write_text(os.path.join(pdir, "conn_errors.csv"),
               csv_text(["cell", "method", "seed", "host", "idx", "kind", "exception"], errs))
    write_text(os.path.join(pdir, "timing.csv"), csv_text(["tag", "attempt", "wall_s", "hosts"], timing))
    for a_ in (1, 2):
        wdir = os.path.join(pdir, "work_a%d" % a_)
        if os.path.isdir(wdir):
            # keep the stderr and obs files (small); remove checkpoint / pid files
            for fn in os.listdir(wdir):
                if fn.startswith("ckpt_") or fn.startswith("pid_"):
                    os.remove(os.path.join(wdir, fn))
    return tag, rows, retry, hrows, timing


# ====================================================================== aggregate
def pct(vals, p):
    import math
    if not vals:
        return ""
    s = sorted(vals)
    return s[max(0, math.ceil(p / 100.0 * len(s)) - 1)]


def aggregate(cfg, out, results, retries, hosts, log):
    cells = cfg["cells_P"]; methods = cfg["methods"]; seeds = cfg["seeds"]
    keyf = lambda r: (methods.index(r["method"]), cells.index(r["cell"]), int(r["seed"]), int(r.get("host", 0)))  # noqa: E731
    results.sort(key=keyf); hosts.sort(key=keyf)
    write_text(os.path.join(out, "results.csv"), csv_text(RES_COLS, results))
    write_text(os.path.join(out, "hosts.csv"), csv_text(HOST_COLS, hosts))
    if retries:
        retries.sort(key=keyf)
        write_text(os.path.join(out, "results_retry.csv"), csv_text(RES_COLS, retries))
    summ = []
    for method in methods:
        for cell_id in cells:
            rs = [r for r in results if r["method"] == method and r["cell"] == cell_id]
            ok = [r for r in rs if r.get("status") == "ok"]
            hs = [h for h in hosts if h["method"] == method and h["cell"] == cell_id]
            he = [h for h in hs if i0(h["established"]) == 1]
            rp = [i0(h["R_proc"]) for h in he]
            fv = [float(h["fail_visible"]) for h in he if h["fail_visible"] != ""]
            bound = max(0, cfg["cells"][cell_id]["L"] + cfg["cells"][cell_id]["d"] - 2)
            fn = sum(i0(r["fail_num"]) for r in ok); fd = sum(i0(r["fail_den"]) for r in ok)
            s = {"method": method, "cell": cell_id, "planned": len(seeds), "first_ok": len(ok),
                 "first_fail": sum(1 for r in rs if r.get("status") == "first_fail"),
                 "ineligible": sum(1 for r in rs if r.get("status") == "ineligible"),
                 "hosts_established": len(he), "n1_bound": bound,
                 "N1_max": max([i0(r["N1_run"]) for r in ok] or [""]),
                 "allow_stale": sum(i0(r["allow_stale"]) for r in ok), "dec_apply": sum(i0(r["dec_apply"]) for r in ok),
                 "safety_ok": int(all(i0(r["N1_run"]) <= bound and i0(r["allow_stale"]) == 0 and i0(r["dec_apply"]) == 0
                                      for r in ok)),
                 "stuck": sum(i0(h["stuck"]) for h in he),
                 "fail_num": fn, "fail_den": fd, "fail_visible": ("%.6f" % (fn / fd)) if fd else "",
                 "fail_visible_host_p50": pct(fv, 50), "fail_visible_host_p95": pct(fv, 95),
                 "fail_visible_host_max": max(fv) if fv else "",
                 "R_proc_p50": pct(rp, 50), "R_proc_p95": pct(rp, 95), "R_proc_max": max(rp) if rp else "",
                 "R_proc_censored": sum(i0(h["censored"]) for h in he),
                 "stale_at_start": sum(i0(h["stale_at_start"]) for h in he),
                 "downtime_calls": sum(i0(r["downtime_calls"]) for r in ok),
                 "inflight_at_kill": sum(i0(r["inflight_at_kill"]) for r in ok),
                 "conn_exc": sum(i0(r["conn_exc"]) for r in ok),
                 "conn_exc_expected": sum(i0(r["conn_exc_expected"]) for r in ok),
                 "unexpected_exc": sum(i0(r["unexpected_exc"]) for r in ok),
                 "held": sum(i0(r["held"]) for r in ok), "timeout": sum(i0(r["timeout_rejects"]) for r in ok),
                 "I412_checked": sum(i0(r["I412_checked"]) for r in ok), "I412_viol": sum(i0(r["I412_viol"]) for r in ok),
                 "registry_rows_unequal_runs": sum(1 for r in ok if i0(r["registry_rows_equal"]) != 1)}
            for k in ("ckpt_write", "ckpt_bytes", "ckpt_load", "ckpt_missing", "ckpt_reject", "abandon", "retry",
                      "late_ignored", "range_error", "latest_error", "gate_exc"):
                s[k] = sum(i0(r[k]) for r in ok)
            summ.append(s)
    write_text(os.path.join(out, "summary.csv"), csv_text(list(summ[0].keys()), summ))
    # checks (invalidity, 0절 / 5절)
    ok_all = [r for r in results if r.get("status") == "ok"]
    checks = []
    w_ok = [r for r in ok_all if r["method"] == "RC300w"]
    ic = sum(i0(r["I412_checked"]) for r in w_ok); iv = sum(i0(r["I412_viol"]) for r in w_ok)
    checks.append({"check": "I-41-2 RC300w: checkpoint number read by the new proxy process = last number applied "
                            "before the kill (hosts with >= 1 application before the kill)",
                   "n": ic, "pass": ic - iv, "ok": int(iv == 0 and ic > 0)})
    ce = sum(i0(r["conn_exc"]) for r in ok_all); cx = sum(i0(r["conn_exc_expected"]) for r in ok_all)
    un = sum(i0(r["unexpected_exc"]) for r in ok_all)
    checks.append({"check": "harness E41-P07: every call in flight at the kill or sent while down ended with a "
                            "connection exception; no other call did",
                   "n": cx, "pass": ce - un, "ok": int(ce - un == cx and un == 0)})
    rq = sum(1 for r in ok_all if i0(r["registry_rows_equal"]) == 1)
    checks.append({"check": "harness: registry rows equal between proxy A and proxy B of every host (as run_proxy)",
                   "n": len(ok_all), "pass": rq, "ok": int(rq == len(ok_all))})
    write_text(os.path.join(out, "checks.csv"), csv_text(["check", "n", "pass", "ok"], checks))
    for c in checks:
        log("check %-120s n %5d pass %5d ok %d" % (c["check"], c["n"], c["pass"], c["ok"]))
    valid = all(c["ok"] for c in checks)
    verd = [{"line": "invalid (0절 / 5절 I-41-2)", "result": "valid" if valid else "INVALID",
             "basis": "checks.csv ok column: %s" % ",".join(str(c["ok"]) for c in checks)}]
    for method in methods:
        rows_m = [s for s in summ if s["method"] == method]
        tag = "registered (adopted RC300w)" if method == "RC300w" else "comparison (no checkpoint), observation"
        sok = all(s["safety_ok"] for s in rows_m)
        stuck = sum(s["stuck"] for s in rows_m)
        ff = sum(s["first_fail"] for s in rows_m)
        verd.append({"line": "H29 part P %s [%s]" % (method, tag),
                     "result": ("위반 0" if sok else "위반 있음") if valid else "무효",
                     "basis": "summary.csv safety_ok (N1_run <= n1_bound, allow_stale = 0, dec_apply = 0) over first-attempt "
                              "completed runs; rows with safety_ok = 0: %s; first-attempt failures %d" % (
                                  ";".join("%s=%s" % (s["cell"], s["N1_max"]) for s in rows_m if not s["safety_ok"]) or "none", ff)})
        verd.append({"line": "H30 part P %s [%s]" % (method, tag),
                     "result": ("stuck 0" if stuck == 0 else "stuck %d" % stuck) if valid else "무효",
                     "basis": "summary.csv stuck over established hosts: %s" % ";".join(
                         "%s=%d/%d" % (s["cell"], s["stuck"], s["hosts_established"]) for s in rows_m)})
    write_text(os.path.join(out, "verdicts.csv"), csv_text(["line", "result", "basis"], verd))
    planned = len(seeds) * len(cells) * len(methods)
    st = {"part": "P", "harness_valid": valid, "planned_runs": planned,
          "first_ok": sum(s["first_ok"] for s in summ), "first_fail": sum(s["first_fail"] for s in summ),
          "ineligible": sum(s["ineligible"] for s in summ), "retry_rows": len(retries),
          "retry_ok": sum(1 for r in retries if r.get("status") == "ok"),
          "retry_fail": sum(1 for r in retries if r.get("status") == "retry_fail"),
          "missing": sum(1 for r in results if r.get("status") == "first_fail") -
          sum(1 for r in retries if r.get("status") == "ok"),
          "excluded": 0, "not_run": planned - len(results)}
    write_text(os.path.join(out, "status.json"), json.dumps(st, ensure_ascii=False, indent=1))
    for v in verd:
        log("verdict %-60s %-10s %s" % (v["line"], v["result"], v["basis"]))
    log("summary: %s" % json.dumps(st, ensure_ascii=False))


def check_inputs(cfg, log):
    bad = []
    for fn, h in cfg["code_sha256"].items():
        if sha_file(os.path.join(CODE, "freshgate", fn)) != h:
            bad.append(fn)
    for rel, h in (("code/e021h.py", cfg["e021h_sha256"]), ("code/e034h.py", cfg["e034h_sha256"]),
                   ("run_e034.py", cfg["run_e034_sha256"])):
        if sha_file(os.path.join(RUNDIR, rel)) != h:
            bad.append(rel)
    log("code/freshgate files checked: %d (proxy.py %s), e021h.py · e034h.py · run_e034.py checked; mismatched: %s" % (
        len(cfg["code_sha256"]), cfg["code_sha256"]["proxy.py"][:12], bad or "none"))
    log("e041proc.py sha256 %s" % sha_file(os.path.abspath(__file__)))
    return bad


def run_main(a):
    from multiprocessing import Pool
    cfg_path = os.path.abspath(a.config)
    cfg = load_config(cfg_path)
    out = os.path.abspath(a.out) if a.out else os.path.dirname(cfg_path)
    os.makedirs(out, exist_ok=True)
    if os.path.exists(os.path.join(out, "results.csv")):
        raise SystemExit("results.csv exists in %s; not overwritten" % out)
    log = Logger(os.path.join(out, "log.txt"))
    log("P7-E041 part P start %s (wall-clock for the record only)" % datetime.now().astimezone().isoformat())
    log("config %s sha256 %s" % (cfg_path, sha_file(cfg_path)))
    bad = check_inputs(cfg, log)
    if bad:
        raise SystemExit("input sha256 mismatch: %s" % bad)
    seeds = cfg["seeds"] if a.seeds is None else [int(x) for x in a.seeds.split(",")]
    cfg = dict(cfg); cfg["seeds"] = seeds
    n_par = a.jobs or cfg["parallelism"]
    py = sys.executable
    log("python %s · parallel %d · seeds %s · cells %s · methods %s · u %d" % (
        py, n_par, "%d-%d" % (seeds[0], seeds[-1]), cfg["cells_P"], cfg["methods"], cfg["u"]))
    parts = os.path.join(out, "parts")
    jobs = []
    for seed in seeds:
        for cell_id in cfg["cells_P"]:
            for method in cfg["methods"]:
                tag = "%s__%s__s%03d" % (method, cell_id, seed)
                jobs.append((cfg, tag, cell_id, method, seed, parts, py))
    log("jobs %d" % len(jobs))
    results, retries, hosts, timing = [], [], [], []
    t0 = time.perf_counter()
    with Pool(n_par) as pool:
        for tag, rows, retry, hrows, tm in pool.imap_unordered(job, jobs):
            results.extend(rows); retries.extend(retry); hosts.extend(hrows); timing.extend(tm)
            r = rows[0] if rows else {}
            log("done %-26s status %-10s attempt %s fail_visible %s stuck %s I412_viol %s wall %s s (elapsed %.0f s)" % (
                tag, r.get("status"), r.get("attempt"), r.get("fail_visible", ""), r.get("stuck_hosts", ""),
                r.get("I412_viol", ""), tm[-1]["wall_s"] if tm else "", time.perf_counter() - t0))
            for rr in retry:
                log("RETRY row %s status %s error %s" % (tag, rr.get("status"), rr.get("error", "")))
    timing.sort(key=lambda r: (r["tag"], r["attempt"]))
    write_text(os.path.join(out, "timing.csv"), csv_text(["tag", "attempt", "wall_s", "hosts"], timing))
    aggregate(cfg, out, results, retries, hosts, log)
    log("P7-E041 part P end %s" % datetime.now().astimezone().isoformat())


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="role", required=True)
    p = sub.add_parser("proxy")
    p.add_argument("--gate", required=True, choices=["RC300w", "RC300"])
    p.add_argument("--omega", type=int, required=True)
    p.add_argument("--ckpt", default="")
    p.add_argument("--start-tick", type=int, default=0)
    p.add_argument("--skip-draws", type=int, default=0)
    p.add_argument("--pid-file", required=True)
    p.add_argument("--obs-file", required=True)
    p.add_argument("--n-hosts", type=int, default=10)
    r = sub.add_parser("run")
    r.add_argument("--config", required=True)
    r.add_argument("--out", default=None)
    r.add_argument("--seeds", default=None)
    r.add_argument("--jobs", type=int, default=None)
    a = ap.parse_args()
    if a.role == "proxy":
        proxy_role(a)
    else:
        run_main(a)


if __name__ == "__main__":
    main()
