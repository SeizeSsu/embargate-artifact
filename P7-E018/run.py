#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E018 (B06): chained-certificate main evaluation -- simulator + implementation, next to the cumulative model.

Registration: 연구/P7_MCP도구신선도/01_B06_사전등록.md v1.2 (commit e04f33e1) 0절 + 2절. Parts:
  S  sim_e018 (chain, sequential delays): 48 cells x {P_fix, e} x seeds 1-200  +  18 cells x P x seeds 1-200
  C  cum_e018 (cumulative, sequential, CRN off) = V3 rerun: 48 cells x {P_fix, e} x seeds 1-200 (byte columns from here)
  X  CRN (common delay table): 48 cells x {P_fix, e} x seeds 1-200 x {cum, chain}
  I  implementation (impl/ = E015 harness, direct mode, run beforehand by impl/jobs.py): read its logs, compare with
     sim_e018 part S on seeds 1-30 (E016 compare, E16-04 unit)
  R  V1 (S, X: chain e = cum e + gen_workload sha256) · V2 (sim_e018 reproduces E016 7 cells x seeds 1-30 P_fix / e,
     420 runs) · V3 (cum_e018 = E014 results.csv rows) · V4 (impl D06m2 / D16m2 / G15 = E015 rows) · V5 (bytes impl = sim)
Logical integer ticks only. Wall-clock time stamps in log.txt are bookkeeping and enter no metric.
Usage: python -B run.py --config config.yaml      (system Python 3.10 + numpy, after impl/jobs.py)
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
import math  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = None
M = {}          # loaded modules
DEC_MAP = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"), "reject": ("REJECT", "timeout")}
N_HOSTS = 10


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
    spec = importlib.util.spec_from_file_location("p7e018_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def init_worker(cfg):
    global CFG
    CFG = cfg
    F = cfg["files"]
    M["chain"] = load_mod("sim_e018", F["sim_e018"], F["sim_e018_sha256"])
    M["cum"] = load_mod("cum_e018", F["cum_e018"], F["cum_e018_sha256"])
    M["canon"] = load_mod("canon", F["canon"], F["canon_sha256"])
    M["evlog"] = load_mod("evlog", F["evlog"], F["evlog_sha256"])
    M["chain"].ObsSim.cbytes = staticmethod(M["canon"].cbytes)
    M["cum"].CumObsSim.cbytes = staticmethod(M["canon"].cbytes)
    M["cfg14"] = load_config(P(cfg["inputs"]["e014_config"]))
    cells, _orig = M["cum"].build_cells_E14(M["cfg14"])
    M["cells"] = cells
    M["cell_by_name"] = {c: (s, cp) for (s, c), cp in cells.items()}


def q_near(vals, q):
    """B06 0절: nearest rank, index max(0, ceil(q n) - 1) of the sorted values; None if empty."""
    if not vals:
        return None
    v = sorted(vals)
    return v[max(0, math.ceil(q * len(v)) - 1)]


def wl_sha(wl):
    return sha_bytes(json.dumps(wl, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def chain_cp(cp, crn):
    return {"L": cp["L"], "d": cp["d"], "r": cp["r"], "p_late": cp["p_late"], "dist": cp["dist"],
            "Delta": cp["Delta"], "rho": cp["rho"], "T": cp["T"], "warm": cp["warm"], "g": cp["g"],
            "late_max_mult": cp["late_max_mult"], "crn": crn}


def cum_cp(cp, crn):
    c = dict(cp)
    c["t_o"] = None
    c["crn"] = crn
    return c


def run_sim(model, crn, cell, method, seed):
    """One simulator run. Returns (wl, out, sim)."""
    W = CFG["workload"]
    _s, cp = M["cell_by_name"][cell]
    if model == "chain":
        mod = M["chain"]
        wl = mod.gen_workload(seed, W, cp["g"])
        sim = mod.ObsSim(method, chain_cp(cp, crn), wl, seed)
    else:
        mod = M["cum"]
        wl = mod.gen_workload(seed, W, cp["g"])
        sim = mod.CumObsSim(method, cum_cp(cp, crn), wl, seed)
    out = sim.run()
    return wl, out, sim


def per_call(sim):
    pc = {}
    for h in range(len(sim.calls)):
        for idx, c in enumerate(sim.calls[h]):
            verdict, reason = DEC_MAP[c["dec"]]
            pc[(h, idx)] = {"first": "DEFER" if c.get("entered_hold") else verdict, "final": verdict,
                            "reason": reason, "at": c["at"], "call_t": c["t"], "v": c["v"]}
    return pc


def catchup_stats(ranges, calls):
    """ranges: per host list of [send, apply]; calls: iterable of (h, call_t, held(bool), at, final, reason).
    README 구현 선택 K-2..K-4: all ticks; chain = next range sent at the apply tick of the previous one (same host);
    held during catch-up = held call whose [call_t, at] meets a [send, apply] interval of its host."""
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


BASE_KEYS = ["calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout", "held", "N1_run", "n1_events",
             "q_total", "v_total", "wrongful_rev_blocks", "revoked_allowed", "q_cert", "q_crl", "v_cert", "v_crl"]


def sim_metrics(model, out, sim, pc):
    r = {k: out[k] for k in BASE_KEYS}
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
    if model == "chain":
        calls = [(h, v["call_t"], v["first"] == "DEFER", v["at"], v["final"], v["reason"]) for (h, _i), v in pc.items()]
        st = catchup_stats([[tuple(iv) for iv in sim.x_range[h]] for h in range(N_HOSTS)], calls)
        r.update({"range_all": st["range_all"], "range_hosts": st["range_hosts"],
                  "range_lens": ";".join(map(str, st["range_lens"])), "chain_lens": ";".join(map(str, st["chain_lens"])),
                  "held_in_cu": st["held_in_cu"], "held_in_cu_timeout": st["held_in_cu_timeout"]})
    else:
        r.update({"range_all": 0, "range_hosts": 0, "range_lens": "", "chain_lens": "", "held_in_cu": "NA",
                  "held_in_cu_timeout": "NA"})
    return r


def classify(pc_chain, pc_cum, ranges):
    """B06 2절 (실행, 호스트) 기계 분류: first verdict-difference tick per host vs the chain host's range intervals."""
    first = {}
    for k in set(pc_chain) | set(pc_cum):
        a, b = pc_chain.get(k), pc_cum.get(k)
        if a is None or b is None:
            t = (a or b)["call_t"]
        elif (a["first"], a["final"], a["reason"], a["at"]) == (b["first"], b["final"], b["reason"], b["at"]):
            continue
        elif a["first"] != b["first"]:
            t = a["call_t"]
        else:
            t = min(a["at"], b["at"])
        h = k[0]
        if h not in first or t < first[h]:
            first[h] = t
    cnt = {"in": 0, "out": 0, "none": 0}
    for h, t in first.items():
        iv = ranges[h]
        if not iv:
            cnt["none"] += 1
        elif any(s <= t <= a for s, a in iv):
            cnt["in"] += 1
        else:
            cnt["out"] += 1
    return cnt


def max_lag_allow(sim, pc):
    best = None
    for (h, idx), v in pc.items():
        if v["final"] == "ALLOW" and v["v"] in sim.R_revoked:
            tau = sim.R_revoked[v["v"]][0]
            lag = v["at"] - tau
            if lag >= 0 and (best is None or lag > best[0]):
                best = (lag, h, idx, tau, v["v"])
    return best


def trace_text(cell, method, seed, models):
    """models: {'chain': (sim, pc, out), 'cum': (...)} -- example event order for the |N1 diff| maximum run (B06 2절)."""
    cand = []
    for nm, (sim, pc, out) in models.items():
        b = max_lag_allow(sim, pc)
        if b:
            cand.append((b[0], nm, b))
    if not cand:
        return "%s %s seed %d: no allowed revoked call in either model\n" % (cell, method, seed)
    cand.sort(key=lambda x: (-x[0], x[1]))
    _lag, nm0, (lag, h, idx, tau, v) = cand[0]
    sim0 = models[nm0][0]
    L = sim0.L
    hi = tau + max(m[2]["N1_run"] for m in models.values()) + 1
    lo = tau - 2 * L
    lines = ["== EXAMPLE (one run per cell, B06 2절) cell %s method %s seed %d host %d: revoked v %d tau %d; "
             "N1_run chain %d cum %d; max-lag allow in %s (call idx %d, lag %d); window [%d, %d]"
             % (cell, method, seed, h, v, tau, models["chain"][2]["N1_run"], models["cum"][2]["N1_run"], nm0, idx, lag, lo, hi)]
    for nm in ("chain", "cum"):
        sim, pc, out = models[nm]
        ev = []
        for (hh, c, t, b) in sim.x_req:
            if hh == h and lo <= t <= hi:
                ev.append((t, 0, "send kind c=%d" % c))
        for (t, kind, k, kb) in sim.x_arr[h]:
            if lo <= t <= hi:
                ev.append((t, 1, "arrive %s k=%d (k_H before %d)" % (kind, k, kb)))
        if nm == "chain":
            for s, a in sim.x_range[h]:
                if lo <= s <= hi or lo <= a <= hi:
                    ev.append((s, 0, "range request sent (applied %d)" % a))
        for (hh, i), x in pc.items():
            if hh == h and (lo <= x["call_t"] <= hi or lo <= x["at"] <= hi):
                rv = "revoked v" if x["v"] in sim.R_revoked and sim.R_revoked[x["v"]][0] <= x["at"] else "v"
                ev.append((x["at"], 2, "call idx %d t %d %s %d: first %s final %s %s at %d"
                           % (i, x["call_t"], rv, x["v"], x["first"], x["final"], x["reason"], x["at"])))
        ev.sort()
        lines.append("-- model %s" % nm)
        lines += ["   %6d  %s" % (t, s) for t, _o, s in ev]
    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------- implementation side (part I)
def read_bundle(path):
    with open(path, "rb") as fh:
        data = fh.read()
    text = gzip.decompress(data).decode("utf-8")
    runs, cur = [], None
    for line in text.splitlines(keepends=True):
        d = json.loads(line)
        if d.get("ev") == "run":
            cur = {"hdr": d, "lines": []}
            runs.append(cur)
        else:
            cur["lines"].append(line)
    out = {}
    for r in runs:
        b = "".join(r["lines"]).encode("utf-8")
        if sha_bytes(b) != r["hdr"]["log_sha256"]:
            raise RuntimeError("run log sha256 mismatch in %s seed %s" % (path, r["hdr"]["seed"]))
        out[int(r["hdr"]["seed"])] = ([json.loads(x) for x in r["lines"]], r["hdr"]["log_sha256"])
    return sha_bytes(data), out


CNT = None


def compare(mode, cell_id, method, seed, impl_rows, sim_out, sim_calls, scr_eq, n_rev, consts):
    """P7-E016 run.py compare() (= E015 compare = E8-19, without the host-log projection column) -- copied unchanged."""
    evlog = M["evlog"]
    CNT_ = evlog.Q_COMPONENTS + evlog.V_COMPONENTS + ["catchup_queries", "catchup_certs"]
    OTHER_CMP = ["N1_run", "calls", "normal", "normal_err", "held", "wrongful_rev_blocks", "revoked_allowed"]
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
    for c in CNT_:
        dv = met[c] - sim_out[c]
        a["d_" + c] = dv
        tot += abs(dv)
    a["count_diff_abs"] = tot
    for c in OTHER_CMP:
        a["d_" + c] = met[c] - sim_out[c]
    a["sim_N1_run"] = sim_out["N1_run"]; a["sim_q_total"] = sim_out["q_total"]; a["sim_v_total"] = sim_out["v_total"]
    a["sim_normal_err"] = sim_out["normal_err"]
    a["other_diff_abs"] = sum(abs(a["d_" + c]) for c in OTHER_CMP)
    return met, a, det, first, final, calls


def script_equal(rows, wl, sim):
    impl_calls = {(r["host"], r["idx"]): (r["call_t"], r["x"], r["v"]) for r in rows if r["ev"] == "call"}
    sim_calls = {(h, i): (c["t"], c["x"], c["v"]) for h in range(len(sim.calls)) for i, c in enumerate(sim.calls[h])}
    impl_rev = sorted((r["t"], r["v"]) for r in rows if r["ev"] == "judge" and r["kind"] == "REVOKE_DEF")
    sim_rev = sorted((rv["tau"], rv["v"]) for rv in wl["revs"])
    return impl_calls == sim_calls and impl_rev == sim_rev


def impl_metrics(met, rows, irow, warm):
    r = {k: met[k] for k in BASE_KEYS}
    r["catchup_queries"] = met["catchup_queries"]; r["catchup_certs"] = met["catchup_certs"]
    for c in (1, 2, 3, 4, 5):
        r["req_c%d_warm" % c] = int(irow["obs_req_c%d_warm" % c])
        r["bytes_c%d_warm" % c] = int(irow["obs_bytes_c%d_warm" % c])
    r["req_other"] = int(irow["obs_req_other"])
    r["bytes_warm"] = int(irow["obs_bytes_warm"]); r["bytes_all"] = int(irow["obs_bytes_all"])
    T = CFG["consts"]["T"]
    _s, cp = M["cell_by_name"][irow["cell"]]
    r["epochs"] = sum(1 for k in range(0, T // cp["L"] + 1) if warm <= k * cp["L"] < T)
    ranges = [[] for _ in range(N_HOSTS)]
    for tok in [x for x in irow["obs_ranges"].split(";") if x]:
        h, s, a = map(int, tok.split(":"))
        ranges[h].append((s, a))
    _m, first, final, calls = M["evlog"].metrics(rows, warm, CFG["consts"]["Delta"], CFG["workload"]["n_revocations"])
    cl = [(k[0], calls[k]["call_t"], first[k]["verdict"] == "DEFER", final[k]["t"], final[k]["verdict"], final[k]["reason"])
          for k in final]
    st = catchup_stats(ranges, cl)
    r.update({"range_all": st["range_all"], "range_hosts": st["range_hosts"],
              "range_lens": ";".join(map(str, st["range_lens"])), "chain_lens": ";".join(map(str, st["chain_lens"])),
              "held_in_cu": st["held_in_cu"], "held_in_cu_timeout": st["held_in_cu_timeout"]})
    return r


# ----------------------------------------------------------------- worker tasks
V1_KEYS = ["N1_run", "n1_events", "calls", "normal", "normal_err", "held", "q_total", "v_total"]


def task_cm(args):
    """One (cell, method) of the 48-cell block: per seed 4 runs (chain seq = S, cum seq = C/V3, chain crn, cum crn = X)."""
    cell, method, e14_lines, impl_rows = args
    seeds = CFG["seeds"]
    cum = M["cum"]
    setname, cp = M["cell_by_name"][cell]
    res_rows, v3, v1, cls_rows, logs, agr, det = [], [], [], [], [], [], []
    best = (-1, None)
    bundle_sha = None
    impl_runs = {}
    if impl_rows is not None:
        bpath = P(os.path.join(CFG["impl"]["dir"], "parts", "direct__%s" % cell, "logs", "%s_%s.jsonl.gz" % (cell, method)))
        bundle_sha, impl_runs = read_bundle(bpath)
    for seed in seeds:
        runs = {}
        for model, delay in (("chain", "seq"), ("cum", "seq"), ("chain", "crn"), ("cum", "crn")):
            part = {"chain/seq": "S", "cum/seq": "C", "chain/crn": "X", "cum/crn": "X"}[model + "/" + delay]
            got = None
            for attempt in (1, 2):
                try:
                    wl, out, sim = run_sim(model, delay == "crn", cell, method, seed)
                    got = (wl, out, sim, attempt)
                    break
                except Exception:
                    logs.append("ERROR %s %s %s seed %d %s/%s attempt %d\n%s" % (part, cell, method, seed, model, delay,
                                                                               attempt, traceback.format_exc()))
                    res_rows.append({"part": part, "model": model, "delay": delay, "cell": cell, "method": method,
                                     "seed": seed, "status": "first_fail" if attempt == 1 else "retry_fail",
                                     "attempt": attempt})
            if got is None or got[3] != 1:
                if got is not None:      # retry succeeded: reported separately, not in the main values (B06 0절)
                    wl, out, sim, attempt = got
                    pc = per_call(sim)
                    rr = sim_metrics(model, out, sim, pc)
                    rr.update({"part": part, "model": model, "delay": delay, "cell": cell, "method": method,
                               "seed": seed, "status": "retry_ok", "attempt": 2})
                    res_rows.append(rr)
                runs[(model, delay)] = None
                continue
            wl, out, sim, _a = got
            pc = per_call(sim)
            rr = sim_metrics(model, out, sim, pc)
            rr.update({"part": part, "model": model, "delay": delay, "cell": cell, "late_max_mult": cp["late_max_mult"],
                       "method": method, "seed": seed, "status": "ok", "attempt": 1, "wl_sha256": wl_sha(wl)})
            res_rows.append(rr)
            runs[(model, delay)] = (wl, out, sim, pc, rr)
            if (model, delay) == ("cum", "seq"):       # V3: byte row as E014 wrote it
                res = dict(out); res["attempts"] = 1; res["status"] = "ok"; res["_t_o"] = None
                ln = cum.results_line(M["cells"], (setname, cell, method, seed, res, []))
                f = next(csv.reader([ln]))
                full = cum.csv_line(f + [res.get("_x_base_same_k", "")])
                v3.append((seed, int(e14_lines.get(str(seed)) == full)))
        # V1, classification, decomposition example
        for delay in ("seq", "crn"):
            a, b = runs.get(("chain", delay)), runs.get(("cum", delay))
            if a is None or b is None:
                continue
            eq_wl = a[4]["wl_sha256"] == b[4]["wl_sha256"]
            eq_e = all(a[1][k] == b[1][k] for k in V1_KEYS) if method == "e" else ""
            v1.append({"cell": cell, "method": method, "seed": seed, "delay": delay, "wl_sha_equal": int(eq_wl),
                       "e_values_equal": "" if eq_e == "" else int(eq_e)})
            cnt = classify(a[3], b[3], [[tuple(iv) for iv in a[2].x_range[h]] for h in range(N_HOSTS)])
            cls_rows.append({"cell": cell, "method": method, "seed": seed, "delay": delay,
                             "hosts_diff_in_range_wait": cnt["in"], "hosts_diff_outside_range_wait": cnt["out"],
                             "hosts_diff_no_catchup": cnt["none"]})
            if delay == "seq":
                dn1 = abs(a[1]["N1_run"] - b[1]["N1_run"])
                if dn1 > best[0]:
                    best = (dn1, trace_text(cell, method, seed, {"chain": (a[2], a[3], a[1]), "cum": (b[2], b[3], b[1])})
                            if dn1 > 0 else None)
        # part I comparison on seeds 1-30 with chain seq
        if impl_rows is not None and seed in impl_runs:
            irow = impl_rows[str(seed)]
            a = runs.get(("chain", "seq"))
            rows, lsha = impl_runs[seed]
            if a is None:
                agr.append({"cell": cell, "method": method, "seed": seed, "status": "sim_missing"})
            else:
                wl, out, sim, pc, rr = a
                sc = {k: {"first": v["first"], "final": v["final"], "reason": v["reason"], "at": v["at"],
                          "call_t": v["call_t"]} for k, v in pc.items()}
                se = script_equal(rows, wl, sim)
                met, ag, dd, first, final, calls = compare("direct", cell, method, seed, rows, out, sc, se,
                                                           CFG["workload"]["n_revocations"], CFG["consts"])
                st_i = irow["status"]; att = int(irow["attempts"])
                im = impl_metrics(met, rows, irow, CFG["consts"]["warm"])
                ag["impl_range_all"] = im["range_all"]; ag["sim_range_all"] = rr["range_all"]
                ag["d_range_all"] = im["range_all"] - rr["range_all"]
                ag["impl_bytes_warm"] = im["bytes_warm"]; ag["sim_bytes_warm"] = rr["bytes_warm"]
                ag["bytes_equal"] = int(all(im[k] == rr[k] for k in ["bytes_c%d_warm" % c for c in (1, 2, 3, 4, 5)]
                                            + ["bytes_warm", "bytes_all"]))
                ag["req_equal"] = int(all(im["req_c%d_warm" % c] == rr["req_c%d_warm" % c] for c in (1, 2, 3, 4, 5)))
                ag["any_diff"] = int(bool(ag["mismatch_calls"] or ag["count_diff_abs"] or ag["other_diff_abs"] or not se))
                ag["impl_status"] = st_i; ag["impl_attempts"] = att; ag["log_sha256"] = lsha
                agr.append(ag)
                det += dd
                im.update({"part": "I", "model": "impl", "delay": "seq", "cell": cell, "late_max_mult": cp["late_max_mult"],
                           "method": method, "seed": seed, "attempt": att,
                           "status": "ok" if (st_i == "ok" and att == 1) else ("retry_ok" if st_i == "ok" else st_i)})
                res_rows.append(im)
    return {"cell": cell, "method": method, "results": res_rows, "v3": v3, "v1": v1, "cls": cls_rows, "log": logs,
            "agr": agr, "det": det, "trace": best[1], "trace_n1diff": best[0], "bundle_sha": bundle_sha}


def task_p(args):
    """Part S: 18 cells x P (previous variant, chain sim, sequential delays) x seeds 1-200."""
    cell18, cell = args
    _s, cp = M["cell_by_name"][cell]
    rows, logs = [], []
    for seed in CFG["seeds"]:
        for attempt in (1, 2):
            try:
                wl, out, sim = run_sim("chain", False, cell, "P", seed)
                pc = per_call(sim)
                rr = sim_metrics("chain", out, sim, pc)
                rr.update({"part": "S", "model": "chain", "delay": "seq", "cell": cell, "late_max_mult": cp["late_max_mult"],
                           "method": "P", "seed": seed, "status": "ok" if attempt == 1 else "retry_ok",
                           "attempt": attempt, "wl_sha256": wl_sha(wl)})
                rows.append(rr)
                break
            except Exception:
                logs.append("ERROR S %s P seed %d attempt %d\n%s" % (cell, seed, attempt, traceback.format_exc()))
                rows.append({"part": "S", "model": "chain", "delay": "seq", "cell": cell, "method": "P", "seed": seed,
                             "status": "first_fail" if attempt == 1 else "retry_fail", "attempt": attempt})
    return {"cell": cell, "results": rows, "log": logs}


E16_METRICS = ["calls", "normal", "normal_err", "normal_err_timeout", "held", "wrongful_rev_blocks", "revoked_allowed",
               "N1_run", "n1_events", "q_total", "v_total", "q_cert", "q_status", "q_ts", "q_snap", "q_targets", "q_crl",
               "q_pp", "v_cert", "v_status", "v_ts", "v_snap", "v_targets", "v_crl", "v_pp", "v_toolsig",
               "catchup_queries", "catchup_certs", "reject_timeout_all", "hold_len_max_all", "catchup_events_all"]


def task_v2(args):
    """V2: sim_e018 (CRN off) reproduces the E016 simulator values (mode direct, 7 cells x seeds 1-30)."""
    cell, method, e16 = args
    out_rows = []
    for seed in CFG["v2"]["seeds"]:
        wl, out, sim = run_sim("chain", False, cell, method, seed)
        pc = per_call(sim)
        x = dict(out)
        x["reject_timeout_all"] = sum(1 for v in pc.values() if v["final"] == "REJECT" and v["reason"] == "timeout")
        x["hold_len_max_all"] = max([v["at"] - v["call_t"] for v in pc.values() if v["first"] == "DEFER"] or [0])
        x["catchup_events_all"] = sum(len(r) for r in sim.x_range)
        ref = e16[str(seed)]
        diff = [k for k in E16_METRICS if str(x[k]) != ref["sim_" + k]]
        out_rows.append({"check": "V2", "cell": cell, "method": method, "seed": seed, "equal": int(not diff),
                         "diff": ";".join(diff)})
    return out_rows


# ----------------------------------------------------------------- output helpers
def csv_text(cols, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow(["" if r.get(c) is None else r.get(c, "") for c in cols])
    return buf.getvalue()


def write_text(name, text):
    with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def fmt(x, nd=6):
    if x is None or x == "":
        return ""
    if isinstance(x, float):
        return ("%." + str(nd) + "f") % x
    return x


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


RES_COLS = ["part", "model", "delay", "cell", "late_max_mult", "method", "seed", "status", "attempt"] + BASE_KEYS + \
    ["catchup_queries", "catchup_certs", "range_all", "range_hosts", "range_lens", "chain_lens", "held_in_cu",
     "held_in_cu_timeout"] + ["req_c%d_warm" % c for c in (1, 2, 3, 4, 5)] + ["bytes_c%d_warm" % c for c in (1, 2, 3, 4, 5)] + \
    ["req_other", "bytes_warm", "bytes_all", "epochs", "wl_sha256"]
AGR_COLS = ["mode", "cell", "method", "seed", "status", "impl_status", "impl_attempts", "script_equal", "n_calls",
            "match_calls", "mismatch_calls", "mismatch_first", "mismatch_final", "mismatch_reason", "mismatch_time",
            "count_diff_abs", "other_diff_abs", "d_N1_run", "d_calls", "d_normal", "d_normal_err", "d_held",
            "d_wrongful_rev_blocks", "d_revoked_allowed", "sim_N1_run", "impl_range_all", "sim_range_all", "d_range_all",
            "impl_bytes_warm", "sim_bytes_warm", "bytes_equal", "req_equal", "any_diff", "log_sha256"]
DET_COLS = ["mode", "cell", "method", "seed", "host", "idx", "call_t", "impl_first", "impl_final", "impl_reason",
            "impl_at", "sim_first", "sim_final", "sim_reason", "sim_at"]


def summarise(rows, cell_cp, Delta):
    """rows of one (group, cell, method); main values = status ok first attempts only (B06 0절)."""
    ok = [r for r in rows if r["status"] == "ok"]
    s = {"runs_ok": len(ok), "first_fail": sum(1 for r in rows if r["status"] == "first_fail"),
         "retry_ok": sum(1 for r in rows if r["status"] == "retry_ok")}
    if not ok:
        return s
    n = lambda k: sum(int(r[k]) for r in ok)  # noqa: E731
    n1r = [int(r["N1_run"]) for r in ok]
    n1e = [int(x) for r in ok for x in str(r["n1_events"]).split(";") if x != ""]
    calls = n("calls")
    s.update({"N1": max(n1r), "N1_run_p50": q_near(n1r, 0.5), "N1_run_p95": q_near(n1r, 0.95),
              "N1_event_p50": q_near(n1e, 0.5), "N1_event_p95": q_near(n1e, 0.95),
              "runs_N1_gt_Delta": sum(1 for x in n1r if x > Delta),
              "N2_num": n("normal_err"), "N2_den": n("normal"),
              "N2": n("normal_err") / n("normal") if n("normal") else None,
              "N2_block": n("normal_err_block"), "N2_timeout": n("normal_err_timeout"),
              "N2_late_allow": n("normal_err") - n("normal_err_block") - n("normal_err_timeout"),
              "N3_full_per1000": 1000.0 * (n("q_total") + n("v_total")) / calls if calls else None,
              "calls": calls, "held": n("held"), "wrongful_rev_blocks": n("wrongful_rev_blocks")})
    if "req_c1_warm" in ok[0] and ok[0].get("req_c1_warm", "") != "":
        q = {c: n("req_c%d_warm" % c) for c in (1, 2, 3, 4, 5)}
        s.update({"req_periodic_cert_per1000": 1000.0 * q[1] / calls, "req_latest_cert_per1000": 1000.0 * q[2] / calls,
                  "req_range_per1000": 1000.0 * q[3] / calls, "req_crl_per1000": 1000.0 * (q[4] + q[5]) / calls,
                  "req_total_per1000": 1000.0 * sum(q.values()) / calls,
                  "req_total_eq_q_total": int(sum(q.values()) == n("q_total")),
                  "bytes_per1000": 1000.0 * n("bytes_warm") / calls,
                  "bytes_per_epoch": n("bytes_warm") / n("epochs") if n("epochs") else None})
    if ok[0]["model"] in ("chain", "impl"):
        rl = [int(x) for r in ok for x in str(r["range_lens"]).split(";") if x != ""]
        cl = [int(x) for r in ok for x in str(r["chain_lens"]).split(";") if x != ""]
        s.update({"range_total": n("range_all"), "range_per_run": n("range_all") / len(ok),
                  "runs_with_range": sum(1 for r in ok if int(r["range_all"]) > 0),
                  "run_hosts_with_range": n("range_hosts"),
                  "recovery_n": len(rl), "recovery_p50": q_near(rl, 0.5), "recovery_p95": q_near(rl, 0.95),
                  "recovery_max": max(rl) if rl else None,
                  "chain_n": len(cl), "chain_p50": q_near(cl, 0.5), "chain_p95": q_near(cl, 0.95),
                  "chain_max": max(cl) if cl else None,
                  "held_in_catchup": n("held_in_cu"), "held_in_catchup_timeout": n("held_in_cu_timeout")})
    else:
        for k in ("range_total", "range_per_run", "runs_with_range", "run_hosts_with_range", "recovery_n", "recovery_p50",
                  "recovery_p95", "recovery_max", "chain_n", "chain_p50", "chain_p95", "chain_max", "held_in_catchup",
                  "held_in_catchup_timeout"):
            s[k] = "NA"
        s["range_total"] = 0
    return s


SUM_COLS = ["group", "part", "model", "delay", "cell", "L", "d", "g", "r", "p_late", "late_max_mult", "method",
            "runs_planned", "runs_ok", "first_fail", "retry_ok", "N1", "N1_run_p50", "N1_run_p95", "N1_event_p50",
            "N1_event_p95", "runs_N1_gt_Delta", "N2", "N2_num", "N2_den", "N2_block", "N2_timeout", "N2_late_allow",
            "N3_full_per1000", "calls", "held", "wrongful_rev_blocks", "range_total", "range_per_run", "runs_with_range",
            "run_hosts_with_range", "recovery_n", "recovery_p50", "recovery_p95", "recovery_max", "chain_n", "chain_p50",
            "chain_p95", "chain_max", "held_in_catchup", "held_in_catchup_timeout", "req_periodic_cert_per1000",
            "req_latest_cert_per1000", "req_range_per1000", "req_crl_per1000", "req_total_per1000", "req_total_eq_q_total",
            "bytes_per1000", "bytes_per_epoch", "bytes_note", "impl_calls_compared", "impl_calls_matched",
            "impl_verdict_agreement", "impl_count_diff_abs_sum", "impl_n1_diff_abs_sum", "impl_other_diff_abs_sum",
            "impl_runs_any_diff", "impl_runs_script_equal", "impl_differs_from_sim"]


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--workers", type=int, default=None)
    args = ap.parse_args()
    log = Logger(os.path.join(HERE, "log.txt"))
    log("P7-E018 start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    try:
        _main(args, log)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E018 end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E018 end %s" % datetime.now().isoformat(timespec="seconds"))


def _main(args, log):
    global CFG
    import numpy as np
    cfgp = os.path.join(HERE, args.config)
    cfg = load_config(cfgp)
    CFG = cfg
    log("config %s sha256 %s · run.py sha256 %s · python %s · numpy %s" % (
        args.config, sha_file(cfgp), sha_file(os.path.abspath(__file__)), sys.version.split()[0], np.__version__))
    for k, v in cfg["files"].items():
        if k.endswith("_sha256"):
            continue
        log("file %s %s sha256 %s (config %s)" % (k, v, sha_file(P(v)), cfg["files"][k + "_sha256"]))
    I = cfg["inputs"]
    for k in list(I):
        if k.endswith("_sha256"):
            continue
        got = sha_file(P(I[k]))
        log("input %s %s sha256 %s" % (k, I[k], got))
        if got != I[k + "_sha256"]:
            raise RuntimeError("input %s sha256 %s != config %s" % (k, got, I[k + "_sha256"]))
    init_worker(cfg)
    Delta = cfg["consts"]["Delta"]
    cells48 = cfg["cells48"]
    for c in cells48:
        if c not in M["cell_by_name"]:
            raise RuntimeError("cell %s not in E014 cells" % c)
    methods = cfg["methods48"]
    seeds = cfg["seeds"]

    # E014 rows for V3
    e14 = {}
    with open(P(I["e014_results"]), "rb") as fh:
        lines = fh.read().decode("utf-8").splitlines(keepends=True)
    for ln in lines[1:]:
        f = next(csv.reader([ln]))
        if f[8] in methods:
            e14.setdefault((f[1], f[8]), {})[f[10]] = ln
    # implementation part I rows
    impl_ok = True
    impl_res = {}
    for c in cells48:
        p = P(os.path.join(cfg["impl"]["dir"], "parts", "direct__%s" % c, "results.csv"))
        if not os.path.exists(p):
            impl_ok = False
            log("part I: missing %s" % p)
            continue
        for r in read_csv(p):
            impl_res.setdefault((r["cell"], r["method"]), {})[r["seed"]] = r
    log("part I implementation parts present: %s (%d (cell, method) groups)" % (impl_ok, len(impl_res)))

    tasks = [(c, m, e14.get((c, m), {}), impl_res.get((c, m))) for c in cells48 for m in methods]
    p_tasks = [(c18, c) for c18, c in cfg["cells18"].items()]
    e16 = {}
    for r in read_csv(P(I["e016_results"])):
        if r["mode"] == "direct":
            e16.setdefault((r["cell"], r["method"]), {})[r["seed"]] = r
    v2_tasks = [(c, m, e16[(c, m)]) for c in cfg["v2"]["cells"] for m in methods]
    workers = args.workers or cfg["workers"]
    log("tasks: %d (cell, method) x 200 seeds x 4 runs · %d P cells x 200 · %d V2 jobs x 30 · workers %d"
        % (len(tasks), len(p_tasks), len(v2_tasks), workers))
    with Pool(workers, initializer=init_worker, initargs=(cfg,)) as pool:
        out_cm = []
        for i, o in enumerate(pool.imap_unordered(task_cm, tasks, chunksize=1)):
            out_cm.append(o)
            if (i + 1) % 12 == 0:
                log("progress (cell, method) %d/%d %s" % (i + 1, len(tasks), datetime.now().isoformat(timespec="seconds")))
        out_p = pool.map(task_p, p_tasks, chunksize=1)
        out_v2 = pool.map(task_v2, v2_tasks, chunksize=1)
    log("simulation finished %s" % datetime.now().isoformat(timespec="seconds"))

    corder = {c: i for i, c in enumerate(cells48)}
    morder = {"P_fix": 0, "e": 1, "P": 2}
    porder = {"S": 0, "C": 1, "X": 2, "I": 3}
    results, v3, v1, cls, agr, det = [], [], [], [], [], []
    traces = []
    bundles = []
    for o in out_cm:
        for ln in o["log"]:
            log(ln)
        results += o["results"]; v1 += o["v1"]; cls += o["cls"]; agr += o["agr"]; det += o["det"]
        v3 += [(o["cell"], o["method"], s, e) for s, e in o["v3"]]
        if o["trace"]:
            traces.append((corder[o["cell"]], morder[o["method"]], o["trace"]))
        if o["bundle_sha"]:
            bundles.append("%s  impl/parts/direct__%s/logs/%s_%s.jsonl.gz" % (o["bundle_sha"], o["cell"], o["cell"], o["method"]))
    for o in out_p:
        for ln in o["log"]:
            log(ln)
        results += o["results"]
    v2 = [r for o in out_v2 for r in o]
    key = lambda r: (porder[r["part"]], r["model"], r["delay"], corder.get(r["cell"], 99), morder[r["method"]], int(r["seed"]),  # noqa: E731
                     int(r.get("attempt", 1)))
    results.sort(key=key)
    for r in results:
        r.setdefault("late_max_mult", M["cell_by_name"][r["cell"]][1]["late_max_mult"])
    write_text("results.csv", csv_text(RES_COLS, results))
    agr.sort(key=lambda r: (corder[r["cell"]], morder[r["method"]], int(r["seed"])))
    write_text("agreement.csv", csv_text(AGR_COLS, agr))
    det.sort(key=lambda r: (corder[r["cell"]], morder[r["method"]], int(r["seed"]), int(r["host"]), int(r["idx"])))
    write_text("agreement_detail.csv", csv_text(DET_COLS, det))
    write_text("impl_logs_sha256.txt", "\n".join(sorted(bundles)) + "\n")
    traces.sort()
    write_text("trace_examples.txt", "# B06 2절: one example per (cell, method) = the run with the largest |N1_run chain - cum| "
               "(sequential delays; first seed on ties); host = host of the larger maximum-lag allow. Example only.\n\n"
               + "\n".join(t for _a, _b, t in traces))
    log("results.csv %d rows · agreement.csv %d · agreement_detail.csv %d · traces %d"
        % (len(results), len(agr), len(det), len(traces)))

    # ------------------------------------------------ regression V1-V5
    reg = []
    for c in cells48:
        for m in methods:
            for dl in ("seq", "crn"):
                rr = [x for x in v1 if x["cell"] == c and x["method"] == m and x["delay"] == dl]
                reg.append({"check": "V1 wl_sha256 chain = cum", "cell": c, "method": m, "delay": dl, "runs": len(rr),
                            "runs_equal": sum(x["wl_sha_equal"] for x in rr)})
                if m == "e":
                    reg.append({"check": "V1 (e) values chain = cum", "cell": c, "method": m, "delay": dl, "runs": len(rr),
                                "runs_equal": sum(x["e_values_equal"] for x in rr)})
    V1 = all(r["runs"] == len(seeds) and r["runs_equal"] == r["runs"] for r in reg if r["check"].startswith("V1"))
    for c in cfg["v2"]["cells"]:
        for m in methods:
            rr = [x for x in v2 if x["cell"] == c and x["method"] == m]
            reg.append({"check": "V2 sim_e018 = E016 sim values", "cell": c, "method": m, "delay": "seq", "runs": len(rr),
                        "runs_equal": sum(x["equal"] for x in rr),
                        "first_diff": ";".join(sorted({d for x in rr for d in x["diff"].split(";") if d}))})
    V2 = all(r["runs"] == len(cfg["v2"]["seeds"]) and r["runs_equal"] == r["runs"] for r in reg if r["check"].startswith("V2"))
    for c in cells48:
        for m in methods:
            rr = [x for x in v3 if x[0] == c and x[1] == m]
            reg.append({"check": "V3 cum_e018 row = E014 results.csv row", "cell": c, "method": m, "delay": "seq",
                        "runs": len(rr), "runs_equal": sum(x[3] for x in rr)})
    V3 = all(r["runs"] == len(seeds) and r["runs_equal"] == r["runs"] for r in reg if r["check"].startswith("V3"))
    # V4: implementation rows = E015 rows (E015 result columns)
    e15 = {(r["mode"], r["cell"], r["method"], r["seed"]): r for r in read_csv(P(I["e015_results"]))}
    with open(P(I["e015_results"]), encoding="utf-8") as fh:
        e15_cols = next(csv.reader([fh.readline()]))
    V4 = impl_ok
    for c in cfg["v4"]["cells"]:
        for m in methods:
            mine = impl_res.get((c, m), {})
            eq = 0
            diffs = set()
            for sd, r in mine.items():
                ref = e15.get(("direct", c, m, sd))
                dd = [k for k in e15_cols if ref is None or r.get(k) != ref.get(k)]
                eq += int(not dd)
                diffs |= set(dd)
            ok4 = len(mine) == 30 and eq == 30
            V4 = V4 and ok4
            reg.append({"check": "V4 impl row = E015 direct row (all E015 columns)", "cell": c, "method": m, "delay": "seq",
                        "runs": len(mine), "runs_equal": eq, "first_diff": ";".join(sorted(diffs))})
    # V5: bytes impl = sim (seeds 1-30)
    b_runs = [a for a in agr if a.get("status") == "ok"]
    V5 = impl_ok and len(b_runs) == len(cells48) * len(methods) * 30 and all(a["bytes_equal"] == 1 for a in b_runs)
    reg.append({"check": "V5 bytes impl = chain sim (per kind, warm and all)", "cell": "all48", "method": "P_fix,e",
                "delay": "seq", "runs": len(b_runs), "runs_equal": sum(a["bytes_equal"] for a in b_runs)})
    write_text("regression.csv", csv_text(["check", "cell", "method", "delay", "runs", "runs_equal", "first_diff"], reg))
    log("regression: V1 %s · V2 %s · V3 %s · V4 %s · V5 %s" % (V1, V2, V3, V4, V5))

    # ------------------------------------------------ summary
    groups = {}
    for r in results:
        g = {"S": "S_chain_sim_seq", "C": "C_cum_sim_seq", "I": "I_impl"}.get(r["part"])
        if r["part"] == "X":
            g = "X_%s_sim_crn" % r["model"]
        groups.setdefault((g, r["part"], r["model"], r["delay"], r["cell"], r["method"]), []).append(r)
    # cumulative P of the 18 cells: E013 results.csv (read)
    cell18_inv = {v: k for k, v in cfg["cells18"].items()}
    for r in read_csv(P(I["e013_results"])):
        if r["method"] == "P":
            c = cfg["cells18"][r["cell"]]
            rr = {k: r[k] for k in BASE_KEYS if k in r}
            rr.update({"part": "C", "model": "cum", "delay": "seq", "cell": c, "method": "P", "seed": r["seed"],
                       "status": "ok" if (r["status"] == "ok" and r["attempts"] == "1") else r["status"]})
            for k in ("q_crl", "v_crl"):
                rr.setdefault(k, r.get(k, 0))
            groups.setdefault(("C_cum_sim_seq_E013", "C", "cum", "seq", c, "P"), []).append(rr)
    agr_by = {}
    for a in agr:
        agr_by.setdefault((a["cell"], a["method"]), []).append(a)
    summ = []
    gorder = {"S_chain_sim_seq": 0, "C_cum_sim_seq": 1, "C_cum_sim_seq_E013": 2, "X_chain_sim_crn": 3, "X_cum_sim_crn": 4,
              "I_impl": 5}
    for (g, part, model, delay, c, m), rows in sorted(groups.items(), key=lambda kv: (gorder[kv[0][0]], corder.get(kv[0][4], 99),
                                                                                      morder[kv[0][5]])):
        cp = M["cell_by_name"][c][1]
        s = summarise(rows, cp, Delta)
        s.update({"group": g, "part": part, "model": model, "delay": delay, "cell": c, "L": cp["L"], "d": cp["d"],
                  "g": cp["g"], "r": cp["r"], "p_late": cp["p_late"], "late_max_mult": cp["late_max_mult"], "method": m,
                  "runs_planned": 30 if part == "I" else len(seeds)})
        if g == "C_cum_sim_seq_E013":
            s["bytes_note"] = "E013 results.csv (read); no byte rerun registered"
            for k in ("range_total",):
                s[k] = 0
        elif model == "cum":
            s["bytes_note"] = "author's comparison encoding (cumulative list)"
        elif model == "chain":
            s["bytes_note"] = "implementation body form" if V5 else "NOT REPORTED (V5 failed)"
            if not V5:
                for k in ("bytes_per1000", "bytes_per_epoch"):
                    s[k] = ""
        else:
            s["bytes_note"] = "implementation bytes (link.py body)"
        if part == "I":
            aa = [a for a in agr_by.get((c, m), []) if a.get("status") == "ok"]
            cc = sum(a["n_calls"] for a in aa); mt = sum(a["match_calls"] for a in aa)
            s.update({"impl_calls_compared": cc, "impl_calls_matched": mt,
                      "impl_verdict_agreement": (mt / cc) if cc else None,
                      "impl_count_diff_abs_sum": sum(a["count_diff_abs"] for a in aa),
                      "impl_n1_diff_abs_sum": sum(abs(a["d_N1_run"]) for a in aa),
                      "impl_other_diff_abs_sum": sum(a["other_diff_abs"] for a in aa),
                      "impl_runs_any_diff": sum(a["any_diff"] for a in aa),
                      "impl_runs_script_equal": sum(1 for a in aa if a["script_equal"] is True)})
            s["impl_differs_from_sim"] = int(bool(cc != mt or s["impl_count_diff_abs_sum"]))
        summ.append({k: fmt(v) for k, v in s.items()})
    write_text("summary.csv", csv_text(SUM_COLS, summ))
    log("summary.csv %d rows" % len(summ))
    S = {(x["group"], x["cell"], x["method"]): x for x in summ}

    # ------------------------------------------------ bootstrap (B06 0절)
    BS = cfg["bootstrap"]
    ss = sorted(seeds); nS = len(ss); sidx = {sd: i for i, sd in enumerate(ss)}
    brng = random.Random(BS["seed"])
    C = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            C[b, brng.randrange(nS)] += 1
    e2, e3 = cfg["eps2"], cfg["eps3"]

    def ci(x):
        lo, hi = np.percentile(x, [2.5, 97.5])
        return float(lo), float(hi)

    def three(lo, hi, eps):
        if lo > eps or hi < -eps:
            return "다르다"
        if lo >= -eps and hi <= eps:
            return "작다(동등 범위 안)"
        return "미결정"

    run_by = {}
    for r in results:
        if r["status"] == "ok" and r["part"] in ("S", "C", "X"):
            run_by[(r["model"], r["delay"], r["cell"], r["method"], int(r["seed"]))] = r

    def arrays(model, delay, c, m):
        arr = np.zeros((nS, 4), dtype=np.int64)
        n1 = np.zeros(nS, dtype=np.int64)
        held = np.zeros(nS, dtype=np.int64)
        for sd in ss:
            x = run_by.get((model, delay, c, m, sd))
            if x is None:
                return None
            arr[sidx[sd]] = [x["normal_err"], x["normal"], x["q_total"] + x["v_total"], x["calls"]]
            n1[sidx[sd]] = x["N1_run"]; held[sidx[sd]] = x["held"]
        return arr, n1, held

    cmp_rows, dec_rows = [], []
    for c in cells48:
        for m in methods:
            pt = {}
            for dl in ("seq", "crn"):
                A = arrays("chain", dl, c, m); B = arrays("cum", dl, c, m)
                if A is None or B is None:
                    continue
                SA, SB = C @ A[0], C @ B[0]
                tA, tB = A[0].sum(axis=0), B[0].sum(axis=0)
                n2a, n2b = tA[0] / tA[1], tB[0] / tB[1]
                n3a, n3b = 1000.0 * tA[2] / tA[3], 1000.0 * tB[2] / tB[3]
                d2lo, d2hi = ci(SA[:, 0] / SA[:, 1] - SB[:, 0] / SB[:, 1])
                row = {"cell": c, "late_max_mult": M["cell_by_name"][c][1]["late_max_mult"], "method": m, "delay": dl,
                       "N1_chain": int(A[1].max()), "N1_cum": int(B[1].max()), "N1_diff": int(A[1].max() - B[1].max()),
                       "N2_chain": n2a, "N2_cum": n2b, "N2_diff": n2a - n2b, "N2_diff_lo": d2lo, "N2_diff_hi": d2hi,
                       "N2_class_eps2": three(d2lo, d2hi, e2),
                       "N3_chain": n3a, "N3_cum": n3b, "N3_diff": n3a - n3b,
                       "held_chain": int(A[2].sum()), "held_cum": int(B[2].sum()), "held_diff": int(A[2].sum() - B[2].sum())}
                if n3b == 0:
                    row.update({"N3_rel": "기준 0", "N3_rel_lo": "", "N3_rel_hi": "", "N3_class_eps3": "기준 0"})
                else:
                    r3lo, r3hi = ci((1000.0 * SA[:, 2] / SA[:, 3]) / (1000.0 * SB[:, 2] / SB[:, 3]) - 1.0)
                    row.update({"N3_rel": n3a / n3b - 1.0, "N3_rel_lo": r3lo, "N3_rel_hi": r3hi,
                                "N3_class_eps3": three(r3lo, r3hi, e3)})
                cc = [x for x in cls if x["cell"] == c and x["method"] == m and x["delay"] == dl]
                row.update({"hosts_diff_in_range_wait": sum(x["hosts_diff_in_range_wait"] for x in cc),
                            "hosts_diff_outside_range_wait": sum(x["hosts_diff_outside_range_wait"] for x in cc),
                            "hosts_diff_no_catchup": sum(x["hosts_diff_no_catchup"] for x in cc)})
                cmp_rows.append({k: fmt(v) for k, v in row.items()})
                pt[dl] = row
            if "seq" in pt and "crn" in pt:
                for met in ("N1", "N2", "N3", "held"):
                    ds, dc = pt["seq"][met + "_diff"], pt["crn"][met + "_diff"]
                    dec_rows.append({"cell": c, "method": m, "metric": met, "delta_seq": fmt(ds), "delta_crn": fmt(dc),
                                     "remainder": fmt(ds - dc)})
    write_text("compare_chain_vs_cum.csv", csv_text(list(cmp_rows[0].keys()), cmp_rows))
    write_text("decomposition.csv", csv_text(["cell", "method", "metric", "delta_seq", "delta_crn", "remainder"], dec_rows))
    log("compare_chain_vs_cum.csv %d rows · decomposition.csv %d rows" % (len(cmp_rows), len(dec_rows)))

    # ------------------------------------------------ 17절 table (values only; the comparison is the verifier's)
    s17 = []
    for c in cells48:
        cp = M["cell_by_name"][c][1]
        for m in methods:
            s17.append({"cell": c, "L": cp["L"], "d": cp["d"], "p_late": cp["p_late"], "late_max_mult": cp["late_max_mult"],
                        "method": m, "N1_max_chain_sim_seeds_1_200": S.get(("S_chain_sim_seq", c, m), {}).get("N1", ""),
                        "N1_max_cum_sim_seeds_1_200": S.get(("C_cum_sim_seq", c, m), {}).get("N1", ""),
                        "N1_max_impl_seeds_1_30": S.get(("I_impl", c, m), {}).get("N1", "")})
    write_text("fig_n1_for_s17.csv", csv_text(list(s17[0].keys()), s17))

    # ------------------------------------------------ baseline verdict lines (B02 6절, design 2절 H2 / H3), G01-G16
    base = baseline_lines(cfg, results, np, C, sidx, log)

    # ------------------------------------------------ report (generated)
    write_report(cfg, summ, S, reg, cmp_rows, base, (V1, V2, V3, V4, V5), impl_ok, results, agr, log)


def baseline_lines(cfg, results, np, C, sidx, log):
    I = cfg["inputs"]
    grid = sorted(k for k in cfg["cells18"] if k.startswith("G"))
    Delta, e2, e3 = cfg["consts"]["Delta"], cfg["eps2"], cfg["eps3"]
    nS = len(sidx)
    per = {}       # (variant, cell, method) -> rows by seed

    def add(variant, cell, method, seed, d):
        if int(seed) not in sidx:          # only the configured seeds (1-200)
            return
        per.setdefault((variant, cell, method), {})[int(seed)] = d

    def mk(r):
        return {"N1_run": int(r["N1_run"]), "normal_err": int(r["normal_err"]), "normal": int(r["normal"]),
                "full": int(r["q_total"]) + int(r["v_total"]), "core": int(r["q_total"]) + int(r["v_total"]) - int(r.get("v_toolsig") or 0),
                "calls": int(r["calls"]), "wrongful": int(r["wrongful_rev_blocks"]), "ok": r["status"] == "ok" and str(r.get("attempts", r.get("attempt", "1"))) == "1",
                "L": r.get("L"), "d": r.get("d"), "g": r.get("g"), "r": r.get("r"), "p_late": r.get("p_late")}
    for r in read_csv(P(I["e003_results"])):
        if r["set"] != "grid":
            continue
        m = r["sub"] if r["method"] == "c" else r["method"]
        if m in ("a", "a_cache", "c1", "c2", "d"):
            add("B", r["cell"], m, r["seed"], mk(r))
    for r in read_csv(P(I["e011b_results"])):
        if r["source"] == "E003" and r["variant"] == "rtuf" and r["method"] == "b_plus" and r["set"] == "grid":
            add("B", r["cell"], "b_plus", r["seed"], mk(r))
    for r in read_csv(P(I["e013_results"])):
        if r["method"] == "P_fix" and r["cell"] in grid:
            add("cum", r["cell"], "P_fix", r["seed"], mk(r))
    for r in results:
        if r["part"] == "S" and r["method"] == "P_fix" and r["status"] == "ok":
            c18 = {v: k for k, v in cfg["cells18"].items()}.get(r["cell"])
            if c18 in grid:
                d = dict(r); d["v_toolsig"] = 0; d["attempts"] = 1
                add("chain", c18, "P_fix", r["seed"], mk(d))
    # cell parameter check: E003 baseline rows vs E014 cells
    bad = []
    for c in grid:
        cp = M["cell_by_name"][cfg["cells18"][c]][1]
        for (v, cc, m), rows in per.items():
            if cc == c and v == "B":
                x = rows[min(rows)]
                if x["L"] is not None and (int(x["L"]), int(x["d"]), int(x["g"]), int(x["r"]), float(x["p_late"])) != \
                        (cp["L"], cp["d"], cp["g"], cp["r"], float(cp["p_late"])):
                    bad.append((c, m))
    if bad:
        raise RuntimeError("baseline cell parameters differ from E014 cells: %r" % bad)
    BASE = ["a", "a_cache", "b_plus", "c1", "c2", "d"]

    def summ(v, c, m):
        rows = per[(v, c, m)]
        if len(rows) != nS or not all(x["ok"] for x in rows.values()):
            return None
        arr = np.zeros((nS, 5), dtype=np.int64)
        for sd, x in rows.items():
            arr[sidx[sd]] = [x["normal_err"], x["normal"], x["full"], x["core"], x["calls"]]
        t = arr.sum(axis=0)
        Sm = C @ arr
        return {"N1": max(x["N1_run"] for x in rows.values()), "N2": t[0] / t[1], "N3_full": 1000.0 * t[2] / t[4],
                "N3_core": 1000.0 * t[3] / t[4], "wrongful": sum(x["wrongful"] for x in rows.values()),
                "bN2": Sm[:, 0] / Sm[:, 1], "bN3_full": 1000.0 * Sm[:, 2] / Sm[:, 4], "bN3_core": 1000.0 * Sm[:, 3] / Sm[:, 4]}
    vrows, crows, lines = [], [], {}
    for pm in ("chain", "cum"):
        Sx, comp = {}, {}
        for c in grid:
            Pp = summ(pm, c, "P_fix")
            for B in BASE:
                Bb = summ("B", c, B)
                if Pp is None or Bb is None:
                    raise RuntimeError("baseline verdict: missing or failed runs %s %s %s" % (pm, c, B))
                for acc in ("full", "core"):
                    col = "N3_" + acc
                    f1 = Bb["N1"] > Delta; f2 = Bb["N2"] > Pp["N2"] + e2; f3 = Bb[col] > (1 + e3) * Pp[col]
                    Sx[(c, B, acc)] = not (f1 or f2 or f3)
                    vrows.append({"P_model": pm, "cell": c, "baseline": B, "accounting": acc, "N1_B": Bb["N1"],
                                  "N2_B": fmt(Bb["N2"]), "N3_B": fmt(Bb[col]), "N1_P": Pp["N1"], "N2_P": fmt(Pp["N2"]),
                                  "N3_P": fmt(Pp[col]), "worse_N1": int(f1), "worse_N2": int(f2), "worse_N3": int(f3),
                                  "S_B": int(Sx[(c, B, acc)])})
                lo2, hi2 = np.percentile(Bb["bN2"] - Pp["bN2"], [2.5, 97.5])
                lof, hif = np.percentile(Bb["bN3_full"] / Pp["bN3_full"] - 1.0, [2.5, 97.5])
                loc, hic = np.percentile(Bb["bN3_core"] / Pp["bN3_core"] - 1.0, [2.5, 97.5])
                comp[(c, B)] = (lo2 > e2, lof > e3, loc > e3)
                crows.append({"P_model": pm, "cell": c, "baseline": B, "N2_diff_point": fmt(Bb["N2"] - Pp["N2"]),
                              "N2_diff_lo": fmt(float(lo2)), "N2_diff_hi": fmt(float(hi2)), "claim_N2_better": int(lo2 > e2),
                              "N3full_rel_point": fmt(Bb["N3_full"] / Pp["N3_full"] - 1.0), "N3full_rel_lo": fmt(float(lof)),
                              "N3full_rel_hi": fmt(float(hif)), "claim_N3full_better": int(lof > e3),
                              "N3core_rel_point": fmt(Bb["N3_core"] / Pp["N3_core"] - 1.0), "N3core_rel_lo": fmt(float(loc)),
                              "N3core_rel_hi": fmt(float(hic)), "claim_N3core_better": int(loc > e3)})
            for acc in ("full", "core"):
                Sx[(c, "c", acc)] = Sx[(c, "c1", acc)] or Sx[(c, "c2", acc)]
        PLAN_B = ["a", "a_cache", "b_plus", "c", "d"]
        P_fail = [c for c in grid if summ(pm, c, "P_fix")["N1"] > Delta]
        ln = {"proposal": "P_fix (%s)" % ("chained-certificate simulation sim_e018, seeds 1-200" if pm == "chain"
                                          else "cumulative-certificate simulation, E013 results.csv"),
              "baselines": "a, a_cache (E003) · b_plus R-TUF (E011b rtuf) · c = c1 or c2 (E003) · d (E003)",
              "proposal_N1_over_Delta_cells": P_fail}
        for acc in ("full", "core"):
            stop_B = [B for B in PLAN_B if all(Sx[(c, B, acc)] for c in grid)]
            go = (not any(Sx[(c, B, acc)] for c in grid for B in PLAN_B)) and not P_fail
            ln["B02_line_N3_" + acc] = "Stop" if (stop_B or P_fail) else ("Go" if go else "중간")
            ln["stop_baselines_N3_" + acc] = stop_B
            ln["cells_S_B_N3_" + acc] = {B: [c for c in grid if Sx[(c, B, acc)]] for B in PLAN_B}
        ln["stop_baselines_both_accountings"] = [B for B in PLAN_B if all(Sx[(c, B, "full")] and Sx[(c, B, "core")] for c in grid)]
        ln["original_threshold_exists_B_all_cells_N1_le_Delta"] = [B for B in BASE if all(summ("B", c, B)["N1"] <= Delta for c in grid)]
        ln["H2_P_wrongful_blocks_sync_cells"] = sum(summ(pm, c, "P_fix")["wrongful"] for c in grid
                                                    if float(M["cell_by_name"][cfg["cells18"][c]][1]["p_late"]) == 0)
        ln["H2_N2_claim_cells_CI_lo_gt_eps2"] = {B: [c for c in grid if comp[(c, B)][0]] for B in BASE}
        ln["H3_point_narrowing_cells"] = {acc: {B: [c for c in grid if summ(pm, c, "P_fix")["N3_" + acc] >
                                                    summ("B", c, B)["N3_" + acc] / (1 + e3)] for B in BASE}
                                          for acc in ("full", "core")}
        ln["H3_N3_claim_cells_CI_full"] = {B: [c for c in grid if comp[(c, B)][1]] for B in BASE}
        ln["H3_N3_claim_cells_CI_core"] = {B: [c for c in grid if comp[(c, B)][2]] for B in BASE}
        ln["H3_N3_claim_cells_CI_both"] = {B: [c for c in grid if comp[(c, B)][1] and comp[(c, B)][2]] for B in BASE}
        lines[pm] = ln
    write_text("baseline_verdict.csv", csv_text(list(vrows[0].keys()), vrows))
    write_text("baseline_compare.csv", csv_text(list(crows[0].keys()), crows))
    with open(os.path.join(HERE, "baseline_lines.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(lines, fh, ensure_ascii=False, indent=1)
    log("baseline lines: chain %s / %s · cumulative %s / %s (N3 full / core)" % (
        lines["chain"]["B02_line_N3_full"], lines["chain"]["B02_line_N3_core"], lines["cum"]["B02_line_N3_full"],
        lines["cum"]["B02_line_N3_core"]))
    return lines


def write_report(cfg, summ, S, reg, cmp_rows, base, V, impl_ok, results, agr, log):
    V1, V2, V3, V4, V5 = V
    Delta = cfg["consts"]["Delta"]
    L = ["# P7-E018 report (generated by run.py from summary.csv / regression.csv / compare_chain_vs_cum.csv / "
         "baseline_lines.json; no hand-written numbers)", ""]
    alert = [x for x in summ if x["method"] == "P_fix" and x["group"] in ("S_chain_sim_seq", "I_impl")
             and x.get("N1", "") != "" and int(x["N1"]) > Delta]
    if alert:
        L.append("**ALERT (B06 2절): P_fix cell N1 > Delta %d: %s — 사용자에게 올림 (설계서 2절 H1 기각 기준)**" % (
            Delta, ", ".join("%s/%s N1 %s" % (x["group"], x["cell"], x["N1"]) for x in alert)))
    else:
        L.append("- ALERT check (B06 2절): no P_fix cell with N1 > Delta %d in part S or part I." % Delta)
    L += ["", "## ① harness checks", "",
          "- V1 (S, X) chain (e) = cumulative (e) values and gen_workload sha256 equal: **%s**" % V1,
          "- V2 sim_e018 (CRN off) = E016 simulator values, 7 cells x {P_fix, e} x seeds 1-30: **%s**" % V2,
          "- V3 cum_e018 (CRN off) rows = E014 results.csv rows, 48 cells x {P_fix, e} x seeds 1-200: **%s**" % V3,
          "- V4 implementation rows = E015 direct rows (D06m2, D16m2, G15): **%s**" % V4,
          "- V5 bytes implementation = chain simulator (seeds 1-30): **%s**" % V5,
          "- rows: regression.csv", ""]
    # accounting
    def cnt(part, st):
        return sum(1 for r in results if r["part"] == part and r["status"] == st)
    L += ["## ⑧ accounting (first attempts; B06 0절)", ""]
    for part, planned in (("S", 22800), ("C", 19200), ("X", 38400), ("I", 2880)):
        L.append("- part %s: planned %d · first-attempt ok %d · first-attempt failed %d · retry ok %d · retry failed %d"
                 % (part, planned, cnt(part, "ok"), cnt(part, "first_fail"), cnt(part, "retry_ok"), cnt(part, "retry_fail")))
    L.append("- part I: implementation parts present = %s" % impl_ok)
    L += ["", "## ③ implementation vs simulator (E016 compare, sim_e018 part S seeds 1-30)", "",
          "| cell | method | calls | matched | agreement | count diff | N1 diff | other diff | runs any diff | flag |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for x in summ:
        if x["group"] == "I_impl":
            L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                x["cell"], x["method"], x["impl_calls_compared"], x["impl_calls_matched"], x["impl_verdict_agreement"],
                x["impl_count_diff_abs_sum"], x["impl_n1_diff_abs_sum"], x["impl_other_diff_abs_sum"],
                x["impl_runs_any_diff"], "DIFFERS" if x["impl_differs_from_sim"] == 1 else ""))
    L += ["", "## ② / ⑦ N1 maxima, N2, N3 per cell (three columns; full table summary.csv, fig_n1_for_s17.csv)", "",
          "| cell | method | N1 chain sim | N1 cum sim | N1 impl | N2 chain | N2 cum | N2 impl | N3 chain | N3 cum | N3 impl | range/run chain | bytes/1000 impl | bytes/1000 chain sim | bytes/1000 cum |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in cfg["cells48"]:
        for m in cfg["methods48"]:
            a, b, i = S.get(("S_chain_sim_seq", c, m), {}), S.get(("C_cum_sim_seq", c, m), {}), S.get(("I_impl", c, m), {})
            L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                c, m, a.get("N1", ""), b.get("N1", ""), i.get("N1", ""), a.get("N2", ""), b.get("N2", ""), i.get("N2", ""),
                a.get("N3_full_per1000", ""), b.get("N3_full_per1000", ""), i.get("N3_full_per1000", ""),
                a.get("range_per_run", ""), i.get("bytes_per1000", ""), a.get("bytes_per1000", ""), b.get("bytes_per1000", "")))
    L += ["", "## ⑥ comparison lines chain vs cumulative (0절 3단계; CIs per cell are individual and exploratory)", ""]
    for dl in ("seq", "crn"):
        rr = [x for x in cmp_rows if x["delay"] == dl]
        for k, nm in (("N2_class_eps2", "N2"), ("N3_class_eps3", "N3 rel")):
            cnts = {}
            for x in rr:
                cnts[x[k]] = cnts.get(x[k], 0) + 1
            L.append("- %s %s: %s (of %d cell x method)" % (dl, nm, ", ".join("%s %d" % kv for kv in sorted(cnts.items())), len(rr)))
        L.append("- %s N1 diff (chain - cum) nonzero in %d of %d; (run, host) first-difference classes: in range wait %d · "
                 "outside %d · no catch-up %d" % (dl, sum(1 for x in rr if int(x["N1_diff"]) != 0), len(rr),
                                                  sum(int(x["hosts_diff_in_range_wait"]) for x in rr),
                                                  sum(int(x["hosts_diff_outside_range_wait"]) for x in rr),
                                                  sum(int(x["hosts_diff_no_catchup"]) for x in rr)))
    L += ["", "## ⑤ baseline verdict lines (B02 6절, H2 / H3), G01-G16 (baseline_lines.json)", ""]
    for pm in ("chain", "cum"):
        b = base[pm]
        L.append("- %s: B02 line (N3 full) **%s** · (N3 core) **%s** · stop baselines full %s / core %s · P N1>Δ cells %s · "
                 "original threshold ∃B ∀c N1_B ≤ Δ: %s · H2 P wrongful (sync) %s" % (
                     b["proposal"], b["B02_line_N3_full"], b["B02_line_N3_core"], b["stop_baselines_N3_full"],
                     b["stop_baselines_N3_core"], b["proposal_N1_over_Delta_cells"],
                     b["original_threshold_exists_B_all_cells_N1_le_Delta"], b["H2_P_wrongful_blocks_sync_cells"]))
    L += ["", "## expected properties (results, not checks; B06 0절)", ""]
    for x in summ:
        if x["method"] == "P_fix" and x["group"] in ("S_chain_sim_seq", "I_impl", "C_cum_sim_seq") and float(x["p_late"]) == 0:
            lim = int(x["L"]) + int(x["d"])
            L.append("- %s %s P_fix N1 %s < L + d %d: %s" % (x["group"], x["cell"], x["N1"], lim, int(x["N1"]) < lim))
    write_text("report.md", "\n".join(L) + "\n")
    log("report.md written")


if __name__ == "__main__":
    main()
