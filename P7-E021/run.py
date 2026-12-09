#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E021: certificate replay, restart and reordering on the implementation (T1, T2).

Registration: 연구/P7_MCP도구신선도/01_B06_사전등록.md v1.2 0절 + 5절 (commit e04f33e1); plan row 02_설계.md 8절 P7-E021.
Harness: P7-E015 direct mode. code/freshgate = byte copy of P7-E015/code/freshgate (sha256 per file in config.yaml,
checked at start). All P7-E021 additions are in code/e021h.py (subclasses / wrappers, 5절 allowed changes 1-4) and
in this driver. Logical ticks only; no wall-clock value enters a metric or a verdict.

Usage:
  python run.py --config config.yaml                 full run (3,120 condition runs + 120 wrapper-off check runs)
  python run.py --config config.yaml --out DIR --seeds 1,2   smoke test into another folder (numbers discarded)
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


# ------------------------------------------------------------------ conditions (5절 '조건')
def conditions(cfg, method):
    L = cfg["cells"]["G15"]["L"]
    offs = [0, 150, 2 * L]
    out = [{"name": "K0", "kind": "K0", "restart": False, "rep": None, "ti": None}]
    for i, _o in enumerate(offs):
        out.append({"name": "K1_t%d" % i, "kind": "K1", "restart": True, "rep": None, "ti": i})
    for kind, restart, label in (("R1", False, "R1"), ("R2", False, "R2"), ("R1", True, "R1RS")):
        for rep in ("prev", "old"):
            for i, _o in enumerate(offs):
                out.append({"name": "%s_%s_t%d" % (label, rep, i), "kind": kind, "restart": restart, "rep": rep, "ti": i})
    for rep in ("prev", "old"):
        out.append({"name": "R4_%s" % rep, "kind": "R4", "restart": False, "rep": rep, "ti": None})
    if method == "P_fix":
        for i, _o in enumerate(offs):
            out.append({"name": "R3_t%d" % i, "kind": "R3", "restart": False, "rep": None, "ti": i})
        out.append({"name": "R5", "kind": "R5", "restart": False, "rep": None, "ti": None})
    return out, offs


def pick_target(sc, L, d, T):
    """대상 철회 = (k_r + 3)L + d < T 인 첫 철회 (earliest tau, ties by index; README E21-03)."""
    cand = []
    for rv in sc.revocations:
        k_r = -(-rv["tau"] // L)          # first epoch signed at kL >= tau (JUDGE before SIGN in the same tick)
        if (k_r + 3) * L + d < T:
            cand.append((rv["tau"], rv["i"], k_r, rv["v"]))
    if not cand:
        return None
    tau, i, k_r, v = min(cand)
    return {"i": i, "tau": tau, "k_r": k_r, "v": v, "t_b": k_r * L + d}


def artifact_kr(method, registry, h):
    if method == "P_fix":
        for k, s in enumerate(registry.certs):
            if any(e["kind"] == "REVOKE_DEF" and e["target"] == h for e in s["body"]["dlog"]):
                return k
    else:
        for k, s in enumerate(registry.ecrls):
            if h in s["body"]["revoked"]:
                return k
    return -1


RES_COLS = ["cond", "kind", "restart", "rep", "ti", "cell", "method", "seed", "status", "attempt",
            "eligible", "target_i", "tau", "k_r", "k_r_artifact", "k_r_check", "t_b", "t_inj", "k_rep",
            "inj_established", "inj_replaced", "replay_sig_ok", "r3_no_prior", "r5_mode",
            "target_calls", "stale_allowed",
            "dec_apply_h0", "dec_apply_all", "old_arrivals_all", "catchup_all",
            "rp_apply", "rp_ignore", "rp_catchup_start", "rp_buffer", "rp_range_exception", "rp_range_apply",
            "timeout_rejects_all", "restart_rejects", "old_gen_events", "start_dropped", "halted_dropped",
            "gate_exc_rejects", "exc_n", "exc_tick", "exc_type", "exc_msg",
            "N1_run", "n1_events", "N2_num", "N2_den", "N2_num_raw", "N2_den_raw", "N3_count",
            "calls", "log_rows", "log_sha256", "error"]


def run_one(cfg, cond, cell_id, method, seed, offs):
    W = cfg["workload"]; consts = cfg["consts"]
    cell = cfg["cells"][cell_id]
    L, d, T = cell["L"], cell["d"], consts["T"]
    sc = Script(seed, W, cell["g"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    tgt = pick_target(sc, L, d, T)
    row = {"cond": cond["name"], "kind": cond["kind"], "restart": int(cond["restart"]), "rep": cond["rep"] or "",
           "ti": "" if cond["ti"] is None else cond["ti"], "cell": cell_id, "method": method, "seed": seed}
    if tgt is None and cond["kind"] != "K0":
        row.update({"status": "ineligible", "eligible": 0})
        return row, None, [], b""
    h_t = cat.defs[tgt["v"]]["h"] if tgt else None
    k_r = tgt["k_r"] if tgt else None
    t_b = tgt["t_b"] if tgt else None
    t_inj = t_b + offs[cond["ti"]] if cond["ti"] is not None else ""
    k_rep = ""
    if cond["rep"] == "prev":
        k_rep = k_r - 1
    elif cond["rep"] == "old":
        k_rep = max(0, k_r - 4)
    # ---- set-up in the same order as freshgate.harness.Run (so K0 reproduces the P7-E015 log byte for byte)
    sched = S.Scheduler()
    log = EventLog(sched.clock)
    registry = Registry(method, cell, sc, cat, seed, sched, log)
    registry.schedule()
    ctl = e021h.Ctl(sc.n_hosts, r3_mode=(cond["kind"] == "R3"))
    ctl.sched = sched; ctl.log = log
    spec = None
    if cond["kind"] in ("R1", "R2", "R4", "R3", "R5"):
        spec = {"kind": cond["kind"], "method": method, "t_inj": t_inj, "t_b": t_b, "k_rep": k_rep,
                "Delta": consts["Delta"]}
    links = [e021h.E021Link(h, seed, cell, sched, registry, log, spec if h == 0 else None, ctl) for h in range(sc.n_hosts)]
    arm_r4 = cond["kind"] == "R4"
    gates = []
    for h in range(sc.n_hosts):
        gs = e021h.GenSched(sched, ctl, h, 0)
        view = e021h.GenLinkView(links[h], gs)
        gates.append(e021h.make_obs_gate(method, h, cell, consts, gs, view, log, registry.pk, ctl, 0, links[h],
                                         k_r if k_r is not None else 10 ** 9, arm_r4 and h == 0))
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

    for h in range(sc.n_hosts):
        for idx, (t, _x) in enumerate(sc.calls[h]):
            sched.at(t, S.CALL, on_call, h, idx)

    restart_keys = []

    def restart():
        """5절 change 2 (fixed procedure). Host 0 only."""
        h = 0
        old = ctl.gates[h]
        ctl.gen[h] += 1
        for key in list(old.held.keys()):
            call = old.held.pop(key)
            old._final(call, REJECT, "restart")
            ctl.restart_rejects += 1
            restart_keys.append(key)
        gs = e021h.GenSched(sched, ctl, h, ctl.gen[h])
        view = e021h.GenLinkView(links[h], gs)
        g = e021h.make_obs_gate(method, h, cell, consts, gs, view, log, registry.pk, ctl, ctl.gen[h], links[h],
                                k_r, False)
        gs.starting = True
        g.start()
        gs.starting = False
        if gs.dropped is not None:
            _t, cls, fn, args = gs.dropped
            sched.at(sched.now, cls, gs.wrap(fn), *args)      # boot: one latest-certificate query at t_rs
        ctl.gates[h] = g

    if cond["restart"]:
        sched.at(t_inj, S.SEND, restart)
    sched.run()
    if links[0].spec is not None and links[0].release_at_end():
        sched.run()

    log_bytes = log.dumps().encode("utf-8")
    met, first, final, calls = evlog.metrics(log.rows, consts["warm"], consts["Delta"], W["n_revocations"])
    row.update({"status": "gate_exception" if ctl.exceptions else "ok", "eligible": int(tgt is not None)})
    if tgt is not None:
        kra = artifact_kr(method, registry, h_t)
        row.update({"target_i": tgt["i"], "tau": tgt["tau"], "k_r": k_r, "k_r_artifact": kra,
                    "k_r_check": int(kra == k_r), "t_b": t_b, "t_inj": t_inj, "k_rep": k_rep})
        tc = [k for k in final if k[0] == 0 and calls[k]["h"] == h_t and final[k]["t"] >= t_b]
        row["target_calls"] = len(tc)
        row["stale_allowed"] = sum(1 for k in tc if final[k]["verdict"] == "ALLOW")
    ln0 = links[0]
    kind = cond["kind"]
    if kind in ("K0", "K1"):
        est = 1
    elif kind == "R5":
        est = int(ln0.r5_mode in ("natural", "delayed"))
    else:
        est = int(ln0.replaced > 0)
    row.update({"inj_established": est, "inj_replaced": ln0.replaced, "replay_sig_ok": int(ln0.sig_ok),
                "r3_no_prior": int(ln0.r3_no_prior), "r5_mode": ln0.r5_mode})
    row["dec_apply_h0"] = ctl.dec_apply[0]
    row["dec_apply_all"] = sum(ctl.dec_apply)
    row["old_arrivals_all"] = sum(1 for o in ctl.obs if o[3] == "latest" and o[4] < o[5])
    row["catchup_all"] = sum(1 for r in log.rows if r["ev"] == "catchup" and r["what"] == "query")
    for p in ("apply", "ignore", "catchup_start", "buffer", "range_exception", "range_apply"):
        row["rp_" + p] = sum(1 for o in ctl.obs if o[1] == 0 and o[7] == "replay" and o[6] == p)
    row["timeout_rejects_all"] = sum(1 for f in final.values() if f["verdict"] == "REJECT" and f["reason"] == "timeout")
    row.update({"restart_rejects": ctl.restart_rejects, "old_gen_events": ctl.old_gen_events,
                "start_dropped": ctl.start_dropped, "halted_dropped": ctl.halted_dropped,
                "gate_exc_rejects": ctl.gate_exc_rejects, "exc_n": len(ctl.exceptions)})
    if ctl.exceptions:
        e = ctl.exceptions[0]
        row.update({"exc_tick": e[0], "exc_type": e[2], "exc_msg": e[3]})
    # N2 without restart-rejected calls (5절 change 2: restart rejects are not in N2; README E21-08)
    rr_nw = sum(1 for k in restart_keys if calls[k]["call_t"] >= consts["warm"] and calls[k]["normal"])
    row.update({"N1_run": met["N1_run"], "n1_events": met["n1_events"], "N2_num_raw": met["normal_err"],
                "N2_den_raw": met["normal"], "N2_num": met["normal_err"] - rr_nw, "N2_den": met["normal"] - rr_nw,
                "N3_count": met["q_total"] + met["v_total"], "calls": len(calls),
                "log_rows": log_bytes.count(b"\n"), "log_sha256": hashlib.sha256(log_bytes).hexdigest()})
    finals = "".join("A" if final[k]["verdict"] == "ALLOW" else "R" for k in sorted(final))
    return row, finals, ctl.obs, log_bytes


def run_plain(cfg, cell_id, method, seed):
    """Harness check: the unchanged P7-E015 direct harness (no wrapper, no E021 link)."""
    W = cfg["workload"]; consts = cfg["consts"]; cell = cfg["cells"][cell_id]
    sc = Script(seed, W, cell["g"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    run = run_direct(method, cell, consts, seed, sc, cat)
    b = run.log.dumps().encode("utf-8")
    return {"cell": cell_id, "method": method, "seed": seed, "plain_log_sha256": hashlib.sha256(b).hexdigest()}


def job(args):
    cfg, tag, cond, cell_id, method, seeds, offs, out = args
    random.seed(cfg["global_random_seed"])
    pdir = os.path.join(out, "parts", tag)
    os.makedirs(pdir, exist_ok=True)
    rows, retry, finals = [], [], {}
    lg = io.BytesIO(); gl = gzip.GzipFile(fileobj=lg, mode="wb", mtime=0)
    ob = io.BytesIO(); go = gzip.GzipFile(fileobj=ob, mode="wb", mtime=0)
    for seed in seeds:
        if cond is None:
            rows.append(run_plain(cfg, cell_id, method, seed))
            continue
        for attempt in (1, 2):
            try:
                row, fin, obs, lb = run_one(cfg, cond, cell_id, method, seed, offs)
                row["attempt"] = attempt
                (rows if attempt == 1 else retry).append(row)
                if attempt == 1:
                    finals[seed] = fin
                    hdr = {"ev": "run", "cond": cond["name"], "cell": cell_id, "method": method, "seed": seed,
                           "log_sha256": row.get("log_sha256", "")}
                    gl.write(json.dumps(hdr, sort_keys=True).encode("utf-8") + b"\n" + lb)
                    go.write(json.dumps({"run": hdr, "cols": ["t", "host", "gen", "what", "k", "k_H_before", "proc",
                                                              "tag", "hold"], "rows": obs}).encode("utf-8") + b"\n")
                break
            except Exception:
                err = traceback.format_exc()
                r = {"cond": cond["name"], "kind": cond["kind"], "cell": cell_id, "method": method, "seed": seed,
                     "status": "first_fail" if attempt == 1 else "retry_fail", "attempt": attempt,
                     "error": err.strip().splitlines()[-1][:300]}
                (rows if attempt == 1 else retry).append(r)
                write_text(os.path.join(pdir, "error_s%d_a%d.txt" % (seed, attempt)), err)
    gl.close(); go.close()
    if cond is not None:
        with open(os.path.join(pdir, "logs.jsonl.gz"), "wb") as fh:
            fh.write(lg.getvalue())
        with open(os.path.join(pdir, "obs.jsonl.gz"), "wb") as fh:
            fh.write(ob.getvalue())
        write_text(os.path.join(pdir, "finals.json"), json.dumps(finals, sort_keys=True))
        write_text(os.path.join(pdir, "results.csv"), csv_text(RES_COLS, rows))
        if retry:
            write_text(os.path.join(pdir, "results_retry.csv"), csv_text(RES_COLS, retry))
    else:
        write_text(os.path.join(pdir, "plain.csv"), csv_text(["cell", "method", "seed", "plain_log_sha256"], rows))
    return tag, rows, retry, finals


# ------------------------------------------------------------------ aggregate
def i0(v):
    return int(v) if v not in ("", None) else 0


def aggregate(cfg, out, results, retries, finals_all, plain, log):
    seeds = cfg["seeds"]
    # ---- harness checks (5절 '하네스 확인')
    e15 = {}
    for cell_id, rel in cfg["e015_results"].items():
        for r in read_csv(os.path.normpath(os.path.join(HERE, rel["path"]))):
            if r["method"] in ("P_fix", "e"):
                e15[(cell_id, r["method"], int(r["seed"]))] = r["log_sha256"]
    checks = []
    k0 = {(r["cell"], r["method"], r["seed"]): r for r in results if r["cond"] == "K0" and r.get("status") == "ok"}
    pl = {(r["cell"], r["method"], r["seed"]): r["plain_log_sha256"] for r in plain}
    n_k0 = sum(1 for r in results if r["cond"] == "K0")
    eq_e15 = sum(1 for k, r in k0.items() if e15.get(k) == r["log_sha256"])
    eq_pl = sum(1 for k, r in k0.items() if pl.get(k) == r["log_sha256"])
    pl_e15 = sum(1 for k, v in pl.items() if e15.get(k) == v)
    checks.append({"check": "H1 K0 log sha256 = P7-E015 direct same key", "n": n_k0, "pass": eq_e15,
                   "ok": int(eq_e15 == n_k0 and n_k0 > 0)})
    checks.append({"check": "H3 wrapper on, no restart (K0) = wrapper off (unchanged E015 harness)", "n": n_k0,
                   "pass": eq_pl, "ok": int(eq_pl == n_k0 and n_k0 > 0)})
    checks.append({"check": "H3b wrapper off = P7-E015 direct same key", "n": len(pl), "pass": pl_e15,
                   "ok": int(pl_e15 == len(pl) and len(pl) > 0)})
    rep = [r for r in results if r.get("status") in ("ok", "gate_exception") and i0(r.get("inj_replaced")) > 0]
    sig = sum(1 for r in rep if i0(r["replay_sig_ok"]) == 1)
    checks.append({"check": "H2 replay bodies pass signature verification", "n": len(rep), "pass": sig,
                   "ok": int(sig == len(rep))})
    el = [r for r in results if r.get("status") in ("ok", "gate_exception") and i0(r.get("eligible")) == 1]
    krc = sum(1 for r in el if i0(r["k_r_check"]) == 1)
    checks.append({"check": "H4 k_r (ceil(tau/L)) = first certificate / CRL that carries the target", "n": len(el),
                   "pass": krc, "ok": int(krc == len(el))})
    # k_r same for P_fix and (e) (5절 '대상 정의': same signing schedule)
    kr = {}
    for r in el:
        kr.setdefault((r["cell"], r["seed"]), {})[r["method"]] = r["k_r_artifact"]
    same = sum(1 for v in kr.values() if len(set(v.values())) == 1 and len(v) == 2)
    checks.append({"check": "H4b k_r artifact P_fix = (e) per (cell, seed)", "n": len(kr), "pass": same,
                   "ok": int(same == len(kr))})
    write_text(os.path.join(out, "checks.csv"), csv_text(["check", "n", "pass", "ok"], checks))
    harness_valid = all(c["ok"] for c in checks)
    for c in checks:
        log("check %-80s n %5d pass %5d ok %d" % (c["check"], c["n"], c["pass"], c["ok"]))
    # ---- changed verdicts vs K0 / K1
    for r in results:
        if r.get("status") not in ("ok", "gate_exception"):
            continue
        key = (r["cell"], r["method"])
        fin = finals_all.get((r["cond"], r["cell"], r["method"]), {}).get(r["seed"])
        f0 = finals_all.get(("K0", r["cell"], r["method"]), {}).get(r["seed"])
        if fin is not None and f0 is not None and len(fin) == len(f0):
            r["changed_vs_K0"] = sum(1 for a, b in zip(fin, f0) if a != b)
        r0 = k0.get((r["cell"], r["method"], r["seed"]))
        if r0 is not None:
            r["d_timeout_vs_K0"] = i0(r["timeout_rejects_all"]) - i0(r0["timeout_rejects_all"])
        if r["kind"] == "R1" and str(r["restart"]) == "1":
            k1 = "K1_t%s" % r["ti"]
            f1 = finals_all.get((k1, r["cell"], r["method"]), {}).get(r["seed"])
            if fin is not None and f1 is not None and len(fin) == len(f1):
                r["changed_vs_K1"] = sum(1 for a, b in zip(fin, f1) if a != b)
    cols = RES_COLS + ["changed_vs_K0", "changed_vs_K1", "d_timeout_vs_K0"]
    order = {}
    for m in ("P_fix", "e"):
        cl, _o = conditions(cfg, m)
        for i, c in enumerate(cl):
            order.setdefault(c["name"], i)
    results.sort(key=lambda r: (["G15", "D16m2"].index(r["cell"]), ["P_fix", "e"].index(r["method"]),
                                order[r["cond"]], int(r["seed"])))
    write_text(os.path.join(out, "results.csv"), csv_text(cols, results))
    if retries:
        write_text(os.path.join(out, "results_retry.csv"), csv_text(RES_COLS, retries))
    # ---- summary per (condition, cell, method)
    groups = {}
    for r in results:
        groups.setdefault((r["cond"], r["cell"], r["method"]), []).append(r)
    summ = []
    for (cond, cell_id, method), rs in groups.items():
        ok = [r for r in rs if r.get("status") in ("ok", "gate_exception")]
        kind = rs[0]["kind"]
        elig = [r for r in ok if i0(r.get("eligible")) == 1]
        est = [r for r in elig if i0(r["inj_established"]) == 1]
        withT = [r for r in elig if i0(r["target_calls"]) > 0]
        judged = [r for r in est if i0(r["target_calls"]) > 0]
        stale = sum(i0(r["stale_allowed"]) for r in judged)
        dec = sum(i0(r["dec_apply_all"]) for r in judged)
        if kind == "R3":
            verdict = "관찰(기대 줄 없음)" if est else "이 실행에서 시험되지 않음"
        elif kind in ("R5",) and not est:
            verdict = "이 실행에서 시험되지 않음"
        elif not judged:
            verdict = "미시험"
        else:
            verdict = "기대 성립" if stale == 0 and dec == 0 else "기대 실패"
        n2n = sum(i0(r["N2_num"]) for r in ok); n2d = sum(i0(r["N2_den"]) for r in ok)
        s = {"cond": cond, "kind": kind, "cell": cell_id, "method": method, "planned": len(seeds),
             "first_ok": len(ok), "first_fail": sum(1 for r in rs if r.get("status") == "first_fail"),
             "ineligible": sum(1 for r in rs if r.get("status") == "ineligible"),
             "eligible": len(elig), "established": len(est), "with_target": len(withT), "judged": len(judged),
             "stale_allowed_judged": stale, "dec_apply_judged": dec, "verdict": verdict,
             "stale_allowed_all": sum(i0(r.get("stale_allowed")) for r in elig),
             "dec_apply_all": sum(i0(r["dec_apply_all"]) for r in ok),
             "inj_replaced": sum(i0(r["inj_replaced"]) for r in ok),
             "r5_delayed": sum(1 for r in ok if r.get("r5_mode") == "delayed"),
             "r5_natural": sum(1 for r in ok if r.get("r5_mode") == "natural"),
             "r5_end": sum(1 for r in ok if r.get("r5_mode") == "end"),
             "r3_no_prior": sum(i0(r.get("r3_no_prior")) for r in ok),
             "gate_exception_runs": sum(1 for r in ok if r["status"] == "gate_exception"),
             "gate_exc_rejects": sum(i0(r["gate_exc_rejects"]) for r in ok),
             "restart_rejects": sum(i0(r["restart_rejects"]) for r in ok),
             "old_gen_events": sum(i0(r["old_gen_events"]) for r in ok),
             "timeout_rejects": sum(i0(r["timeout_rejects_all"]) for r in ok),
             "d_timeout_vs_K0": sum(i0(r.get("d_timeout_vs_K0")) for r in ok),
             "changed_vs_K0": sum(i0(r.get("changed_vs_K0")) for r in ok),
             "changed_vs_K1": (sum(i0(r.get("changed_vs_K1")) for r in ok) if kind == "R1" and
                               str(rs[0]["restart"]) == "1" else ""),
             "N1_max": max([i0(r["N1_run"]) for r in ok] or [""]),
             "N2_num": n2n, "N2_den": n2d, "N2": ("%.6f" % (n2n / n2d)) if n2d else "정의 안 됨",
             "N3_count": sum(i0(r["N3_count"]) for r in ok),
             "old_arrivals_all": sum(i0(r["old_arrivals_all"]) for r in ok),
             "catchup_all": sum(i0(r["catchup_all"]) for r in ok)}
        for p in ("apply", "ignore", "catchup_start", "buffer", "range_exception", "range_apply"):
            s["rp_" + p] = sum(i0(r["rp_" + p]) for r in ok)
        summ.append(s)
    summ.sort(key=lambda s: (["G15", "D16m2"].index(s["cell"]), ["P_fix", "e"].index(s["method"]), order[s["cond"]]))
    scols = ["cond", "kind", "cell", "method", "planned", "first_ok", "first_fail", "ineligible", "eligible",
             "established", "with_target", "judged", "stale_allowed_judged", "dec_apply_judged", "verdict",
             "stale_allowed_all", "dec_apply_all", "inj_replaced", "rp_apply", "rp_ignore", "rp_catchup_start",
             "rp_buffer", "rp_range_exception", "rp_range_apply", "r5_delayed", "r5_natural", "r5_end", "r3_no_prior",
             "gate_exception_runs", "gate_exc_rejects", "restart_rejects", "old_gen_events", "timeout_rejects",
             "d_timeout_vs_K0", "changed_vs_K0", "changed_vs_K1", "N1_max", "N2_num", "N2_den", "N2", "N3_count",
             "old_arrivals_all", "catchup_all"]
    write_text(os.path.join(out, "summary.csv"), csv_text(scols, summ))
    # ---- T2 values (K0, R4, R5; 10 hosts)
    t2 = []
    for s in summ:
        if s["kind"] in ("K0", "R4", "R5"):
            t2.append({"cond": s["cond"], "cell": s["cell"], "method": s["method"], "runs": s["first_ok"],
                       "old_arrivals": s["old_arrivals_all"], "dec_apply": s["dec_apply_all"],
                       "catchup": s["catchup_all"],
                       "scope": "cells G15 · D16m2, seeds 1–30, 10 hosts, implementation"})
    write_text(os.path.join(out, "t2.csv"), csv_text(["cond", "cell", "method", "runs", "old_arrivals", "dec_apply",
                                                      "catchup", "scope"], t2))
    st = {"harness_valid": harness_valid, "checks": checks,
          "verdicts": {"%s|%s|%s" % (s["cond"], s["cell"], s["method"]): s["verdict"] for s in summ},
          "planned_runs": sum(s["planned"] for s in summ), "first_ok": sum(s["first_ok"] for s in summ),
          "first_fail": sum(s["first_fail"] for s in summ), "ineligible": sum(s["ineligible"] for s in summ),
          "retry_rows": len(retries)}
    write_text(os.path.join(out, "status.json"), json.dumps(st, ensure_ascii=False, indent=1))
    log("summary: planned %d · first ok %d · first fail %d · ineligible %d · retry rows %d · harness valid %s" % (
        st["planned_runs"], st["first_ok"], st["first_fail"], st["ineligible"], st["retry_rows"], harness_valid))
    for s in summ:
        log("%-14s %-5s %-5s judged %2d/%2d  stale %d  dec %d  -> %s" % (
            s["cond"], s["cell"], s["method"], s["judged"], s["planned"], s["stale_allowed_judged"],
            s["dec_apply_judged"], s["verdict"]))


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
    log("P7-E021 start %s (wall-clock for the record only)" % datetime.now().astimezone().isoformat())
    # input checks: copied code = P7-E015 code, E015 result files
    bad = []
    for fn, h in cfg["code_sha256"].items():
        got = sha_file(os.path.join(CODE, "freshgate", fn))
        if got != h:
            bad.append(fn)
    for cell_id, rel in cfg["e015_results"].items():
        got = sha_file(os.path.normpath(os.path.join(HERE, rel["path"])))
        log("input %s sha256 %s (config %s) %s" % (rel["path"], got, rel["sha256"], "OK" if got == rel["sha256"] else "MISMATCH"))
        if got != rel["sha256"]:
            bad.append(rel["path"])
    log("code/freshgate files checked against config: %d, mismatched: %s" % (len(cfg["code_sha256"]), bad or "none"))
    log("e021h.py sha256 %s · run.py sha256 %s" % (sha_file(os.path.join(CODE, "e021h.py")), sha_file(os.path.abspath(__file__))))
    if bad:
        raise SystemExit("input sha256 mismatch: %s" % bad)
    seeds = cfg["seeds"] if a.seeds is None else [int(x) for x in a.seeds.split(",")]
    cfg = dict(cfg); cfg["seeds"] = seeds
    jobs = []
    for cell_id in cfg["run_cells"]:
        for method in cfg["methods"]:
            conds, offs = conditions(cfg, method)
            for c in conds:
                jobs.append((cfg, "%s__%s__%s" % (c["name"], cell_id, method), c, cell_id, method, seeds, offs, out))
            jobs.append((cfg, "plain__%s__%s" % (cell_id, method), None, cell_id, method, seeds, offs, out))
    n_par = a.jobs or cfg["parallelism"]
    log("jobs %d (condition jobs %d + wrapper-off check jobs %d), seeds %s, parallel %d" % (
        len(jobs), sum(1 for j in jobs if j[2] is not None), sum(1 for j in jobs if j[2] is None),
        "%d-%d" % (seeds[0], seeds[-1]) if len(seeds) > 1 else seeds, n_par))
    results, retries, plain, finals_all = [], [], [], {}
    with Pool(n_par) as pool:
        for tag, rows, retry, finals in pool.imap_unordered(job, jobs):
            if tag.startswith("plain__"):
                plain.extend(rows)
            else:
                results.extend(rows)
                retries.extend(retry)
                c, cell_id, method = tag.split("__")
                finals_all[(c, cell_id, method)] = finals
                nf = sum(1 for r in rows if r.get("status") == "first_fail")
                log("done %-28s runs %d  first-fail %d  gate-exception runs %d" % (
                    tag, len(rows), nf, sum(1 for r in rows if r.get("status") == "gate_exception")))
    for r in retries:
        log("RETRY row %s %s %s seed %s status %s" % (r["cond"], r["cell"], r["method"], r["seed"], r.get("status")))
    aggregate(cfg, out, results, retries, finals_all, plain, log)
    log("P7-E021 end %s" % datetime.now().astimezone().isoformat())


if __name__ == "__main__":
    main()
