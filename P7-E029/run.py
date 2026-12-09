#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E029 (B08): near-duplicate republication -- EmbarGate (P_fix) and mitigations M1 / M2 on the chained simulator.

Registration: 연구/P7_MCP도구신선도/01_B08_사전등록.md v1 (commit f1b0777c) 0절 · 3절 · 5–8절; decisions #ND-1 A ·
#ND-2 B · #ND-3 A · #ND-4 A · #ND-5 A. Design 02_설계.md 끝 절 "설계 v1.4 (2026-12-09)".

Parts (single process, fixed order):
  P0   string check of add_evasion (sim_e018 141-157 vs P7-E006/run.py 152-168)
  I-1  add_evasion(offset 1) of sims/sim_e029.py == add_evasion of sims/sim_e018.py (byte copy), seeds 1-200
  R1   sim_e029 with evasion off: G13 · G15 x {P_fix, e, P} x seeds 1-200 == P7-E018 results.csv part S rows (bytes)
  S    9 cells x 14 methods x seeds 1-200 (B08 3-2, 3-3)
  R2   S rows of E-r{0,60,300} ND-x x {P, c1, c2, d} in P7-E006 results.csv format == P7-E006 rows (bytes)
  Q    P7-E006 run.py + config.yaml byte copies (run_e006.py, config_e006.yaml) rerun -> partQ/; R3 = sha256 of
       results.csv · summary.csv · ci.csv · verdict.json equal to P7-E006
  A    summary · bootstrap CI · paired comparison with EF · invariants I-2..I-6 · H8 · H9 · H10 (simulation side) · H11
Logical integer ticks only; wall-clock stamps in log.txt are bookkeeping and enter no metric or verdict.
Usage: python -B run.py --config config.yaml      (Python 3.10.11 + numpy 2.2.6 for the bootstrap; no install)
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import subprocess  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
N_HOSTS = 10
DEC_MAP = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"), "reject": ("REJECT", "timeout")}


# ----------------------------------------------------------------- helpers
def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    with open(p, "rb") as fh:
        return sha_bytes(fh.read())


def P(rel):
    return os.path.normpath(os.path.join(HERE, rel))


def load_mod(name, rel, sha):
    path = P(rel)
    got = sha_file(path)
    if got != sha:
        raise RuntimeError("%s sha256 %s != config %s" % (path, got, sha))
    spec = importlib.util.spec_from_file_location("p7e029_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def q_near(vals, q):
    """nearest rank: index max(0, ceil(q n) - 1) of the sorted values (B06 0절 / E018 q_near); None if empty."""
    if not vals:
        return None
    v = sorted(vals)
    return v[max(0, math.ceil(q * len(v)) - 1)]


def csv_line(row):
    """P7-E006 / E003 formatting: csv.writer default dialect (CRLF)."""
    buf = io.StringIO()
    csv.writer(buf).writerow(row)
    return buf.getvalue()


class Logger:
    def __init__(self, path):
        self.fh = open(path, "w", encoding="utf-8", newline="\n")

    def __call__(self, msg):
        try:
            print(msg, flush=True)
        except UnicodeEncodeError:
            print(msg.encode("ascii", "backslashreplace").decode("ascii"), flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


# ------------------------------------------------ R1: P7-E018 row format (copied from P7-E018/run.py 94-195, 584-587)
def wl_sha(wl):
    return sha_bytes(json.dumps(wl, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def chain_cp(cp, crn):
    return {"L": cp["L"], "d": cp["d"], "r": cp["r"], "p_late": cp["p_late"], "dist": cp["dist"],
            "Delta": cp["Delta"], "rho": cp["rho"], "T": cp["T"], "warm": cp["warm"], "g": cp["g"],
            "late_max_mult": cp["late_max_mult"], "crn": crn}


def per_call(sim):
    pc = {}
    for h in range(len(sim.calls)):
        for idx, c in enumerate(sim.calls[h]):
            verdict, reason = DEC_MAP[c["dec"]]
            pc[(h, idx)] = {"first": "DEFER" if c.get("entered_hold") else verdict, "final": verdict,
                            "reason": reason, "at": c["at"], "call_t": c["t"], "v": c["v"]}
    return pc


def catchup_stats(ranges, calls):
    lens, chains = [], []
    nhost = 0
    for h in range(N_HOSTS):
        iv = sorted(ranges[h])
        if iv:
            nhost += 1
        cur = None
        for s, a in iv:
            lens.append(a - s)
            if cur is not None and s == cur[1]:
                cur[1] = a
            else:
                if cur is not None:
                    chains.append(cur[1] - cur[0])
                cur = [s, a]
        if cur is not None:
            chains.append(cur[1] - cur[0])
    held_cu = held_cu_to = 0
    for (h, t, held, at, final, reason) in calls:
        if not held or not ranges[h]:
            continue
        if any(t <= a and at >= s for s, a in ranges[h]):
            held_cu += 1
            if final == "REJECT" and reason == "timeout":
                held_cu_to += 1
    return {"range_all": len(lens), "range_hosts": nhost, "range_lens": lens, "chain_lens": chains,
            "held_in_cu": held_cu, "held_in_cu_timeout": held_cu_to}


E18_BASE_KEYS = ["calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "held", "N1_run", "n1_events",
                 "q_total", "v_total", "wrongful_rev_blocks", "revoked_allowed", "q_cert", "q_crl", "v_cert", "v_crl"]
E18_RES_COLS = ["part", "model", "delay", "cell", "late_max_mult", "method", "seed", "status", "attempt"] + E18_BASE_KEYS + \
    ["catchup_queries", "catchup_certs", "range_all", "range_hosts", "range_lens", "chain_lens", "held_in_cu",
     "held_in_cu_timeout"] + ["req_c%d_warm" % c for c in (1, 2, 3, 4, 5)] + ["bytes_c%d_warm" % c for c in (1, 2, 3, 4, 5)] + \
    ["req_other", "bytes_warm", "bytes_all", "epochs", "wl_sha256"]


def e18_metrics(out, sim, pc):
    r = {k: out[k] for k in E18_BASE_KEYS}
    r["catchup_queries"] = out.get("catchup_queries", 0)
    r["catchup_certs"] = out.get("catchup_certs", 0)
    warm = sim.warm
    for c in (1, 2, 3, 4, 5):
        r["req_c%d_warm" % c] = sum(1 for x in sim.x_req if x[1] == c and x[2] >= warm)
        r["bytes_c%d_warm" % c] = sum(x[3] for x in sim.x_req if x[1] == c and x[2] >= warm)
    r["req_other"] = sum(1 for x in sim.x_req if x[1] == 0)
    r["bytes_warm"] = sum(x[3] for x in sim.x_req if x[2] >= warm and x[3] is not None)
    r["bytes_all"] = sum(x[3] for x in sim.x_req if x[3] is not None)
    r["epochs"] = sum(1 for k in range(0, sim.T // sim.L + 1) if warm <= k * sim.L < sim.T)
    calls = [(h, v["call_t"], v["first"] == "DEFER", v["at"], v["final"], v["reason"]) for (h, _i), v in pc.items()]
    st = catchup_stats([[tuple(iv) for iv in sim.x_range[h]] for h in range(N_HOSTS)], calls)
    r.update({"range_all": st["range_all"], "range_hosts": st["range_hosts"],
              "range_lens": ";".join(map(str, st["range_lens"])), "chain_lens": ";".join(map(str, st["chain_lens"])),
              "held_in_cu": st["held_in_cu"], "held_in_cu_timeout": st["held_in_cu_timeout"]})
    return r


def e18_line(r):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["" if r.get(c) is None else r.get(c, "") for c in E18_RES_COLS])
    return buf.getvalue()


# ------------------------------------------------ R2: P7-E006 row format (copied from P7-E006/run.py 930-968)
E6_Q = ["q_cert", "q_status", "q_ts", "q_snap", "q_targets", "q_crl", "q_pp"]
E6_V = ["v_cert", "v_status", "v_ts", "v_snap", "v_targets", "v_crl", "v_pp", "v_toolsig"]
E6_RES_COLS = ["set", "cell", "L", "d", "g", "r", "p_late", "dist", "method", "sub", "seed", "status", "attempts",
               "calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout",
               "upd_normal", "upd_err", "sib_normal", "sib_err", "revoked_calls", "revoked_allowed",
               "N1_run", "n1_events", "q_total", "v_total", "messages"] + E6_Q + E6_V + \
              ["held", "wrongful_rev_blocks", "ev_calls", "ev_allowed", "ev_window_run", "ev_windows"] + \
              ["catchup_queries", "catchup_certs"] + ["q_normal", "q_err", "nq_normal", "nq_err"]


def ms(method):
    return ("c" if method in ("c1", "c2") else method), (method if method in ("c1", "c2") else "-")


def e6_row(cp, method, seed, res, setname, cid):
    meth, sub = ms(method)
    row = [setname, cid, cp["L"], cp["d"], cp["g"], cp["r"], cp["p_late"], cp["dist"], meth, sub, seed,
           res["status"], res["attempts"]]
    row += [res.get(c, "") for c in E6_RES_COLS[len(row):]]
    return row


# ----------------------------------------------------------------- part S
CERT_METHODS = ("P", "P_fix", "e", "EF_M1", "EF_M2r", "EF_M2a", "EF_M2mr", "EF_M2ma", "EF_M1_M2r", "EF_M1_M2mr")
RES_HEAD = ["part", "cell", "nd", "offset", "L", "d", "g", "r", "p_late", "dist", "method", "seed", "status", "attempts"]
RES_MET = ["calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "upd_normal", "upd_err",
           "sib_normal", "sib_err", "revoked_calls", "revoked_allowed", "N1_run", "n1_events", "q_total", "v_total",
           "messages"] + E6_Q + E6_V + \
          ["held", "wrongful_rev_blocks", "ev_calls", "ev_allowed", "ev_window_run", "ev_windows", "catchup_queries",
           "catchup_certs", "q_normal", "q_err", "nq_normal", "nq_err", "q_normal_noev", "q_err_noev", "nd_allow_after",
           "m2hold_q_n", "m2hold_nq_n", "m2hold_q_lens", "m2hold_nq_lens", "v_toolsig_init"]
RES_COLS = RES_HEAD + RES_MET


def run_one(mod, method, cp, W, seed, offset, evasion=True):
    wl = mod.gen_workload(seed, W, cp["g"])
    if evasion:
        wl = mod.add_evasion(wl, offset)
    mod.RTUF = (method == "b_plus")          # (b+) = R-TUF variant (P7-E011 "rtuf": RTUF True, clause 2 on)
    try:
        out = mod.Sim(method, cp, wl, seed).run()
    finally:
        mod.RTUF = False
    return out


def res_row(part, cell, cp, method, seed, status, attempts, out):
    row = {"part": part, "cell": cell, "nd": cp["nd"], "offset": cp["offset"], "L": cp["L"], "d": cp["d"],
           "g": cp["g"], "r": cp["r"], "p_late": cp["p_late"], "dist": cp["dist"], "method": method, "seed": seed,
           "status": status, "attempts": attempts}
    if out is not None:
        for k in RES_MET:
            if k == "v_toolsig_init":
                row[k] = out["_x_v_toolsig_init"]
            elif k == "nd_allow_after" and method not in CERT_METHODS:
                row[k] = "NA"
            else:
                row[k] = out[k]
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=None, help="output directory (default: this folder)")
    ap.add_argument("--seeds", default=None, help="smoke only: comma list overriding config seeds")
    ap.add_argument("--skip-q", action="store_true", help="smoke only: do not rerun part Q")
    args = ap.parse_args()
    out = os.path.abspath(args.out) if args.out else HERE
    os.makedirs(out, exist_ok=True)
    log = Logger(os.path.join(out, "log.txt"))
    log("P7-E029 start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    try:
        _main(args, out, log)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E029 end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E029 end %s" % datetime.now().isoformat(timespec="seconds"))


def write_csv(out, name, cols, rows, crlf=False):
    with open(os.path.join(out, name), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\r\n" if crlf else "\n")
        w.writerow(cols)
        for r in rows:
            if isinstance(r, dict):
                w.writerow(["" if r.get(c) is None else r.get(c, "") for c in cols])
            else:
                w.writerow(r)


def _main(args, out, log):
    import numpy as np
    cfgp = P(args.config)
    cfg = load_config(cfgp)
    smoke = args.seeds is not None
    if smoke:
        cfg["seeds"] = [int(s) for s in args.seeds.split(",")]
        log("SMOKE: seeds overridden by --seeds %s (not a design run)" % args.seeds)
    seeds = cfg["seeds"]
    log("config %s sha256 %s · run.py sha256 %s · python %s · numpy %s" % (
        args.config, sha_file(cfgp), sha_file(os.path.abspath(__file__)), sys.version.split()[0], np.__version__))
    F, I = cfg["files"], cfg["inputs"]
    bad = []
    for k in list(F) + list(I):
        D = F if k in F else I
        if k.endswith("_sha256"):
            continue
        got = sha_file(P(D[k]))
        ok = got == D[k + "_sha256"]
        log("file %s %s sha256 %s (config %s) %s" % (k, D[k], got, D[k + "_sha256"], "OK" if ok else "MISMATCH"))
        if not ok:
            bad.append(k)
    if bad:
        raise RuntimeError("fixed-file sha256 mismatch (B08 0절 무효 사유): %s" % bad)
    sim = load_mod("sim_e029", F["sim_e029"], F["sim_e029_sha256"])
    orig = load_mod("sim_e018", F["sim_e018"], F["sim_e018_sha256"])
    canon = load_mod("canon", F["canon"], F["canon_sha256"])
    sim.ObsSim.cbytes = staticmethod(canon.cbytes)
    W = cfg["workload"]
    C = cfg["consts"]
    inv = []      # (id, where, value, bound, pass)

    # ---------------- P0-2: add_evasion bodies as strings
    def lines(rel, a, b):
        with open(P(rel), encoding="utf-8") as fh:
            return fh.read().split("\n")[a - 1:b]
    p02 = cfg["p0_2"]
    sa = lines(p02["sim_e018"], *p02["sim_e018_lines"])
    sb = lines(p02["e006_run"], *p02["e006_run_lines"])
    p02_ok = sa == sb and sa[0].startswith("def add_evasion")
    log("P0-2 add_evasion sim_e018 %s vs P7-E006 run.py %s: %d vs %d lines, identical %s" % (
        p02["sim_e018_lines"], p02["e006_run_lines"], len(sa), len(sb), p02_ok))

    # ---------------- I-1: offset-1 add_evasion == original
    i1_eq = 0
    for s in seeds:
        wl = orig.gen_workload(s, W, cfg["main_cell"]["g"])
        a = json.dumps(orig.add_evasion(wl), sort_keys=True)
        b = json.dumps(sim.add_evasion(sim.gen_workload(s, W, cfg["main_cell"]["g"]), 1), sort_keys=True)
        i1_eq += int(a == b)
    inv.append(("I-1", "seeds %d-%d g %d" % (seeds[0], seeds[-1], cfg["main_cell"]["g"]), i1_eq, len(seeds),
                i1_eq == len(seeds)))
    log("I-1 add_evasion(offset 1) == original: %d/%d seeds" % (i1_eq, len(seeds)))

    # ---------------- R1
    reg_rows = []
    e18 = {}
    with open(P(I["e018_results"]), encoding="utf-8", newline="") as fh:
        txt = fh.read()
    want_cells = set(c["cell"] for c in cfg["r1"]["cells"])
    for ln in txt.split("\n")[1:]:
        if not ln:
            continue
        f = ln.split(",", 7)
        if f[0] == "S" and f[3] in want_cells:
            e18[(f[3], f[5], int(f[6]))] = ln + "\n"
    r1_n = r1_eq = 0
    blk_a, blk_b = [], []
    for ce in cfg["r1"]["cells"]:
        cp = {"L": C["L"], "d": ce["d"], "g": ce["g"], "r": ce["r"], "p_late": ce["p_late"], "dist": C["dist"],
              "Delta": C["Delta"], "rho": C["rho"], "T": C["T"], "warm": C["warm"], "late_max_mult": ce["late_max_mult"]}
        for method in cfg["r1"]["methods"]:
            for s in seeds:
                wl = sim.gen_workload(s, W, cp["g"])
                so = sim.ObsSim(method, chain_cp(cp, False), wl, s)
                o = so.run()
                rr = e18_metrics(o, so, per_call(so))
                rr.update({"part": "S", "model": "chain", "delay": "seq", "cell": ce["cell"],
                           "late_max_mult": cp["late_max_mult"], "method": method, "seed": s, "status": "ok",
                           "attempt": 1, "wl_sha256": wl_sha(wl)})
                mine = e18_line(rr)
                ref = e18.get((ce["cell"], method, s))
                eq = int(ref == mine)
                r1_n += 1; r1_eq += eq
                blk_a.append(ref or ""); blk_b.append(mine)
                reg_rows.append(["R1", "P7-E018 results.csv part S", ce["cell"], ce["cell"], method, s, eq])
    r1_ok = r1_n == r1_eq and r1_n == len(cfg["r1"]["cells"]) * len(cfg["r1"]["methods"]) * len(seeds)
    log("R1 vs P7-E018 part S (%s x %s x %d seeds): rows %d identical %d; block sha256 E018 %s / E029 %s -> %s" % (
        sorted(want_cells), cfg["r1"]["methods"], len(seeds), r1_n, r1_eq,
        sha_bytes("".join(blk_a).encode()), sha_bytes("".join(blk_b).encode()), "PASS" if r1_ok else "FAIL"))

    # ---------------- part S
    cells = []
    for ce in cfg["cells"]:
        cp = {"L": C["L"], "d": C["d"], "g": C["g"], "r": ce["r"], "p_late": C["p_late"], "dist": C["dist"],
              "Delta": C["Delta"], "rho": C["rho"], "T": C["T"], "warm": C["warm"],
              "late_max_mult": C["late_max_mult"], "nd": ce["nd"], "offset": ce["offset"]}
        cells.append((ce["cell"], ce["kind"], cp))
    methods = cfg["methods"]
    rows = []
    results = {}       # (cell, method, seed) -> out (main values; None if missing)
    n_first_fail = n_retry_ok = n_missing = 0
    total = len(cells) * len(methods) * len(seeds)
    done = 0
    log("part S: %d cells x %d methods x %d seeds = %d runs" % (len(cells), len(methods), len(seeds), total))
    for (cid, kind, cp) in cells:
        for method in methods:
            for s in seeds:
                got = None
                for attempt in (1, 2):
                    try:
                        o = run_one(sim, method, cp, W, s, cp["offset"])
                        got = (o, attempt)
                        break
                    except Exception:
                        log("ERROR S %s %s seed %d attempt %d\n%s" % (cid, method, s, attempt, traceback.format_exc()))
                        rows.append(res_row("S", cid, cp, method, s, "first_fail" if attempt == 1 else "retry_fail",
                                            attempt, None))
                        if attempt == 1:
                            n_first_fail += 1
                if got is None:
                    n_missing += 1
                    results[(cid, method, s)] = None
                else:
                    o, attempt = got
                    o["status"] = "ok" if attempt == 1 else "retry_ok"
                    o["attempts"] = attempt
                    n_retry_ok += int(attempt == 2)
                    rows.append(res_row("S", cid, cp, method, s, o["status"], attempt, o))
                    results[(cid, method, s)] = o
                done += 1
                if done % 2000 == 0 or done == total:
                    log("part S progress %d/%d (%s, wall clock bookkeeping only)" % (
                        done, total, datetime.now().isoformat(timespec="seconds")))
    write_csv(out, "results.csv", RES_COLS, rows)
    log("results.csv rows %d · first-attempt failures %d · retry ok %d · missing %d" % (
        len(rows), n_first_fail, n_retry_ok, n_missing))

    # ---------------- R2 vs P7-E006 results.csv (common columns = E006 results.csv header, P0-4)
    with open(P(I["e006_results"]), encoding="utf-8", newline="") as fh:
        e6lines = fh.read().splitlines(keepends=True)
    e6hdr_ok = e6lines[0] == csv_line(E6_RES_COLS) and e6lines[0].rstrip("\r\n").split(",") == cfg["p0_4_common_columns"]
    e6 = {}
    for ln in e6lines[1:]:
        f = next(csv.reader([ln]))
        e6[(f[1], f[8], f[9], int(f[10]))] = ln
    r2_n = r2_eq = 0
    blk_a, blk_b = [], []
    for (cid, kind, cp) in cells:
        if kind != "main" or cp["nd"] != "x":
            continue
        e6cell = "E-r%d" % cp["r"]
        for method in cfg["r2"]["methods"]:
            meth, sub = ms(method)
            for s in seeds:
                o = results[(cid, method, s)]
                mine = csv_line(e6_row(cp, method, s, o, "evasion", e6cell)) if o is not None else ""
                ref = e6.get((e6cell, meth, sub, s))
                eq = int(ref == mine)
                r2_n += 1; r2_eq += eq
                blk_a.append(ref or ""); blk_b.append(mine)
                reg_rows.append(["R2", "P7-E006 results.csv", e6cell, cid, method, s, eq])
    r2_ok = e6hdr_ok and r2_n == r2_eq and r2_n == 3 * len(cfg["r2"]["methods"]) * len(seeds)
    log("R2 vs P7-E006 (E-r0/60/300 ND-x x %s x %d seeds; columns = E006 header %d, header check %s): rows %d "
        "identical %d; block sha256 E006 %s / E029 %s -> %s" % (
            cfg["r2"]["methods"], len(seeds), len(E6_RES_COLS), e6hdr_ok, r2_n, r2_eq,
            sha_bytes("".join(blk_a).encode()), sha_bytes("".join(blk_b).encode()), "PASS" if r2_ok else "FAIL"))

    # ---------------- part Q: P7-E006 rerun (byte copies), R3
    q = cfg["part_q"]
    qdir = os.path.join(out, q["out_dir"])
    r3_rows = []
    if args.skip_q:
        r3_ok = False
        log("part Q skipped (--skip-q, smoke only)")
    else:
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        cmd = [sys.executable, "-B", P(q["run"]), "--config", q["config"], "--out", qdir]
        log("part Q command: %s (cwd %s)" % (" ".join(cmd), HERE))
        with open(os.path.join(out, "partQ_stdout.txt"), "wb") as fo, \
                open(os.path.join(out, "partQ_stderr.txt"), "wb") as fe:
            rc = subprocess.run(cmd, cwd=HERE, env=env, stdout=fo, stderr=fe).returncode
        log("part Q return code %d" % rc)
        r3_ok = rc == 0
        for nm in q["compare"]:
            ref = sha_file(P(os.path.join(q["e006_dir"], nm)))
            mine = sha_file(os.path.join(qdir, nm)) if os.path.exists(os.path.join(qdir, nm)) else ""
            eq = int(ref == mine)
            r3_ok = r3_ok and bool(eq)
            r3_rows.append(["R3", "P7-E006 " + nm, nm, q["out_dir"] + "/" + nm, ref, mine, eq])
            log("R3 %s sha256 E006 %s / partQ %s -> %s" % (nm, ref, mine, "same" if eq else "DIFFERENT"))
        log("R3 -> %s" % ("PASS" if r3_ok else "FAIL"))
    write_csv(out, "regression.csv", ["check", "reference", "ref_cell", "cell", "method", "seed", "identical"], reg_rows)
    write_csv(out, "regression_R3.csv", ["check", "reference", "file", "partQ_file", "sha256_E006", "sha256_partQ",
                                         "identical"], r3_rows)

    # ---------------- analysis
    analyse(cfg, out, log, cells, methods, seeds, results, rows, inv, np, r1_ok, r2_ok, r3_ok, p02_ok, n_first_fail,
            n_retry_ok, n_missing, smoke or args.skip_q)


def analyse(cfg, out, log, cells, methods, seeds, results, rows, inv, np, r1_ok, r2_ok, r3_ok, p02_ok, n_first_fail,
            n_retry_ok, n_missing, partial):
    C = cfg["consts"]
    Lpd = C["L"] + C["d"]
    e2, e3 = cfg["eps2"], cfg["eps3"]
    sidx = {s: i for i, s in enumerate(seeds)}
    cell_cp = {cid: cp for (cid, kind, cp) in cells}
    cell_kind = {cid: kind for (cid, kind, cp) in cells}

    def ratio(a, b):
        return a / b if b else None

    summ = {}
    per = {}
    for (cid, kind, cp) in cells:
        for m in methods:
            outs = [results[(cid, m, s)] for s in seeds]
            ok = [o for o in outs if o is not None]
            S = {"cell": cid, "kind": kind, "nd": cp["nd"], "offset": cp["offset"], "r": cp["r"], "method": m,
                 "runs_planned": len(seeds), "runs_ok": len(ok), "runs_missing": len(outs) - len(ok)}
            if ok:
                n = lambda k: sum(o[k] for o in ok)  # noqa: E731
                evw = [int(x) for o in ok for x in o["ev_windows"].split(";") if x != ""]
                n1e = [int(x) for o in ok for x in o["n1_events"].split(";") if x != ""]
                hq = [int(x) for o in ok for x in o["m2hold_q_lens"].split(";") if x != ""]
                hn = [int(x) for o in ok for x in o["m2hold_nq_lens"].split(";") if x != ""]
                calls = n("calls")
                full = n("q_total") + n("v_total")
                S.update({
                    "ND_calls": n("ev_calls"), "ND_allow": n("ev_allowed"),
                    "ND_win": max(o["ev_window_run"] for o in ok),
                    "ND_win_event_p50": q_near(evw, 0.5), "ND_win_event_p95": q_near(evw, 0.95),
                    "ND_allow_after": n("nd_allow_after") if m in CERT_METHODS else "NA",
                    "N1": max(o["N1_run"] for o in ok), "N1_event_p50": q_near(n1e, 0.5),
                    "N1_event_p95": q_near(n1e, 0.95), "L_plus_d": Lpd,
                    "N2": ratio(n("normal_err"), n("normal")), "N2_num": n("normal_err"), "N2_den": n("normal"),
                    "N2_q": ratio(n("q_err"), n("q_normal")), "N2_q_num": n("q_err"), "N2_q_den": n("q_normal"),
                    "N2_q_normal": ratio(n("q_err_noev"), n("q_normal_noev")), "N2_q_normal_num": n("q_err_noev"),
                    "N2_q_normal_den": n("q_normal_noev"),
                    "N2_nq": ratio(n("nq_err"), n("nq_normal")), "N2_nq_num": n("nq_err"), "N2_nq_den": n("nq_normal"),
                    "N2_block": n("normal_err_block"), "N2_timeout": n("normal_err_timeout"),
                    "hold_m2_q_n": len(hq), "hold_m2_q_p50": q_near(hq, 0.5), "hold_m2_q_p95": q_near(hq, 0.95),
                    "hold_m2_q_max": max(hq) if hq else None,
                    "hold_m2_nq_n": len(hn), "hold_m2_nq_p50": q_near(hn, 0.5), "hold_m2_nq_p95": q_near(hn, 0.95),
                    "hold_m2_nq_max": max(hn) if hn else None,
                    "N3_full": 1000.0 * full / calls if calls else None,
                    "N3_core": 1000.0 * (full - n("v_toolsig")) / calls if calls else None,
                    "calls": calls, "held": n("held"), "wrongful_rev_blocks": n("wrongful_rev_blocks"),
                    "revoked_calls": n("revoked_calls"), "revoked_allowed": n("revoked_allowed"),
                    "catchup_queries": n("catchup_queries"), "catchup_certs": n("catchup_certs")})
            summ[(cid, m)] = S
            if len(ok) == len(seeds):
                arr = np.zeros((len(seeds), 12), dtype=np.int64)
                for s in seeds:
                    o = results[(cid, m, s)]
                    full = o["q_total"] + o["v_total"]
                    arr[sidx[s]] = [o["ev_allowed"], o["normal_err"], o["normal"], o["q_err"], o["q_normal"],
                                    o["q_err_noev"], o["q_normal_noev"], o["nq_err"], o["nq_normal"], full,
                                    full - o["v_toolsig"], o["calls"]]
                per[(cid, m)] = arr
    SCOLS = ["cell", "kind", "nd", "offset", "r", "method", "runs_planned", "runs_ok", "runs_missing",
             "ND_calls", "ND_allow", "ND_win", "ND_win_event_p50", "ND_win_event_p95", "ND_allow_after", "N1",
             "N1_event_p50", "N1_event_p95", "L_plus_d", "N2", "N2_num", "N2_den", "N2_q", "N2_q_num", "N2_q_den",
             "N2_q_normal", "N2_q_normal_num", "N2_q_normal_den", "N2_nq", "N2_nq_num", "N2_nq_den", "N2_block",
             "N2_timeout", "hold_m2_q_n", "hold_m2_q_p50", "hold_m2_q_p95", "hold_m2_q_max", "hold_m2_nq_n",
             "hold_m2_nq_p50", "hold_m2_nq_p95", "hold_m2_nq_max", "N3_full", "N3_core", "calls", "held",
             "wrongful_rev_blocks", "revoked_calls", "revoked_allowed", "catchup_queries", "catchup_certs"]
    write_csv(out, "summary.csv", SCOLS, [summ[(cid, m)] for (cid, _k, _c) in cells for m in methods])

    # ---------------- bootstrap (seed unit, Random(20261111), 10,000 x n, same matrix for every pair)
    BS = cfg["bootstrap"]
    brng = random.Random(BS["seed"])
    nS = len(seeds)
    Cm = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            Cm[b, brng.randrange(nS)] += 1

    def div(a, b):
        a = a.astype(float); b = b.astype(float)
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(b > 0, a / np.where(b > 0, b, 1.0), np.nan)
    boot = {}
    for k, arr in per.items():
        Sm = Cm @ arr
        boot[k] = {"ND_allow": Sm[:, 0].astype(float), "N2": div(Sm[:, 1], Sm[:, 2]), "N2_q": div(Sm[:, 3], Sm[:, 4]),
                   "N2_q_normal": div(Sm[:, 5], Sm[:, 6]), "N2_nq": div(Sm[:, 7], Sm[:, 8]),
                   "N3_full": 1000.0 * div(Sm[:, 9], Sm[:, 11]), "N3_core": 1000.0 * div(Sm[:, 10], Sm[:, 11])}
    BMET = ["ND_allow", "N2", "N2_q", "N2_q_normal", "N2_nq", "N3_full", "N3_core"]

    def ci(x):
        nn = int(np.isnan(x).sum())
        if nn == len(x):
            return None, None, nn
        lo, hi = np.nanpercentile(x, [BS["ci_low_pct"], BS["ci_high_pct"]])
        return float(lo), float(hi), nn
    ci_rows = []
    for (cid, _k, _c) in cells:
        for m in methods:
            for met in BMET:
                if (cid, m) in boot:
                    lo, hi, nn = ci(boot[(cid, m)][met])
                else:
                    lo, hi, nn = None, None, ""
                ci_rows.append([cid, m, met, summ[(cid, m)].get(met), lo, hi, nn])
    write_csv(out, "ci.csv", ["cell", "method", "metric", "point", "ci_lo", "ci_hi", "resamples_undefined"], ci_rows)

    # ---------------- paired comparison with EF (P_fix)
    cmp_rows = []
    for (cid, _k, _c) in cells:
        for m in methods:
            if m == "P_fix" or (cid, m) not in boot or (cid, "P_fix") not in boot:
                continue
            bm, bf = boot[(cid, m)], boot[(cid, "P_fix")]
            sm, sf = summ[(cid, m)], summ[(cid, "P_fix")]
            for met in BMET:
                if met in ("N3_full", "N3_core"):
                    pt = sm[met] / sf[met] - 1.0
                    lo, hi, nn = ci(bm[met] / bf[met] - 1.0)
                    eps = e3; kind = "relative"
                else:
                    a, b = sm[met], sf[met]
                    pt = None if a is None or b is None else a - b
                    lo, hi, nn = ci(bm[met] - bf[met])
                    eps = e2 if met.startswith("N2") else None; kind = "absolute"
                if eps is None or lo is None:
                    claim = "report only" if eps is None else "undefined"
                elif lo > eps:
                    claim = "larger than EF"
                elif hi < -eps:
                    claim = "smaller than EF"
                else:
                    claim = "not distinguished"
                cmp_rows.append([cid, m, met, kind, pt, lo, hi, eps if eps is not None else "", claim])
    write_csv(out, "compare_EF.csv", ["cell", "method", "metric", "diff_kind", "point_method_minus_EF", "ci_lo",
                                      "ci_hi", "eps", "claim"], cmp_rows)

    # ---------------- invariants I-2..I-6
    rowmap = {}
    for r in rows:
        if r["status"] in ("ok", "retry_ok"):
            rowmap[(r["cell"], r["method"], r["seed"])] = r
    drop = {"cell", "nd", "method"}
    ncmp = [c for c in RES_COLS if c not in drop]

    def same(a, b):
        return a is not None and b is not None and all(str(a[c]) == str(b[c]) for c in ncmp)
    non_m1 = [m for m in methods if not m.startswith("EF_M1")]
    for (cid, kind, cp) in cells:
        if kind == "main" and cp["nd"] == "c":
            cx = cid[:-1] + "x"
            for m in non_m1:
                k = sum(1 for s in seeds if same(rowmap.get((cid, m, s)), rowmap.get((cx, m, s))))
                inv.append(("I-2", "%s vs %s / %s" % (cid, cx, m), k, len(seeds), k == len(seeds)))
        if cp["nd"] == "x":
            for a, b in (("EF_M1", "P_fix"), ("EF_M1_M2r", "EF_M2r"), ("EF_M1_M2mr", "EF_M2mr")):
                k = sum(1 for s in seeds if same(rowmap.get((cid, a, s)), rowmap.get((cid, b, s))))
                inv.append(("I-3", "%s / %s = %s" % (cid, a, b), k, len(seeds), k == len(seeds)))
        if kind == "main":
            for m in cfg["i4_methods"]:
                v = summ[(cid, m)].get("N1")
                inv.append(("I-4", "%s / %s N1" % (cid, m), v, Lpd, v is not None and v < Lpd))
        for m in methods:
            if m in ("c1", "d"):
                continue
            v = summ[(cid, m)].get("wrongful_rev_blocks")
            inv.append(("I-5", "%s / %s wrongful_rev_blocks" % (cid, m), v, 0, v == 0))
        for m in ("EF_M2r", "EF_M2mr"):
            v = summ[(cid, m)].get("ND_allow_after")
            inv.append(("I-6", "%s / %s ND_allow_after" % (cid, m), v, 0, v == 0))
    info = []
    for (cid, kind, cp) in cells:
        if kind == "main":
            for m in ("P", "e"):
                info.append(("I-4 info (not in the 8-method check)", "%s / %s N1" % (cid, m), summ[(cid, m)].get("N1"),
                             Lpd, summ[(cid, m)].get("N1") is not None and summ[(cid, m)].get("N1") < Lpd))
        for m in ("EF_M1_M2r", "EF_M1_M2mr"):
            info.append(("I-6 info", "%s / %s ND_allow_after" % (cid, m), summ[(cid, m)].get("ND_allow_after"), 0,
                         summ[(cid, m)].get("ND_allow_after") == 0))
    inv.append(("P0-2", "add_evasion string sim_e018 vs P7-E006", int(p02_ok), 1, p02_ok))
    write_csv(out, "invariants.csv", ["check", "where", "value", "bound", "pass"],
              [list(x[:4]) + [int(bool(x[4]))] for x in inv] + [list(x[:4]) + [int(bool(x[4]))] for x in info])
    inv_fail = [x for x in inv if not x[4]]
    log("invariants: %d checks, %d fail (+ %d information rows)" % (len(inv), len(inv_fail), len(info)))
    for x in inv_fail[:50]:
        log("INVARIANT FAIL %s" % (x,))

    # ---------------- verdict lines (B08 6절)
    main_c = [cid for (cid, k, cp) in cells if k == "main"]
    all_c = [cid for (cid, k, cp) in cells]
    ndc_main = [cid for (cid, k, cp) in cells if k == "main" and cp["nd"] == "c"]
    h8 = [{"cell": c, "ND_win": summ[(c, "EF_M2r")].get("ND_win"), "rejects": summ[(c, "EF_M2r")].get("ND_win") is None
           or summ[(c, "EF_M2r")]["ND_win"] >= Lpd} for c in main_c]
    h9 = [{"cell": c, "ND_allow": summ[(c, "EF_M2mr")].get("ND_allow"), "ND_calls": summ[(c, "EF_M2mr")].get("ND_calls"),
           "rejects": summ[(c, "EF_M2mr")].get("ND_allow") is None or summ[(c, "EF_M2mr")]["ND_allow"] >= 1}
          for c in all_c]
    h10 = [{"cell": c, "ND_win": summ[(c, "EF_M1")].get("ND_win"), "rejects": summ[(c, "EF_M1")].get("ND_win") is None
            or summ[(c, "EF_M1")]["ND_win"] >= Lpd} for c in ndc_main]
    h11 = []
    for c in main_c:
        for m in ("EF_M2r", "EF_M2a", "EF_M2mr", "EF_M2ma"):
            a, b = summ[(c, m)].get("N2_nq"), summ[(c, "P_fix")].get("N2_nq")
            d = None if a is None or b is None else a - b
            h11.append({"cell": c, "method": m, "N2_nq": a, "N2_nq_EF": b, "diff": d,
                        "rejects": d is None or abs(d) > e2})
    valid = r1_ok and r2_ok and r3_ok and not inv_fail and n_missing == 0 and not partial
    reasons = []
    if not r1_ok: reasons.append("R1")  # noqa: E701
    if not r2_ok: reasons.append("R2")  # noqa: E701
    if not r3_ok: reasons.append("R3")  # noqa: E701
    if inv_fail: reasons.append("invariants %d" % len(inv_fail))  # noqa: E701
    if n_missing: reasons.append("missing %d" % n_missing)  # noqa: E701
    if partial: reasons.append("smoke / partial run")  # noqa: E701

    def verdict(lst):
        raw = "기각" if any(x["rejects"] for x in lst) else "성립"
        return ("무효" if not valid else raw), raw
    v8, v8r = verdict(h8)
    v9, v9r = verdict(h9)
    v10s, v10r = verdict(h10)
    v11, v11r = verdict(h11)
    vj = {"run_id": cfg["run_id"], "prereg": cfg["prereg"], "valid": valid, "invalid_reasons": reasons,
          "regression": {"R1": r1_ok, "R2": r2_ok, "R3": r3_ok, "RT-1": "P7-E030 (not part of this run)"},
          "invariant_checks": len(inv), "invariant_failures": len(inv_fail),
          "H8": {"verdict": v8, "rule_result_ignoring_validity": v8r,
                 "rule": "rejected if any main cell has EF_M2r ND_win >= L + d", "cells": h8},
          "H9": {"verdict": v9, "rule_result_ignoring_validity": v9r,
                 "rule": "rejected if any of 9 cells has EF_M2mr ND_allow >= 1", "cells": h9},
          "H10_simulation_side": {"verdict": v10s, "rule_result_ignoring_validity": v10r,
                                  "rule": "simulation side only: rejected if any ND-c main cell has EF_M1 ND_win >= L + d; "
                                          "the text side (merges in P7-E030) is not part of this run, so H10 as a whole "
                                          "is not judged here", "cells": h10},
          "H11": {"verdict": v11, "rule_result_ignoring_validity": v11r,
                  "rule": "rejected if any main cell has |N2_nq(M2 variant) - N2_nq(EF)| > eps2 = %s" % e2, "cells": h11},
          "accounting": {"runs_planned_S": len(cells) * len(methods) * len(seeds), "first_attempt_failures": n_first_fail,
                         "retry_ok": n_retry_ok, "missing": n_missing, "excluded": 0},
          "bootstrap": cfg["bootstrap"], "eps2": e2, "eps3": e3}
    with open(os.path.join(out, "verdict.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(vj, fh, ensure_ascii=False, indent=1)
    log("valid %s %s" % (valid, reasons))
    log("H8 %s (rule %s): EF_M2r ND_win by main cell %s" % (v8, v8r, [(x["cell"], x["ND_win"]) for x in h8]))
    log("H9 %s (rule %s): EF_M2mr ND_allow / ND_calls %s" % (v9, v9r, [(x["cell"], x["ND_allow"], x["ND_calls"]) for x in h9]))
    log("H10 simulation side %s (rule %s): EF_M1 ND_win %s" % (v10s, v10r, [(x["cell"], x["ND_win"]) for x in h10]))
    log("H11 %s (rule %s): max |diff| %s" % (v11, v11r, max((abs(x["diff"]) for x in h11 if x["diff"] is not None),
                                                         default=None)))

    # ---------------- table ND (B08 6절 보고): 9 cells x 15 methods incl. P_q from part Q
    pq = {}
    qsum = os.path.join(out, cfg["part_q"]["out_dir"], "summary.csv")
    if r3_ok and os.path.exists(qsum):
        with open(qsum, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                if row["method"] == "P_q":
                    pq[row["cell"]] = row
    TCOLS = ["cell", "method", "source", "ND_calls", "ND_allow", "ND_win", "ND_allow_after", "N1", "N2", "N2_q",
             "N2_q_normal", "N2_nq", "hold_m2_q_n", "hold_m2_q_p50", "hold_m2_q_p95", "hold_m2_q_max", "hold_m2_nq_n",
             "hold_m2_nq_p50", "hold_m2_nq_p95", "hold_m2_nq_max", "N3_full", "N3_core"]
    trows = []
    for (cid, kind, cp) in cells:
        for m in methods:
            s = summ[(cid, m)]
            d = {c: s.get(c) for c in TCOLS if c in s}
            d.update({"cell": cid, "method": m, "source": "part S (results.csv)"})
            trows.append(d)
        e6c = "E-r%d" % cp["r"]
        if kind == "main" and cp["nd"] == "x" and e6c in pq:
            p = pq[e6c]
            trows.append({"cell": cid, "method": "P_q", "source": "part Q = P7-E006 rerun (partQ/summary.csv)",
                          "ND_calls": p["ev_calls"], "ND_allow": p["ev_allowed"], "ND_win": p["ev_window_max"],
                          "ND_allow_after": "NA", "N1": p["N1"], "N2": p["N2"], "N2_q": p["N2_q"],
                          "N2_q_normal": "NA", "N2_nq": p["N2_nq"], "N3_full": p["N3_full"], "N3_core": p["N3_core"]})
        else:
            trows.append({"cell": cid, "method": "P_q",
                          "source": "not run (E006 code has no such cell)" if not (kind == "main" and cp["nd"] == "x")
                          else "not used (R3 failed or part Q missing)"})
    write_csv(out, "table_nd.csv", TCOLS, trows)
    log("analysis done: summary.csv %d rows, ci.csv %d, compare_EF.csv %d, table_nd.csv %d" % (
        len(summ), len(ci_rows), len(cmp_rows), len(trows)))


if __name__ == "__main__":
    main()
