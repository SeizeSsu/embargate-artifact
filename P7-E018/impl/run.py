#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E018 part I (01_B06_사전등록.md v1.2 2절): copy of P7-E015/run.py (sha256 d81afd0a6d26...) run in direct mode only,
48 cells x {P_fix, e} x seeds 1-30. Changes (tagged "P7-E018"): observer columns OBS_RES from code/freshgate/link.py
(request kinds, response body bytes, catch-up range send / arrival ticks); run-ID strings. The comparison with sim_e018
is done by ../run.py (E016 compare); the sim_e014 columns this file still writes are diagnostic only (B06 2절 N1).
Original P7-E015 docstring follows.

P7-E015: implementation check of P_fix, (e) and e_rx0 (decision P7-35; 02_설계.md 8절 P7-E015 row, commit 3c6dd751).
Copy of P7-E008d run.py (sha256 832194fcb76f...) with (README E15-01..E15-12, fixed before the run):
  * cells = E014 late cells D06 / D16 x late_max_mult {1, 2, 4} (D06m1 ... D16m4) + sync cell G15;
  * new methods P_fix, e, e_rx0 (implementation: code/freshgate/e015.py) compared with the E014 simulator
    (sims/sim_e014.py = byte copy of P7-E014/run.py, loaded by code/simref14.py); the existing methods keep the
    P7-E008d reference simulators (sims/sim_e004b.py, sims/sim_e006.py, byte copies of P7-E008d/sims);
  * mode 'trace' = direct mode on the E014 trace seeds (D16m4 seed 32, D06m2 seed 58);
  * diagnostic (not a criterion): direct-mode method P also compared with the E014 simulator's P (E15-07);
  * regression (validity): direct D06m2 / D16m2 rows of the 7 existing methods = P7-E008d direct D06 / D16 rows (E15-08);
  * extra summary columns (N1 / N2 numerator / held differences) and the P7-E015 verdict (E15-09..E15-11).
Original P7-E008d docstring follows.

P7-E008d: fault-injection diagnostic cells (user decision P7-25 = B). Copy of P7-E008c run.py with: cells D06 / D16
(E008b G06 / G16, p_late 0.2, late delay d + U[1, 2L]; README E8d-01), simulators = patched copies in P7-E008d/sims,
implementation = P7-E008c code with the same delay rule in code/freshgate/link.py, extra success criterion
"method P hold-length max <= Delta" (8절 P7-E008d row; README E8d-06), run-ID strings. Original P7-E008c docstring follows.

P7-E008c: P-path implementation test (user decisions P7-23 = A, P7-24 = A). Copy of P7-E008b run.py with:
cells G06p20 / G16p20 (E008b G06 / G16 with p_late 0.2, README E8c-01), no regression cells (E8b-06 dropped),
hold-length maxima (E8c-04), success criteria of the 8절 P7-E008c row (N1 <= Delta for method P only, P7-23 = A).
The implementation (code/freshgate) is the P7-E008b copy, unchanged. Original P7-E008b docstring follows.

P7-E008b: implementation reinforcement of P7-E008 (user decisions P7-21 = A, P7-22 = A).

Design 02_설계.md v1.1 + 6절 (b+) row v1.2 (R-TUF, two clauses) + 변경로그 2026-11-16: 8절 P7-E008b row,
2절 H1 (delay-violation cells: N1 <= Delta) / H6, 7절 (tolerance 0). Interpretation items E8b-01.. are fixed
in README.md before the run.

What runs (per (mode, cell, method, seed)): build the replay script, run the reference simulator
(P7-E011/sims, R-TUF on; read-only import) and the implementation (code/freshgate = P7-E008 copy with R-TUF
clause 2 added to (b+)) on the same script, then compare per-call verdict rows (first verdict, final verdict,
reason, decision tick) and the N3 counts (P7-E008 README E8-19, unchanged). Implementation metrics come from
its K8 event log only. Extra per-run event counts (catch-up, REJECT_TIMEOUT, R-TUF reuse) also come from the log.

Usage:
  python run.py --config config.yaml                  all modes in mode_order, then aggregate
  python run.py --config config.yaml --modes proxy --cells G06 --methods P     one job (parts/<tag>/)
  python run.py --config config.yaml --aggregate-only build results/summary/agreement/regression/verdict
Environment: P7-E008 _env/venv python (mcp 2.3.0, tuf 7.0.1, ...), PYTHONUTF8=1, node on PATH (sdk_ref only).
"""
import sys
sys.dont_write_bytecode = True      # never write __pycache__ (P7-E011 sims and the P7-E008 venv are read-only)

import argparse  # noqa: E402
import csv  # noqa: E402
import gzip  # noqa: E402
import hashlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"    # inherited by the proxy / server child processes

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = HERE          # output root (--out, smoke tests only)
CODE = os.path.join(HERE, "code")
sys.path.insert(0, CODE)

from freshgate import evlog  # noqa: E402
from freshgate.catalog import Catalog, synthetic_profile  # noqa: E402
from freshgate.harness import host_projection, run_direct  # noqa: E402
from freshgate.script import Script  # noqa: E402
from simref import SimRef  # noqa: E402
from simref14 import SimRef14  # noqa: E402            P7-E015

E14_REF = ("P_fix", "e", "e_rx0")       # P7-E015 (E15-06): methods whose reference simulator is sims/sim_e014.py

CNT = evlog.Q_COMPONENTS + evlog.V_COMPONENTS + ["catchup_queries", "catchup_certs"]
OTHER_CMP = ["N1_run", "calls", "normal", "normal_err", "held", "wrongful_rev_blocks", "revoked_allowed"]
# ---- P7-E008 column lists, unchanged (regression projects onto them)
E8_RES_COLS = ["mode", "cell", "L", "d", "g", "r", "p_late", "method", "seed", "status", "attempts",
               "calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "upd_normal", "upd_err",
               "sib_normal", "sib_err", "revoked_calls", "revoked_allowed", "N1_run", "n1_events", "q_total", "v_total"] + \
    evlog.Q_COMPONENTS + evlog.V_COMPONENTS + \
    ["catchup_queries", "catchup_certs", "held", "wrongful_rev_blocks", "local_verifications",
     "forward_ok", "forward_err", "mcp_lists", "registry_requests", "hash_mismatch", "log_rows", "log_sha256"]
E8_AGR_COLS = ["mode", "cell", "method", "seed", "status", "script_equal", "n_calls", "match_calls", "mismatch_calls",
               "mismatch_first", "mismatch_final", "mismatch_reason", "mismatch_time"] + \
    ["d_" + c for c in CNT] + ["count_diff_abs"] + ["d_" + c for c in OTHER_CMP] + \
    ["sim_N1_run", "sim_q_total", "sim_v_total", "sim_normal_err", "log_equal_direct"]
DET_COLS = ["mode", "cell", "method", "seed", "host", "idx", "call_t", "impl_first", "impl_final", "impl_reason",
            "impl_at", "sim_first", "sim_final", "sim_reason", "sim_at"]
# ---- P7-E008b extra columns (README E8b-05, E8b-07)
X_RES = ["catchup_events_all", "catchup_certs_all", "reject_timeout_all", "reject_timeout_warm",
         "rtuf_reuse_ts", "rtuf_reuse_snap", "rtuf_reuse_ts_all", "rtuf_reuse_snap_all", "local_reverify",
         "rtuf_local_rejected", "n3_full_count", "n3_full_with_reverify_count",
         "hold_len_max_all"]                                                      # P7-E008c (E8c-04)
X_AGR = ["impl_reject_timeout_all", "sim_reject_timeout_all", "d_reject_timeout_all",
         "sim_hold_len_max_all", "d_hold_len_max_all",                            # P7-E008c (E8c-04)
         "impl_reuse_ts", "sim_reuse_ts", "d_reuse_ts", "impl_reuse_snap", "sim_reuse_snap", "d_reuse_snap",
         "impl_reuse_ts_all", "sim_reuse_ts_all", "impl_reuse_snap_all", "sim_reuse_snap_all"]
X_AGR += ["sim_ref", "sim_held", "sim_N1_events",                                 # P7-E015 (E15-06, E15-09)
          "x14_n_calls", "x14_mismatch_calls", "x14_count_diff_abs", "x14_d_N1_run", "x14_sim_N1_run",
          "x14_d_held", "x14_d_normal_err"]                                       # P7-E015 (E15-07, diagnostic)
OBS_RES = ["obs_req_c%d_warm" % c for c in (1, 2, 3, 4, 5)] + ["obs_bytes_c%d_warm" % c for c in (1, 2, 3, 4, 5)] +     ["obs_req_other", "obs_bytes_warm", "obs_bytes_all", "obs_ranges"]                         # P7-E018 observer columns
RES_COLS = E8_RES_COLS + X_RES + OBS_RES                                                       # P7-E018: + OBS_RES
AGR_COLS = E8_AGR_COLS + X_AGR
REUSE_EV = "p7e011_rtuf_targets_reuse"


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


def csv_line(cols, r):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerow([r.get(c, "") for c in cols])
    return buf.getvalue()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


class Logger:
    def __init__(self, path, mode="w"):
        self.fh = open(path, mode, encoding="utf-8", newline="\n")

    def __call__(self, msg):
        print(msg, flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


def compare(mode, cell_id, method, seed, impl_rows, sim_out, sim_calls, script_equal, n_rev, consts, direct_rows):
    """P7-E008 run.py compare(), unchanged (E8-19)."""
    met, first, final, calls = evlog.metrics(impl_rows, consts["warm"], consts["Delta"], n_rev)
    a = {"mode": mode, "cell": cell_id, "method": method, "seed": seed, "status": "ok",
         "script_equal": script_equal, "n_calls": len(sim_calls)}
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
    if direct_rows is None:
        a["log_equal_direct"] = ""
    else:
        a["log_equal_direct"] = all(host_projection(direct_rows, h) == host_projection(impl_rows, h) for h in range(10))
    return met, a, det, final


def extras(method, impl_rows, final, met, sim_out, sim_calls, warm):
    """P7-E008b per-run event counts from the K8 log (README E8b-05, E8b-07)."""
    x = {}
    x["catchup_events_all"] = sum(1 for r in impl_rows if r["ev"] == "catchup" and r["what"] == "query")
    x["catchup_certs_all"] = sum(1 for r in impl_rows if r["ev"] == "catchup" and r["what"] == "cert")
    calls = {(r["host"], r["idx"]): r for r in impl_rows if r["ev"] == "call"}
    to = [k for k, f in final.items() if f["verdict"] == "REJECT" and f["reason"] == "timeout"]
    x["reject_timeout_all"] = len(to)
    x["reject_timeout_warm"] = sum(1 for k in to if calls[k]["call_t"] >= warm)
    n3 = met["q_total"] + met["v_total"]
    x["n3_full_count"] = n3
    ag = {}
    sim_to = sum(1 for s in sim_calls.values() if s["final"] == "REJECT" and s["reason"] == "timeout")
    ag["impl_reject_timeout_all"] = x["reject_timeout_all"]
    ag["sim_reject_timeout_all"] = sim_to
    ag["d_reject_timeout_all"] = x["reject_timeout_all"] - sim_to
    # P7-E008c (README E8c-04): hold length = final verdict tick - call tick, over calls whose first verdict is
    # DEFER, all ticks; 0 when no call was held. Simulator side from the same per-call fields (entered_hold, at, t).
    first_v = {}
    for r in impl_rows:
        if r["ev"] == "verdict" and (r["host"], r["idx"]) not in first_v:
            first_v[(r["host"], r["idx"])] = r["verdict"]
    x["hold_len_max_all"] = max([final[k]["t"] - calls[k]["call_t"] for k in final
                                 if first_v[k] == "DEFER"] or [0])
    sim_h = max([s["at"] - s["call_t"] for s in sim_calls.values() if s["first"] == "DEFER"] or [0])
    ag["sim_hold_len_max_all"] = sim_h
    ag["d_hold_len_max_all"] = x["hold_len_max_all"] - sim_h
    if method == "b_plus":
        loc = [r for r in impl_rows if r["ev"] == "local"]
        x["rtuf_reuse_ts"] = sum(1 for r in loc if r["what"] == "snapshot" and r["t"] >= warm)
        x["rtuf_reuse_ts_all"] = sum(1 for r in loc if r["what"] == "snapshot")
        mis = [r for r in impl_rows if r["ev"] == "misc"]
        x["rtuf_reuse_snap"] = sum(1 for r in mis if r.get("what") == REUSE_EV and r["t"] >= warm)
        x["rtuf_reuse_snap_all"] = sum(1 for r in mis if r.get("what") == REUSE_EV)
        x["rtuf_local_rejected"] = sum(1 for r in mis if r.get("what") == "rtuf_local_targets_rejected")
        # re-verification of reused local copies (P7-22 = A: not in N3; sensitivity only, E8b-07)
        x["local_reverify"] = sum(1 for r in loc if r["what"] in ("snapshot", "targets") and r["t"] >= warm)
        x["n3_full_with_reverify_count"] = n3 + x["local_reverify"]
        for k in ("reuse_ts", "reuse_snap", "reuse_ts_all", "reuse_snap_all"):
            ag["impl_" + k] = x["rtuf_" + k]
            ag["sim_" + k] = sim_out["_x_rtuf_" + k]
        ag["d_reuse_ts"] = ag["impl_reuse_ts"] - ag["sim_reuse_ts"]
        ag["d_reuse_snap"] = ag["impl_reuse_snap"] - ag["sim_reuse_snap"]
    return x, ag


def result_row(mode, cell_id, cell, method, seed, met, attempts, extra, log_bytes, x):
    r = {"mode": mode, "cell": cell_id, "L": cell["L"], "d": cell["d"], "g": cell["g"], "r": cell["r"],
         "p_late": cell["p_late"], "method": method, "seed": seed, "status": "ok", "attempts": attempts}
    for c in E8_RES_COLS:
        if c in met and c not in r:
            r[c] = met[c]
    r["mcp_lists"] = extra.get("lists", "")
    r["registry_requests"] = extra.get("registry_http", extra.get("registry_requests", ""))
    r["hash_mismatch"] = extra.get("hash_mismatch", "")
    r["log_rows"] = log_bytes.count(b"\n")
    r["log_sha256"] = hashlib.sha256(log_bytes).hexdigest()
    r.update(x)
    return r


def mode_plan(cfg, mode):
    m = cfg["modes"][mode]
    methods = cfg["methods"] if m["methods"] == "all" else m["methods"]
    seeds = cfg["seeds"] if m["seeds"] == "all" else m["seeds"]
    return methods, seeds, list(m["cells"])


def run_mode(cfg, mode, log, cells=None, only_methods=None):
    import anyio
    methods, seeds, mcells = mode_plan(cfg, mode)
    cell_ids = [c for c in mcells if cells is None or c in cells]
    if not cell_ids:
        raise RuntimeError("mode %s has no cell among %r (config cells %r)" % (mode, cells, mcells))
    tag = mode if cells is None else mode + "__" + "_".join(cell_ids)
    if only_methods is not None:
        tag += "__" + "_".join(m for m in cfg["methods"] if m in only_methods)
        methods = [m for m in methods if m in only_methods]
    out = os.path.join(OUT, "parts", tag)
    if os.path.exists(os.path.join(out, "results.csv")):
        raise RuntimeError("parts/%s/results.csv exists; not overwritten" % tag)
    os.makedirs(os.path.join(out, "logs"), exist_ok=True)
    S = cfg["simulators"]
    ref = SimRef(os.path.normpath(os.path.join(HERE, S["e004b"])), S["e004b_sha256"],
                 os.path.normpath(os.path.join(HERE, S["e006"])), S["e006_sha256"])
    log("simulators loaded (P7-E008d patched copies; R-TUF on): sim_e004b sha256 %s, sim_e006 sha256 %s (checked against config); "
        "RTUF %s/%s, RTUF_CLAUSE2 %s/%s" % (S["e004b_sha256"], S["e006_sha256"], ref.e004b.RTUF, ref.e006.RTUF,
                                           ref.e004b.RTUF_CLAUSE2, ref.e006.RTUF_CLAUSE2))
    ref14 = SimRef14(os.path.normpath(os.path.join(HERE, S["e014"])), S["e014_sha256"])    # P7-E015 (E15-06)
    log("simulator loaded (P7-E015): sim_e014 sha256 %s (checked against config; byte copy of P7-E014/run.py)" % S["e014_sha256"])
    seeds_by_cell = cfg["modes"][mode].get("seeds_by_cell", {})                          # P7-E015: trace mode
    W = cfg["workload"]; consts = cfg["consts"]
    n_rev = W["n_revocations"]
    results, agreement, details = [], [], []
    state = {}

    async def setup_async(stack):
        if mode == "sdk_ref":
            from freshgate.servers import ReferenceServers, make_sandbox
            sb = make_sandbox(tempfile.mkdtemp(prefix="p7e015_%s_" % mode))
            log("sandbox %s (fresh temp folder; fsroot/a.txt, one-commit git repo, memory.jsonl)" % sb)
            errf = open(os.path.join(out, "servers_stderr.txt"), "w", encoding="utf-8")
            names = cfg["modes"][mode]["servers"]
            env_dir = os.path.normpath(os.path.join(HERE, cfg["env_dir"]))
            refs = await stack.enter_async_context(ReferenceServers(env_dir, sb, errf, origins=names))
            log("reference servers: %s" % json.dumps(refs.info, sort_keys=True))
            profiles = []
            for j, o in enumerate(names):
                profiles.append(await refs.profile(o) if not o.startswith("synthetic") else synthetic_profile(j))
            state["profiles"] = profiles
            state["upstream"] = {o: refs.sessions[o] for o in names if o in refs.sessions}
        elif mode == "proxy":
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
            env = dict(os.environ); env["PYTHONPATH"] = CODE; env["PYTHONUTF8"] = "1"; env["PYTHONDONTWRITEBYTECODE"] = "1"
            errf = open(os.path.join(out, "proxy_stderr.txt"), "w", encoding="utf-8")
            prm = StdioServerParameters(command=sys.executable, args=["-B", "-m", "freshgate.proxy", "--servers", "5"], env=env)
            r, w = await stack.enter_async_context(stdio_client(prm, errlog=errf))
            ps = await stack.enter_async_context(ClientSession(r, w))
            ir = await ps.initialize()
            log("proxy process: %s %s protocol %s" % (ir.server_info.name, ir.server_info.version, ir.protocol_version))
            state["ps"] = ps

    async def one(cell_id, cell, method, seed):
        from freshgate.harness import run_proxy, run_sdk
        sc = Script(seed, W, cell["g"])
        if method in E14_REF:                                    # P7-E015 (E15-06): E014 simulator
            wl, sim_out, sim_calls, _sim = ref14.run(method, cell, consts, seed, W)
        else:
            wl, sim_out, sim_calls = ref.run(method, cell, consts, seed, W)
        script_equal = sc.same_as_sim(wl)
        if mode == "sdk_ref":
            cat = Catalog(state["profiles"], sc)
        else:
            cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
        direct = run_direct(method, cell, consts, seed, sc, cat)          # (b+): R-TUF on (default here)
        if mode in ("direct", "trace"):                                   # P7-E015: trace = direct on the trace seeds
            impl, extra, drows = direct, {}, None
        elif mode == "sdk_ref":
            impl = await run_sdk(method, cell, consts, seed, sc, cat, state["upstream"])
            extra, drows = impl.mcp_stats, direct.log.rows
        else:
            impl = await run_proxy(method, cell, consts, seed, sc, cat, state["ps"], W)
            extra, drows = impl.mcp_stats, direct.log.rows
        obs = [(h,) + o for h, lk in enumerate(direct.links) for o in lk.obs]   # P7-E018 observer: (host, send, c, arrive, bytes)
        log_bytes = impl.log.dumps().encode("utf-8")
        met, a, det, final = compare(mode, cell_id, method, seed, impl.log.rows, sim_out, sim_calls, script_equal,
                                     n_rev, consts, drows)
        x, ag = extras(method, impl.log.rows, final, met, sim_out, sim_calls, consts["warm"])
        a.update(ag)
        warm = consts["warm"]                                                 # P7-E018 observer columns (B06 2절)
        for c in (1, 2, 3, 4, 5):                                             # P7-E018: requests sent at t >= warm (N3 rule)
            x["obs_req_c%d_warm" % c] = sum(1 for o in obs if o[2] == c and o[1] >= warm)
            x["obs_bytes_c%d_warm" % c] = sum(o[4] for o in obs if o[2] == c and o[1] >= warm)
        x["obs_req_other"] = sum(1 for o in obs if o[2] == 0)                 # P7-E018
        x["obs_bytes_warm"] = sum(o[4] for o in obs if o[1] >= warm)          # P7-E018
        x["obs_bytes_all"] = sum(o[4] for o in obs)                           # P7-E018
        x["obs_ranges"] = ";".join("%d:%d:%d" % (o[0], o[1], o[3]) for o in obs if o[2] == 3)   # P7-E018: host:send:arrive
        # P7-E015 (E15-06, E15-09): which reference simulator; simulator-side held count and per-event N1
        a["sim_ref"] = "sim_e014" if method in E14_REF else ("sim_e006" if method == "P_q" else "sim_e004b")
        a["sim_held"] = sim_out["held"]
        a["sim_N1_events"] = sim_out["n1_events"]
        if mode == "direct" and method == "P":
            # P7-E015 (E15-07, diagnostic only): the same implementation P run against the E014 simulator's P
            wl14, so14, sc14, _s = ref14.run("P", cell, consts, seed, W)
            if not sc.same_as_sim(wl14):
                raise RuntimeError("E014 simulator workload differs from the script")
            _m, a14, _d, _f = compare(mode, cell_id, method, seed, impl.log.rows, so14, sc14, True, n_rev, consts, None)
            a["x14_n_calls"] = a14["n_calls"]; a["x14_mismatch_calls"] = a14["mismatch_calls"]
            a["x14_count_diff_abs"] = a14["count_diff_abs"]; a["x14_d_N1_run"] = a14["d_N1_run"]
            a["x14_sim_N1_run"] = a14["sim_N1_run"]; a["x14_d_held"] = a14["d_held"]
            a["x14_d_normal_err"] = a14["d_normal_err"]
        if mode == "proxy" and not extra.get("registry_rows_equal", True):
            raise RuntimeError("proxy: registry rows differ between host sub-runs")
        return met, a, det, extra, log_bytes, x

    async def main_async():
        from contextlib import AsyncExitStack
        async with AsyncExitStack() as stack:
            await setup_async(stack)
            for cell_id in cell_ids:
                cell = cfg["cells"][cell_id]
                for method in methods:
                    bundle = io.BytesIO()
                    gz = gzip.GzipFile(fileobj=bundle, mode="wb", mtime=0)
                    for seed in seeds_by_cell.get(cell_id, seeds):          # P7-E015: trace mode seeds per cell
                        attempts = 0
                        errs = []
                        res = None
                        while attempts < 2 and res is None:     # 7절: same-seed rerun once
                            attempts += 1
                            try:
                                res = await one(cell_id, cell, method, seed)
                            except Exception:
                                errs.append(traceback.format_exc())
                                log("ERROR %s %s %s seed %d attempt %d\n%s" % (mode, cell_id, method, seed, attempts, errs[-1]))
                        if res is None:
                            results.append({"mode": mode, "cell": cell_id, "method": method, "seed": seed,
                                            "status": "missing", "attempts": attempts})
                            agreement.append({"mode": mode, "cell": cell_id, "method": method, "seed": seed,
                                              "status": "missing"})
                            continue
                        met, a, det, extra, log_bytes, x = res
                        results.append(result_row(mode, cell_id, cell, method, seed, met, attempts, extra, log_bytes, x))
                        agreement.append(a)
                        details.extend(det)
                        hdr = json.dumps({"ev": "run", "mode": mode, "cell": cell_id, "method": method, "seed": seed,
                                          "log_sha256": hashlib.sha256(log_bytes).hexdigest()}, sort_keys=True)
                        gz.write(hdr.encode("utf-8") + b"\n" + log_bytes)
                    gz.close()
                    with open(os.path.join(out, "logs", "%s_%s.jsonl.gz" % (cell_id, method)), "wb") as fh:
                        fh.write(bundle.getvalue())
                    sub = [a for a in agreement if a["cell"] == cell_id and a["method"] == method and a["status"] == "ok"]
                    rs = [r for r in results if r["cell"] == cell_id and r["method"] == method and r["status"] == "ok"]
                    log("%s %s %-6s runs %d/%d  calls %d  mismatched calls %d  |count diff| %d  N1max %s  "
                        "catch-up %d  REJECT_TIMEOUT %d (sim %d)" % (
                            mode, cell_id, method, len(sub), len(seeds_by_cell.get(cell_id, seeds)), sum(a["n_calls"] for a in sub),
                            sum(a["mismatch_calls"] for a in sub), sum(a["count_diff_abs"] for a in sub),
                            max([r["N1_run"] for r in rs] or [""]), sum(r["catchup_events_all"] for r in rs),
                            sum(r["reject_timeout_all"] for r in rs), sum(a["sim_reject_timeout_all"] for a in sub)))

    anyio.run(main_async)
    write_text(os.path.join(out, "results.csv"), csv_text(RES_COLS, results))
    write_text(os.path.join(out, "agreement.csv"), csv_text(AGR_COLS, agreement))
    write_text(os.path.join(out, "agreement_detail.csv"), csv_text(DET_COLS, details))
    log("mode %s done: runs %d, missing %d, mismatch rows %d" % (
        mode, len(results), sum(1 for r in results if r["status"] != "ok"), len(details)))


# ---------------------------------------------------------------- aggregate
def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def raw_lines(path):
    """{(mode, cell, method, seed): raw line} of a P7-E008-style csv file (first 4 key columns)."""
    with open(path, "rb") as fh:
        lines = fh.read().decode("utf-8").splitlines(keepends=True)
    hdr = next(csv.reader([lines[0]]))
    pos = [hdr.index(c) for c in ("mode", "cell", "method", "seed")]
    mp = {}
    for ln in lines[1:]:
        f = next(csv.reader([ln]))
        mp[tuple(f[p] for p in pos)] = ln
    return lines[0], mp


def i0(v):
    return int(v) if v not in ("", None) else 0


def aggregate(cfg, log):
    allres, allagr, alldet = [], [], []
    present = []
    pdir = os.path.join(OUT, "parts")
    corder = {c: i for i, c in enumerate(cfg["cells"])}
    morder = {m: i for i, m in enumerate(cfg["methods"])}
    for mode in cfg["mode_order"]:
        dirs = sorted(d for d in (os.listdir(pdir) if os.path.isdir(pdir) else [])
                      if (d == mode or d.startswith(mode + "__")) and os.path.exists(os.path.join(pdir, d, "results.csv")))
        if not dirs:
            log("aggregate: mode %s has no parts (not run)" % mode)
            continue
        present.append(mode)
        res_m, agr_m, det_m = [], [], []
        for d in dirs:
            log("aggregate: %s <- parts/%s" % (mode, d))
            res_m += read_csv(os.path.join(pdir, d, "results.csv"))
            agr_m += read_csv(os.path.join(pdir, d, "agreement.csv"))
            det_m += read_csv(os.path.join(pdir, d, "agreement_detail.csv"))
        key = lambda r: (corder[r["cell"]], morder[r["method"]], int(r["seed"]))  # noqa: E731
        res_m.sort(key=key); agr_m.sort(key=key)
        det_m.sort(key=lambda r: (corder[r["cell"]], morder[r["method"]], int(r["seed"]), int(r["host"]), int(r["idx"])))
        seen = set()
        for r in res_m:
            k = (r["cell"], r["method"], r["seed"])
            if k in seen:
                raise RuntimeError("duplicate run in parts: %s %r" % (mode, k))
            seen.add(k)
        allres += res_m; allagr += agr_m; alldet += det_m
    write_text(os.path.join(OUT, "results.csv"), csv_text(RES_COLS, allres))
    write_text(os.path.join(OUT, "agreement.csv"), csv_text(AGR_COLS, allagr))
    write_text(os.path.join(OUT, "agreement_detail.csv"), csv_text(DET_COLS, alldet))
    # logs_sha256.txt
    lines = []
    for d in sorted(os.listdir(pdir)):
        ld = os.path.join(pdir, d, "logs")
        if os.path.isdir(ld):
            for f in sorted(os.listdir(ld)):
                if f.endswith(".jsonl.gz"):
                    lines.append("%s  parts/%s/logs/%s" % (sha_file(os.path.join(ld, f)), d, f))
    write_text(os.path.join(OUT, "logs_sha256.txt"), "\n".join(lines) + "\n")
    log("logs_sha256.txt: %d jsonl.gz files" % len(lines))
    cells = cfg["cells"]
    dvc = set(cfg["delay_violation_cells"])
    summ = []
    groups = {}
    for r, a in zip(allres, allagr):
        assert (r["mode"], r["cell"], r["method"], r["seed"]) == (a["mode"], a["cell"], a["method"], a["seed"])
        groups.setdefault((r["mode"], r["cell"], r["method"]), []).append((r, a))
    for (mode, cell_id, method), rows in groups.items():
        ok = [(r, a) for r, a in rows if r["status"] == "ok"]
        c = cells[cell_id]
        n = lambda k: sum(i0(r[k]) for r, _a in ok)  # noqa: E731
        na = lambda k: sum(i0(a[k]) for _r, a in ok)  # noqa: E731
        calls_total = na("n_calls")
        match = na("match_calls")
        n1max = max([int(r["N1_run"]) for r, _a in ok] or [-1])
        calls_w = n("calls")
        q = n("q_total"); v = n("v_total"); vt = n("v_toolsig")
        bp = method == "b_plus"
        xp = mode == "direct" and method == "P"          # P7-E015 (E15-07) diagnostic columns
        s = {"mode": mode, "cell": cell_id, "L": c["L"], "d": c["d"], "g": c["g"], "r": c["r"], "p_late": c["p_late"],
             "delay_violation_cell": cell_id in dvc, "method": method,
             "runs": len(rows), "runs_ok": len(ok), "runs_missing": len(rows) - len(ok),
             "calls_compared": calls_total, "calls_matched": match, "calls_mismatched": na("mismatch_calls"),
             "verdict_agreement": ("%.6f" % (match / calls_total)) if calls_total else "",
             "count_diff_abs_sum": na("count_diff_abs"),
             "runs_count_diff_nonzero": sum(1 for _r, a in ok if int(a["count_diff_abs"]) != 0),
             "runs_script_equal": sum(1 for _r, a in ok if a["script_equal"] == "True"),
             "runs_log_equal_direct": sum(1 for _r, a in ok if a["log_equal_direct"] == "True") if mode != "direct" else "",
             "N1_max": n1max, "L_plus_d": c["L"] + c["d"], "N1_lt_L_plus_d": n1max < c["L"] + c["d"],
             "Delta": cfg["consts"]["Delta"], "N1_le_Delta": n1max <= cfg["consts"]["Delta"],
             "N2": ("%.6f" % (n("normal_err") / n("normal"))) if n("normal") else "",
             "normal_calls": n("normal"), "normal_err": n("normal_err"),
             "normal_err_timeout": n("normal_err_timeout"),
             "N3_full_per1000": ("%.4f" % ((q + v) / calls_w * 1000)) if calls_w else "",
             "N3_core_per1000": ("%.4f" % ((q + v - vt) / calls_w * 1000)) if calls_w else "",
             "queries": q, "verifications": v, "v_toolsig": vt, "calls_after_warmup": calls_w,
             "held": n("held"), "wrongful_rev_blocks": n("wrongful_rev_blocks"),
             "catchup_events_all": n("catchup_events_all"), "catchup_events_warm": n("catchup_queries"),
             "catchup_certs_all": n("catchup_certs_all"),
             "reject_timeout_all": n("reject_timeout_all"), "reject_timeout_warm": n("reject_timeout_warm"),
             "sim_reject_timeout_all": na("sim_reject_timeout_all"),
             "rtuf_reuse_ts_sum": n("rtuf_reuse_ts") if bp else "", "rtuf_reuse_snap_sum": n("rtuf_reuse_snap") if bp else "",
             "rtuf_reuse_diff_abs_sum": sum(abs(i0(a["d_reuse_ts"])) + abs(i0(a["d_reuse_snap"])) for _r, a in ok) if bp else "",
             "rtuf_local_rejected": n("rtuf_local_rejected") if bp else "",
             "local_reverify_sum": n("local_reverify") if bp else "",
             "N3_full_with_reverify_per1000": ("%.4f" % ((q + v + n("local_reverify")) / calls_w * 1000)) if (bp and calls_w) else "",
             "forward_ok": n("forward_ok"), "forward_err": n("forward_err"),
             "hash_mismatch": sum(i0(r["hash_mismatch"]) for r, _a in ok),
             # P7-E008c (E8c-04, E8c-05)
             "hold_len_max": max([int(r["hold_len_max_all"]) for r, _a in ok] or [-1]),
             "sim_hold_len_max": max([int(a["sim_hold_len_max_all"]) for _r, a in ok] or [-1]),
             "hold_len_diff_abs_sum": sum(abs(i0(a["d_hold_len_max_all"])) for _r, a in ok),
             "reject_timeout_diff_abs_sum": sum(abs(i0(a["d_reject_timeout_all"])) for _r, a in ok),
             "n1_criterion_method": method in cfg["n1_criterion_methods"],
             # P7-E015 (README E15-09): reference simulator and the per-quantity differences implementation - simulator
             "late_max_mult": c["late_max_mult"],
             "sim_ref": ok[0][1]["sim_ref"] if ok else "",
             "sim_N1_max": max([int(a["sim_N1_run"]) for _r, a in ok] or [-1]),
             "n1_diff_abs_sum": sum(abs(i0(a["d_N1_run"])) for _r, a in ok),
             "runs_n1_events_differ": sum(1 for r, a in ok if r["n1_events"] != a["sim_N1_events"]),
             "sim_held": na("sim_held"),
             "held_diff_abs_sum": sum(abs(i0(a["d_held"])) for _r, a in ok),
             "sim_normal_err": na("sim_normal_err"),
             "normal_diff_abs_sum": sum(abs(i0(a["d_normal"])) for _r, a in ok),
             "normal_err_diff_abs_sum": sum(abs(i0(a["d_normal_err"])) for _r, a in ok),
             "other_diff_abs_sum": sum(abs(i0(a["d_" + k])) for _r, a in ok for k in OTHER_CMP),
             "runs_any_diff": sum(1 for _r, a in ok if int(a["mismatch_calls"]) != 0 or int(a["count_diff_abs"]) != 0
                                  or any(i0(a["d_" + k]) != 0 for k in OTHER_CMP)),
             # P7-E015 (E15-07) diagnostic: direct-mode P against the E014 simulator's P
             "x14_calls_compared": sum(i0(a["x14_n_calls"]) for _r, a in ok) if xp else "",
             "x14_calls_mismatched": sum(i0(a["x14_mismatch_calls"]) for _r, a in ok) if xp else "",
             "x14_count_diff_abs_sum": sum(i0(a["x14_count_diff_abs"]) for _r, a in ok) if xp else "",
             "x14_n1_diff_abs_sum": sum(abs(i0(a["x14_d_N1_run"])) for _r, a in ok) if xp else "",
             "x14_sim_N1_max": max([i0(a["x14_sim_N1_run"]) for _r, a in ok] or [-1]) if xp else "",
             "x14_runs_differ": sum(1 for _r, a in ok if i0(a["x14_mismatch_calls"]) or i0(a["x14_count_diff_abs"])
                                    or i0(a["x14_d_N1_run"]) or i0(a["x14_d_held"]) or i0(a["x14_d_normal_err"]))
             if xp else ""}
        summ.append(s)
    SUM_COLS = list(summ[0].keys()) if summ else []
    write_text(os.path.join(OUT, "summary.csv"), csv_text(SUM_COLS, summ))
    reg = regression(cfg, allres, allagr, log)
    write_verdict(cfg, summ, present, alldet, reg, allres, allagr, log)


def regression(cfg, allres, allagr, log):
    """README E15-08 (validity): direct rows of the 7 existing methods in D06m2 / D16m2 must be byte-identical to the
    P7-E008d direct rows of D06 / D16 (same cells): results.csv lines (cell renamed) and agreement.csv lines projected
    onto the P7-E008d agreement columns (cell renamed)."""
    R = cfg["regression"]
    p_res = os.path.normpath(os.path.join(HERE, R["e008d_results"]))
    p_agr = os.path.normpath(os.path.join(HERE, R["e008d_agreement"]))
    for p, k in ((p_res, "e008d_results_sha256"), (p_agr, "e008d_agreement_sha256")):
        if sha_file(p) != R[k]:
            raise RuntimeError("STOP: regression input sha256 differs: %s" % p)
    log("regression inputs: P7-E008d results.csv / agreement.csv sha256 as in config")
    hdr_r, e8r = raw_lines(p_res)
    hdr_a, e8a = raw_lines(p_agr)
    cols_r = next(csv.reader([hdr_r]))
    cols_a = next(csv.reader([hdr_a]))
    if cols_r != RES_COLS:
        raise RuntimeError("P7-E008d results.csv columns differ from RES_COLS")
    rows = []
    for new_cell, old_cell in R["cell_map"].items():
        for method in R["methods"]:
            mine_r = [r for r in allres if r["mode"] == "direct" and r["cell"] == new_cell and r["method"] == method]
            mine_a = [a for a in allagr if a["mode"] == "direct" and a["cell"] == new_cell and a["method"] == method]
            same_r = same_a = 0
            for r in mine_r:
                k = ("direct", old_cell, method, r["seed"])
                rr = dict(r); rr["cell"] = old_cell
                if k in e8r and csv_line(RES_COLS, rr) == e8r[k]:
                    same_r += 1
            for a in mine_a:
                k = ("direct", old_cell, method, a["seed"])
                aa = dict(a); aa["cell"] = old_cell
                if k in e8a and csv_line(cols_a, aa) == e8a[k]:
                    same_a += 1
            n_old = sum(1 for k in e8r if k[0] == "direct" and k[1] == old_cell and k[2] == method)
            row = {"cell": new_cell, "e008d_cell": old_cell, "method": method, "runs_new": len(mine_r), "runs_e008d": n_old,
                   "results_line_identical": same_r, "agreement_line_identical": same_a}
            row["pass"] = (len(mine_r) == n_old == 30 and same_r == 30 and same_a == 30)
            rows.append(row)
    cols = ["cell", "e008d_cell", "method", "runs_new", "runs_e008d", "results_line_identical", "agreement_line_identical", "pass"]
    write_text(os.path.join(OUT, "regression.csv"), csv_text(cols, rows))
    log("regression rows %d, failing %d" % (len(rows), sum(1 for r in rows if not r["pass"])))
    return rows


def write_verdict(cfg, summ, present, alldet, reg, allres, allagr, log):
    """P7-E015 success criteria (02_설계.md 8절 P7-E015 row; README E15-10, E15-11). Every number below is read from
    summary / agreement / results rows computed by this file."""
    V = cfg["verdict"]
    D = cfg["consts"]["Delta"]
    newm = V["new_methods"]
    late = V["late_cells"]
    L = ["# P7-E015 verdict (generated by run.py from summary.csv / agreement.csv / results.csv; no hand-written numbers)", ""]
    L.append("Success (02_설계.md 8절 P7-E015 row, P7-35; README E15-10), all required, tolerance 0:")
    L.append("- S1 implementation = simulator for the new methods %s in every mode they run: verdict agreement 100%% "
             "(first verdict, final verdict, reason, decision tick per call) · N3 count difference 0 · N1_run, N2 numerator "
             "and denominator, held, calls, wrongful blocks, revoked-allowed differences 0 · missing 0" % ", ".join(newm))
    L.append("- S2 P_fix proxy-mode N1_max <= Delta (%d) in every late cell (%s)" % (D, ", ".join(late)))
    L.append("- S3 e_rx0 trace seeds (direct implementation): N1_run = E014 simulator N1_run = expected value from "
             "P7-E014 exceed_cells.csv")
    L.append("- validity: regression of the 7 existing methods (D06m2 / D16m2 direct = P7-E008d direct D06 / D16) passes")
    L.append("")
    # S1
    s1_rows = [s for s in summ if s["method"] in newm]
    s1_fail = []
    L.append("## S1 implementation = simulator, new methods (reference sim_e014)")
    L.append("")
    L.append("| mode | cell | mult | method | runs ok/all | calls | mismatched | agreement | count diff | N1 diff | "
             "N1 max impl / sim | held impl / sim | N2 err impl / sim | other diff | runs with any diff | catch-up (all) |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for s in s1_rows:
        bad = (s["runs_missing"] != 0 or s["calls_mismatched"] != 0 or s["count_diff_abs_sum"] != 0
               or s["other_diff_abs_sum"] != 0)
        if bad:
            s1_fail.append("%s/%s/%s" % (s["mode"], s["cell"], s["method"]))
        L.append("| %s | %s | %s | %s | %d/%d | %d | %d | %s | %d | %d | %d / %d | %d / %d | %d / %d | %d | %d | %d |" % (
            s["mode"], s["cell"], s["late_max_mult"], s["method"], s["runs_ok"], s["runs"], s["calls_compared"],
            s["calls_mismatched"], s["verdict_agreement"], s["count_diff_abs_sum"], s["n1_diff_abs_sum"], s["N1_max"],
            s["sim_N1_max"], s["held"], s["sim_held"], s["normal_err"], s["sim_normal_err"], s["other_diff_abs_sum"],
            s["runs_any_diff"], s["catchup_events_all"]))
    S1 = bool(s1_rows) and not s1_fail
    tot = sum(s["calls_compared"] for s in s1_rows)
    mt = sum(s["calls_matched"] for s in s1_rows)
    L.append("")
    L.append("(count diff, N1 diff, other diff = sums of absolute per-run differences implementation - simulator)")
    L.append("")
    L.append("- new methods, all modes: calls compared %d · matched %d · agreement %s · count diff sum %d · N1 diff sum %d · "
             "other diff sum %d" % (tot, mt, ("%.6f" % (mt / tot)) if tot else "", sum(s["count_diff_abs_sum"] for s in s1_rows),
                                    sum(s["n1_diff_abs_sum"] for s in s1_rows), sum(s["other_diff_abs_sum"] for s in s1_rows)))
    for m in newm:
        rs = [s for s in s1_rows if s["method"] == m]
        t = sum(s["calls_compared"] for s in rs)
        x = sum(s["calls_matched"] for s in rs)
        L.append("  - %s: calls %d · matched %d · agreement %s · count diff %d · N1 diff %d · runs with any diff %d of %d" % (
            m, t, x, ("%.6f" % (x / t)) if t else "", sum(s["count_diff_abs_sum"] for s in rs),
            sum(s["n1_diff_abs_sum"] for s in rs), sum(s["runs_any_diff"] for s in rs), sum(s["runs_ok"] for s in rs)))
    L.append("- failing (mode/cell/method): %s" % (", ".join(s1_fail) if s1_fail else "none"))
    L.append("- **S1: %s**" % S1)
    L.append("")
    # S2
    s2_rows = [s for s in summ if s["mode"] == "proxy" and s["method"] == "P_fix" and s["cell"] in late]
    S2 = len(s2_rows) == len(late) and all(s["N1_max"] <= D for s in s2_rows)
    L.append("## S2 P_fix proxy late cells N1_max <= Delta (%d)" % D)
    L.append("")
    L.append("- " + ", ".join("%s N1max %d (sim %d)" % (s["cell"], s["N1_max"], s["sim_N1_max"]) for s in s2_rows))
    L.append("- also recorded (not S2): " + ", ".join(
        "%s/%s/%s N1max %d" % (s["mode"], s["cell"], s["method"], s["N1_max"]) for s in summ
        if s["method"] in newm and s["mode"] != "trace" and not (s["mode"] == "proxy" and s["method"] == "P_fix")))
    L.append("- **S2: %s**" % S2)
    L.append("")
    # S3
    L.append("## S3 e_rx0 trace seeds (mode trace = direct implementation)")
    L.append("")
    s3_ok = []
    for cell, seed, exp in V["trace_expect"]:
        r = [x for x in allres if x["mode"] == "trace" and x["cell"] == cell and x["method"] == "e_rx0" and int(x["seed"]) == seed]
        a = [x for x in allagr if x["mode"] == "trace" and x["cell"] == cell and x["method"] == "e_rx0" and int(x["seed"]) == seed]
        if len(r) != 1 or r[0]["status"] != "ok":
            s3_ok.append(False)
            L.append("- %s seed %d: missing" % (cell, seed))
            continue
        impl_n1 = int(r[0]["N1_run"])
        sim_n1 = int(a[0]["sim_N1_run"])
        ok = impl_n1 == sim_n1 == exp
        s3_ok.append(ok)
        L.append("- %s seed %d: implementation N1_run %d (n1_events %s) · E014 simulator %d (%s) · expected %d (P7-E014) · "
                 "calls mismatched %s · count diff %s · equal: %s" % (cell, seed, impl_n1, r[0]["n1_events"], sim_n1,
                                                                   a[0]["sim_N1_events"], exp, a[0]["mismatch_calls"],
                                                                   a[0]["count_diff_abs"], ok))
    for x in allres:
        if x["mode"] == "trace" and x["method"] != "e_rx0" and x["status"] == "ok":
            a = [y for y in allagr if y["mode"] == "trace" and (y["cell"], y["method"], y["seed"]) == (x["cell"], x["method"], x["seed"])][0]
            L.append("  - context (not S3): %s seed %s %s implementation N1_run %s · simulator %s · calls mismatched %s · count diff %s"
                     % (x["cell"], x["seed"], x["method"], x["N1_run"], a["sim_N1_run"], a["mismatch_calls"], a["count_diff_abs"]))
    S3 = bool(s3_ok) and all(s3_ok)
    L.append("- **S3: %s**" % S3)
    L.append("")
    # regression
    REG = bool(reg) and all(r["pass"] for r in reg)
    L.append("## Validity: regression (README E15-08)")
    L.append("")
    L.append("- rows %d · passing %d · %s" % (
        len(reg), sum(1 for r in reg if r["pass"]),
        "; ".join("%s/%s results %d agreement %d" % (r["cell"], r["method"], r["results_line_identical"],
                                                     r["agreement_line_identical"]) for r in reg if not r["pass"]) or "all identical"))
    L.append("- **regression: %s**" % REG)
    L.append("")
    # existing methods, recorded
    L.append("## Existing methods on the E015 cells (recorded, not criteria; README E15-10; reference sim_e004b / sim_e006)")
    L.append("")
    L.append("| mode | cell | method | runs ok | calls | mismatched | count diff | N1 diff | N1 max | runs with any diff |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for s in summ:
        if s["method"] not in newm:
            L.append("| %s | %s | %s | %d/%d | %d | %d | %d | %d | %d | %d |" % (
                s["mode"], s["cell"], s["method"], s["runs_ok"], s["runs"], s["calls_compared"], s["calls_mismatched"],
                s["count_diff_abs_sum"], s["n1_diff_abs_sum"], s["N1_max"], s["runs_any_diff"]))
    L.append("")
    L.append("## Diagnostic (README E15-07): direct-mode implementation P against the E014 simulator's P")
    L.append("")
    for s in summ:
        if s["mode"] == "direct" and s["method"] == "P":
            L.append("- %s: calls %s · mismatched %s · count diff %s · N1 diff %s · runs differing %s · N1max impl %d / E014 sim %s / "
                     "E004b sim %d" % (s["cell"], s["x14_calls_compared"], s["x14_calls_mismatched"], s["x14_count_diff_abs_sum"],
                                       s["x14_n1_diff_abs_sum"], s["x14_runs_differ"], s["N1_max"], s["x14_sim_N1_max"], s["sim_N1_max"]))
    L.append("")
    L.append("## Mismatch rows (agreement_detail.csv)")
    L.append("")
    L.append("- total mismatched call rows: %d" % len(alldet))
    by = {}
    for d in alldet:
        by[(d["mode"], d["cell"], d["method"])] = by.get((d["mode"], d["cell"], d["method"]), 0) + 1
    for k in sorted(by):
        L.append("  - %s / %s / %s: %d" % (k[0], k[1], k[2], by[k]))
    L.append("")
    miss = sum(s["runs_missing"] for s in summ)
    L.append("## Overall")
    L.append("")
    L.append("- modes run: %s · missing runs (all methods) %d" % (", ".join(present), miss))
    L.append("- S1 %s · S2 %s · S3 %s · regression %s" % (S1, S2, S3, REG))
    if not REG or miss:
        res = "INVALID (regression failed or missing runs)"
    elif S1 and S2 and S3:
        res = "SUCCESS"
    else:
        res = "NOT MET (failing: %s; README '불일치 분석')" % ", ".join(n for n, v in (("S1", S1), ("S2", S2), ("S3", S3)) if not v)
    L.append("- **P7-E015 result: %s**" % res)
    write_text(os.path.join(OUT, "verdict.md"), "\n".join(L) + "\n")
    log("verdict: %s" % res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--modes", default=None)
    ap.add_argument("--methods", default=None, help="run only these methods (comma list); parts/<mode>__<cells>__<methods>/")
    ap.add_argument("--cells", default=None, help="run only these cells (comma list); parts/<mode>__<cells>/")
    ap.add_argument("--aggregate-only", action="store_true")
    ap.add_argument("--out", default=None, help="smoke tests only: output root instead of this folder")
    ap.add_argument("--seeds", default=None, help="smoke tests only: comma list overriding every mode's seeds")
    args = ap.parse_args()
    global OUT
    if args.out:
        OUT = os.path.abspath(args.out)
        os.makedirs(OUT, exist_ok=True)
    cfg_path = args.config if os.path.isabs(args.config) else os.path.join(HERE, args.config)
    cfg = load_config(cfg_path)
    if args.seeds:
        sd = [int(x) for x in args.seeds.split(",")]
        cfg["seeds"] = sd
        for m in cfg["modes"].values():
            m["seeds"] = sd
    if args.aggregate_only:
        log = Logger(os.path.join(OUT, "log_aggregate.txt"))
    elif args.modes:
        os.makedirs(os.path.join(OUT, "parts"), exist_ok=True)
        log = Logger(os.path.join(OUT, "parts", "log_%s%s.txt" % (args.modes.replace(",", "_"),
                                                                 ("" if not args.cells else "__" + args.cells.replace(",", "_")) +
                                                                 ("" if not args.methods else "__" + args.methods.replace(",", "_")))))
    else:
        log = Logger(os.path.join(OUT, "log_run.txt"))
    if args.seeds or args.out:
        log("SMOKE: --seeds %s --out %s (not a design run)" % (args.seeds, args.out))
    log("P7-E018 part I (copy of P7-E015 run.py) start %s (wall-clock bookkeeping only; not used by any metric or verdict)" % datetime.now().isoformat(timespec="seconds"))
    log("run.py sha256 %s" % sha_file(os.path.abspath(__file__)))
    log("config.yaml sha256 %s" % sha_file(cfg_path))
    for root, _dirs, files in os.walk(os.path.join(CODE)):
        for f in sorted(files):
            if f.endswith(".py"):
                p = os.path.join(root, f)
                log("code %s sha256 %s" % (os.path.relpath(p, HERE).replace("\\", "/"), sha_file(p)))
    log("python %s (%s)" % (sys.version.replace("\n", " "), sys.executable))
    import tuf
    log("tuf %s (python-tuf)" % tuf.__version__)
    from freshgate import canon
    probe = [chr(c) for c in range(0, 0x300)] + [" ", "﻿", "\U0001f600", "a\"b\\c\n\t"]
    bad = [x for x in probe if canon._str(x) != canon._str_ref(x)]
    log("canon self-check: json string escaping == JCS reference string rule on %d probes, differing %d"
        % (len(probe), len(bad)))
    if bad:
        raise RuntimeError("canonical string encoder differs from the JCS reference")
    try:
        if not args.aggregate_only:
            modes = args.modes.split(",") if args.modes else cfg["mode_order"]
            for mode in modes:
                log("== mode %s: %s" % (mode, cfg["modes"][mode]["what"]))
                run_mode(cfg, mode, log, cells=args.cells.split(",") if args.cells else None,
                         only_methods=args.methods.split(",") if args.methods else None)
        if args.aggregate_only or not args.modes:
            aggregate(cfg, log)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        raise
    finally:
        log("P7-E018 part I end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))


if __name__ == "__main__":
    main()
