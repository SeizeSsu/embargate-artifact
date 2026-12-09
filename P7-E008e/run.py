#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E008e: (b+) simulator timestamp-expiry model correction (user decision P7-26 = A).

Design 02_설계.md 8절 P7-E008e row (282행), 6절 (b+) row R-TUF (216행), 7절 tolerance 0. Interpretation items
E8e-01..E8e-09 are fixed in README.md before the run.

No implementation run. For every run of P7-E008d (part D: D06/D16) and P7-E008b (part G: G05..G16) this script
  1. reads the implementation K8 log from the run's jsonl.gz bundle (sha256 checked; read only),
  2. runs the corrected simulator (sims/sim_e004b.py: (b+) rejects an expired new timestamp on arrival) and the
     reference simulator of that run (P7-E008d sims for D, P7-E011 sims for G; read only, no bytecode written),
  3. rebuilds the agreement row with compare() / extras() copied verbatim from P7-E008d run.py (lines 58-84,
     87-125, 127-221, 384-398 of that file), and adds the expiry-event columns (E8e-02),
  4. writes results.csv, agreement.csv, agreement_detail.csv, summary.csv and verdict.md (no hand-written numbers).

Usage: PYTHONUTF8=1 ../P7-E008/_env/venv/Scripts/python.exe -B run.py --config config.yaml
Logical integer ticks only.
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
from datetime import datetime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = HERE
CODE = os.path.join(HERE, "code")
sys.path.insert(0, CODE)

from freshgate import evlog  # noqa: E402
from freshgate.harness import host_projection  # noqa: E402
from freshgate.script import Script  # noqa: E402

# ======== verbatim from P7-E008d/run.py (sha256 832194fcb76f...) lines 58-84 ========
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


# ======== verbatim from P7-E008d/run.py lines 87-125 ========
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


# ======== verbatim from P7-E008d/run.py lines 127-221 ========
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


# ======== verbatim from P7-E008d/run.py lines 384-398 ========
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


# ======== P7-E008e code ========
X_EXP = ["impl_ts_expired_all", "sim_ts_expired_all", "d_ts_expired_all"]      # E8e-02
AGR_COLS_E8E = AGR_COLS + X_EXP + ["log_equal_direct_synth"]                   # E8e-04a
RES_COLS_E8E = ["part", "mode", "cell", "method", "seed", "status", "log_sha256",
                "impl_q_total", "impl_v_total", "impl_q_ts", "impl_q_snap", "impl_q_targets",
                "impl_v_ts", "impl_v_snap", "impl_v_targets", "impl_N1_run",
                "sim_q_total", "sim_v_total", "sim_q_ts", "sim_q_snap", "sim_q_targets",
                "sim_v_ts", "sim_v_snap", "sim_v_targets", "sim_N1_run",
                "n_calls", "mismatch_calls", "count_diff_abs", "d_reuse_ts", "d_reuse_snap",
                "impl_ts_expired_all", "sim_ts_expired_all", "d_ts_expired_all",
                "impl_reread_equal_base", "sim_digest", "sim_digest_ref", "sim_equal_ref",
                "agr_line_equal_base", "e011_agreement_equal",
                "log_equal_direct_source", "log_equal_direct_synth"]          # E8e-04a
DEC_MAP = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"), "reject": ("REJECT", "timeout")}   # = simref.py


def P(rel):
    return os.path.normpath(os.path.join(HERE, rel))


def check_sha(path, want, what):
    got = sha_file(path)
    if got != want:
        raise RuntimeError("STOP: sha256 of %s (%s) is %s, config says %s" % (what, path, got, want))


def load_sim(path, sha, name, expect_expiry):
    check_sha(path, sha, "simulator " + name)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.RTUF = True
    mod.RTUF_CLAUSE2 = True
    if expect_expiry:
        if getattr(mod, "TS_EXPIRY", None) is not True:
            raise RuntimeError("STOP: %s has no TS_EXPIRY = True" % path)
    elif hasattr(mod, "TS_EXPIRY") and name.startswith("ref_"):
        raise RuntimeError("STOP: reference simulator %s has TS_EXPIRY" % path)
    return mod


def sim_run(mod, method, cell, consts, seed, W):
    """Same reading as P7-E008d code/simref.py SimRef.run (README E8e-04), plus a digest and the expiry counter."""
    cp = {"L": cell["L"], "d": cell["d"], "r": cell["r"], "p_late": cell["p_late"], "dist": cell["dist"],
          "Delta": consts["Delta"], "rho": consts["rho"], "T": consts["T"], "warm": consts["warm"],
          "g": cell["g"], "late_max_mult": cell["late_max_mult"]}
    wl = mod.gen_workload(seed, W, cell["g"])
    sim = mod.Sim(method, cp, wl, seed)
    out = sim.run()
    per_call = {}
    for h in range(len(sim.calls)):
        for idx, c in enumerate(sim.calls[h]):
            verdict, reason = DEC_MAP[c["dec"]]
            per_call[(h, idx)] = {"first": "DEFER" if c.get("entered_hold") else verdict,
                                  "final": verdict, "reason": reason, "at": c["at"], "call_t": c["t"]}
    blob = json.dumps({"out": out, "calls": sim.calls}, sort_keys=True, default=repr, separators=(",", ":"))
    digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    expired = getattr(sim, "_ts_expired_all") if hasattr(type(sim), "_ts_expired_all") else ""
    return wl, out, per_call, digest, expired


def read_bundle(path):
    """jsonl.gz bundle of P7-E008b/d run_mode(): header line {ev: run, ..., log_sha256} then that run's log."""
    with open(path, "rb") as fh:
        data = gzip.decompress(fh.read())
    lines = data.split(b"\n")
    if lines and lines[-1] == b"":
        lines = lines[:-1]
    runs = {}
    cur = None
    buf = []
    for line in lines:
        d = json.loads(line)
        if d.get("ev") == "run" and "log_sha256" in d and "mode" in d:
            if cur is not None:
                runs[cur["seed"]] = (cur, b"".join(buf))
            cur, buf = d, []
        else:
            buf.append(line + b"\n")
    if cur is not None:
        runs[cur["seed"]] = (cur, b"".join(buf))
    for seed, (hdr, lb) in runs.items():
        if hashlib.sha256(lb).hexdigest() != hdr["log_sha256"]:
            raise RuntimeError("STOP: log sha256 mismatch in %s seed %s" % (path, seed))
    return runs


def part_cells(pc, base_cfg):
    cells = {}
    for cid, c in base_cfg["cells"].items():
        c = dict(c)
        if "late_max_mult" not in c:
            if pc["late_max_mult_default"] is None:
                raise RuntimeError("STOP: cell %s has no late_max_mult" % cid)
            c["late_max_mult"] = pc["late_max_mult_default"]          # E8e-06
        cells[cid] = c
    return cells


def summarize(pname, mode, cid, cell, method, ok, n_plan):
    bp = method == "b_plus"
    na = lambda k: sum(i0(a[k]) for _r, a in ok)  # noqa: E731
    calls = na("n_calls"); match = na("match_calls")
    e011 = [r["e011_agreement_equal"] for r, _a in ok if r["e011_agreement_equal"] != ""]
    return {"part": pname, "mode": mode, "cell": cid, "L": cell["L"], "d": cell["d"], "g": cell["g"], "r": cell["r"],
            "p_late": cell["p_late"], "late_max_mult": cell["late_max_mult"], "method": method,
            "runs_planned": n_plan, "runs": len(ok),
            "calls_compared": calls, "calls_matched": match, "calls_mismatched": na("mismatch_calls"),
            "verdict_agreement": ("%.6f" % (match / calls)) if calls else "",
            "count_diff_abs_sum": na("count_diff_abs"),
            "runs_count_diff_nonzero": sum(1 for _r, a in ok if int(a["count_diff_abs"]) != 0),
            "rtuf_reuse_diff_abs_sum": sum(abs(i0(a["d_reuse_ts"])) + abs(i0(a["d_reuse_snap"])) for _r, a in ok) if bp else "",
            "impl_ts_expired_sum": na("impl_ts_expired_all") if bp else "",
            "sim_ts_expired_sum": na("sim_ts_expired_all") if bp else "",
            "ts_expired_diff_abs_sum": sum(abs(i0(a["d_ts_expired_all"])) for _r, a in ok) if bp else "",
            "runs_script_equal": sum(1 for _r, a in ok if a["script_equal"] is True),
            "runs_log_equal_direct": sum(1 for _r, a in ok if a["log_equal_direct"] in (True, "True")) if mode != "direct" else "",
            "log_equal_direct_source": ok[0][0]["log_equal_direct_source"] if (ok and mode != "direct") else "",   # E8e-04a
            "runs_sim_equal_ref": sum(1 for r, _a in ok if r["sim_equal_ref"]),
            "runs_agr_line_equal_base": sum(1 for r, _a in ok if r["agr_line_equal_base"]),
            "runs_impl_reread_equal_base": sum(1 for r, _a in ok if r["impl_reread_equal_base"]),
            "runs_e011_agreement_equal": sum(1 for x in e011 if x) if e011 else ""}


def run_part(cfg, pname, log, simnew, sum_rows, res_rows, agr_rows, det_rows):
    pc = cfg["parts"][pname]
    base_dir = P(pc["base_dir"])
    for k in ("base_config", "agreement", "results", "logs_sha256"):
        check_sha(P(pc[k]), pc[k + "_sha256"], "part %s %s" % (pname, k))
    if "e011_agreement" in pc:
        check_sha(P(pc["e011_agreement"]), pc["e011_agreement_sha256"], "part G e011_agreement")
    bcfg = load_config(P(pc["base_config"]))
    cells = part_cells(pc, bcfg)
    W = bcfg["workload"]; consts = bcfg["consts"]; n_rev = W["n_revocations"]
    R = pc["ref_sims"]
    ref = {"e004b": load_sim(P(R["e004b"]), R["e004b_sha256"], "ref_%s_e004b" % pname, False),
           "e006": load_sim(P(R["e006"]), R["e006_sha256"], "ref_%s_e006" % pname, False)}
    log("part %s: base %s, reference simulators %s (%s...) / %s (%s...)" % (
        pname, pc["base_dir"], R["e004b"], R["e004b_sha256"][:12], R["e006"], R["e006_sha256"][:12]))
    use = cfg["simulators"]["use"]
    bundles = {}
    with open(P(pc["logs_sha256"]), encoding="utf-8") as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln:
                continue
            sha, rel = ln.split("  ", 1)
            p = os.path.join(base_dir, rel)
            check_sha(p, sha, "log bundle")
            tag = rel.split("/")[1]
            mode = tag.split("__")[0]
            fn = os.path.basename(rel)[:-len(".jsonl.gz")]
            cid, method = fn.split("_", 1)
            if (mode, cid, method) in bundles:
                raise RuntimeError("duplicate bundle %r" % ((mode, cid, method),))
            bundles[(mode, cid, method)] = p
    log("part %s: %d log bundles, sha256 equal to %s" % (pname, len(bundles), pc["logs_sha256"]))
    base_res = {}
    with open(P(pc["results"]), encoding="utf-8", newline="") as fh:
        rdr = csv.DictReader(fh)
        base_res_cols = rdr.fieldnames
        for r in rdr:
            base_res[(r["mode"], r["cell"], r["method"], r["seed"])] = r
    agr_hdr_line, base_agr = raw_lines(P(pc["agreement"]))
    base_agr_cols = next(csv.reader([agr_hdr_line]))
    led_pos = base_agr_cols.index("log_equal_direct")
    base_led = {k: next(csv.reader([ln]))[led_pos] for k, ln in base_agr.items()}     # E8e-04a
    e011 = {}
    if "e011_agreement" in pc:
        with open(P(pc["e011_agreement"]), encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if r["variant"] == pc["e011_variant"]:
                    e011[(r["cell"], r["seed"])] = r
    e011_cols = [c for c in E8_AGR_COLS if c not in ("mode", "log_equal_direct")] + \
        ["impl_reuse_ts", "sim_reuse_ts", "impl_reuse_snap", "sim_reuse_snap", "impl_reuse_ts_all",
         "sim_reuse_ts_all", "impl_reuse_snap_all", "sim_reuse_snap_all", "d_reuse_ts", "d_reuse_snap"]
    reread_cols = [c for c in base_res_cols if c not in ("mode", "cell", "L", "d", "g", "r", "p_late", "method",
                                                         "seed", "status", "attempts", "mcp_lists",
                                                         "registry_requests", "hash_mismatch")]
    log("part %s: implementation re-read columns compared with base results.csv: %d" % (pname, len(reread_cols)))
    simcache = {}
    for cid in list(bcfg["cells"]):
        cell = cells[cid]
        for method in bcfg["methods"]:
            modes = [m for m in bcfg["mode_order"] if (m, cid, method) in bundles]
            if not modes:
                continue
            if "direct" not in modes:
                raise RuntimeError("no direct bundle for %s %s" % (cid, method))
            loaded = {m: read_bundle(bundles[(m, cid, method)]) for m in modes}
            direct_rows = {}
            for mode in modes:
                runs = loaded[mode]
                ok_runs = []
                for seed in bcfg["seeds"]:
                    if seed not in runs:
                        raise RuntimeError("STOP: run missing in bundle %s %s %s seed %d" % (mode, cid, method, seed))
                    hdr, lb = runs[seed]
                    key = (mode, cid, method, str(seed))
                    if base_res[key]["log_sha256"] != hdr["log_sha256"]:
                        raise RuntimeError("STOP: log sha256 differs from base results.csv: %r" % (key,))
                    rows = evlog.read_jsonl(lb)
                    if mode == "direct":
                        direct_rows[seed] = rows
                    sk = (cid, method, seed)
                    if sk not in simcache:
                        mod = simnew[use[method]]
                        wl, s_out, s_calls, dg, ex = sim_run(mod, method, cell, consts, seed, W)
                        _w2, _o2, _c2, dg_ref, _e2 = sim_run(ref[use[method]], method, cell, consts, seed, W)
                        simcache[sk] = (wl, s_out, s_calls, dg, ex, dg_ref)
                    wl, s_out, s_calls, dg, ex, dg_ref = simcache[sk]
                    script_equal = Script(seed, W, cell["g"]).same_as_sim(wl)
                    drows = None if mode == "direct" else direct_rows[seed]
                    met, a, det, final = compare(mode, cid, method, seed, rows, s_out, s_calls, script_equal,
                                                 n_rev, consts, drows)
                    x, ag = extras(method, rows, final, met, s_out, s_calls, consts["warm"])
                    a.update(ag)
                    # E8e-04a (added after run 1, README): in sdk_ref the base run compared against a direct run
                    # built with the sdk_ref catalogue (P7-E008d run.py 303-307), which no stored log holds and
                    # which cannot be rebuilt without running the implementation. The recomputed value (against the
                    # synthetic-catalogue direct log) is kept in log_equal_direct_synth; log_equal_direct is taken
                    # from the base agreement.csv row. Simulator-side columns are unaffected.
                    a["log_equal_direct_synth"] = a["log_equal_direct"]
                    led_src = "recomputed"
                    if mode == "sdk_ref":
                        a["log_equal_direct"] = base_led[key]
                        led_src = "base"
                    if method == "b_plus":
                        ie = sum(1 for r in rows if r["ev"] == "misc" and r.get("what") == cfg["expiry_event"])
                        a["impl_ts_expired_all"] = ie
                        a["sim_ts_expired_all"] = ex
                        a["d_ts_expired_all"] = ie - ex
                    mine = dict(met)
                    mine.update(x)
                    mine["log_rows"] = lb.count(b"\n")
                    mine["log_sha256"] = hdr["log_sha256"]
                    br = base_res[key]
                    reread_eq = all(str(mine.get(c, "")) == br[c] for c in reread_cols)
                    agr_eq = csv_line(base_agr_cols, a) == base_agr.get(key)
                    e011_eq = ""
                    if e011 and method == "b_plus" and mode == "direct" and cid in pc["e011_cells"]:
                        er = e011.get((cid, str(seed)))
                        e011_eq = er is not None and all(str(a[c]) == er[c] for c in e011_cols)
                    agr_rows.append(dict(a, part=pname))
                    for dd in det:
                        det_rows.append(dict(dd, part=pname))
                    rr = {"part": pname, "mode": mode, "cell": cid, "method": method, "seed": seed, "status": "ok",
                          "log_sha256": hdr["log_sha256"], "n_calls": a["n_calls"],
                          "mismatch_calls": a["mismatch_calls"], "count_diff_abs": a["count_diff_abs"],
                          "d_reuse_ts": a.get("d_reuse_ts", ""), "d_reuse_snap": a.get("d_reuse_snap", ""),
                          "impl_ts_expired_all": a.get("impl_ts_expired_all", ""),
                          "sim_ts_expired_all": a.get("sim_ts_expired_all", ""),
                          "d_ts_expired_all": a.get("d_ts_expired_all", ""),
                          "impl_reread_equal_base": reread_eq, "sim_digest": dg, "sim_digest_ref": dg_ref,
                          "sim_equal_ref": dg == dg_ref, "agr_line_equal_base": agr_eq,
                          "e011_agreement_equal": e011_eq,
                          "log_equal_direct_source": led_src,
                          "log_equal_direct_synth": a["log_equal_direct_synth"]}
                    for c in ("q_total", "v_total", "q_ts", "q_snap", "q_targets", "v_ts", "v_snap", "v_targets",
                              "N1_run"):
                        rr["impl_" + c] = met[c]
                        rr["sim_" + c] = s_out[c]
                    res_rows.append(rr)
                    ok_runs.append((rr, a))
                s = summarize(pname, mode, cid, cell, method, ok_runs, len(bcfg["seeds"]))
                sum_rows.append(s)
                log("part %s %-7s %s %-6s runs %d  calls %d  mismatched %d  |count diff| %d  |reuse diff| %s  "
                    "expired impl %s sim %s  sim=ref %d/%d  agr line=base %d/%d  impl reread=base %d/%d%s" % (
                        pname, mode, cid, method, s["runs"], s["calls_compared"], s["calls_mismatched"],
                        s["count_diff_abs_sum"], s["rtuf_reuse_diff_abs_sum"], s["impl_ts_expired_sum"],
                        s["sim_ts_expired_sum"], s["runs_sim_equal_ref"], s["runs"], s["runs_agr_line_equal_base"],
                        s["runs"], s["runs_impl_reread_equal_base"], s["runs"],
                        ("  e011 equal %s/%d" % (s["runs_e011_agreement_equal"], s["runs"]))
                        if s["runs_e011_agreement_equal"] != "" else ""))
            del loaded, direct_rows


def write_verdict(cfg, summ, det_rows, log):
    L = ["# P7-E008e verdict (generated by run.py from summary.csv; no hand-written numbers)", "",
         "Success criteria (02_설계.md 8절 P7-E008e row, P7-26 = A; README E8e-07), all required. Tolerance 0.", ""]
    D = [s for s in summ if s["part"] == "D"]
    G = [s for s in summ if s["part"] == "G"]
    allruns = lambda rows, k: all(s[k] == s["runs"] == s["runs_planned"] for s in rows)  # noqa: E731
    dbp = [s for s in D if s["method"] == "b_plus"]
    dnb = [s for s in D if s["method"] != "b_plus"]
    c = {}
    c["D (b+) count diff 0"] = sum(s["count_diff_abs_sum"] for s in dbp) == 0
    c["D (b+) R-TUF reuse diff 0"] = sum(s["rtuf_reuse_diff_abs_sum"] for s in dbp) == 0
    c["D verdict agreement 100% (all methods, modes)"] = all(s["calls_mismatched"] == 0 and s["calls_compared"] > 0 for s in D)
    c["D all runs present"] = all(s["runs"] == s["runs_planned"] for s in D)
    c["D non-(b+) simulator output = P7-E008d simulator (byte)"] = allruns(dnb, "runs_sim_equal_ref")
    c["D non-(b+) agreement line = P7-E008d agreement.csv (byte)"] = allruns(dnb, "runs_agr_line_equal_base")
    c["D non-(b+) count diff 0"] = sum(s["count_diff_abs_sum"] for s in dnb) == 0
    c["D implementation log re-read = P7-E008d results.csv"] = allruns(D, "runs_impl_reread_equal_base")
    g = {}
    gbp = [s for s in G if s["method"] == "b_plus"]
    g["G simulator expiry events 0"] = sum(s["sim_ts_expired_sum"] for s in gbp) == 0
    g["G implementation expiry events 0"] = sum(s["impl_ts_expired_sum"] for s in gbp) == 0
    g["G simulator output = P7-E011 simulator, every method (byte)"] = allruns(G, "runs_sim_equal_ref")
    g["G agreement line = P7-E008b agreement.csv (byte)"] = allruns(G, "runs_agr_line_equal_base")
    g["G (b+) G05..G15 direct = P7-E011 agreement rtuf rows"] = all(
        s["runs_e011_agreement_equal"] == s["runs"] for s in G if s["runs_e011_agreement_equal"] != "")
    g["G implementation log re-read = P7-E008b results.csv"] = allruns(G, "runs_impl_reread_equal_base")
    L.append("## Part D (P7-E008d diagnostic cells D06 / D16)")
    L.append("")
    for k, v in c.items():
        L.append("- %s: **%s**" % (k, v))
    L.append("")
    L.append("| mode | cell | method | runs | calls | mismatched | agreement | count diff | reuse diff | expired impl / sim | sim = E008d sim | agr line = E008d |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for s in D:
        L.append("| %s | %s | %s | %d/%d | %d | %d | %s | %d | %s | %s / %s | %d/%d | %d/%d |" % (
            s["mode"], s["cell"], s["method"], s["runs"], s["runs_planned"], s["calls_compared"], s["calls_mismatched"],
            s["verdict_agreement"], s["count_diff_abs_sum"], s["rtuf_reuse_diff_abs_sum"], s["impl_ts_expired_sum"],
            s["sim_ts_expired_sum"], s["runs_sim_equal_ref"], s["runs"], s["runs_agr_line_equal_base"], s["runs"]))
    L.append("")
    L.append("(b+) rows: 'sim = E008d sim' and 'agr line = E008d' are expected to be below 30 exactly where the corrected "
             "simulator saw an expired timestamp (results.csv sim_ts_expired_all > 0). Not criteria.")
    L.append("")
    L.append("## Part G (P7-E008b general cells, extra check)")
    L.append("")
    for k, v in g.items():
        L.append("- %s: **%s**" % (k, v))
    L.append("")
    L.append("| mode | cell | method | runs | calls | mismatched | count diff | expired impl / sim | sim = E011 sim | agr line = E008b | = E011 rtuf |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for s in G:
        L.append("| %s | %s | %s | %d/%d | %d | %d | %d | %s / %s | %d/%d | %d/%d | %s |" % (
            s["mode"], s["cell"], s["method"], s["runs"], s["runs_planned"], s["calls_compared"], s["calls_mismatched"],
            s["count_diff_abs_sum"], s["impl_ts_expired_sum"], s["sim_ts_expired_sum"], s["runs_sim_equal_ref"],
            s["runs"], s["runs_agr_line_equal_base"], s["runs"], s["runs_e011_agreement_equal"]))
    L.append("")
    L.append("Note (README E8e-04a, added after run 1): in sdk_ref rows the column log_equal_direct is copied from the "
             "base agreement.csv (the base run's in-process direct reference used the sdk_ref catalogue and is not stored); "
             "every other column of the line is recomputed. Run 1 outputs (line check without this rule) are kept in "
             "run1_2026-11-16T1632/.")
    L.append("")
    L.append("## Mismatch rows (agreement_detail.csv)")
    L.append("")
    L.append("- total mismatched call rows: %d" % len(det_rows))
    L.append("")
    dok = all(c.values())
    gok = all(g.values())
    L.append("## Overall")
    L.append("")
    L.append("- part D criteria: **%s**" % ("MET" if dok else "NOT MET"))
    L.append("- part G check: **%s**" % ("SAME as P7-E008b / P7-E011" if gok else "DIFFERS -> E011 re-judgement needed"))
    if dok and gok:
        res = "MET"
    elif dok:
        res = "PART D MET; part G differs -> E011 re-judgement needed (not a failure of part D)"
    else:
        res = "NOT MET"
    L.append("- **P7-E008e result: %s**" % res)
    write_text(os.path.join(OUT, "verdict.md"), "\n".join(L) + "\n")
    log("verdict: part D %s, part G %s -> %s" % (dok, gok, res))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    args = ap.parse_args()
    cfg = load_config(os.path.join(HERE, args.config))
    log = Logger(os.path.join(OUT, "log.txt"))
    log("P7-E008e start %s (wall clock, record only)" % datetime.now().isoformat(timespec="seconds"))
    log("python %s; config %s sha256 %s" % (sys.version.split()[0], args.config, sha_file(os.path.join(HERE, args.config))))
    log("run.py sha256 %s" % sha_file(os.path.abspath(__file__)))
    S = cfg["simulators"]
    simnew = {"e004b": load_sim(P(S["e004b"]), S["e004b_sha256"], "e8e_e004b", True),
              "e006": load_sim(P(S["e006"]), S["e006_sha256"], "e8e_e006", False)}
    log("corrected simulators: sims/sim_e004b.py sha256 %s (RTUF %s, RTUF_CLAUSE2 %s, TS_EXPIRY %s); "
        "sims/sim_e006.py sha256 %s (unchanged copy)" % (S["e004b_sha256"], simnew["e004b"].RTUF,
                                                         simnew["e004b"].RTUF_CLAUSE2, simnew["e004b"].TS_EXPIRY,
                                                         S["e006_sha256"]))
    sum_rows, res_rows, agr_rows, det_rows = [], [], [], []
    for pname in cfg["part_order"]:
        run_part(cfg, pname, log, simnew, sum_rows, res_rows, agr_rows, det_rows)
    write_text(os.path.join(OUT, "results.csv"), csv_text(RES_COLS_E8E, res_rows))
    write_text(os.path.join(OUT, "agreement.csv"), csv_text(["part"] + AGR_COLS_E8E, agr_rows))
    write_text(os.path.join(OUT, "agreement_detail.csv"), csv_text(["part"] + DET_COLS, det_rows))
    write_text(os.path.join(OUT, "summary.csv"), csv_text(list(sum_rows[0].keys()), sum_rows))
    log("written: results.csv %d rows, agreement.csv %d rows, agreement_detail.csv %d rows, summary.csv %d rows" % (
        len(res_rows), len(agr_rows), len(det_rows), len(sum_rows)))
    for pname in cfg["part_order"]:
        pc = cfg["parts"][pname]
        for k in ("base_config", "agreement", "results", "logs_sha256"):
            check_sha(P(pc[k]), pc[k + "_sha256"], "part %s %s (end of run)" % (pname, k))
    log("input files: sha256 unchanged at end of run")
    write_verdict(cfg, sum_rows, det_rows, log)
    log("P7-E008e end %s" % datetime.now().isoformat(timespec="seconds"))


if __name__ == "__main__":
    main()
