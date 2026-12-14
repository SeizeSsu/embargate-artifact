# -*- coding: utf-8 -*-
"""E39 part O': re-encoding on the E36 part O outage / restart runs (01_B12_사전등록.md v1, 3-3, 4, 6 R-39-O /
I-39-1 / determinism check).

P0-4 found no per-response logs with the requester state, so the (e) conditions of E36 part O (K0 · O1 · O4 · O12 · C1 ·
C4 · C12 x G15 · D06m2 · D16m2 x seeds 1-200, 10 hosts, |Rev_0| = 0) are run again through E36 run_o.py run_one (byte
copy, loaded read-only) with the E39-2 observation classes (code/e039trace.py) in place of E036Link / EcrlGate36. Rows are
compared with E36 O/results.csv and O/hosts.csv (R-39-O, log_sha256 included). Each delivered (e) response is then
re-encoded at |Rev_0| in {0, 10^3, 10^4, 10^5} as (e), (f1) x 12 and (g1): rec_bytes, join_bytes, state_bytes (B10 4-5).

Usage (E08-freeze venv, PYTHONUTF8=1): python -B run_o39.py --config config.yaml --out out/O
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
import common39 as C  # noqa: E402
import e039enc as X  # noqa: E402
import e039re as RE  # noqa: E402
import e039trace as TR  # noqa: E402

G = {}


def init_worker(cfg):
    if "ro" in G:                            # once per process: the wrappers must not wrap themselves
        G["cfg"] = cfg
        return
    G["cfg"] = cfg
    path = C.P(cfg["e036_dir"], "run_o.py")
    spec = importlib.util.spec_from_file_location("p7e036_run_o", path)
    ro = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ro)
    E039Link, EcrlGate39, make_gate39 = TR.make_impl_classes(ro.e036h)
    inst = []

    class E039LinkReg(E039Link):
        def __init__(self, *a, **k):
            E039Link.__init__(self, *a, **k)
            inst.append(self)
    ro.e036h.E036Link = E039LinkReg          # observation subclasses in place of the E36 classes (files unchanged)
    ro.e036h.make_gate36 = make_gate39
    G["ro"] = ro
    G["inst"] = inst
    G["c36"] = C.e036_cfg(cfg)
    from freshgate import canon
    G["cb"] = canon.cbytes
    _PE, PH, _PJ = C.pre_tables(canon.cbytes, max(cfg["rev0"]))
    G["PH"] = PH
    G["ih"] = len(canon.cbytes(X.HASH_PH))
    G["fcs"] = [X.FConf(n, M, w) for n, M, w in cfg["f_configs"]]
    G["consts"] = ro.R34_cfg(G["c36"])["consts"]
    G["cells"] = ro.R34_cfg(G["c36"])["cells"]


def methods(cfg):
    return ["e"] + ["f_" + n for n, _M, _w in cfg["f_configs"]] + ["g"]


def host_cols(cfg):
    cols = ["cond", "cell", "seed", "host", "rev0", "established", "t_e", "t_fresh", "censored"]
    for m in methods(cfg):
        cols += ["rec_bytes_" + m, "join_bytes_" + m, "state_bytes_" + m]
    return cols


def run_cols(cfg):
    ms = methods(cfg)
    cols = ["cond", "cell", "seed", "rev0", "hosts_established", "resp_list", "resp_list_warm"]
    for m in ms:
        cols += ["peak_" + m]
    for m in ms[1:]:
        cols += ["req_multi_" + m, "i39_1_viol_" + m]
    cols += ["e_state_check_viol", "unprocessed_delivered"]
    return cols


def reencode(cond, cell_id, seed, row, hrows, links):
    cfg = G["cfg"]
    fcs = G["fcs"]
    cell = G["cells"][cell_id]
    T, warm = G["consts"]["T"], G["consts"]["warm"]
    enc = X.Enc(G["cb"], cell["L"], cell["d"])
    reg = links[0].registry
    sets = {k: frozenset(c["body"]["revoked"]) for k, c in enumerate(reg.ecrls)}
    E_long = T + cell["L"]
    tab0 = RE.Tables(enc, sets, 0, G["PH"], G["ih"], fcs, E_long)
    # ---- I-39-1 shadows per (host, generation), in arrival order
    viol = {"f_" + cf.name: 0 for cf in fcs}
    viol["g"] = 0
    e_viol = 0
    unproc = 0
    for ln in links:
        ev = []
        for x in ln.rec:
            if x[1] != "E":
                continue
            for t_arr, order, proc in x[8]:
                ev.append((order, x, proc))
        ev.sort(key=lambda z: z[0])
        sh = {}
        for order, x, proc in ev:
            if proc is None:
                unproc += 1
                continue
            gen = x[0]
            if gen not in sh:
                sh[gen] = [RE.ShadowF(cf, sets) for cf in fcs] + [RE.ShadowG(tab0, sets)]
            pre, post, deny = proc
            e_viol += int(post >= 0 and deny != sets[post])
            for s_ in sh[gen]:
                s_.on(int(x[2]), x[7], post)
        for gen, lst in sh.items():
            for cf, s_ in zip(fcs, lst[:-1]):
                viol["f_" + cf.name] += s_.viol
            viol["g"] += lst[-1].viol
    multi = {}
    for cf in fcs:
        multi["f_" + cf.name] = sum(cf.req_f2(int(x[2]), x[7]) for ln in links for x in ln.rec
                                    if x[1] == "E" and x[3] >= warm)
    multi["g"] = sum(3 if tab0.g_attach(int(x[2]), x[7]) else 1 for ln in links for x in ln.rec
                     if x[1] == "E" and x[3] >= warm)
    hrow_by = {int(h["host"]): h for h in hrows}
    out_h, out_r = [], []
    for rev0 in cfg["rev0"]:
        tab = tab0 if rev0 == 0 else RE.Tables(enc, sets, rev0, G["PH"], G["ih"], fcs, E_long)
        fns = [("e", lambda K, have: tab.e_resp(K), tab.e_state)]
        for cf in fcs:
            fns.append(("f_" + cf.name, (lambda cf_: (lambda K, have: tab.f_resp(cf_, K, have)))(cf), tab.f_state))
        fns.append(("g", lambda K, have: tab.g_resp(K, have), tab.g_state))
        peaks = {}
        hv = {h: [] for h in hrow_by}
        for m, fn, stf in fns:
            pk = {}
            for h, ln in enumerate(links):
                hr = hrow_by[h]
                for x in ln.rec:
                    if x[1] == "E" and x[3] >= warm:
                        pk[x[3]] = pk.get(x[3], 0) + fn(int(x[2]), x[7])[0]
                if cond == "K0":
                    rb = jb = ""
                else:
                    t_e = int(hr["t_e"])
                    tf = hr.get("t_fresh", "")
                    if tf == "":
                        rb = jb = ""
                    else:
                        hi = min(int(tf), T)
                        items = [x for x in ln.rec if x[6] == 1 and t_e <= x[4] <= hi]
                        rb = sum(fn(int(x[2]), x[7])[0] for x in items)
                        jb = sum(fn(int(x[2]), x[7])[0] for x in items if x[0] >= 1) if cond[0] in ("C", "W") else ""
                sb = stf(int(hr["state_k"]))
                hv[h] += [rb, jb, sb]
            peaks[m] = max(pk.values()) if pk else 0
        for h in sorted(hrow_by):
            hr = hrow_by[h]
            out_h.append([cond, cell_id, seed, h, rev0, hr["established"], hr.get("t_e", ""), hr.get("t_fresh", ""),
                          hr.get("censored", "")] + hv[h])
        nl = sum(1 for ln in links for x in ln.rec if x[1] == "E")
        nlw = sum(1 for ln in links for x in ln.rec if x[1] == "E" and x[3] >= warm)
        r = [cond, cell_id, seed, rev0, row["hosts_established"], nl, nlw] + [peaks[m] for m, _f, _s in fns]
        for m, _f, _s in fns[1:]:
            r += [multi[m], viol[m]]
        r += [e_viol, unproc]
        out_r.append(r)
    return out_h, out_r


def job(args):
    cfg, cond, cell_id, seeds = args
    init_worker(cfg)
    ro = G["ro"]
    c36 = G["c36"]
    rows36, hosts36, oh, orr, logs = [], [], [], [], []
    for seed in seeds:
        got = None
        for attempt in (1, 2):
            try:
                del G["inst"][:]
                row, hr = ro.run_one(c36, cond, "e", cell_id, seed, None, 0)
                row["attempt"] = attempt
                if attempt == 2:
                    row["status"] = "retry_" + row["status"]
                got = (row, hr, list(G["inst"]))
                break
            except Exception:
                logs.append("ERROR O' %s %s seed %d attempt %d\n%s" % (cond, cell_id, seed, attempt,
                                                                      traceback.format_exc()))
                rows36.append({"cond": cond, "method": "e", "cell": cell_id, "seed": seed, "rev0": 0,
                               "status": "first_fail" if attempt == 1 else "retry_fail", "attempt": attempt})
        if got is None:
            continue
        row, hr, links = got
        rows36.append(row)
        hosts36.extend(hr)
        try:
            a, b = reencode(cond, cell_id, seed, row, hr, links)
            oh += a; orr += b
        except Exception:
            logs.append("ERROR O' re-encoding %s %s seed %d\n%s" % (cond, cell_id, seed, traceback.format_exc()))
    return (cond, cell_id, seeds[0]), rows36, hosts36, oh, orr, logs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--seeds_to", type=int, default=None, help="smoke tests / determinism check pass")
    args = ap.parse_args()
    cfg = C.load_config(os.path.join(HERE, args.config))
    out = os.path.join(HERE, args.out)
    os.makedirs(out, exist_ok=True)
    log = C.Logger(os.path.join(out, "log.txt"), "w")
    t0 = time.time()
    log("P7-E039 part O' start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    try:
        log("python %s · run_o39.py sha256 %s · e039trace.py %s · e039re.py %s · e039enc.py %s · config %s" % (
            sys.version.split()[0], C.sha_file(__file__), C.sha_file(os.path.join(HERE, "code", "e039trace.py")),
            C.sha_file(os.path.join(HERE, "code", "e039re.py")), C.sha_file(os.path.join(HERE, "code", "e039enc.py")),
            C.sha_file(os.path.join(HERE, args.config))))
        for f in ("run_o.py", "code/e036h.py", "code/prereg36.py", "config.yaml"):
            log("E036 %s sha256 %s" % (f, C.sha_file(C.P(cfg["e036_dir"], f))))
        C.check_freshgate(cfg, log)
        O = cfg["O"]
        s_to = args.seeds_to or O["seeds_to"]
        seeds = list(range(O["seeds_from"], s_to + 1))
        ch = O["chunk_seeds"]
        jobs = [(cfg, cond, c, seeds[i:i + ch]) for cond in O["conds"] for c in O["cells"]
                for i in range(0, len(seeds), ch)]
        res = {}
        errs = []
        with Pool(args.workers or cfg["workers"]) as pool:
            n = 0
            for key, r36, h36, oh, orr, logs in pool.imap_unordered(job, jobs):
                res[key] = (r36, h36, oh, orr); errs += logs; n += 1
                if n % 12 == 0 or n == len(jobs):
                    log("%d/%d jobs (%.0f s)" % (n, len(jobs), time.time() - t0))
        for e in errs:
            log(e)
        ro_cols = None
        r36, h36, oh, orr = [], [], [], []
        for j in jobs:
            a, b, c, d = res[(j[1], j[2], j[3][0])]
            r36 += a; h36 += b; oh += c; orr += d
        init_worker(cfg)
        ro = G["ro"]
        ro_cols, h_cols = ro.RES_COLS, ro.HOST_COLS
        C.write_text(os.path.join(out, "rerun_e_results.csv"), C.csv_text(ro_cols, r36))
        C.write_text(os.path.join(out, "rerun_e_hosts.csv"), C.csv_text(h_cols, h36))
        C.write_text(os.path.join(out, "hosts_reenc.csv"), C.csv_text_rows(host_cols(cfg), [[str(x) for x in r] for r in oh]))
        C.write_text(os.path.join(out, "runs_reenc.csv"), C.csv_text_rows(run_cols(cfg), [[str(x) for x in r] for r in orr]))
        log("rerun rows %d · rerun host rows %d · hosts_reenc rows %d · runs_reenc rows %d · errors %d" % (
            len(r36), len(h36), len(oh), len(orr), len(errs)))
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E039 part O' end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E039 part O' end %s (elapsed %.0f s, bookkeeping)" % (datetime.now().isoformat(timespec="seconds"),
                                                                  time.time() - t0))


if __name__ == "__main__":
    main()
