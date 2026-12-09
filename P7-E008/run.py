#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E008: implementation fidelity + end-to-end runs with real MCP servers (logical clock).

Design 02_설계.md v1.1, 8절 P7-E008 row; H1/H6; 4-2, 4-3, 4-6 K1-K8; 7절 (tolerance 0).
For every (mode, cell, method, seed): build the replay script, run the reference simulator
(P7-E004b / P7-E006 run.py, imported read-only) and the implementation (code/freshgate) on the
same script, then compare per-call verdict rows (first verdict ALLOW/DEFER/REJECT, final verdict,
reason, decision tick) and the N3 counts. Metrics of the implementation are computed from its
K8 event log only.

Usage:
  python run.py --config config.yaml                  all modes in mode_order, then aggregate
  python run.py --config config.yaml --modes proxy    one mode only (writes parts/proxy/)
  python run.py --config config.yaml --aggregate-only build results/summary/agreement/verdict from parts/
Environment: _env/venv python (mcp 2.3.0, tuf 7.0.1, ...), PYTHONUTF8=1, node on PATH.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime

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
RES_COLS = ["mode", "cell", "L", "d", "g", "r", "p_late", "method", "seed", "status", "attempts",
            "calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "upd_normal", "upd_err",
            "sib_normal", "sib_err", "revoked_calls", "revoked_allowed", "N1_run", "n1_events", "q_total", "v_total"] + \
    evlog.Q_COMPONENTS + evlog.V_COMPONENTS + \
    ["catchup_queries", "catchup_certs", "held", "wrongful_rev_blocks", "local_verifications",
     "forward_ok", "forward_err", "mcp_lists", "registry_requests", "hash_mismatch", "log_rows", "log_sha256"]
AGR_COLS = ["mode", "cell", "method", "seed", "status", "script_equal", "n_calls", "match_calls", "mismatch_calls",
            "mismatch_first", "mismatch_final", "mismatch_reason", "mismatch_time"] + \
    ["d_" + c for c in CNT] + ["count_diff_abs"] + ["d_" + c for c in OTHER_CMP] + \
    ["sim_N1_run", "sim_q_total", "sim_v_total", "sim_normal_err", "log_equal_direct"]
DET_COLS = ["mode", "cell", "method", "seed", "host", "idx", "call_t", "impl_first", "impl_final", "impl_reason",
            "impl_at", "sim_first", "sim_final", "sim_reason", "sim_at"]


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
        self.fh = open(path, "w", encoding="utf-8", newline="\n")

    def __call__(self, msg):
        print(msg, flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


def compare(mode, cell_id, method, seed, impl_rows, sim_out, sim_calls, script_equal, n_rev, consts, direct_rows):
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
    return met, a, det


def result_row(mode, cell_id, cell, method, seed, met, attempts, extra, log_bytes):
    r = {"mode": mode, "cell": cell_id, "L": cell["L"], "d": cell["d"], "g": cell["g"], "r": cell["r"],
         "p_late": cell["p_late"], "method": method, "seed": seed, "status": "ok", "attempts": attempts}
    for c in RES_COLS:
        if c in met and c not in r:
            r[c] = met[c]
    r["mcp_lists"] = extra.get("lists", "")
    r["registry_requests"] = extra.get("registry_http", extra.get("registry_requests", ""))
    r["hash_mismatch"] = extra.get("hash_mismatch", "")
    r["log_rows"] = log_bytes.count(b"\n")
    r["log_sha256"] = hashlib.sha256(log_bytes).hexdigest()
    return r


def mode_plan(cfg, mode):
    m = cfg["modes"][mode]
    methods = cfg["methods"] if m["methods"] == "all" else m["methods"]
    seeds = cfg["seeds"] if m["seeds"] == "all" else m["seeds"]
    return methods, seeds


def run_mode(cfg, mode, log, cells=None, only_methods=None):
    import anyio
    cell_ids = [c for c in cfg["cells"] if cells is None or c in cells]
    tag = mode if cells is None else mode + "__" + "_".join(cell_ids)
    if only_methods is not None:
        tag += "__" + "_".join(m for m in cfg["methods"] if m in only_methods)
    out = os.path.join(OUT, "parts", tag)
    os.makedirs(os.path.join(out, "logs"), exist_ok=True)
    S = cfg["simulators"]
    ref = SimRef(os.path.normpath(os.path.join(HERE, S["e004b"])), S["e004b_sha256"],
                 os.path.normpath(os.path.join(HERE, S["e006"])), S["e006_sha256"])
    log("simulators loaded: E004b sha256 %s, E006 sha256 %s (checked against config)" % (S["e004b_sha256"], S["e006_sha256"]))
    W = cfg["workload"]; consts = cfg["consts"]
    methods, seeds = mode_plan(cfg, mode)
    if only_methods is not None:
        methods = [m for m in methods if m in only_methods]
    n_rev = W["n_revocations"]
    results, agreement, details = [], [], []
    state = {}

    async def setup_async(stack):
        if mode in ("sdk_ref", "sdk_git"):
            from freshgate.servers import ReferenceServers, make_sandbox
            sb = make_sandbox(tempfile.mkdtemp(prefix="p7e008_%s_" % mode))
            log("sandbox %s (fresh temp folder; fsroot/a.txt, one-commit git repo, memory.jsonl)" % sb)
            errf = open(os.path.join(out, "servers_stderr.txt"), "w", encoding="utf-8")
            names = cfg["modes"][mode]["servers"]
            refs = await stack.enter_async_context(ReferenceServers(os.path.join(HERE, "_env"), sb, errf, origins=names))
            log("reference servers: %s" % json.dumps(refs.info, sort_keys=True))
            profiles = []
            for j, o in enumerate(names):
                profiles.append(await refs.profile(o) if not o.startswith("synthetic") else synthetic_profile(j))
            state["refs"] = refs
            state["profiles"] = profiles
            state["upstream"] = {o: refs.sessions[o] for o in names if o in refs.sessions}
        elif mode == "proxy":
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
            env = dict(os.environ); env["PYTHONPATH"] = CODE; env["PYTHONUTF8"] = "1"
            errf = open(os.path.join(out, "proxy_stderr.txt"), "w", encoding="utf-8")
            prm = StdioServerParameters(command=sys.executable, args=["-m", "freshgate.proxy", "--servers", "5"], env=env)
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
        if mode in ("sdk_ref", "sdk_git"):
            cat = Catalog(state["profiles"], sc)
        else:
            cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
        direct = run_direct(method, cell, consts, seed, sc, cat, tuf_reuse_local=(mode == "diag_tuf_reuse"))
        if mode in ("direct", "diag_tuf_reuse"):
            impl, extra, drows = direct, {}, None
        elif mode in ("sdk_ref", "sdk_git"):
            impl = await run_sdk(method, cell, consts, seed, sc, cat, state["upstream"])
            extra, drows = impl.mcp_stats, direct.log.rows
        else:
            impl = await run_proxy(method, cell, consts, seed, sc, cat, state["ps"], W)
            extra, drows = impl.mcp_stats, direct.log.rows
        log_bytes = impl.log.dumps().encode("utf-8")
        met, a, det = compare(mode, cell_id, method, seed, impl.log.rows, sim_out, sim_calls, script_equal, n_rev,
                              consts, drows)
        return met, a, det, extra, log_bytes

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
                        met, a, det, extra, log_bytes = res
                        results.append(result_row(mode, cell_id, cell, method, seed, met, attempts, extra, log_bytes))
                        agreement.append(a)
                        details.extend(det)
                        hdr = json.dumps({"ev": "run", "mode": mode, "cell": cell_id, "method": method, "seed": seed,
                                          "log_sha256": hashlib.sha256(log_bytes).hexdigest()}, sort_keys=True)
                        gz.write(hdr.encode("utf-8") + b"\n" + log_bytes)
                    gz.close()
                    with open(os.path.join(out, "logs", "%s_%s.jsonl.gz" % (cell_id, method)), "wb") as fh:
                        fh.write(bundle.getvalue())
                    sub = [a for a in agreement if a["cell"] == cell_id and a["method"] == method and a["status"] == "ok"]
                    log("%s %s %-6s runs %d/%d  calls %d  mismatched calls %d  |count diff| %d  N1max %s" % (
                        mode, cell_id, method, len(sub), len(seeds), sum(a["n_calls"] for a in sub),
                        sum(a["mismatch_calls"] for a in sub), sum(a["count_diff_abs"] for a in sub),
                        max([r["N1_run"] for r in results if r["cell"] == cell_id and r["method"] == method
                             and r["status"] == "ok"] or [""])))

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
    cells = cfg["cells"]
    summ = []
    groups = {}
    for r, a in zip(allres, allagr):
        assert (r["mode"], r["cell"], r["method"], r["seed"]) == (a["mode"], a["cell"], a["method"], a["seed"])
        groups.setdefault((r["mode"], r["cell"], r["method"]), []).append((r, a))
    for (mode, cell_id, method), rows in groups.items():
        ok = [(r, a) for r, a in rows if r["status"] == "ok"]
        c = cells[cell_id]
        n = lambda k: sum(int(r[k]) for r, _a in ok)  # noqa: E731
        na = lambda k: sum(int(a[k]) for _r, a in ok)  # noqa: E731
        calls_total = na("n_calls")
        match = na("match_calls")
        n1max = max([int(r["N1_run"]) for r, _a in ok] or [-1])
        calls_w = n("calls")
        q = n("q_total"); v = n("v_total"); vt = n("v_toolsig")
        s = {"mode": mode, "cell": cell_id, "L": c["L"], "d": c["d"], "g": c["g"], "r": c["r"], "method": method,
             "runs": len(rows), "runs_ok": len(ok), "runs_missing": len(rows) - len(ok),
             "calls_compared": calls_total, "calls_matched": match, "calls_mismatched": na("mismatch_calls"),
             "verdict_agreement": ("%.6f" % (match / calls_total)) if calls_total else "",
             "count_diff_abs_sum": na("count_diff_abs"),
             "runs_count_diff_nonzero": sum(1 for _r, a in ok if int(a["count_diff_abs"]) != 0),
             "runs_script_equal": sum(1 for _r, a in ok if a["script_equal"] == "True"),
             "runs_log_equal_direct": sum(1 for _r, a in ok if a["log_equal_direct"] == "True") if mode not in ("direct", "diag_tuf_reuse") else "",
             "N1_max": n1max, "L_plus_d": c["L"] + c["d"], "N1_lt_L_plus_d": n1max < c["L"] + c["d"],
             "N1_le_Delta": n1max <= cfg["consts"]["Delta"],
             "N2": ("%.6f" % (n("normal_err") / n("normal"))) if n("normal") else "",
             "normal_calls": n("normal"), "normal_err": n("normal_err"),
             "N3_full_per1000": ("%.4f" % ((q + v) / calls_w * 1000)) if calls_w else "",
             "N3_core_per1000": ("%.4f" % ((q + v - vt) / calls_w * 1000)) if calls_w else "",
             "queries": q, "verifications": v, "v_toolsig": vt, "calls_after_warmup": calls_w,
             "held": n("held"), "wrongful_rev_blocks": n("wrongful_rev_blocks"),
             "forward_ok": n("forward_ok"), "forward_err": n("forward_err"),
             "hash_mismatch": sum(int(r["hash_mismatch"] or 0) for r, _a in ok)}
        summ.append(s)
    SUM_COLS = list(summ[0].keys()) if summ else []
    write_text(os.path.join(OUT, "summary.csv"), csv_text(SUM_COLS, summ))
    write_verdict(cfg, summ, present, alldet, log)


def write_verdict(cfg, summ, present, alldet, log):
    gate = cfg["gate_methods"]
    lines = ["# P7-E008 verdict (generated by run.py from summary.csv / agreement.csv; no hand-written numbers)", ""]
    lines.append("Success criteria (02_설계.md 8절 P7-E008 row, 2절 H6): verdict agreement 100% · N3 count difference 0 · "
                 "N1 < L + d (gate methods P, P_od, P_q). Tolerance 0 (7절 249행).")
    lines.append("")
    overall = {}
    for mode in present:
        rows = [s for s in summ if s["mode"] == mode]
        diag = mode.startswith("diag")
        tot = sum(s["calls_compared"] for s in rows)
        mt = sum(s["calls_matched"] for s in rows)
        cd = sum(s["count_diff_abs_sum"] for s in rows)
        miss = sum(s["runs_missing"] for s in rows)
        runs = sum(s["runs"] for s in rows)
        n1_ok = all(s["N1_lt_L_plus_d"] for s in rows if s["method"] in gate)
        n1_rows = [s for s in rows if s["method"] in gate]
        crit = (tot > 0 and mt == tot and cd == 0 and n1_ok and miss == 0)
        overall[mode] = crit
        lines.append("## mode `%s`%s" % (mode, " (diagnostic, not a result)" if diag else ""))
        lines.append("")
        lines.append("- %s" % cfg["modes"][mode]["what"])
        lines.append("- runs %d (missing %d) · calls compared %d · matched %d · mismatched %d · |N3 count diff| sum %d" % (
            runs, miss, tot, mt, tot - mt, cd))
        lines.append("- N1 < L + d for every gate-method row: %s (%s)" % (
            n1_ok, ", ".join("%s/%s N1max %d < %d" % (s["cell"], s["method"], s["N1_max"], s["L_plus_d"]) for s in n1_rows)))
        if not diag:
            lines.append("- **H6 criteria met in this mode: %s**" % crit)
        lines.append("")
        lines.append("| cell | method | runs ok | calls | mismatched | agreement | |count diff| | N1 max | L+d | N2 | N3-full/1000 | log = direct |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for s in rows:
            lines.append("| %s | %s | %d/%d | %d | %d | %s | %d | %d | %d | %s | %s | %s |" % (
                s["cell"], s["method"], s["runs_ok"], s["runs"], s["calls_compared"], s["calls_mismatched"],
                s["verdict_agreement"], s["count_diff_abs_sum"], s["N1_max"], s["L_plus_d"], s["N2"],
                s["N3_full_per1000"], s["runs_log_equal_direct"]))
        lines.append("")
    lines.append("## Mismatch rows (agreement_detail.csv)")
    lines.append("")
    lines.append("- total mismatched call rows: %d" % len(alldet))
    by = {}
    for d in alldet:
        by.setdefault((d["mode"], d["method"]), 0)
        by[(d["mode"], d["method"])] += 1
    for k in sorted(by):
        lines.append("  - %s / %s: %d" % (k[0], k[1], by[k]))
    lines.append("")
    main_modes = [m for m in present if not m.startswith("diag")]
    allok = all(overall[m] for m in main_modes) and bool(main_modes)
    lines.append("## Overall")
    lines.append("")
    lines.append("- modes run: %s" % ", ".join(present))
    lines.append("- H6 criteria met in every non-diagnostic mode: **%s**" % allok)
    lines.append("- If not met: see README '불일치 분석'. A mismatch that remains after cause analysis is a Stop signal "
                 "(8절 P7-E008 row).")
    write_text(os.path.join(OUT, "verdict.md"), "\n".join(lines) + "\n")
    log("verdict: H6 criteria met in every non-diagnostic mode run (%s): %s" % (", ".join(main_modes), allok))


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
        log = Logger(os.path.join(OUT, "log.txt"))
    if args.seeds or args.out:
        log("SMOKE: --seeds %s --out %s (not a design run)" % (args.seeds, args.out))
    log("P7-E008 start %s (wall-clock bookkeeping only; not used by any metric or verdict)" % datetime.now().isoformat(timespec="seconds"))
    log("run.py sha256 %s" % sha_file(os.path.abspath(__file__)))
    log("config.yaml sha256 %s" % sha_file(cfg_path))
    for root, _dirs, files in os.walk(os.path.join(CODE)):
        for f in sorted(files):
            if f.endswith(".py"):
                p = os.path.join(root, f)
                log("code %s sha256 %s" % (os.path.relpath(p, HERE).replace("\\", "/"), sha_file(p)))
    log("python %s" % sys.version.replace("\n", " "))
    from freshgate import canon
    probe = [chr(c) for c in range(0, 0x300)] + [" ", "﻿", "\U0001f600", "a\"b\\c\n\t"]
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
        log("P7-E008 end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))


if __name__ == "__main__":
    main()
