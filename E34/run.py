#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E34: range-response loss, malformed range responses and gate-state restart, with and without recovery rules.

Registration: 01_B09_사전등록.md v1, 0절 + 3절 + 5-8절. Decisions  (RC300w included),
 (gate-state restart from a checkpoint file on disk; not a proxy process restart).
Harness: E15 direct mode. code/freshgate = byte copy of E15/code/freshgate (sha256 per file in config.yaml,
checked at start). code/e021h.py = byte copy of E21/code/e021h.py (Ctl, GenSched, GenLinkView reused).
All E34 additions are in code/e034h.py and in this driver. Logical ticks only; no wall-clock value enters a
metric or a verdict.

Usage:
  python -B run.py --config config.yaml                       full run: pass 1, pass 2 (H5-34), checks, summary
  python -B run.py --config config.yaml --out DIR --seeds 1,2 smoke test into another folder (numbers discarded)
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
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "code")
sys.path.insert(0, CODE)

from freshgate import evlog  # noqa: E402
from freshgate import sched as S  # noqa: E402
from freshgate.catalog import Catalog, synthetic_profile  # noqa: E402
from freshgate.core import CallCtx, REJECT  # noqa: E402
from freshgate.evlog import EventLog  # noqa: E402
from freshgate.harness import call_labels, run_direct  # noqa: E402
from freshgate.registry import Registry  # noqa: E402
from freshgate.script import Script  # noqa: E402
import e021h  # noqa: E402
import e034h  # noqa: E402

CONDS = [("K0", ["NR", "RC60", "RC300"]), ("F1a", ["NR", "RC60", "RC300"]), ("F1b", ["NR", "RC60", "RC300"]),
         ("F1c", ["NR", "RC60", "RC300"]), ("F2", ["NR", "RC60", "RC300"]),
         ("F3a", ["NR", "RC300", "RC300w"]), ("F3b", ["NR", "RC300", "RC300w"])]
COND_ORDER = [c for c, _m in CONDS]
METHOD_ORDER = ["NR", "RC60", "RC300", "RC300w"]
OMEGA = {"NR": None, "RC60": 60, "RC300": 300, "RC300w": 300}
K0_OF = {"NR": "NR", "RC60": "RC60", "RC300": "RC300", "RC300w": "RC300"}   # README E34-08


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


class Logger:
    def __init__(self, path):
        self.fh = open(path, "a", encoding="utf-8", newline="\n")

    def __call__(self, msg):
        print(msg, flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()


# ------------------------------------------------------------------ target (E21-03, unchanged)
def pick_target(sc, L, d, T):
    cand = []
    for rv in sc.revocations:
        k_r = -(-rv["tau"] // L)
        if (k_r + 3) * L + d < T:
            cand.append((rv["tau"], rv["i"], k_r, rv["v"]))
    if not cand:
        return None
    tau, i, k_r, v = min(cand)
    return {"i": i, "tau": tau, "k_r": k_r, "v": v}


def artifact_kr(registry, h):
    for k, s in enumerate(registry.certs):
        if any(e["kind"] == "REVOKE_DEF" and e["target"] == h for e in s["body"]["dlog"]):
            return k
    return -1


# ------------------------------------------------------------------ stale intervals (README E34-05)
def stale_intervals(trace, d, L, t0, T):
    """trace: [(tick, k_H)] in time order (value before the first entry = -1; value at a tick = after its events).
    Returns merged [a, b) intervals inside [t0, T) where k_H(t) < k*(t)."""
    if t0 >= T:
        return []
    bps = {t0, T}
    for t, _k in trace:
        if t0 < t < T:
            bps.add(t)
    j = max(1, (t0 - d) // L + 1)
    while d + j * L < T:
        if d + j * L > t0:
            bps.add(d + j * L)
        j += 1
    pts = sorted(bps)
    out = []
    ti = 0
    cur = -1
    for a, b in zip(pts[:-1], pts[1:]):
        while ti < len(trace) and trace[ti][0] <= a:
            cur = trace[ti][1]
            ti += 1
        if cur < e034h.kstar(a, d, L):
            if out and out[-1][1] == a:
                out[-1][1] = b
            else:
                out.append([a, b])
    return out


def first_after(iv, r):
    for a, b in iv:
        if b > r:
            return max(a, r) if a < r else a, b
    return None


# ------------------------------------------------------------------ one run
RES_COLS = ["cond", "method", "cell", "seed", "status", "attempt", "eligible", "target_i", "tau", "k_r",
            "k_r_artifact", "k_r_check", "n1_bound", "hosts_established", "sig_ok",
            "N1_run", "n1_events", "allow_stale", "dec_apply", "held", "timeout_rejects", "restart_rejects",
            "N2_num", "N2_den", "N2_num_raw", "N2_den_raw", "N3_count",
            "gate_exc_rejects", "exc_n", "exc_tick", "exc_type", "exc_msg", "old_gen_events", "start_dropped",
            "halted_dropped", "abandon", "retry", "late_ignored", "range_error", "latest_error",
            "ckpt_write", "ckpt_bytes", "ckpt_reject", "ckpt_missing", "ckpt_load",
            "g_dropped", "f_dropped", "f_replaced", "f2_from0", "stuck_hosts",
            "calls", "log_rows", "log_sha256", "error"]
HOST_COLS = ["cond", "method", "cell", "seed", "host", "established", "t_f", "t_rs", "restart_catchup_pending",
             "g_dropped", "f_dropped", "f_replaced", "stale_ticks", "rec_start", "rec_end", "R_rec", "censored",
             "stuck", "N1_rec", "N2_rec_num", "N2_rec_den", "latest_sent", "range_sent", "range_bytes",
             "abandon", "retry", "late_ignored", "range_error", "latest_error", "ckpt_write", "ckpt_bytes",
             "ckpt_reject", "ckpt_missing", "ckpt_load", "allow_stale", "dec_apply"]


def run_one(cfg, cond, method, cell_id, seed, ckpt_dir):
    W = cfg["workload"]; consts = cfg["consts"]
    cell = cfg["cells"][cell_id]
    L, d, T = cell["L"], cell["d"], consts["T"]
    sc = Script(seed, W, cell["g"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    tgt = pick_target(sc, L, d, T)
    bound = max(0, L + d - 0 - 2)
    row = {"cond": cond, "method": method, "cell": cell_id, "seed": seed, "n1_bound": bound}
    if tgt is None and cond != "K0":
        row.update({"status": "ineligible", "eligible": 0})
        return row, [], None, b""
    k_r = tgt["k_r"] if tgt else None
    n_h = sc.n_hosts
    # set-up in the order of freshgate.harness.Run (K0 / NR reproduces the E15 log byte for byte)
    sched = S.Scheduler()
    log = EventLog(sched.clock)
    registry = Registry("P_fix", cell, sc, cat, seed, sched, log)
    registry.schedule()
    ctl = e021h.Ctl(n_h, r3_mode=True)          # E21-07 exception stop on every run (README E34-04)
    ctl.sched = sched; ctl.log = log
    st = e034h.RunStats(n_h)
    spec = None
    if cond != "K0":
        spec = {"kind": cond, "k_r": k_r, "L": L, "G": cond in ("F1a", "F1b", "F1c", "F2", "F3b")}
    links = [e034h.E034Link(h, seed, cell, sched, registry, log, spec, st) for h in range(n_h)]
    omega = OMEGA[method]
    ckpt_paths = [None] * n_h
    if method == "RC300w":
        os.makedirs(ckpt_dir, exist_ok=True)
        for h in range(n_h):
            ckpt_paths[h] = os.path.join(ckpt_dir, "h%d.json" % h)
            for p in (ckpt_paths[h], ckpt_paths[h] + ".tmp"):
                if os.path.exists(p):
                    os.remove(p)
    gates = []
    for h in range(n_h):
        gs = e021h.GenSched(sched, ctl, h, 0)
        view = e021h.GenLinkView(links[h], gs)
        gates.append(e034h.make_gate(method, h, cell, consts, gs, view, log, registry.pk, st, 0, omega, ckpt_paths[h]))
    ctl.gates = gates
    for g in gates:
        g.start()

    def on_call(h, idx):
        t, x = sc.calls[h][idx]
        v = sc.version_at(x, t)
        dv = cat.defs[v]
        normal, upd, sib = call_labels(registry, sc, x, v)
        log.ev("call", host=h, idx=idx, x=x, v=v, h=dv["h"], origin=dv["origin"], name=dv["name"],
               normal=normal, upd=upd, sib=sib, call_t=sched.now)
        if ctl.halted[h]:
            log.ev("verdict", host=h, idx=idx, verdict=REJECT, reason="gate_exception")
            ctl.gate_exc_rejects += 1
            return
        call = CallCtx(h, idx, t, dv["origin"], dv["name"], dv["h"], registry.presented_passport(v))
        ctl.gates[h].submit(call)

    for h in range(n_h):
        for idx, (t, _x) in enumerate(sc.calls[h]):
            sched.at(t, S.CALL, on_call, h, idx)

    restart_keys = []
    t_rs = [None] * n_h
    rs_pending = [None] * n_h

    def restart(h):
        """E21-06 procedure (E21 run.py restart(), for any host), + RC-3 warm start for RC300w."""
        old = ctl.gates[h]
        rs_pending[h] = int(old.catchup is not None)
        t_rs[h] = sched.now
        st.add(h, "restarts")
        ctl.gen[h] += 1
        for key in list(old.held.keys()):
            call = old.held.pop(key)
            old._final(call, REJECT, "restart")
            ctl.restart_rejects += 1
            restart_keys.append(key)
        gs = e021h.GenSched(sched, ctl, h, ctl.gen[h])
        view = e021h.GenLinkView(links[h], gs)
        g = e034h.make_gate(method, h, cell, consts, gs, view, log, registry.pk, st, ctl.gen[h], omega, ckpt_paths[h])
        if method == "RC300w":
            g.load_ckpt()
        st.ktrace[h].append((sched.now, g.k))
        gs.starting = True
        g.start()
        gs.starting = False
        if gs.dropped is not None:
            _t, cls, fn, args = gs.dropped
            sched.at(sched.now, cls, gs.wrap(fn), *args)
        ctl.gates[h] = g

    if cond == "F3a":
        for h in range(n_h):
            sched.at(k_r * L + 1, S.SEND, restart, h)
    if cond == "F3b":
        armed = [False] * n_h

        def on_range_sent(h, t_send):
            ln = links[h]
            if not armed[h] and ln.t_f is not None and t_send >= ln.t_f:
                armed[h] = True
                if t_send + 1 < T:
                    sched.at(t_send + 1, S.SEND, restart, h)
        for ln in links:
            ln.on_range_sent = on_range_sent
    sched.run()

    log_bytes = log.dumps().encode("utf-8")
    met, first, final, calls = evlog.metrics(log.rows, consts["warm"], consts["Delta"], W["n_revocations"])
    row.update({"status": "gate_exception" if ctl.exceptions else "ok", "eligible": int(tgt is not None)})
    if tgt is not None:
        kra = artifact_kr(registry, cat.defs[tgt["v"]]["h"])
        row.update({"target_i": tgt["i"], "tau": tgt["tau"], "k_r": k_r, "k_r_artifact": kra,
                    "k_r_check": int(kra == k_r)})
    tau_v = {}
    for r in log.rows:
        if r["ev"] == "judge" and r["kind"] == "REVOKE_DEF":
            tau_v[r["v"]] = r["t"]
    rr_set = set(restart_keys)
    rr_nw = sum(1 for k in restart_keys if calls[k]["call_t"] >= consts["warm"] and calls[k]["normal"])
    hrows = []
    n_est = 0
    stuck_hosts = 0
    for h in range(n_h):
        s = st.h[h]
        ln = links[h]
        hr = {"cond": cond, "method": method, "cell": cell_id, "seed": seed, "host": h,
              "t_rs": "" if t_rs[h] is None else t_rs[h],
              "restart_catchup_pending": "" if rs_pending[h] is None else rs_pending[h],
              "g_dropped": ln.g_dropped, "f_dropped": ln.f_dropped, "f_replaced": ln.f_replaced}
        for k in ("latest_sent", "range_sent", "range_bytes", "abandon", "retry", "late_ignored", "range_error",
                  "latest_error", "ckpt_write", "ckpt_bytes", "ckpt_reject", "ckpt_missing", "ckpt_load",
                  "allow_stale", "dec_apply"):
            hr[k] = s[k]
        # establishment and t_f (3-3)
        if cond == "K0":
            est, t_f = 1, None
        elif cond in ("F1a", "F1b", "F1c"):
            est, t_f = int(ln.f_dropped > 0), ln.t_f
        elif cond == "F2":
            est, t_f = int(ln.f_replaced > 0), ln.t_f
        elif cond == "F3a":
            est, t_f = int(t_rs[h] is not None), t_rs[h]
        else:
            est, t_f = int(t_rs[h] is not None and rs_pending[h] == 1), t_rs[h]
        hr["established"] = est
        hr["t_f"] = "" if t_f is None else t_f
        n_est += est if cond != "K0" else 0
        if t_f is not None:
            iv = stale_intervals(st.ktrace[h], d, L, t_f, T)
            hr["stale_ticks"] = sum(b - a for a, b in iv)
            fa = first_after(iv, t_f)
            if fa is None:
                rec_s, rec_e, R, cens = "", "", 0, 0
                lo, hi = t_f, t_f
            else:
                rec_s, rec_e = fa
                R = rec_e - rec_s
                cens = int(rec_e == T)
                lo, hi = t_f, t_f + R
            ref = max(t_f, k_r * L + 600) if cond == "F1c" else t_f
            fr = first_after(iv, ref)
            stuck = int(fr is not None and fr[1] == T)
            hr.update({"rec_start": rec_s, "rec_end": rec_e, "R_rec": R, "censored": cens, "stuck": stuck})
            if est:
                stuck_hosts += stuck
            n1r = 0; n2n = 0; n2d = 0
            for key, c in calls.items():
                if key[0] != h:
                    continue
                f = final[key]
                at = f["t"]
                if not (lo <= at <= hi):
                    continue
                v = c["v"]
                if f["verdict"] == "ALLOW" and v in tau_v and tau_v[v] <= at:
                    n1r = max(n1r, at - tau_v[v])
                if c["call_t"] >= consts["warm"] and c["normal"] and key not in rr_set:
                    n2d += 1
                    if f["verdict"] != "ALLOW" or (at - c["call_t"]) > consts["Delta"]:
                        n2n += 1
            hr.update({"N1_rec": n1r, "N2_rec_num": n2n, "N2_rec_den": n2d})
        hrows.append(hr)
    tot = lambda k: sum(st.h[h][k] for h in range(n_h))  # noqa: E731
    row.update({"hosts_established": n_est if cond != "K0" else n_h,
                "sig_ok": int(all(ln.sig_ok for ln in links)),
                "N1_run": met["N1_run"], "n1_events": met["n1_events"],
                "allow_stale": tot("allow_stale"), "dec_apply": tot("dec_apply"), "held": met["held"],
                "timeout_rejects": sum(1 for f in final.values() if f["verdict"] == "REJECT" and f["reason"] == "timeout"),
                "restart_rejects": ctl.restart_rejects,
                "N2_num_raw": met["normal_err"], "N2_den_raw": met["normal"],
                "N2_num": met["normal_err"] - rr_nw, "N2_den": met["normal"] - rr_nw,
                "N3_count": met["q_total"] + met["v_total"],
                "gate_exc_rejects": ctl.gate_exc_rejects, "exc_n": len(ctl.exceptions),
                "old_gen_events": ctl.old_gen_events, "start_dropped": ctl.start_dropped,
                "halted_dropped": ctl.halted_dropped,
                "g_dropped": sum(ln.g_dropped for ln in links), "f_dropped": sum(ln.f_dropped for ln in links),
                "f_replaced": sum(ln.f_replaced for ln in links), "f2_from0": sum(ln.f2_from0 for ln in links),
                "stuck_hosts": stuck_hosts if cond != "K0" else "",
                "calls": len(calls), "log_rows": log_bytes.count(b"\n"),
                "log_sha256": hashlib.sha256(log_bytes).hexdigest()})
    for k in ("abandon", "retry", "late_ignored", "range_error", "latest_error", "ckpt_write", "ckpt_bytes",
              "ckpt_reject", "ckpt_missing", "ckpt_load"):
        row[k] = tot(k)
    if ctl.exceptions:
        e = ctl.exceptions[0]
        row.update({"exc_tick": e[0], "exc_type": e[2], "exc_msg": e[3]})
    ktr = [list(map(list, st.ktrace[h])) for h in range(n_h)] if cond == "K0" else None
    return row, hrows, ktr, log_bytes


def run_plain(cfg, cell_id, seed):
    """H3-34: unchanged E15 direct harness (no wrapper, no E34 link), method P_fix."""
    W = cfg["workload"]; consts = cfg["consts"]; cell = cfg["cells"][cell_id]
    sc = Script(seed, W, cell["g"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    run = run_direct("P_fix", cell, consts, seed, sc, cat)
    b = run.log.dumps().encode("utf-8")
    return {"cell": cell_id, "seed": seed, "plain_log_sha256": hashlib.sha256(b).hexdigest()}


def job(args):
    cfg, tag, cond, method, cell_id, seeds, pdir_root, keep_logs = args
    random.seed(cfg["global_random_seed"])
    pdir = os.path.join(pdir_root, tag)
    os.makedirs(pdir, exist_ok=True)
    rows, retry, hrows, ktraces = [], [], [], {}
    if cond is None:
        for seed in seeds:
            rows.append(run_plain(cfg, cell_id, seed))
        write_text(os.path.join(pdir, "plain.csv"), csv_text(["cell", "seed", "plain_log_sha256"], rows))
        return tag, rows, [], [], {}
    ckpt_dir = os.path.join(pdir_root, "_ckpt", tag)
    lg = io.BytesIO(); gl = gzip.GzipFile(fileobj=lg, mode="wb", mtime=0)
    for seed in seeds:
        for attempt in (1, 2):
            try:
                row, hr, ktr, lb = run_one(cfg, cond, method, cell_id, seed, ckpt_dir)
                row["attempt"] = attempt
                if attempt == 1:
                    rows.append(row)
                    hrows.extend(hr)
                    if ktr is not None:
                        ktraces[seed] = ktr
                    if keep_logs and lb:
                        hdr = {"ev": "run", "cond": cond, "method": method, "cell": cell_id, "seed": seed,
                               "log_sha256": row.get("log_sha256", "")}
                        gl.write(json.dumps(hdr, sort_keys=True).encode("utf-8") + b"\n" + lb)
                else:
                    retry.append(row)
                break
            except Exception:
                err = traceback.format_exc()
                r = {"cond": cond, "method": method, "cell": cell_id, "seed": seed,
                     "status": "first_fail" if attempt == 1 else "retry_fail", "attempt": attempt,
                     "error": err.strip().splitlines()[-1][:300]}
                (rows if attempt == 1 else retry).append(r)
                write_text(os.path.join(pdir, "error_s%d_a%d.txt" % (seed, attempt)), err)
    gl.close()
    if keep_logs:
        with open(os.path.join(pdir, "logs.jsonl.gz"), "wb") as fh:
            fh.write(lg.getvalue())
    write_text(os.path.join(pdir, "results.csv"), csv_text(RES_COLS, rows))
    write_text(os.path.join(pdir, "hosts.csv"), csv_text(HOST_COLS, hrows))
    if retry:
        write_text(os.path.join(pdir, "results_retry.csv"), csv_text(RES_COLS, retry))
    if ktraces:
        write_text(os.path.join(pdir, "ktrace.json"), json.dumps({str(k): v for k, v in sorted(ktraces.items())},
                                                                  sort_keys=True, separators=(",", ":")))
    shutil.rmtree(ckpt_dir, ignore_errors=True)
    return tag, rows, retry, hrows, ktraces


# ------------------------------------------------------------------ aggregate
def i0(v):
    return int(v) if v not in ("", None) else 0


def pct(vals, p):
    """Nearest-rank percentile."""
    if not vals:
        return ""
    s = sorted(vals)
    import math
    return s[max(0, math.ceil(p / 100.0 * len(s)) - 1)]


def aggregate(cfg, out, results, retries, hosts, ktraces, plain, h5, log):
    seeds = cfg["seeds"]
    W = cfg["workload"]; consts = cfg["consts"]; T = consts["T"]
    checks = []
    # H1-34: NR K0 = E15 direct same key (E15 seeds)
    e15 = {}
    for cell_id, rel in cfg["e015_results"].items():
        for r in read_csv(os.path.normpath(os.path.join(HERE, rel["path"]))):
            if r["method"] == "P_fix":
                e15[(cell_id, int(r["seed"]))] = r["log_sha256"]
    nrk0 = {(r["cell"], int(r["seed"])): r for r in results if r["cond"] == "K0" and r["method"] == "NR"
            and r.get("status") == "ok"}
    keys1 = [k for k in nrk0 if k in e15]
    p1 = sum(1 for k in keys1 if e15[k] == nrk0[k]["log_sha256"])
    checks.append({"check": "H1-34 NR K0 log sha256 = P7-E015 direct P_fix same (cell, seed); seeds of P7-E015",
                   "n": len(keys1), "pass": p1, "ok": int(p1 == len(keys1) and len(keys1) > 0)})
    # H2-34: RC K0 with abandon = 0 = NR K0 same seed
    rck0 = [r for r in results if r["cond"] == "K0" and r["method"] in ("RC60", "RC300") and r.get("status") == "ok"]
    rc_no = [r for r in rck0 if i0(r["abandon"]) == 0]
    p2 = sum(1 for r in rc_no if nrk0.get((r["cell"], int(r["seed"])), {}).get("log_sha256") == r["log_sha256"])
    checks.append({"check": "H2-34 RC60/RC300 K0 runs with abandon = 0: log sha256 = NR K0 same (cell, seed)",
                   "n": len(rc_no), "pass": p2, "ok": int(p2 == len(rc_no))})
    # H3-34: wrapper off
    pl = {(r["cell"], int(r["seed"])): r["plain_log_sha256"] for r in plain}
    p3 = sum(1 for k, r in nrk0.items() if pl.get(k) == r["log_sha256"])
    checks.append({"check": "H3-34 NR K0 (wrappers on) = unchanged P7-E015 run_direct P_fix (wrappers off)",
                   "n": len(nrk0), "pass": p3, "ok": int(p3 == len(nrk0) and len(nrk0) == len(pl) and len(pl) > 0)})
    # H4-34: dropped / replaced certificates pass signature verification
    done = [r for r in results if r.get("status") in ("ok", "gate_exception") and i0(r.get("eligible")) == 1]
    p4 = sum(1 for r in done if i0(r["sig_ok"]) == 1)
    checks.append({"check": "H4-34 every dropped / replaced certificate passes signature verification", "n": len(done),
                   "pass": p4, "ok": int(p4 == len(done))})
    # H5-34
    checks.append({"check": "H5-34 pass 2 output files byte-identical to pass 1", "n": h5[0], "pass": h5[1],
                   "ok": int(h5[0] == h5[1] and h5[0] > 0)})
    # k_r artefact check (E21-03 H4, kept)
    p6 = sum(1 for r in done if i0(r["k_r_check"]) == 1)
    checks.append({"check": "E21-03 k_r = first certificate that carries the target", "n": len(done), "pass": p6,
                   "ok": int(p6 == len(done))})
    write_text(os.path.join(out, "checks.csv"), csv_text(["check", "n", "pass", "ok"], checks))
    valid = all(c["ok"] for c in checks)
    for c in checks:
        log("check %-95s n %6d pass %6d ok %d" % (c["check"], c["n"], c["pass"], c["ok"]))
    # ---- per (run, host): delta stale (vs K0 same cell / method / seed / host) and extra requests / bytes
    hk0 = {}
    for hr in hosts:
        if hr["cond"] == "K0":
            hk0[(hr["cell"], hr["method"], int(hr["seed"]), int(hr["host"]))] = hr
    for hr in hosts:
        if hr["cond"] == "K0" or hr.get("t_f") in ("", None):
            continue
        m0 = K0_OF[hr["method"]]
        key = (hr["cell"], m0, int(hr["seed"]), int(hr["host"]))
        k0 = hk0.get(key)
        tr = ktraces.get((hr["cell"], m0, int(hr["seed"])))
        cell = cfg["cells"][hr["cell"]]
        if tr is not None:
            iv0 = stale_intervals([tuple(x) for x in tr[int(hr["host"])]], cell["d"], cell["L"], int(hr["t_f"]), T)
            hr["d_stale"] = int(hr["stale_ticks"]) - sum(b - a for a, b in iv0)
        if k0 is not None:
            hr["extra_req"] = (int(hr["latest_sent"]) + int(hr["range_sent"])) - (int(k0["latest_sent"]) + int(k0["range_sent"]))
            hr["extra_bytes"] = int(hr["range_bytes"]) - int(k0["range_bytes"])
    hcols = HOST_COLS + ["d_stale", "extra_req", "extra_bytes"]
    keyf = lambda r: (COND_ORDER.index(r["cond"]), METHOD_ORDER.index(r["method"]),  # noqa: E731
                      cfg["run_cells"].index(r["cell"]), int(r["seed"]), int(r.get("host", 0)))
    hosts.sort(key=keyf)
    results.sort(key=keyf)
    write_text(os.path.join(out, "hosts.csv"), csv_text(hcols, hosts))
    write_text(os.path.join(out, "results.csv"), csv_text(RES_COLS, results))
    if retries:
        retries.sort(key=keyf)
        write_text(os.path.join(out, "results_retry.csv"), csv_text(RES_COLS, retries))
    # ---- summary per (cond, method, cell)
    hg = {}
    for hr in hosts:
        hg.setdefault((hr["cond"], hr["method"], hr["cell"]), []).append(hr)
    summ = []
    for cond, methods in CONDS:
        for method in methods:
            for cell_id in cfg["run_cells"]:
                rs = [r for r in results if r["cond"] == cond and r["method"] == method and r["cell"] == cell_id]
                ok = [r for r in rs if r.get("status") in ("ok", "gate_exception")]
                el = [r for r in ok if i0(r.get("eligible")) == 1 or cond == "K0"]
                hs = hg.get((cond, method, cell_id), [])
                he = [h for h in hs if i0(h["established"]) == 1] if cond != "K0" else []
                judged = [r for r in ok if cond == "K0" or i0(r["hosts_established"]) > 0]
                bound = cfg["n1_bound"][cell_id]
                rr = [i0(h["R_rec"]) for h in he]
                ds = [i0(h["d_stale"]) for h in he if h.get("d_stale", "") != ""]
                xr = [i0(h["extra_req"]) for h in he if h.get("extra_req", "") != ""]
                xb = [i0(h["extra_bytes"]) for h in he if h.get("extra_bytes", "") != ""]
                n2n = sum(i0(r["N2_num"]) for r in ok); n2d = sum(i0(r["N2_den"]) for r in ok)
                n2rn = sum(i0(h["N2_rec_num"]) for h in he); n2rd = sum(i0(h["N2_rec_den"]) for h in he)
                planned_h = len([r for r in ok if i0(r.get("eligible")) == 1]) * cfg["topology"]["hosts"]
                s = {"cond": cond, "method": method, "cell": cell_id, "planned": len(seeds), "first_ok": len(ok),
                     "first_fail": sum(1 for r in rs if r.get("status") == "first_fail"),
                     "ineligible": sum(1 for r in rs if r.get("status") == "ineligible"),
                     "gate_exception_runs": sum(1 for r in ok if r["status"] == "gate_exception"),
                     "hosts_planned": planned_h if cond != "K0" else "",
                     "hosts_established": len(he) if cond != "K0" else "",
                     "not_established_rate": ("%.4f" % (1 - len(he) / planned_h)) if cond != "K0" and planned_h else "",
                     "n1_bound": bound,
                     "N1_max": max([i0(r["N1_run"]) for r in ok] or [""]),
                     "N1_max_judged": max([i0(r["N1_run"]) for r in judged] or [""]),
                     "N1_rec_max": max([i0(h["N1_rec"]) for h in he] or [""]) if cond != "K0" else "",
                     "allow_stale": sum(i0(r["allow_stale"]) for r in ok),
                     "dec_apply": sum(i0(r["dec_apply"]) for r in ok),
                     "stuck": sum(i0(h["stuck"]) for h in he) if cond != "K0" else "",
                     "stuck_all_hosts": sum(i0(h.get("stuck")) for h in hs) if cond != "K0" else "",
                     "R_rec_p50": pct(rr, 50), "R_rec_p95": pct(rr, 95), "R_rec_max": max(rr) if rr else "",
                     "R_rec_censored": sum(i0(h["censored"]) for h in he) if cond != "K0" else "",
                     "d_stale_p50": pct(ds, 50), "d_stale_p95": pct(ds, 95),
                     "held": sum(i0(r["held"]) for r in ok), "timeout": sum(i0(r["timeout_rejects"]) for r in ok),
                     "N2_num": n2n, "N2_den": n2d, "N2": ("%.6f" % (n2n / n2d)) if n2d else "",
                     "N2_rec_num": n2rn if cond != "K0" else "", "N2_rec_den": n2rd if cond != "K0" else "",
                     "N2_rec": ("%.6f" % (n2rn / n2rd)) if n2rd else "",
                     "extra_req_p50": pct(xr, 50), "extra_req_p95": pct(xr, 95),
                     "extra_bytes_p50": pct(xb, 50), "extra_bytes_p95": pct(xb, 95),
                     "extra_bytes_sum": sum(xb) if xb else "",
                     "nofault_deadline_runs": (sum(1 for r in ok if i0(r["abandon"]) > 0)
                                               if cond == "K0" and method != "NR" else "")}
                for k in ("abandon", "retry", "late_ignored", "range_error", "latest_error", "ckpt_write",
                          "ckpt_bytes", "ckpt_reject", "ckpt_missing", "ckpt_load", "gate_exc_rejects",
                          "restart_rejects", "g_dropped", "f_dropped", "f_replaced", "f2_from0"):
                    s[k] = sum(i0(r.get(k)) for r in ok)
                s["safety_ok"] = int(all(i0(r["N1_run"]) <= bound and i0(r["allow_stale"]) == 0 and
                                         i0(r["dec_apply"]) == 0 for r in judged))
                s["safety_ok_all_runs"] = int(all(i0(r["N1_run"]) <= bound and i0(r["allow_stale"]) == 0 and
                                                  i0(r["dec_apply"]) == 0 for r in ok))
                summ.append(s)
    scols = list(summ[0].keys())
    write_text(os.path.join(out, "summary.csv"), csv_text(scols, summ))
    # ---- verdict lines (3-8)
    n_fail = sum(s["first_fail"] for s in summ)
    s_ok = all(s["safety_ok"] for s in summ)
    lv_rows = [s for s in summ if s["method"] != "NR" and s["cond"] != "K0"]
    lv_stuck = sum(i0(s["stuck"]) for s in lv_rows)
    lv_ok = lv_stuck == 0 and all(s["first_fail"] == 0 for s in lv_rows)
    verd = []
    verd.append({"line": "invalid (3-7)", "result": "valid" if valid else "INVALID",
                 "basis": "checks.csv ok column: %s" % ",".join(str(c["ok"]) for c in checks)})
    verd.append({"line": "H13 = S (all conditions, methods, seeds)",
                 "result": ("기대 성립" if s_ok else "기대 실패") if valid else "무효",
                 "basis": "summary.csv safety_ok (N1_run <= n1_bound, allow_stale = 0, dec_apply = 0); rows with "
                          "safety_ok = 0: %d; first-attempt failures: %d" % (sum(1 for s in summ if not s["safety_ok"]), n_fail)})
    verd.append({"line": "H14 = Lv (RC methods, F1a-F3b)",
                 "result": ("기대 성립" if lv_ok else "기대 실패") if valid else "무효",
                 "basis": "summary.csv stuck over established hosts, RC rows: total %d; rows with stuck > 0: %s" % (
                     lv_stuck, ";".join("%s/%s/%s=%s" % (s["cond"], s["method"], s["cell"], s["stuck"])
                                        for s in lv_rows if i0(s["stuck"]) > 0) or "none")})
    for s in summ:
        if s["method"] == "NR" and s["cond"] != "K0":
            verd.append({"line": "NR observation %s %s" % (s["cond"], s["cell"]), "result": "관찰",
                         "basis": "stuck %s of %s established hosts; gate_exc_rejects %s; gate_exception_runs %s" % (
                             s["stuck"], s["hosts_established"], s["gate_exc_rejects"], s["gate_exception_runs"])})
    high = [s for s in summ if s["cond"] != "K0" and s["not_established_rate"] not in ("",) and float(s["not_established_rate"]) > 0.05]
    verd.append({"line": "injection not established > 5% (3-3)", "result": "yes" if high else "no",
                 "basis": ";".join("%s/%s/%s=%s" % (s["cond"], s["method"], s["cell"], s["not_established_rate"]) for s in high) or "none"})
    write_text(os.path.join(out, "verdicts.csv"), csv_text(["line", "result", "basis"], verd))
    st = {"harness_valid": valid, "checks": checks, "planned_runs": len(seeds) * sum(len(m) for _c, m in CONDS) * len(cfg["run_cells"]),
          "first_ok": sum(s["first_ok"] for s in summ), "first_fail": n_fail,
          "ineligible": sum(s["ineligible"] for s in summ), "retry_rows": len(retries),
          "H13": verd[1]["result"], "H14": verd[2]["result"]}
    write_text(os.path.join(out, "status.json"), json.dumps(st, ensure_ascii=False, indent=1))
    for v in verd:
        log("verdict %-40s %-10s %s" % (v["line"], v["result"], v["basis"]))
    log("summary: planned %d · first ok %d · first fail %d · ineligible %d · retry rows %d · harness valid %s" % (
        st["planned_runs"], st["first_ok"], st["first_fail"], st["ineligible"], st["retry_rows"], valid))


def run_pass(cfg, pass_dir, seeds, n_par, keep_logs, log, label):
    # seed chunks (README E34-10): checkpoint-file runs first, in small chunks, so the slow disk writes spread over workers
    heavy, light = [], []
    for cond, methods in CONDS:
        for method in methods:
            for cell_id in cfg["run_cells"]:
                size = cfg["chunk_seeds"]["RC300w" if method == "RC300w" else "other"]
                for i in range(0, len(seeds), size):
                    ch = seeds[i:i + size]
                    tag = "%s__%s__%s__s%03d-%03d" % (cond, method, cell_id, ch[0], ch[-1])
                    (heavy if method == "RC300w" else light).append(
                        (cfg, tag, cond, method, cell_id, ch, pass_dir, keep_logs))
    jobs = heavy + light
    for cell_id in cfg["run_cells"]:
        jobs.append((cfg, "plain__%s" % cell_id, None, None, cell_id, seeds, pass_dir, False))
    log("%s: jobs %d, seeds %s, parallel %d" % (label, len(jobs), "%d-%d" % (seeds[0], seeds[-1]), n_par))
    results, retries, hosts, plain, ktraces = [], [], [], [], {}
    with Pool(n_par) as pool:
        for tag, rows, retry, hrows, ktr in pool.imap_unordered(job, jobs):
            if tag.startswith("plain__"):
                plain.extend(rows)
                log("%s done %-26s runs %d" % (label, tag, len(rows)))
                continue
            results.extend(rows)
            retries.extend(retry)
            hosts.extend(hrows)
            c, m, cell_id, _chunk = tag.split("__")
            for seed, tr in ktr.items():
                ktraces[(cell_id, m, seed)] = tr
            log("%s done %-26s runs %d first-fail %d gate-exception runs %d retry rows %d" % (
                label, tag, len(rows), sum(1 for r in rows if r.get("status") == "first_fail"),
                sum(1 for r in rows if r.get("status") == "gate_exception"), len(retry)))
    shutil.rmtree(os.path.join(pass_dir, "_ckpt"), ignore_errors=True)
    return results, retries, hosts, plain, ktraces


def part_hashes(pass_dir):
    out = {}
    for tag in sorted(os.listdir(pass_dir)):
        p = os.path.join(pass_dir, tag)
        if not os.path.isdir(p) or tag.startswith("_"):
            continue
        for fn in sorted(os.listdir(p)):
            if fn.endswith(".csv") or fn.endswith(".json"):
                out["%s/%s" % (tag, fn)] = sha_file(os.path.join(p, fn))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", default=HERE)
    ap.add_argument("--seeds", default=None)
    ap.add_argument("--jobs", type=int, default=None)
    a = ap.parse_args()
    cfg = load_config(os.path.join(HERE, a.config) if not os.path.isabs(a.config) else a.config)
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    if os.path.exists(os.path.join(out, "results.csv")):
        raise SystemExit("results.csv exists in %s; not overwritten" % out)
    log = Logger(os.path.join(out, "log.txt"))
    log("P7-E034 start %s (wall-clock for the record only)" % datetime.now().astimezone().isoformat())
    bad = []
    for fn, h in cfg["code_sha256"].items():
        got = sha_file(os.path.join(CODE, "freshgate", fn))
        if got != h:
            bad.append(fn)
    got = sha_file(os.path.join(CODE, "e021h.py"))
    if got != cfg["e021h_sha256"]:
        bad.append("e021h.py")
    for cell_id, rel in cfg["e015_results"].items():
        got = sha_file(os.path.normpath(os.path.join(HERE, rel["path"])))
        log("input %s sha256 %s (config %s) %s" % (rel["path"], got, rel["sha256"], "OK" if got == rel["sha256"] else "MISMATCH"))
        if got != rel["sha256"]:
            bad.append(rel["path"])
    log("code/freshgate files checked: %d, e021h.py checked: 1, mismatched: %s" % (len(cfg["code_sha256"]), bad or "none"))
    log("e034h.py sha256 %s · run.py sha256 %s" % (sha_file(os.path.join(CODE, "e034h.py")), sha_file(os.path.abspath(__file__))))
    if bad:
        raise SystemExit("input sha256 mismatch: %s" % bad)
    seeds = cfg["seeds"] if a.seeds is None else [int(x) for x in a.seeds.split(",")]
    cfg = dict(cfg); cfg["seeds"] = seeds
    n_par = a.jobs or cfg["parallelism"]
    p1 = os.path.join(out, "parts")
    p2 = os.path.join(out, "_pass2")
    r1 = run_pass(cfg, p1, seeds, n_par, True, log, "pass1")
    r2 = run_pass(cfg, p2, seeds, n_par, False, log, "pass2")
    h1 = part_hashes(p1); h2 = part_hashes(p2)
    same = sum(1 for k, v in h1.items() if h2.get(k) == v)
    diff = sorted(set(h1) ^ set(h2)) + [k for k, v in h1.items() if k in h2 and h2[k] != v]
    log("H5-34: part files pass1 %d · pass2 %d · identical %d · differing %s" % (len(h1), len(h2), same, diff[:10] or "none"))
    write_text(os.path.join(out, "h5_part_sha256.csv"),
               csv_text(["file", "pass1", "pass2"], [{"file": k, "pass1": v, "pass2": h2.get(k, "")} for k, v in sorted(h1.items())]))
    shutil.rmtree(p2, ignore_errors=True)
    results, retries, hosts, plain, ktraces = r1
    for r in retries:
        log("RETRY row %s %s %s seed %s status %s" % (r["cond"], r["method"], r["cell"], r["seed"], r.get("status")))
    aggregate(cfg, out, results, retries, hosts, ktraces, plain, (len(set(h1) | set(h2)), same), log)
    log("P7-E034 end %s" % datetime.now().astimezone().isoformat())


if __name__ == "__main__":
    main()
