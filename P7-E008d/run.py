#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E008d: fault-injection diagnostic cells (user decision P7-25 = B). Copy of P7-E008c run.py with: cells D06 / D16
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
RES_COLS = E8_RES_COLS + X_RES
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
    W = cfg["workload"]; consts = cfg["consts"]
    n_rev = W["n_revocations"]
    results, agreement, details = [], [], []
    state = {}

    async def setup_async(stack):
        if mode == "sdk_ref":
            from freshgate.servers import ReferenceServers, make_sandbox
            sb = make_sandbox(tempfile.mkdtemp(prefix="p7e008d_%s_" % mode))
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
        wl, sim_out, sim_calls = ref.run(method, cell, consts, seed, W)
        script_equal = sc.same_as_sim(wl)
        if mode == "sdk_ref":
            cat = Catalog(state["profiles"], sc)
        else:
            cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
        direct = run_direct(method, cell, consts, seed, sc, cat)          # (b+): R-TUF on (default here)
        if mode == "direct":
            impl, extra, drows = direct, {}, None
        elif mode == "sdk_ref":
            impl = await run_sdk(method, cell, consts, seed, sc, cat, state["upstream"])
            extra, drows = impl.mcp_stats, direct.log.rows
        else:
            impl = await run_proxy(method, cell, consts, seed, sc, cat, state["ps"], W)
            extra, drows = impl.mcp_stats, direct.log.rows
        log_bytes = impl.log.dumps().encode("utf-8")
        met, a, det, final = compare(mode, cell_id, method, seed, impl.log.rows, sim_out, sim_calls, script_equal,
                                     n_rev, consts, drows)
        x, ag = extras(method, impl.log.rows, final, met, sim_out, sim_calls, consts["warm"])
        a.update(ag)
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
                    for seed in seeds:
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
                            mode, cell_id, method, len(sub), len(seeds), sum(a["n_calls"] for a in sub),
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
             "n1_criterion_method": method in cfg["n1_criterion_methods"]}
        summ.append(s)
    SUM_COLS = list(summ[0].keys()) if summ else []
    write_text(os.path.join(OUT, "summary.csv"), csv_text(SUM_COLS, summ))
    reg = regression(cfg, allres, allagr, log) if cfg.get("regression") else []
    if not reg:
        log("regression: none (P7-E008d has no regression cells; README E8d-05)")
    write_verdict(cfg, summ, present, alldet, reg, log)


def regression(cfg, allres, allagr, log):
    """README E8b-06: direct rows of the P7-E008 cells. Non-(b+) rows byte-identical to P7-E008 (results.csv and
    agreement.csv lines projected onto the P7-E008 columns, and the jsonl.gz log bundles); (b+) rows: per-seed log
    sha256 equal to the P7-E011 'rtuf' variant (E008 code + E011 clause-2 wrapper) and agreement equal."""
    R = cfg["regression"]
    paths = {}
    for k in ("e008_results", "e008_agreement", "e011_agreement"):
        p = os.path.normpath(os.path.join(HERE, R[k]))
        got = sha_file(p)
        if got != R[k + "_sha256"]:
            raise RuntimeError("STOP: regression input sha256 differs: %s" % p)
        paths[k] = p
    log("regression inputs: sha256 as in config (%s)" % ", ".join(sorted(paths)))
    _h, e8r = raw_lines(paths["e008_results"])
    _h, e8a = raw_lines(paths["e008_agreement"])
    e11 = [r for r in read_csv(paths["e011_agreement"]) if r["variant"] == R["e011_variant"]]
    e11m = {(r["cell"], r["seed"]): r for r in e11}
    rc = set(cfg["regression_cells"])
    rows = []
    mine_r = {(r["mode"], r["cell"], r["method"], r["seed"]): r for r in allres if r["mode"] == "direct" and r["cell"] in rc}
    mine_a = {(r["mode"], r["cell"], r["method"], r["seed"]): r for r in allagr if r["mode"] == "direct" and r["cell"] in rc}
    e8dir = os.path.normpath(os.path.join(HERE, R["e008_dir"]))
    for cell in cfg["regression_cells"]:
        for method in cfg["methods"]:
            keys = [k for k in mine_r if k[1] == cell and k[2] == method]
            e8keys = [k for k in e8r if k[0] == "direct" and k[1] == cell and k[2] == method]
            same_r = sum(1 for k in keys if k in e8r and csv_line(E8_RES_COLS, mine_r[k]) == e8r[k])
            same_a = sum(1 for k in keys if k in e8a and csv_line(E8_AGR_COLS, mine_a[k]) == e8a[k])
            g8 = os.path.join(e8dir, "parts", "direct__%s" % cell, "logs", "%s_%s.jsonl.gz" % (cell, method))
            gm = os.path.join(OUT, "parts", "direct__%s" % cell, "logs", "%s_%s.jsonl.gz" % (cell, method))
            gz_same = os.path.exists(g8) and os.path.exists(gm) and sha_file(g8) == sha_file(gm)
            row = {"cell": cell, "method": method, "runs_new": len(keys), "runs_e008": len(e8keys),
                   "results_line_identical": same_r, "agreement_line_identical": same_a,
                   "log_bundle_identical": gz_same}
            if method != "b_plus":
                row["expect"] = "identical to P7-E008"
                row["pass"] = (len(keys) == len(e8keys) == 30 and same_r == 30 and same_a == 30 and gz_same)
                row["e011_log_sha_equal"] = ""; row["e011_agreement_equal"] = ""
            else:
                eq_log = sum(1 for k in keys if (cell, k[3]) in e11m
                             and e11m[(cell, k[3])]["impl_log_sha256"] == mine_r[k]["log_sha256"])
                cmp_cols = [c for c in E8_AGR_COLS if c not in ("mode", "log_equal_direct")] + \
                    ["impl_reuse_ts", "sim_reuse_ts", "impl_reuse_snap", "sim_reuse_snap", "impl_reuse_ts_all",
                     "sim_reuse_ts_all", "impl_reuse_snap_all", "sim_reuse_snap_all", "d_reuse_ts", "d_reuse_snap"]
                eq_ag = sum(1 for k in keys if (cell, k[3]) in e11m
                            and all(str(mine_a[k][c]) == e11m[(cell, k[3])][c] for c in cmp_cols))
                row["expect"] = "differs from P7-E008 (R-TUF); log sha256 and agreement = P7-E011 rtuf variant"
                row["e011_log_sha_equal"] = eq_log
                row["e011_agreement_equal"] = eq_ag
                row["pass"] = (len(keys) == 30 and eq_log == 30 and eq_ag == 30)
            rows.append(row)
    cols = ["cell", "method", "runs_new", "runs_e008", "results_line_identical", "agreement_line_identical",
            "log_bundle_identical", "e011_log_sha_equal", "e011_agreement_equal", "expect", "pass"]
    write_text(os.path.join(OUT, "regression.csv"), csv_text(cols, rows))
    nf = sum(1 for r in rows if not r["pass"])
    log("regression rows %d, failing %d" % (len(rows), nf))
    return rows


def write_verdict(cfg, summ, present, alldet, reg, log):
    """P7-E008d success criteria (02_설계.md 8절 P7-E008d row; README E8d-06)."""
    gate = cfg["gate_methods"]
    dvc = cfg["delay_violation_cells"]
    em = cfg["event_method"]
    n1m = cfg["n1_criterion_methods"]
    hm = cfg["hold_criterion_methods"]
    D = cfg["consts"]["Delta"]
    L = ["# P7-E008d verdict (generated by run.py from summary.csv / agreement.csv; no hand-written numbers)", ""]
    L.append("Success criteria (02_설계.md 8절 P7-E008d row, P7-25 = B; 2절 H1 v1.3 note, P7-23 = A; README E8d-06), "
             "all required: verdict agreement 100%% · N3 count difference 0 · (b+) R-TUF reuse count difference 0 · "
             "missing runs 0 · N1_max <= Delta (%d) for method(s) %s · hold-length max <= Delta for method(s) %s "
             "(every mode) · method %s catch-up events >= 1 · method %s REJECT_TIMEOUT events >= 1 (direct mode, "
             "all ticks). N1 of the other gate methods (P_od: P7-23 = A) and their hold-length maxima are recorded, "
             "not criteria. Diagnostic (fault-injection) cells, not general performance cells. Tolerance 0."
             % (D, ", ".join(n1m), ", ".join(hm), em, em))
    L.append("")
    ok_modes = {}
    for mode in present:
        rows = [s for s in summ if s["mode"] == mode]
        tot = sum(s["calls_compared"] for s in rows)
        mt = sum(s["calls_matched"] for s in rows)
        cd = sum(s["count_diff_abs_sum"] for s in rows)
        rd = sum(s["rtuf_reuse_diff_abs_sum"] or 0 for s in rows if s["method"] == "b_plus")
        hd = sum(s["hold_len_diff_abs_sum"] for s in rows)
        td = sum(s["reject_timeout_diff_abs_sum"] for s in rows)
        miss = sum(s["runs_missing"] for s in rows)
        runs = sum(s["runs"] for s in rows)
        n1_rows = [s for s in rows if s["method"] in n1m]
        rec_rows = [s for s in rows if s["method"] in gate and s["method"] not in n1m]
        n1_ok = all(s["N1_le_Delta"] for s in n1_rows)
        h_rows = [s for s in rows if s["method"] in hm]
        h_ok = all(s["hold_len_max"] <= D for s in h_rows)
        crit = tot > 0 and mt == tot and cd == 0 and rd == 0 and miss == 0 and n1_ok and h_ok
        ok_modes[mode] = crit
        L.append("## mode `%s`" % mode)
        L.append("")
        L.append("- %s" % cfg["modes"][mode]["what"])
        L.append("- runs %d (missing %d) · calls compared %d · matched %d · mismatched %d · |N3 count diff| sum %d · "
                 "|(b+) R-TUF reuse count diff| sum %d · |REJECT_TIMEOUT diff| sum %d · |hold-length max diff| sum %d"
                 % (runs, miss, tot, mt, tot - mt, cd, rd, td, hd))
        L.append("- criterion N1_max <= Delta (%d), method(s) %s: %s (%s)" % (
            D, ", ".join(n1m), n1_ok, ", ".join("%s/%s N1max %d" % (s["cell"], s["method"], s["N1_max"]) for s in n1_rows)))
        L.append("- criterion hold-length max <= Delta (%d), method(s) %s: %s (%s)" % (
            D, ", ".join(hm), h_ok, ", ".join("%s/%s hold max %d" % (s["cell"], s["method"], s["hold_len_max"]) for s in h_rows)))
        if rec_rows:
            L.append("- recorded only (P7-23 = A, not a criterion): %s" % ", ".join(
                "%s/%s N1max %d (<= Delta: %s)" % (s["cell"], s["method"], s["N1_max"], s["N1_le_Delta"]) for s in rec_rows))
        L.append("- agreement / count / N1 / hold-length criteria met in this mode: **%s**" % crit)
        L.append("")
        L.append("| cell | p_late | method | runs ok | calls | mismatched | agreement | |count diff| | N1 max | Delta | "
                 "catch-up (all) | REJECT_TIMEOUT impl / sim | hold max impl / sim | N2 | N3-full/1000 | log = direct |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for s in rows:
            L.append("| %s | %s | %s | %d/%d | %d | %d | %s | %d | %d | %d | %d | %d / %d | %d / %d | %s | %s | %s |" % (
                s["cell"], s["p_late"], s["method"], s["runs_ok"], s["runs"], s["calls_compared"], s["calls_mismatched"],
                s["verdict_agreement"], s["count_diff_abs_sum"], s["N1_max"], s["Delta"],
                s["catchup_events_all"], s["reject_timeout_all"], s["sim_reject_timeout_all"],
                s["hold_len_max"], s["sim_hold_len_max"], s["N2"], s["N3_full_per1000"], s["runs_log_equal_direct"]))
        L.append("")
    L.append("## Test-establishment events (method %s, all ticks incl. warm-up; README E8b-05 definitions)" % em)
    L.append("")
    ev_ok = {}
    for mode in present:
        rows = [s for s in summ if s["mode"] == mode and s["method"] == em and s["cell"] in dvc]
        cu = sum(s["catchup_events_all"] for s in rows)
        to = sum(s["reject_timeout_all"] for s in rows)
        ev_ok[mode] = (cu >= 1, to >= 1)
        L.append("- %s: catch-up events %d (%s) · REJECT_TIMEOUT events %d (%s)" % (
            mode, cu, ", ".join("%s %d" % (s["cell"], s["catchup_events_all"]) for s in rows),
            to, ", ".join("%s %d" % (s["cell"], s["reject_timeout_all"]) for s in rows)))
    L.append("")
    L.append("Other methods (direct mode), for information: " + "; ".join(
        "%s/%s catch-up %d timeout %d" % (s["cell"], s["method"], s["catchup_events_all"], s["reject_timeout_all"])
        for s in summ if s["mode"] == "direct" and s["method"] != em))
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
    allcrit = bool(present) and all(ok_modes[m] for m in present)
    ev_main = ev_ok.get("direct", (False, False))
    established = ev_main[0] and ev_main[1]
    L.append("## Overall")
    L.append("")
    L.append("- modes run: %s" % ", ".join(present))
    L.append("- agreement 100%% · count diff 0 · N1 (method %s) <= Delta · hold max (method %s) <= Delta, in every mode: **%s**"
             % (", ".join(n1m), ", ".join(hm), allcrit))
    L.append("- method %s catch-up >= 1: %s · REJECT_TIMEOUT >= 1: %s (direct): **%s**" % (
        em, ev_main[0], ev_main[1], established))
    if allcrit and established:
        res = "SUCCESS"
    elif allcrit and not established:
        res = "TEST NOT ESTABLISHED (not success): every other criterion met, but a required event count is 0"
    else:
        res = "NOT MET (see the failing items above; README '불일치 분석')"
    L.append("- **P7-E008d result: %s**" % res)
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
    log("P7-E008d start %s (wall-clock bookkeeping only; not used by any metric or verdict)" % datetime.now().isoformat(timespec="seconds"))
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
        log("P7-E008d end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))


if __name__ == "__main__":
    main()
