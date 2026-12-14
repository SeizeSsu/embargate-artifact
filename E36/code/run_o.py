# -*- coding: utf-8 -*-
"""E36 part O: outage and restart catch-up in the implementation on the logical clock (01_B10_사전등록.md v1, 3-3,
4-3, 4-4, 4-5, 5, 6, 7-1 table S10b). Harness = E34 (byte copies: run.py, code/e034h.py, code/e021h.py,
code/freshgate); additions in code/e036h.py and in this driver.

Conditions (3-3): K0 (no fault) · Ok (partition outage, responses arriving in [t_o, t_e) dropped on all 10 hosts,
t_o = 750, t_e = t_o + kL, state kept) · Ck (Ok + cold gate-state restart at t_e, class SEND) · Wk (Ok + checkpoint
restart at t_e, RC300w), k in {1, 4, 12}. Methods: chain = RC300, chainw = RC300w, e = e015 EcrlGate.
Runs at |Rev_0| = 0; |Rev_0| > 0 bytes by re-encoding (4-4) with registries that hold the pre-loaded entries.

Usage (venv python, PYTHONUTF8=1): python -B run_o.py --config config.yaml --out out/O
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import shutil  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common36 as C  # noqa: E402

CFG0 = C.load_config(os.path.join(HERE, "config.yaml"))
E034_DIR = os.path.normpath(os.path.join(HERE, CFG0["O"]["e034_dir"]))
sys.path.insert(0, os.path.join(E034_DIR, "code"))
sys.path.insert(1, os.path.join(HERE, "code"))
_spec = importlib.util.spec_from_file_location("p7e036_e034run", os.path.join(E034_DIR, "run.py"))
R34 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R34)

from freshgate import canon  # noqa: E402
from freshgate import evlog  # noqa: E402
from freshgate import sched as S  # noqa: E402
from freshgate.catalog import Catalog, synthetic_profile  # noqa: E402
from freshgate.core import CallCtx, REJECT  # noqa: E402
from freshgate.evlog import EventLog  # noqa: E402
from freshgate.harness import call_labels  # noqa: E402
from freshgate.registry import cert_hash  # noqa: E402
from freshgate.script import Script  # noqa: E402
import e021h  # noqa: E402
import e034h  # noqa: E402
import e036h  # noqa: E402

PRE_CACHE = {}


def pre_entries(n):
    if n not in PRE_CACHE:
        PRE_CACHE[n] = C.pre_entries(n)
    return PRE_CACHE[n]


def cond_k(cond):
    return None if cond == "K0" else int(cond[1:])


RES_COLS = ["cond", "method", "cell", "seed", "rev0", "status", "attempt", "t_o", "t_e", "n1_bound", "hosts_established",
            "N1_run", "n1_events", "allow_stale", "dec_apply", "held", "timeout_rejects", "restart_rejects",
            "N2_num", "N2_den", "N3_count", "old_gen_events", "start_dropped", "abandon", "retry", "late_ignored",
            "range_error", "latest_error", "ckpt_write", "ckpt_bytes", "ckpt_reject", "ckpt_missing", "ckpt_load",
            "ckpt_k_hist", "ckpt_empty_deny", "dropped", "resp_total", "bytes_total", "calls", "log_rows",
            "log_sha256", "proj_sha256", "i36_6_collisions", "error"]
HOST_COLS = ["cond", "method", "cell", "seed", "rev0", "host", "established", "dropped", "t_e", "t_fresh", "censored",
             "rec_bytes", "rec_req", "rec_ver", "join_bytes", "rec_items", "R_rec", "rec_start", "rec_end", "stuck",
             "stale_ticks", "N2_out_num", "N2_out_den", "N2_rec_num", "N2_rec_den", "state_bytes", "state_k",
             "state_deny", "ckpt_bytes", "ckpt_k_hist", "ckpt_empty_deny", "latest_sent", "range_sent", "list_sent",
             "abandon", "retry", "allow_stale", "dec_apply"]


projection_sha = C.projection_sha


def run_one(cfg, cond, method, cell_id, seed, ckpt_dir, rev0=0):
    O = cfg["O"]
    W = R34_cfg(cfg)["workload"]; consts = R34_cfg(cfg)["consts"]
    cell = R34_cfg(cfg)["cells"][cell_id]
    L, d, T = cell["L"], cell["d"], consts["T"]
    sc = Script(seed, W, cell["g"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    k = cond_k(cond)
    t_o = O["t_o"]
    t_e = t_o + k * L if k is not None else None
    bound = O["n1_bound"][cell_id]
    row = {"cond": cond, "method": method, "cell": cell_id, "seed": seed, "rev0": rev0, "n1_bound": bound,
           "t_o": t_o if k is not None else "", "t_e": "" if t_e is None else t_e}
    n_h = sc.n_hosts
    pres = pre_entries(rev0) if rev0 else []
    defs = set(dv["h"] for dv in cat.defs)
    row["i36_6_collisions"] = sum(1 for e in pres if e["target"] in defs)
    # set-up in the order of freshgate.harness.Run / E34 run_one
    sched = S.Scheduler()
    log = EventLog(sched.clock)
    RegCls = e036h.make_pre_registry(rev0, pres)
    registry = RegCls("e" if method == "e" else "P_fix", cell, sc, cat, seed, sched, log)
    registry.schedule()
    ctl = e021h.Ctl(n_h, r3_mode=True)          # E21-07 exception stop on every run (E34-04)
    ctl.sched = sched; ctl.log = log
    st = e034h.RunStats(n_h)
    outage = (t_o, t_e) if k is not None else None
    links = [e036h.E036Link(h, seed, cell, sched, registry, log, st, ctl, outage) for h in range(n_h)]
    omega = O["omega"]
    ckpt_paths = [None] * n_h
    if method == "chainw":
        os.makedirs(ckpt_dir, exist_ok=True)
        for h in range(n_h):
            ckpt_paths[h] = os.path.join(ckpt_dir, "h%d.json" % h)
            for p in (ckpt_paths[h], ckpt_paths[h] + ".tmp"):
                if os.path.exists(p):
                    os.remove(p)
    gates = []
    old_gates = [[] for _ in range(n_h)]
    for h in range(n_h):
        gs = e021h.GenSched(sched, ctl, h, 0)
        view = e021h.GenLinkView(links[h], gs)
        gates.append(e036h.make_gate36(method, h, cell, consts, gs, view, log, registry.pk, st, 0, omega, ckpt_paths[h]))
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

    def restart(h):
        """E21-06 procedure (E34 run.py restart(), any host) + RC-3 warm start for RC300w; (e): new EcrlGate object."""
        old = ctl.gates[h]
        old_gates[h].append(old)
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
        g = e036h.make_gate36(method, h, cell, consts, gs, view, log, registry.pk, st, ctl.gen[h], omega, ckpt_paths[h])
        if method == "chainw":
            g.load_ckpt()
        st.ktrace[h].append((sched.now, g.k))
        gs.starting = True
        g.start()
        gs.starting = False
        if gs.dropped is not None:
            _t, cls, fn, args = gs.dropped
            sched.at(sched.now, cls, gs.wrap(fn), *args)
        ctl.gates[h] = g

    if cond[0] in ("C", "W"):
        for h in range(n_h):
            sched.at(t_e, S.SEND, restart, h)
    sched.run()

    log_bytes = log.dumps().encode("utf-8")
    met, first, final, calls = evlog.metrics(log.rows, consts["warm"], consts["Delta"], W["n_revocations"])
    row.update({"status": "gate_exception" if ctl.exceptions else "ok"})
    rr_set = set(restart_keys)
    rr_nw = sum(1 for kk in restart_keys if calls[kk]["call_t"] >= consts["warm"] and calls[kk]["normal"])
    ver_t = [[] for _ in range(n_h)]
    for r in log.rows:
        if r["ev"] == "verify":
            ver_t[r["host"]].append(r["t"])
    hrows = []
    n_est = 0
    for h in range(n_h):
        s = st.h[h]
        ln = links[h]
        g = ctl.gates[h]
        hr = {"cond": cond, "method": method, "cell": cell_id, "seed": seed, "rev0": rev0, "host": h,
              "dropped": ln.dropped, "t_e": "" if t_e is None else t_e,
              "latest_sent": sum(1 for x in ln.rec if x[1] == "C"), "range_sent": sum(1 for x in ln.rec if x[1] == "R"),
              "list_sent": sum(1 for x in ln.rec if x[1] == "E"),
              "abandon": s["abandon"], "retry": s["retry"], "allow_stale": s["allow_stale"], "dec_apply": s["dec_apply"],
              "state_bytes": e036h.state_bytes(g)}
        if method == "e":
            hr["state_k"] = g.ek
            hr["state_deny"] = len(g.deny)
        else:
            hr["state_k"] = g.k
            hr["state_deny"] = len(g.deny)
        if method == "chainw":
            allw = [w for og in old_gates[h] for w in og.ckpt_hist] + list(g.ckpt_hist)
            kh = {}
            for kk, nd in allw:
                kh[kk] = kh.get(kk, 0) + 1
            hr["ckpt_bytes"] = s["ckpt_bytes"]
            hr["ckpt_k_hist"] = ";".join("%d:%d" % (kk, kh[kk]) for kk in sorted(kh))
            hr["ckpt_empty_deny"] = sum(1 for _kk, nd in allw if nd == 0)
        if k is None:
            est = 1
        elif cond[0] == "O":
            est = int(ln.dropped > 0)
        else:
            est = int(ln.dropped > 0 and t_rs[h] is not None)
        hr["established"] = est
        if k is not None:
            n_est += est
            iv = R34.stale_intervals(st.ktrace[h], d, L, t_e, T)
            hr["stale_ticks"] = sum(b - a for a, b in iv)
            fa = R34.first_after(iv, t_e)
            if fa is None:
                rec_s, rec_e, R, cens_r = "", "", 0, 0
            else:
                rec_s, rec_e = fa
                R = rec_e - rec_s
                cens_r = int(rec_e == T)
            stuck = int(fa is not None and fa[1] == T)
            # t_fresh = first tick >= t_e with k_H >= k*(t)
            if iv and iv[0][0] == t_e:
                t_fresh = iv[0][1]
            else:
                t_fresh = t_e
            censored = int(t_fresh >= T)
            hi = min(t_fresh, T)
            items = [x for x in ln.rec if x[6] == 1 and t_e <= x[4] <= hi]
            hr.update({"t_fresh": t_fresh, "censored": censored, "R_rec": R, "rec_start": rec_s, "rec_end": rec_e,
                       "stuck": stuck,
                       "rec_bytes": sum(x[5] for x in items),
                       "rec_req": sum(1 for x in ln.rec if t_e <= x[3] <= hi),
                       "rec_ver": sum(1 for t in ver_t[h] if t_e <= t <= hi),
                       "rec_items": ";".join("%s:%s:%d" % (x[1], x[2], x[0]) for x in items)})
            if cond[0] in ("C", "W"):
                hr["join_bytes"] = sum(x[5] for x in items if x[0] >= 1)
            n2on = n2od = n2rn = n2rd = 0
            for key, c in calls.items():
                if key[0] != h:
                    continue
                if not c["normal"] or c["call_t"] < consts["warm"] or key in rr_set:
                    continue
                f = final[key]
                at = f["t"]
                err = f["verdict"] != "ALLOW" or (at - c["call_t"]) > consts["Delta"]
                if t_o <= c["call_t"] < t_e:
                    n2od += 1; n2on += int(err)
                if t_e <= at <= hi:
                    n2rd += 1; n2rn += int(err)
            hr.update({"N2_out_num": n2on, "N2_out_den": n2od, "N2_rec_num": n2rn, "N2_rec_den": n2rd})
        hrows.append(hr)
    tot = lambda key: sum(st.h[h][key] for h in range(n_h))  # noqa: E731
    row.update({"hosts_established": n_est if k is not None else n_h,
                "N1_run": met["N1_run"], "n1_events": met["n1_events"],
                "allow_stale": tot("allow_stale"), "dec_apply": tot("dec_apply"), "held": met["held"],
                "timeout_rejects": sum(1 for f in final.values() if f["verdict"] == "REJECT" and f["reason"] == "timeout"),
                "restart_rejects": ctl.restart_rejects,
                "N2_num": met["normal_err"] - rr_nw, "N2_den": met["normal"] - rr_nw,
                "N3_count": met["q_total"] + met["v_total"],
                "old_gen_events": ctl.old_gen_events, "start_dropped": ctl.start_dropped,
                "dropped": sum(ln.dropped for ln in links),
                "resp_total": sum(len(ln.rec) for ln in links), "bytes_total": sum(x[5] for ln in links for x in ln.rec),
                "calls": len(calls), "log_rows": log_bytes.count(b"\n"),
                "log_sha256": hashlib.sha256(log_bytes).hexdigest(), "proj_sha256": projection_sha(log.rows)})
    for key in ("abandon", "retry", "late_ignored", "range_error", "latest_error", "ckpt_write", "ckpt_bytes",
                "ckpt_reject", "ckpt_missing", "ckpt_load"):
        row[key] = tot(key)
    if method == "chainw":
        row["ckpt_k_hist"] = "|".join(hr.get("ckpt_k_hist", "") for hr in hrows)
        row["ckpt_empty_deny"] = sum(hr.get("ckpt_empty_deny", 0) for hr in hrows)
    if ctl.exceptions:
        e = ctl.exceptions[0]
        row["error"] = "exception %s %s %s" % (e[0], e[2], e[3])
    return row, hrows


_R34CFG = {}


def R34_cfg(cfg):
    if "c" not in _R34CFG:
        _R34CFG["c"] = C.load_config(os.path.join(E034_DIR, "config.yaml"))
    return _R34CFG["c"]


def job(args):
    cfg, tag, cond, method, cell_id, seeds, root, rev0 = args
    random.seed(cfg["global_random_seed"])
    ckpt_dir = os.path.join(root, "_ckpt", tag)
    rows, retry, hrows = [], [], []
    for seed in seeds:
        for attempt in (1, 2):
            try:
                row, hr = run_one(cfg, cond, method, cell_id, seed, ckpt_dir, rev0)
                row["attempt"] = attempt
                if attempt == 1:
                    rows.append(row); hrows.extend(hr)
                else:
                    row["status"] = "retry_" + row["status"]
                    retry.append(row)
                break
            except Exception:
                err = traceback.format_exc()
                r = {"cond": cond, "method": method, "cell": cell_id, "seed": seed, "rev0": rev0,
                     "status": "first_fail" if attempt == 1 else "retry_fail", "attempt": attempt,
                     "error": err.strip().splitlines()[-1][:300]}
                (rows if attempt == 1 else retry).append(r)
                os.makedirs(os.path.join(root, "errors"), exist_ok=True)
                C.write_text(os.path.join(root, "errors", "%s_s%d_a%d.txt" % (tag, seed, attempt)), err)
    shutil.rmtree(ckpt_dir, ignore_errors=True)
    return tag, rows, retry, hrows


# ------------------------------------------------------------------ 4-4 re-encoding tables
def reenc_tables(args):
    """Per (cell, seed): signed objects of a registry with |Rev_0| pre-loaded entries, run through the script's
    judge / sign events only. Returns for each rev0: P_fix cert lengths, e CRL lengths, and I-36-6 collisions."""
    cfg, cell_id, seed = args
    W = R34_cfg(cfg)["workload"]
    cell = R34_cfg(cfg)["cells"][cell_id]
    sc = Script(seed, W, cell["g"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    out = {}
    defs = set(dv["h"] for dv in cat.defs)
    for rev0 in cfg["rev0"]:
        pres = pre_entries(rev0) if rev0 else []
        res = {"coll": sum(1 for e in pres if e["target"] in defs)}
        for m in ("P_fix", "e"):
            sched = S.Scheduler()
            log = EventLog(sched.clock)
            reg = e036h.make_pre_registry(rev0, pres)(m, cell, sc, cat, seed, sched, log)
            reg.schedule()
            sched.run()
            if m == "P_fix":
                res["ec"] = [len(canon.cbytes(c)) for c in reg.certs]
                res["n0"] = len(reg.certs[0]["body"]["dlog"])
            else:
                res["crl"] = [len(canon.cbytes(c)) for c in reg.ecrls]
        out[rev0] = res
    return cell_id, seed, out


def reenc_item(tab, item):
    code, obj, _gen = item.split(":")
    if code == "C":
        return tab["ec"][int(obj)]
    if code == "E":
        return tab["crl"][int(obj)]
    if code == "R":
        a, b = (int(x) for x in obj.split("-"))
        n = b - a + 1
        return 12 + sum(tab["ec"][a:b + 1]) + (n - 1)
    raise ValueError(item)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--seeds_to", type=int, default=None, help="smoke tests only")
    args = ap.parse_args()
    cfg = C.load_config(os.path.join(HERE, args.config))
    O = cfg["O"]
    out = os.path.join(HERE, args.out)
    os.makedirs(out, exist_ok=True)
    log = C.Logger(os.path.join(out, "log.txt"), "w")
    t0 = time.time()
    log("P7-E036 part O start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    try:
        log("python %s · run_o.py sha256 %s · e036h.py sha256 %s · config sha256 %s" % (
            sys.version.split()[0], C.sha_file(__file__), C.sha_file(os.path.join(HERE, "code", "e036h.py")),
            C.sha_file(os.path.join(HERE, args.config))))
        for f, want in (("run.py", O["e034_run_sha256"]), ("config.yaml", O["e034_config_sha256"]),
                        ("results.csv", O["e034_results_sha256"]), ("code/e034h.py", O["e034h_sha256"]),
                        ("code/e021h.py", O["e021h_sha256"])):
            got = C.sha_file(os.path.join(E034_DIR, f))
            log("E034 %s sha256 %s %s" % (f, got, "ok" if got == want else "MISMATCH"))
            if got != want:
                raise RuntimeError("sha256 mismatch E034 " + f)
        fg = os.path.join(E034_DIR, "code", "freshgate")
        for f, want in sorted(cfg["freshgate_sha256"].items()):
            if C.sha_file(os.path.join(fg, f)) != want:
                raise RuntimeError("freshgate sha256 mismatch " + f)
        log("freshgate (E034 copy) %d files sha256 ok" % len(cfg["freshgate_sha256"]))
        s_to = args.seeds_to or O["seeds_to"]
        seeds = list(range(O["seeds_from"], s_to + 1))
        d36 = [s for s in seeds if s <= O["d36_seeds_to"]]

        def mk(seedlist, root):
            jobs = []
            for cond, methods in O["conds"]:
                for m in methods:
                    for c in O["cells"]:
                        ch = O["chunk_seeds"]["chainw" if m == "chainw" else "other"]
                        for i in range(0, len(seedlist), ch):
                            part = seedlist[i:i + ch]
                            tag = "%s__%s__%s__s%d" % (cond, m, c, part[0])
                            jobs.append((cfg, tag, cond, m, c, part, root, 0))
            jobs.sort(key=lambda j: 0 if j[3] == "chainw" else 1)      # long jobs first
            return jobs
        res = {}
        root1 = os.path.join(out, "parts1"); root2 = os.path.join(out, "parts2_d36")
        jobs1 = mk(seeds, root1); jobs2 = mk(d36, root2)
        tabs = {}
        with Pool(args.workers or cfg["workers"]) as pool:
            n = 0
            for tag, rows, retry, hrows in pool.imap_unordered(job, jobs1):
                res[("1", tag)] = (rows, retry, hrows); n += 1
                if n % 20 == 0 or n == len(jobs1):
                    log("pass 1: %d/%d jobs (%.0f s)" % (n, len(jobs1), time.time() - t0))
            n = 0
            for tag, rows, retry, hrows in pool.imap_unordered(job, jobs2):
                res[("2", tag)] = (rows, retry, hrows); n += 1
            log("pass 2 (결정성 점검, seeds 1-%d): %d jobs (%.0f s)" % (O["d36_seeds_to"], n, time.time() - t0))
            tj = [(cfg, c, s) for c in O["cells"] for s in seeds]
            for cell_id, seed, tb in pool.imap_unordered(reenc_tables, tj, chunksize=4):
                tabs[(cell_id, seed)] = tb
            log("re-encoding tables: %d (cell, seed) (%.0f s)" % (len(tabs), time.time() - t0))
        import analyse_o
        analyse_o.analyse(cfg, out, seeds, jobs1, jobs2, res, tabs, log, RES_COLS, HOST_COLS, reenc_item, E034_DIR)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E036 part O end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E036 part O end %s (elapsed %.0f s, bookkeeping)" % (datetime.now().isoformat(timespec="seconds"),
                                                                 time.time() - t0))


if __name__ == "__main__":
    main()
