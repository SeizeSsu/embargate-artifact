#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E024: concurrent stale calls while a refresh is pending (B06 8절, T6). Logical clock only.

Registration: 연구/P7_MCP도구신선도/01_B06_사전등록.md v1.3 (commit 8f421564) 0절 (common rules) and 8절 (all of it;
v1.3 adds allowed change 5 = (a') gate ACacheGate in code/freshgate/acache.py and premise check F-A24, D-P7M-10 = A);
plan row: 02_설계.md 8절 P7-E024. Harness: P7-E015 implementation, direct mode (code/freshgate = byte copy of
P7-E015/code/freshgate except link.py: delay schedule option, form-B response drop, observer records; diff
link_py_vs_E015.diff). New scenario generator (Scenario below). Observation records are read from the link
(link.obs) and from a wrapper around gate.submit; no decision code is changed.

Usage (P7-E008 venv python, PYTHONUTF8=1):
  python -B run.py --config config.yaml --p0-only        P0 code check only -> p0_check.txt (no run)
  python -B run.py --config config.yaml                  P0 check -> regression (30) -> F-A24 (60 + 60) -> main runs
  python -B run.py --config config.yaml --out <dir> --methods P_fix,e,a --seeds 1    smoke (scratchpad only)
The main run stops before any run if the P0 check fails (B06 0절 "P0": a registered method without an
implementation gate needs a registration change through the supervisor).
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "code")
sys.path.insert(0, CODE)

from freshgate import evlog  # noqa: E402
from freshgate import harness  # noqa: E402
from freshgate import sched as S  # noqa: E402
from freshgate.acache import ACacheGate  # noqa: E402            P7-E024 v1.3 (allowed change 5)
from freshgate.evlog import EventLog  # noqa: E402
from freshgate.link import HostLink  # noqa: E402
from freshgate.registry import Registry  # noqa: E402
from freshgate.catalog import Catalog, synthetic_profile  # noqa: E402
from freshgate.core import CallCtx  # noqa: E402
from freshgate.e015 import E015_METHODS  # noqa: E402
from freshgate.script import Script  # noqa: E402

KINDS = {1: "req_cert_periodic", 2: "req_cert_hold", 3: "req_range", 4: "req_crl_periodic", 5: "req_crl_hold",
         6: "req_status", 0: "req_other"}
V_COMPS = ["v_cert", "v_crl", "v_status"]
RES_COLS = (["method", "form", "delta_p", "layout", "N", "seed", "status", "attempts", "scenario_sha256",
             "win_lo", "win_hi"] + [KINDS[k] for k in (1, 2, 3, 4, 5, 6, 0)] +
            ["req_total", "query_events_in_window", "req_eq_query", "responses_dropped",
             "verify_total"] + V_COMPS +
            ["held_max", "merged", "first_defer", "allow", "reject_rev", "reject_timeout", "reject_other",
             "undecided_end", "wait_p50", "wait_p95", "wait_p99", "wait_max", "N1", "log_rows", "log_sha256", "error"])
REG_COLS = ["cell", "method", "seed", "e015_log_sha256", "log_sha256", "log_equal", "e015_log_rows", "log_rows",
            "metric_cols_compared", "metric_cols_equal", "row_equal"]
REG_METRICS = ["calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "upd_normal", "upd_err",
               "sib_normal", "sib_err", "revoked_calls", "revoked_allowed", "N1_run", "n1_events", "q_total", "v_total"] + \
    evlog.Q_COMPONENTS + evlog.V_COMPONENTS + ["catchup_queries", "catchup_certs", "held", "wrongful_rev_blocks"]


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


class Logger:
    def __init__(self, path):
        self.fh = open(path, "a", encoding="utf-8", newline="\n")

    def __call__(self, msg):
        line = "[%s] %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)   # wall time: record only
        print(line, flush=True)
        self.fh.write(line + "\n")
        self.fh.flush()


def qrank(vals, q):
    """B06 0절: nearest rank, index max(0, ceil(q n) - 1) of the sorted values; None if no value."""
    if not vals:
        return None
    s = sorted(vals)
    import math
    return s[max(0, math.ceil(q * len(s)) - 1)]


# ---------------------------------------------------------------- new scenario generator (B06 8절)
class Scenario:
    """B06 8절: host 0 only, 20 tools (5 servers x 4), no revocation, no update, no background call.
    same tick : N calls at t_s, call id i = 0..N-1, tool i mod 20 (same tick, same class: FIFO by id).
    dispersed : Random(seed) draws N times in [t_s, t_s + span) first, then N tools in range(20); call id = draw order.
    Same interface as freshgate.script.Script for the parts the harness, registry and catalogue read."""

    def __init__(self, T, layout, N, seed, t_s, span, n_servers=5, tools_per_server=4):
        self.seed = seed
        self.g = None
        self.T = T
        self.n_servers = n_servers
        self.tps = tools_per_server
        self.n_tools = n_servers * tools_per_server
        self.n_hosts = 1
        self.versions = [{"tool": x, "kind": "initial", "pub": 0, "rev": None} for x in range(self.n_tools)]
        self.timeline = [[(0, x)] for x in range(self.n_tools)]
        self.revocations = []
        if layout == "same":
            calls = [(t_s, i % self.n_tools) for i in range(N)]
        elif layout == "dispersed":
            rng = random.Random(seed)
            ts = [rng.randrange(t_s, t_s + span) for _ in range(N)]
            xs = [rng.randrange(self.n_tools) for _ in range(N)]
            calls = list(zip(ts, xs))
        else:
            raise ValueError(layout)
        self.calls = [calls]

    def version_at(self, x, t):
        return x                      # initial version only (no update)

    def server_of(self, x):
        return x // self.tps

    def sha256(self):
        """B06 0절 W8 serialisation: json.dumps(sort_keys, (',', ':')) UTF-8, tuples as arrays."""
        wl = {"calls": self.calls, "versions": self.versions, "revocations": self.revocations, "T": self.T}
        return hashlib.sha256(json.dumps(wl, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- P0 code check (B06 0절)
def p0_check(cfg):
    lines = []
    ok = True
    impl = set(harness.METHODS) | set(E015_METHODS) | {"a_cache"}          # P7-E024 v1.3: a_cache = acache.ACacheGate
    lines.append("implementation gates in code/freshgate (harness.METHODS + e015.E015_METHODS + acache.ACacheGate "
                 "for a_cache, B06 v1.3 allowed change 5): %s" % sorted(impl))
    for m in cfg["methods"]:
        name = m["impl"]
        if name in impl:
            lines.append("method %s (%s): gate present" % (m["label"], name))
        else:
            ok = False
            lines.append("method %s (%s): NO implementation gate -> P0 FAIL (registration change needed; "
                         "allowed changes of 8절 do not include a new gate)" % (m["label"], name))
    # zero-revocation scenario through registry + metrics (8절 '철회 0건 대본 처리')
    sc = Scenario(cfg["consts"]["T"], "same", 1, 0, cfg["scenario"]["t_s"], cfg["scenario"]["span"])
    run = harness.Run("P_fix", cfg["cell"], cfg["consts"], 0, sc, Catalog([synthetic_profile(j) for j in range(5)], sc))
    run.schedule_calls(lambda h, idx: None)
    run.sched.run()
    m, _f, _fi, _c = evlog.metrics(run.log.rows, cfg["consts"]["warm"], cfg["consts"]["Delta"], 0)
    lines.append("zero-revocation script: Registry.schedule / run ok (certs signed %d); evlog.metrics(n_revocations=0) "
                 "returns N1_run=%r n1_events=%r -> this run does not use evlog.metrics for N1; N1 is written as "
                 "'undefined' (0 revocations)" % (len(run.registry.certs), m["N1_run"], m["n1_events"]))
    return ok, lines


# ---------------------------------------------------------------- one run
def run_one(cfg, method, form, dp, layout, N, seed):
    sc_cfg = cfg["scenario"]; consts = cfg["consts"]; cell = cfg["cell"]
    t_s = sc_cfg["t_s"]
    sc = Scenario(consts["T"], layout, N, seed, t_s, sc_cfg["span"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    run = make_run(method, cell, consts, seed, sc, cat)             # registry, link, gate (start() scheduled sends only)
    link = run.links[0]; gate = run.gates[0]
    link.delay_schedule = (sc_cfg["window_lo"], sc_cfg["window_hi"], dp)
    if form == "B":
        link.drop_tick = sc_cfg["formB_drop_send_tick"]
    obs = {"held_max": 0, "merged": 0}

    def on_call(h, idx):                                            # = harness.run_direct on_call + observer lines
        t, x = sc.calls[h][idx]
        v = sc.version_at(x, t)
        dv = cat.defs[v]
        run.log_call(h, idx, x, v, dv)
        call = CallCtx(h, idx, t, dv["origin"], dv["name"], dv["h"], run.registry.presented_passport(v))
        sent0, out0 = link.sent, link.outstanding                   # observer
        gate.submit(call)
        if (h, idx) in gate.held and link.sent == sent0 and out0 > 0:
            obs["merged"] += 1                                      # held, own request() sent 0, a request in flight
        obs["held_max"] = max(obs["held_max"], len(gate.held))

    run.schedule_calls(on_call)
    run.sched.run()
    rows = run.log.rows
    lo = t_s
    hi = t_s + consts["Delta"] + dp + consts["rho"]
    r = {"method": method, "form": form, "delta_p": dp, "layout": layout, "N": N, "seed": seed,
         "scenario_sha256": sc.sha256(), "win_lo": lo, "win_hi": hi}
    for k in KINDS.values():
        r[k] = 0
    for (ts, kind, _ta, _b) in link.obs:
        if lo <= ts <= hi:
            r[KINDS[kind]] += 1
    r["req_total"] = sum(r[k] for k in KINDS.values())
    r["query_events_in_window"] = sum(1 for e in rows if e["ev"] == "query" and lo <= e["t"] <= hi)
    r["req_eq_query"] = int(r["req_total"] == r["query_events_in_window"])
    r["responses_dropped"] = link.dropped
    for c in V_COMPS:
        r[c] = 0
    for e in rows:
        if e["ev"] == "verify" and lo <= e["t"] <= hi:
            r[e["comp"]] = r.get(e["comp"], 0) + 1
    r["verify_total"] = sum(1 for e in rows if e["ev"] == "verify" and lo <= e["t"] <= hi)
    first, final = {}, {}
    calls = {}
    for e in rows:
        if e["ev"] == "call":
            calls[(e["host"], e["idx"])] = e
        elif e["ev"] == "verdict":
            key = (e["host"], e["idx"])
            first.setdefault(key, e)
            if e["verdict"] != "DEFER":
                if key in final:
                    raise RuntimeError("two final verdicts for %r" % (key,))
                final[key] = e
    r["held_max"] = obs["held_max"]
    r["merged"] = obs["merged"]
    r["first_defer"] = sum(1 for k in calls if first[k]["verdict"] == "DEFER")
    r["allow"] = sum(1 for f in final.values() if f["verdict"] == "ALLOW")
    r["reject_rev"] = sum(1 for f in final.values() if f["verdict"] == "REJECT" and f["reason"] == "rev")
    r["reject_timeout"] = sum(1 for f in final.values() if f["verdict"] == "REJECT" and f["reason"] == "timeout")
    r["reject_other"] = sum(1 for f in final.values() if f["verdict"] == "REJECT" and f["reason"] not in ("rev", "timeout"))
    r["undecided_end"] = sum(1 for k in calls if k not in final)
    waits = [final[k]["t"] - calls[k]["call_t"] for k in calls if k in final]
    for q, c in ((0.50, "wait_p50"), (0.95, "wait_p95"), (0.99, "wait_p99"), (1.0, "wait_max")):
        v = qrank(waits, q)
        r[c] = "undefined" if v is None else v
    r["N1"] = "undefined (0 revocations)"
    lb = run.log.dumps().encode("utf-8")
    r["log_rows"] = lb.count(b"\n")
    r["log_sha256"] = hashlib.sha256(lb).hexdigest()
    return r, waits


# ---------------------------------------------------------------- (a') selection (B06 v1.3 allowed change 5)
def make_run(method, cell, consts, seed, script, catalog):
    """harness.Run for every method except a_cache; for a_cache the same set-up with the (a) registry features
    (status path) and gate acache.ACacheGate (registry.py FEATURES / harness.make_gate are not changed)."""
    if method != "a_cache":
        return harness.Run(method, cell, consts, seed, script, catalog)
    run = harness.Run.__new__(harness.Run)                          # P7-E024 v1.3: same fields as harness.Run.__init__
    run.method = method; run.cell = cell; run.consts = consts; run.seed = seed; run.script = script; run.cat = catalog
    run.sched = S.Scheduler()
    run.log = EventLog(run.sched.clock)
    run.registry = Registry("a", cell, script, catalog, seed, run.sched, run.log)    # (a') uses the (a) status path
    run.registry.schedule()
    run.links = [HostLink(h, seed, cell, run.sched, run.registry, run.log) for h in range(script.n_hosts)]
    run.gates = [ACacheGate(h, cell, consts, run.sched, run.links[h], run.log, run.registry.pk)
                 for h in range(script.n_hosts)]
    for g in run.gates:
        g.start()
    return run


def run_direct_any(method, cell, consts, seed, script, catalog):
    """= harness.run_direct with make_run (delay schedule off, form-B drop off)."""
    run = make_run(method, cell, consts, seed, script, catalog)

    def on_call(h, idx):
        t, x = script.calls[h][idx]
        v = script.version_at(x, t)
        dv = catalog.defs[v]
        run.log_call(h, idx, x, v, dv)
        call = CallCtx(h, idx, t, dv["origin"], dv["name"], dv["h"], run.registry.presented_passport(v))
        run.gates[h].submit(call)

    run.schedule_calls(on_call)
    run.sched.run()
    return run


# ---------------------------------------------------------------- F-A24 (B06 v1.3 8절, once, before the main run)
FA_COUNTS = ["q_status", "v_status", "held", "calls", "normal", "normal_err", "N1_run"]
FA_COLS = (["cell", "seed", "script_equal", "sim_row_equal_e003", "n_calls", "match_calls", "mismatch_calls",
            "first_mismatch"] + ["impl_" + c for c in FA_COUNTS] + ["sim_" + c for c in FA_COUNTS] +
           ["d_" + c for c in FA_COUNTS] + ["count_diff_abs", "pass"])


def load_sim(cfg):
    import importlib.util
    fa = cfg["fa24"]
    p = os.path.normpath(os.path.join(HERE, fa["sim"]))
    if sha_file(p) != fa["sim_sha256"]:
        raise RuntimeError("sim_e004b sha256 differs from config")
    spec = importlib.util.spec_from_file_location("sim_e004b_e024", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fa24(cfg, log):
    fa = cfg["fa24"]
    sim = load_sim(cfg)
    p3 = os.path.normpath(os.path.join(HERE, fa["e003_results"]))
    if sha_file(p3) != fa["e003_results_sha256"]:
        raise RuntimeError("E003 results.csv sha256 differs from config")
    with open(p3, encoding="utf-8", newline="") as fh:
        e3_lines = fh.read().splitlines()                         # E003 results.csv has CRLF line ends
    e3_cols = e3_lines[0].split(",")
    e3 = {}
    for ln in e3_lines[1:]:
        if ln:
            f = ln.split(",", 11)
            e3[(f[0], f[1], f[8], f[10])] = ln
    log("F-A24: sim_e004b sha256 %s, E003 results.csv sha256 %s (= config)" % (fa["sim_sha256"], fa["e003_results_sha256"]))
    W = fa["workload"]; consts = fa["consts"]
    rows = []
    vmap = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"), "reject": ("REJECT", "timeout")}
    for cid in fa["cells"]:
        cp = dict(fa["cell_params"][cid])
        for seed in fa["seeds"]:
            # simulator side (byte copy of P7-E011b sim_e004b, method a_cache)
            wl = sim.gen_workload(seed, W, cp["g"])
            scp = dict(cp)
            scp.update({"T": W["T"], "warm": consts["warm"], "Delta": consts["Delta"], "rho": consts["rho"]})
            s = sim.Sim("a_cache", scp, wl, seed)
            res = s.run()
            res["status"] = "ok"; res["attempts"] = 1
            head = ["grid", cid, cp["L"], cp["d"], cp["g"], cp["r"], cp["p_late"], cp["dist"], "a_cache", "-", seed, "ok", 1]
            vals = head + [res.get(c, "") for c in e3_cols[len(head):]]
            buf = io.StringIO()
            csv.writer(buf, lineterminator="\n").writerow(vals)
            sim_line = buf.getvalue().rstrip("\n")
            sim_eq = int(e3.get(("grid", cid, "a_cache", str(seed))) == sim_line)
            # implementation side (E015 direct harness, schedule off, sequential delays)
            sc = Script(seed, W, cp["g"])
            cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
            icell = {"L": cp["L"], "d": cp["d"], "g": cp["g"], "r": cp["r"], "p_late": cp["p_late"],
                     "dist": cp["dist"], "late_max_mult": cp["late_max_mult"]}
            run = run_direct_any("a_cache", icell, consts, seed, sc, cat)
            m, _first, final, _calls = evlog.metrics(run.log.rows, consts["warm"], consts["Delta"], W["n_revocations"])
            n = match = 0
            first_mis = ""
            for h in range(sc.n_hosts):
                for ci, c in enumerate(s.calls[h]):
                    n += 1
                    sv, sr = vmap[c["dec"]]
                    f = final.get((h, ci))
                    iv = (f["verdict"], f["reason"], f["t"]) if f else None
                    if iv == (sv, sr, c["at"]):
                        match += 1
                    elif not first_mis:
                        first_mis = "%s/seed %d/host %d/call %d: impl %r sim %r" % (cid, seed, h, ci, iv, (sv, sr, c["at"]))
            n_impl = sum(1 for k in _calls)
            if n_impl != n:
                first_mis = first_mis or "%s/seed %d: impl calls %d != sim calls %d" % (cid, seed, n_impl, n)
                match = min(match, n_impl)
            r = {"cell": cid, "seed": seed, "script_equal": int(sc.same_as_sim(wl)), "sim_row_equal_e003": sim_eq,
                 "n_calls": n, "match_calls": match, "mismatch_calls": n - match, "first_mismatch": first_mis}
            for c in FA_COUNTS:
                r["impl_" + c] = m[c]; r["sim_" + c] = res[c]; r["d_" + c] = m[c] - res[c]
            r["count_diff_abs"] = sum(abs(r["d_" + c]) for c in FA_COUNTS)
            r["pass"] = int(r["mismatch_calls"] == 0 and r["count_diff_abs"] == 0 and n_impl == n)
            rows.append(r)
    return rows


# ---------------------------------------------------------------- regression (B06 8절 하네스 확인)
def regression(cfg, log):
    rg = cfg["regression"]
    path = os.path.normpath(os.path.join(HERE, rg["e015_results"]))
    got = sha_file(path)
    if got != rg["e015_results_sha256"]:
        raise RuntimeError("E015 results.csv sha256 %s != config %s" % (got, rg["e015_results_sha256"]))
    log("input E015 results.csv sha256 %s (= config)" % got)
    with open(path, encoding="utf-8", newline="") as fh:
        e15 = {(r["mode"], r["cell"], r["method"], r["seed"]): r for r in csv.DictReader(fh)}
    cell = rg["cell_params"]
    out = []
    for seed in rg["seeds"]:
        sc = Script(seed, rg["workload"], cell["g"])
        cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
        run = harness.run_direct(rg["method"], cell, rg["consts"], seed, sc, cat)     # delay schedule off
        lb = run.log.dumps().encode("utf-8")
        m, _f, _fi, _c = evlog.metrics(run.log.rows, rg["consts"]["warm"], rg["consts"]["Delta"],
                                       rg["workload"]["n_revocations"])
        ref = e15[("direct", rg["cell"], rg["method"], str(seed))]
        eq = [c for c in REG_METRICS if str(m[c]) == ref[c]]
        row = {"cell": rg["cell"], "method": rg["method"], "seed": seed, "e015_log_sha256": ref["log_sha256"],
               "log_sha256": hashlib.sha256(lb).hexdigest(), "e015_log_rows": ref["log_rows"],
               "log_rows": lb.count(b"\n"), "metric_cols_compared": len(REG_METRICS), "metric_cols_equal": len(eq)}
        row["log_equal"] = int(row["log_sha256"] == row["e015_log_sha256"] and str(row["log_rows"]) == ref["log_rows"])
        row["row_equal"] = int(row["log_equal"] == 1 and len(eq) == len(REG_METRICS))
        out.append(row)
    return out


# ---------------------------------------------------------------- summary
def summarise(results, waits_by_key):
    groups = {}
    for r in results:
        k = (r["method"], r["form"], r["delta_p"], r["layout"], r["N"])
        groups.setdefault(k, []).append(r)
    out = []
    for k, rs in groups.items():
        ok = [r for r in rs if r["status"] == "ok"]
        s = {"method": k[0], "form": k[1], "delta_p": k[2], "layout": k[3], "N": k[4], "runs_planned": len(rs),
             "runs_ok": len(ok), "runs_failed": len(rs) - len(ok)}
        for c in [KINDS[i] for i in (1, 2, 3, 4, 5, 6)] + ["req_total", "verify_total", "held_max", "merged"]:
            vals = [r[c] for r in ok]
            s[c + "_sum"] = sum(vals) if vals else ""
            s[c + "_min"] = min(vals) if vals else ""
            s[c + "_max"] = max(vals) if vals else ""
        for c in ("calls_total", "first_defer", "allow", "reject_rev", "reject_timeout", "reject_other", "undecided_end"):
            src = "N" if c == "calls_total" else c
            s[c + "_sum"] = sum(r[src] for r in ok) if ok else ""
        s["req_eq_query_all"] = int(all(r["req_eq_query"] == 1 for r in ok)) if ok else ""
        pooled = []
        for r in ok:
            pooled.extend(waits_by_key[(r["method"], r["form"], r["delta_p"], r["layout"], r["N"], r["seed"])])
        for q, c in ((0.50, "wait_p50_calls"), (0.95, "wait_p95_calls"), (0.99, "wait_p99_calls"), (1.0, "wait_max_calls")):
            v = qrank(pooled, q)
            s[c] = "undefined" if v is None else v
        p95s = [r["wait_p95"] for r in ok if r["wait_p95"] != "undefined"]
        s["wait_p95_run_min"] = min(p95s) if p95s else "undefined"
        s["wait_p95_run_max"] = max(p95s) if p95s else "undefined"
        out.append(s)
    return out


SUM_COLS = (["method", "form", "delta_p", "layout", "N", "runs_planned", "runs_ok", "runs_failed"] +
            [c + suf for c in [KINDS[i] for i in (1, 2, 3, 4, 5, 6)] + ["req_total", "verify_total", "held_max", "merged"]
             for suf in ("_sum", "_min", "_max")] +
            [c + "_sum" for c in ("calls_total", "first_defer", "allow", "reject_rev", "reject_timeout", "reject_other",
                                  "undecided_end")] +
            ["req_eq_query_all", "wait_p50_calls", "wait_p95_calls", "wait_p99_calls", "wait_max_calls",
             "wait_p95_run_min", "wait_p95_run_max"])


def plan(cfg, only_methods=None, seeds=None):
    jobs = []
    sc = cfg["scenario"]
    for m in cfg["methods"]:
        if only_methods is not None and m["impl"] not in only_methods:
            continue
        for form in m["forms"]:
            for dp in sc["delta_p"]:
                for N in sc["N"]:
                    jobs.append((m["impl"], form, dp, "same", N, 0))
                    for s in (seeds or sc["seeds_dispersed"]):
                        jobs.append((m["impl"], form, dp, "dispersed", N, s))
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.yaml"))
    ap.add_argument("--p0-only", action="store_true")
    ap.add_argument("--out", default=None, help="smoke only: output folder outside this run folder")
    ap.add_argument("--methods", default=None, help="smoke only")
    ap.add_argument("--seeds", default=None, help="smoke only")
    ap.add_argument("--fa-seeds", default=None, help="smoke only: F-A24 seeds outside the registered 1-30")
    a = ap.parse_args()
    cfg = load_config(a.config)
    out = HERE if a.out is None else os.path.abspath(a.out)
    if out != HERE and os.path.commonpath([out, HERE]) == HERE:
        raise SystemExit("--out must be outside the run folder")
    if out == HERE and (a.methods or a.seeds or a.fa_seeds):
        raise SystemExit("--methods/--seeds are for smoke runs (--out) only")
    os.makedirs(out, exist_ok=True)
    ok, lines = p0_check(cfg)
    write_text(os.path.join(out, "p0_check_v13.txt"), "P7-E024 P0 code check (B06 0절)\n" + "\n".join(lines) +
               "\nP0 result: %s\n" % ("PASS" if ok else "FAIL"))
    if a.p0_only:
        print("\n".join(lines)); print("P0", "PASS" if ok else "FAIL")
        return 0 if ok else 3
    if out == HERE and not ok:
        print("P0 FAIL: main run not started (registration change needed)", file=sys.stderr)
        return 3
    if os.path.exists(os.path.join(out, "results.csv")):
        raise SystemExit("results.csv exists in %s; not overwritten" % out)
    log = Logger(os.path.join(out, "log.txt"))
    log("start P7-E024 (B06 8절); config sha256 %s; run.py sha256 %s; link.py sha256 %s" % (
        sha_file(a.config), sha_file(os.path.abspath(__file__)), sha_file(os.path.join(CODE, "freshgate", "link.py"))))
    for ln in lines:
        log("P0: " + ln)
    reg = regression(cfg, log)
    write_text(os.path.join(out, "regression.csv"), csv_text(REG_COLS, reg))
    reg_ok = all(r["row_equal"] == 1 for r in reg)
    log("regression E015 direct G15 P_fix seeds %s: %d/%d rows equal -> %s" % (
        cfg["regression"]["seeds"][0:1] + ["..."] + cfg["regression"]["seeds"][-1:], sum(r["row_equal"] for r in reg),
        len(reg), "PASS" if reg_ok else "FAIL (harness invalid; main run not started)"))
    if not reg_ok:
        return 4
    only = None if a.methods is None else set(a.methods.split(","))
    seeds = None if a.seeds is None else [int(s) for s in a.seeds.split(",")]
    # F-A24 (B06 v1.3 8절): once; failure -> (a') untested, the other 264 runs go on (no fix-and-rerun)
    if only is None or "a_cache" in only:
        if a.fa_seeds:                                   # smoke only (outside this folder)
            cfg["fa24"]["seeds"] = [int(x) for x in a.fa_seeds.split(",")]
        far = fa24(cfg, log)
        write_text(os.path.join(out, "fa24.csv"), csv_text(FA_COLS, far))
        harness_ok = all(r["script_equal"] == 1 and r["sim_row_equal_e003"] == 1 for r in far)
        n_c = sum(r["n_calls"] for r in far)
        n_m = sum(r["match_calls"] for r in far)
        fa_pass = harness_ok and all(r["pass"] == 1 for r in far)
        log("F-A24: runs %d, script_equal %d/%d, sim rows = E003 %d/%d, calls matched %d/%d, runs with count diff %d, "
            "count |diff| sum %d -> %s" % (
                len(far), sum(r["script_equal"] for r in far), len(far), sum(r["sim_row_equal_e003"] for r in far),
                len(far), n_m, n_c, sum(1 for r in far if r["count_diff_abs"]), sum(r["count_diff_abs"] for r in far),
                "PASS" if fa_pass else ("HARNESS INVALID" if not harness_ok else "FAIL")))
        for r in far:
            if r["first_mismatch"]:
                log("F-A24 first mismatch: %s" % r["first_mismatch"])
                break
        if not harness_ok:
            log("F-A24 harness invalid (0절): main run not started")
            return 5
        if not fa_pass:
            log("F-A24 FAIL: (a') = untested (implementation premise failed); main run without a_cache")
            rest = {m["impl"] for m in cfg["methods"] if m["impl"] != "a_cache"}
            only = rest if only is None else only - {"a_cache"}
    jobs = plan(cfg, only, seeds)
    log("main runs planned: %d" % len(jobs))
    results, waits = [], {}
    for (method, form, dp, layout, N, seed) in jobs:
        res = None; attempts = 0; first_err = None; retry = None
        while attempts < 2 and res is None:              # B06 0절: first attempt is the reported value; 1 retry
            attempts += 1
            try:
                res = run_one(cfg, method, form, dp, layout, N, seed)
            except Exception:
                tb = traceback.format_exc()
                log("ERROR %s %s %s %s N=%d seed %d attempt %d\n%s" % (method, form, dp, layout, N, seed, attempts, tb))
                if first_err is None:
                    first_err = tb.strip().splitlines()[-1]
        key = (method, form, dp, layout, N, seed)
        if res is None:
            results.append({"method": method, "form": form, "delta_p": dp, "layout": layout, "N": N, "seed": seed,
                            "status": "first_attempt_failed", "attempts": attempts, "error": first_err})
            waits[key] = []
            continue
        r, w = res
        r["attempts"] = attempts
        if attempts == 1:
            r["status"] = "ok"
        else:                                            # B06 0절 W7: retry success is not a main value
            r["status"] = "first_attempt_failed_retry_ok"; r["error"] = first_err
        results.append(r)
        waits[key] = w if r["status"] == "ok" else []
    write_text(os.path.join(out, "results.csv"), csv_text(RES_COLS, results))
    summ = summarise(results, waits)
    write_text(os.path.join(out, "summary.csv"), csv_text(SUM_COLS, summ))
    n_ok = sum(1 for r in results if r["status"] == "ok")
    log("done: planned %d, first attempt ok %d, first attempt failed %d (retry ok %d)" % (
        len(results), n_ok, len(results) - n_ok, sum(1 for r in results if r["status"] == "first_attempt_failed_retry_ok")))
    for s in summ:
        log("summary %s form %s dp %s %s N %s: req_total sum %s (min %s max %s) held_max max %s merged sum %s "
            "allow %s timeout %s undecided %s wait p95(calls) %s" % (
                s["method"], s["form"], s["delta_p"], s["layout"], s["N"], s["req_total_sum"], s["req_total_min"],
                s["req_total_max"], s["held_max_max"], s["merged_sum"], s["allow_sum"], s["reject_timeout_sum"],
                s["undecided_end_sum"], s["wait_p95_calls"]))
    log("end")
    return 0


if __name__ == "__main__":
    sys.exit(main())
