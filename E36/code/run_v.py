# -*- coding: utf-8 -*-
"""E36 part V: implementation check of large-list bytes with the pre-loaded entries generated for real
(01_B10_사전등록.md v1, 3-2, 4-2 E36-2, 5절 V-1 / V-2 / V-3 / I-36-1).

  --mode vs   V-S: E18 implementation copy (direct harness, observer link) with registry.Registry replaced by the
              E36-2 subclass at run time (freshgate.harness.Registry attribute; no file edited). 3 cells x {P_fix, e} x
              |Rev_0| {10^3, 10^4, 10^5} x seeds 1-5 = 90 runs. Observation (no behaviour change): link obs (kind, bytes)
              and verified body bytes (GateBase.verify_signed wrapped at run time). venv python.
  --mode vo   V-O: part O harness (run_o.run_one) with the E36-2 registry: D16m2 x {O4 chain, O4 e, C4 chain, C4 e,
              W4 chainw} x |Rev_0| {10^4, 10^5} x seeds 1-3 = 30 runs. venv python.
  --mode cmp  V-1 (bytes per kind = part S seq), V-2 (projection = E18 implementation logs, rev0 = 0), V-3 (rec /
              join / state bytes = part O re-encoding), I-36-1 (part V). Any python.
Usage: python -B run_v.py --config config.yaml --mode vs|vo|cmp --out out/V
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import gzip  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common36 as C  # noqa: E402

VS_COLS = ["cell", "method", "seed", "rev0", "status", "attempt", "calls", "N1_run", "normal_err", "normal", "held",
           "q_total", "v_total"] + ["obs_req_c%d_warm" % c for c in (1, 2, 3, 4, 5)] + \
          ["obs_bytes_c%d_warm" % c for c in (1, 2, 3, 4, 5)] + ["obs_bytes_warm", "ver_bytes_warm", "obs_ranges",
                                                                 "log_sha256", "proj_sha256", "i36_6_collisions",
                                                                 "error"]


def vs_setup(cfg):
    p = os.path.normpath(os.path.join(HERE, cfg["V"]["impl_code"]))
    if p not in sys.path:
        sys.path.insert(0, p)
    q = os.path.join(HERE, "code")
    if q not in sys.path:
        sys.path.insert(1, q)


def vs_one(args):
    cfg, cell_id, method, seed, rev0 = args
    vs_setup(cfg)
    random.seed(cfg["global_random_seed"])
    from freshgate import canon, core, harness
    from freshgate.catalog import Catalog, synthetic_profile
    from freshgate.evlog import metrics
    from freshgate.script import Script
    import prereg36
    c34 = C.load_config(os.path.normpath(os.path.join(HERE, cfg["O"]["e034_dir"], "config.yaml")))
    W, consts, cell = c34["workload"], c34["consts"], c34["cells"][cell_id]
    warm = consts["warm"]
    row = {"cell": cell_id, "method": method, "seed": seed, "rev0": rev0}
    for attempt in (1, 2):
        try:
            pres = C.pre_entries(rev0)
            sc = Script(seed, W, cell["g"])
            cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
            defs = set(dv["h"] for dv in cat.defs)
            acc = {"vb": 0}
            orig_reg = harness.Registry
            orig_vs = core.GateBase.verify_signed

            def vs_wrap(self, signed, comp):                      # observation only: verified body bytes at t >= warm
                if self.sched.now >= warm:
                    acc["vb"] += len(canon.cbytes(signed["body"]))
                return orig_vs(self, signed, comp)
            harness.Registry = prereg36.make_pre_registry(rev0, pres)
            core.GateBase.verify_signed = vs_wrap
            try:
                run = harness.run_direct(method, cell, consts, seed, sc, cat)
            finally:
                harness.Registry = orig_reg
                core.GateBase.verify_signed = orig_vs
            obs = [(h,) + o for h, lk in enumerate(run.links) for o in lk.obs]
            lb = run.log.dumps().encode("utf-8")
            met, _f, _fi, _c = metrics(run.log.rows, warm, consts["Delta"], W["n_revocations"])
            row.update({"status": "ok", "attempt": attempt, "calls": met["calls"], "N1_run": met["N1_run"],
                        "normal_err": met["normal_err"], "normal": met["normal"], "held": met["held"],
                        "q_total": met["q_total"], "v_total": met["v_total"],
                        "obs_bytes_warm": sum(o[4] for o in obs if o[1] >= warm), "ver_bytes_warm": acc["vb"],
                        "obs_ranges": ";".join("%d:%d:%d" % (o[0], o[1], o[3]) for o in obs if o[2] == 3),
                        "log_sha256": hashlib.sha256(lb).hexdigest(), "proj_sha256": C.projection_sha(run.log.rows),
                        "i36_6_collisions": sum(1 for e in pres if e["target"] in defs)})
            for c in (1, 2, 3, 4, 5):
                row["obs_req_c%d_warm" % c] = sum(1 for o in obs if o[2] == c and o[1] >= warm)
                row["obs_bytes_c%d_warm" % c] = sum(o[4] for o in obs if o[2] == c and o[1] >= warm)
            return row
        except Exception:
            row.update({"status": "first_fail" if attempt == 1 else "retry_fail", "attempt": attempt,
                        "error": traceback.format_exc().strip().splitlines()[-1][:300]})
    return row


def vo_one(args):
    cfg, cond, method, seed, rev0, root = args
    import run_o
    random.seed(cfg["global_random_seed"])
    cell = cfg["V"]["vo_cell"]
    tag = "%s__%s__%s__s%d__r%d" % (cond, method, cell, seed, rev0)
    for attempt in (1, 2):
        try:
            row, hrows = run_o.run_one(cfg, cond, method, cell, seed, os.path.join(root, "_ckpt", tag), rev0)
            row["attempt"] = attempt
            if attempt == 2:
                row["status"] = "retry_" + row["status"]
            return row, hrows
        except Exception:
            err = traceback.format_exc()
            if attempt == 2:
                return {"cond": cond, "method": method, "cell": cell, "seed": seed, "rev0": rev0,
                        "status": "retry_fail", "attempt": 2, "error": err.strip().splitlines()[-1][:300]}, []
    return None, []


def read_e018_bundle(path):
    """E18 impl log bundle: header line {'ev': 'run', ...} then the run's log rows. Returns seed -> (log_sha, rows)."""
    out = {}
    cur = None
    with gzip.open(path, "rb") as fh:
        for ln in fh.read().split(b"\n"):
            if not ln:
                continue
            r = json.loads(ln)
            if r.get("ev") == "run" and "mode" in r:
                cur = int(r["seed"])
                out[cur] = (r["log_sha256"], [])
            else:
                out[cur][1].append(r)
    return out


def cmp_mode(cfg, out, log):
    V = cfg["V"]
    checks = []

    def add(name, n, p, note=""):
        checks.append({"check": name, "n": n, "pass": p, "ok": int(n == p and n > 0), "note": note})
    vs = C.read_csv(os.path.join(out, "vs_results.csv"))
    vo = C.read_csv(os.path.join(out, "vo_results.csv"))
    voh = C.read_csv(os.path.join(out, "vo_hosts.csv"))
    planned_vs = len(V["vs_cells"]) * len(V["vs_methods"]) * len(V["vs_rev0"]) * len(V["vs_seeds"])
    planned_vo = len(V["vo_conds"]) * len(V["vo_rev0"]) * len(V["vo_seeds"])
    vs_ok = [r for r in vs if r["status"] == "ok"]
    vo_ok = [r for r in vo if r["status"] in ("ok", "gate_exception")]
    # ---- V-1: bytes per kind (and request counts, verified body bytes) = part S seq same key
    want = {(c, m, str(s), str(r0)) for c in V["vs_cells"] for m in V["vs_methods"] for s in V["vs_seeds"]
            for r0 in V["vs_rev0"]}
    srow = {}
    import csv
    with open(os.path.join(HERE, "out", "S", "results.csv"), encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["delay"] == "seq" and r["status"] == "ok":
                k = (r["cell"], r["method"], r["seed"], r["rev0"])
                if k in want:
                    srow[k] = r
    n = p = pv = 0
    bad = []
    for r in vs_ok:
        k = (r["cell"], r["method"], r["seed"], r["rev0"])
        s = srow.get(k)
        n += 1
        if s is None:
            bad.append("/".join(k) + " no S row")
            continue
        eq = all(r["obs_bytes_c%d_warm" % c] == s["bytes_c%d_warm" % c] and
                 r["obs_req_c%d_warm" % c] == s["req_c%d_warm" % c] for c in (1, 2, 3, 4, 5))
        p += int(eq)
        pv += int(r["ver_bytes_warm"] == s["ver_bytes_warm"])
        if not eq and len(bad) < 10:
            bad.append("/".join(k) + " " + ",".join("c%d %s/%s" % (c, r["obs_bytes_c%d_warm" % c], s["bytes_c%d_warm" % c])
                                                    for c in (1, 2, 3, 4, 5)))
    add("V-1 V-S bytes and requests per response kind = part S (seq) same (cell, method, seed, rev0)", n, p, "; ".join(bad))
    add("V-1b V-S verified body bytes = part S ver_bytes_warm (observation column)", n, pv)
    # ---- V-2 / I-36-1 (V-S): projection = E18 implementation log (rev0 = 0) same (cell, method, seed)
    base = {}
    for c in V["vs_cells"]:
        for m in V["vs_methods"]:
            b = read_e018_bundle(os.path.normpath(os.path.join(HERE, V["e018_impl_dir"], "direct__%s" % c, "logs",
                                                               "%s_%s.jsonl.gz" % (c, m))))
            for s in V["vs_seeds"]:
                lsha, rows = b[s]
                base[(c, m, str(s))] = (lsha, C.projection_sha(rows))
    n = p = pl = 0
    for r in vs_ok:
        lsha, psha = base[(r["cell"], r["method"], r["seed"])]
        n += 1
        p += int(r["proj_sha256"] == psha)
        pl += int(r["log_sha256"] == lsha)
    add("V-2 / I-36-1 V-S decision projection sha256 = P7-E018 implementation log (rev0 = 0) same key", n, p)
    add("V-2b V-S whole event-log sha256 = P7-E018 implementation log (rev0 = 0) same key (stronger form)", n, pl)
    add("I-36-6 V-S pre-loaded hash collisions = 0", len(vs_ok), sum(1 for r in vs_ok if r["i36_6_collisions"] == "0"))
    # ---- V-3: rec / join / state bytes = part O re-encoding; I-36-1 (V-O): log / projection = part O rev0 = 0 run
    ox = {}
    with open(os.path.join(HERE, "out", "O", "hosts_bytes_rev0.csv"), encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["cell"] == V["vo_cell"] and r["rev0"] in {str(x) for x in V["vo_rev0"]} and \
                    int(r["seed"]) in V["vo_seeds"]:
                ox[(r["cond"], r["method"], r["seed"], r["host"], r["rev0"])] = r
    n = p = pc = 0
    bad = []
    for h in voh:
        o = ox.get((h["cond"], h["method"], h["seed"], h["host"], h["rev0"]))
        n += 1
        if o is None:
            bad.append("no O row %s" % h)
            continue
        eq = (h["rec_bytes"] == o["rec_bytes"] and h["join_bytes"] == o["join_bytes"] and
              h["state_bytes"] == o["state_bytes"])
        p += int(eq)
        pc += int(h.get("ckpt_bytes", "") == o["ckpt_bytes"])
        if not eq and len(bad) < 10:
            bad.append("%s/%s/%s/h%s/r%s rec %s/%s join %s/%s state %s/%s" % (
                h["cond"], h["method"], h["seed"], h["host"], h["rev0"], h["rec_bytes"], o["rec_bytes"],
                h["join_bytes"], o["join_bytes"], h["state_bytes"], o["state_bytes"]))
    add("V-3 V-O per (run, host) rec_bytes, join_bytes, state_bytes = part O re-encoded value", n, p, "; ".join(bad))
    add("V-3b V-O per (run, host) ckpt_bytes = part O re-encoded value (observation, not in V-3)", n, pc)
    orow = {}
    with open(os.path.join(HERE, "out", "O", "results.csv"), encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["cell"] == V["vo_cell"] and int(r["seed"]) in V["vo_seeds"]:
                orow[(r["cond"], r["method"], r["seed"])] = r
    n = p = pl = 0
    for r in vo_ok:
        o = orow.get((r["cond"], r["method"], r["seed"]))
        n += 1
        if o is not None:
            p += int(o["proj_sha256"] == r["proj_sha256"])
            pl += int(o["log_sha256"] == r["log_sha256"])
    add("I-36-1 V-O decision projection sha256 = part O rev0 = 0 run same key", n, p)
    add("I-36-1b V-O whole event-log sha256 = part O rev0 = 0 run same key", n, pl)
    add("accounting V-S first-attempt ok = planned", planned_vs, sum(1 for r in vs if r["status"] == "ok" and r["attempt"] == "1"))
    add("accounting V-O first-attempt completed = planned", planned_vo,
        sum(1 for r in vo if r["status"] in ("ok", "gate_exception") and r["attempt"] == "1"))
    C.write_text(os.path.join(out, "checks.csv"), C.csv_text(["check", "n", "pass", "ok", "note"], checks))
    for c in checks:
        log("check %-105s n %4d pass %4d ok %d %s" % (c["check"], c["n"], c["pass"], c["ok"], c["note"][:500]))
    v1 = checks[0]["ok"]; v3 = [c for c in checks if c["check"].startswith("V-3 ")][0]["ok"]
    v2 = [c for c in checks if c["check"].startswith("V-2 ")][0]["ok"]
    i1 = [c for c in checks if c["check"].startswith("I-36-1 V-O")][0]["ok"]
    verd = [{"line": "V-1 (S shortcut bytes)", "result": "일치" if v1 else "불일치 -> part S byte columns invalid, H15 판정 불가"},
            {"line": "V-2 / I-36-1 (V)", "result": "일치" if (v2 and i1) else "불일치 -> invalid"},
            {"line": "V-3 (O re-encoded bytes)", "result": "일치" if v3 else "불일치 -> part O rev0>0 byte columns invalid, H16 판정 불가"}]
    C.write_text(os.path.join(out, "verdicts.csv"), C.csv_text(["line", "result"], verd))
    for v in verd:
        log("verdict %s: %s" % (v["line"], v["result"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--mode", required=True, choices=["vs", "vo", "cmp"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=None)
    args = ap.parse_args()
    cfg = C.load_config(os.path.join(HERE, args.config))
    V = cfg["V"]
    out = os.path.join(HERE, args.out)
    os.makedirs(out, exist_ok=True)
    log = C.Logger(os.path.join(out, "log_%s.txt" % args.mode), "w")
    t0 = time.time()
    log("P7-E036 part V mode %s start %s (wall clock, bookkeeping only)" % (args.mode, datetime.now().isoformat(timespec="seconds")))
    try:
        log("python %s · run_v.py sha256 %s · config sha256 %s" % (sys.version.split()[0], C.sha_file(__file__),
                                                                   C.sha_file(os.path.join(HERE, args.config))))
        if args.mode == "vs":
            fg = os.path.normpath(os.path.join(HERE, V["impl_code"], "freshgate"))
            for f, want in sorted(cfg["freshgate_sha256"].items()):
                if f == "link.py":
                    want = V["impl_link_sha256"]
                if C.sha_file(os.path.join(fg, f)) != want:
                    raise RuntimeError("E018 impl freshgate sha256 mismatch " + f)
            log("E018 implementation freshgate copy: %d files sha256 ok (link.py = E018 observer copy)" % len(cfg["freshgate_sha256"]))
            jobs = [(cfg, c, m, s, r0) for r0 in sorted(V["vs_rev0"], reverse=True) for c in V["vs_cells"]
                    for m in V["vs_methods"] for s in V["vs_seeds"]]
            rows = []
            with Pool(args.workers or cfg["workers"]) as pool:
                for r in pool.imap_unordered(vs_one, jobs):
                    rows.append(r)
                    log("V-S %s %s seed %s rev0 %s %s (%.0f s)" % (r["cell"], r["method"], r["seed"], r["rev0"],
                                                                 r["status"], time.time() - t0))
            rows.sort(key=lambda r: (V["vs_cells"].index(r["cell"]), V["vs_methods"].index(r["method"]), r["rev0"], r["seed"]))
            C.write_text(os.path.join(out, "vs_results.csv"), C.csv_text(VS_COLS, rows))
        elif args.mode == "vo":
            import run_o
            jobs = [(cfg, cond, m, s, r0, out) for r0 in sorted(V["vo_rev0"], reverse=True) for cond, m in V["vo_conds"]
                    for s in V["vo_seeds"]]
            rows, hosts = [], []
            with Pool(args.workers or cfg["workers"]) as pool:
                for r, hr in pool.imap_unordered(vo_one, jobs):
                    rows.append(r); hosts += hr
                    log("V-O %s %s seed %s rev0 %s %s (%.0f s)" % (r["cond"], r["method"], r["seed"], r["rev0"],
                                                                 r["status"], time.time() - t0))
            ko = lambda r: (r["cond"], r["method"], r["rev0"], r["seed"], r.get("host", 0))  # noqa: E731
            rows.sort(key=ko); hosts.sort(key=ko)
            C.write_text(os.path.join(out, "vo_results.csv"), C.csv_text(run_o.RES_COLS, rows))
            C.write_text(os.path.join(out, "vo_hosts.csv"), C.csv_text(run_o.HOST_COLS, hosts))
        else:
            cmp_mode(cfg, out, log)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E036 part V mode %s end (failed) %s" % (args.mode, datetime.now().isoformat(timespec="seconds")))
        sys.exit(1)
    log("P7-E036 part V mode %s end %s (elapsed %.0f s, bookkeeping)" % (args.mode, datetime.now().isoformat(timespec="seconds"),
                                                                       time.time() - t0))


if __name__ == "__main__":
    main()
