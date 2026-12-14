# -*- coding: utf-8 -*-
"""E39 part L': long-history computation (01_B12_사전등록.md v1, 3-1, 4, 6 R-39-L / I-39-3 / I-39-4). No simulation.

Same grid and item schedule as E36 part L (K x lambda x |Rev_0| x m; item seq hash sha256("p7e036-L-%d"), t_judged jL,
pre-loaded items in EC_0 / list_0 / B_0 / D_0). Chained certificates and (e) lists are recomputed with the same three
registry lines as E36 run_l.py and compared with E36 L/L_table.csv and L/L_catchup.csv (R-39-L, tolerance 0).
(f) 12 configurations and (g) are built with code/e039enc.py: frames signed with crypto.sign_obj and the E36 part L key
(crypto.derive_key("registry-cert", 1)), long arrays by the additive JCS rule; part V checks real objects byte for byte.

Usage (E08-freeze venv, PYTHONUTF8=1): python -B run_l39.py --config config.yaml --out out/L
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from fractions import Fraction  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
import common39 as C  # noqa: E402
import e039enc as X  # noqa: E402


def l_hash(seq):
    import hashlib
    return hashlib.sha256(("p7e036-L-%d" % seq).encode()).hexdigest()


def job(args):
    cfg, lam_s, rev0 = args
    C.setup_freshgate(cfg)
    from freshgate import canon, crypto
    from freshgate.registry import GENESIS, cert_hash
    LC = cfg["L"]
    L, d = LC["L"], LC["d"]
    Kgrid = LC["K"]
    Kmax = max(Kgrid)
    mgrid = LC["m"]
    lam = Fraction(lam_s)
    sk = crypto.derive_key("registry-cert", LC["key_seed"])
    enc = X.Enc(canon.cbytes, L, d, sign=lambda b: crypto.sign_obj(sk, b))
    fcs = [X.FConf(n, M, w) for n, M, w in cfg["f_configs"]]
    pre = C.pre_entries(rev0)
    hashes = [e["target"] for e in pre]
    HS = [0]                                   # HS[n] = sum of cbytes lengths of the first n items (insertion order)
    for h in hashes:
        HS.append(HS[-1] + len(canon.cbytes(h)))
    seq = rev0
    prev = GENESIS
    ec_len, ecb_len, S = [], [], [0]
    N = []                                     # N[j] = items after epoch j
    list_len, list_blen = [], []
    nnew = []
    for j in range(0, Kmax + 1):
        n_new = int((j + 1) * lam) - int(j * lam)
        nnew.append(n_new)
        new = []
        for _ in range(n_new):
            seq += 1
            e = {"seq": seq, "kind": C.PRE_KIND, "target": l_hash(seq), "t_judged": j * L}
            new.append(e)
            hashes.append(e["target"])
            HS.append(HS[-1] + len(canon.cbytes(e["target"])))
        dlog = (pre + new) if j == 0 else new
        body = {"k": j, "L": L, "d": d, "seq": seq, "dlog": dlog, "prev": prev}
        cur = crypto.sign_obj(sk, body)
        cb = canon.cbytes(cur)
        ec_len.append(len(cb))
        ecb_len.append(len(canon.cbytes(body)))
        S.append(S[-1] + len(cb))
        prev = cert_hash(cur)
        n = len(hashes)
        N.append(n)
        s_, b_ = enc.list_len(j, n, HS[n])
        list_len.append(s_)
        list_blen.append(b_)
    # ---- (f): per-config delta lengths, prefix sums of deltas and bases
    chk = {"I-39-3 b(k) <= max(0, k-w), b(k) < k, b(k) a base epoch": [0, 0],
           "I-39-4 stateful host (have = k-1) gets the delta only, no base after epoch 0": [0, 0]}
    fd = {}
    for cf in fcs:
        dl = [0] * (Kmax + 1)
        DS = [0] * (Kmax + 1)
        BS = [0] * (Kmax + 1)
        BS[0] = list_len[0]
        for k in range(1, Kmax + 1):
            b = cf.b(k)
            chk["I-39-3 b(k) <= max(0, k-w), b(k) < k, b(k) a base epoch"][0] += 1
            chk["I-39-3 b(k) <= max(0, k-w), b(k) < k, b(k) a base epoch"][1] += int(
                b <= max(0, k - cf.w) and b < k and cf.is_base(b))
            chk["I-39-4 stateful host (have = k-1) gets the delta only, no base after epoch 0"][0] += 1
            chk["I-39-4 stateful host (have = k-1) gets the delta only, no base after epoch 0"][1] += int(
                cf.resp(k, k - 1) == (("D", k),))
            n = N[k] - N[b]
            dl[k] = enc.delta_len(k, b, n, HS[N[k]] - HS[N[b]])[0]
            DS[k] = DS[k - 1] + dl[k]
            BS[k] = BS[k - 1] + (list_len[k] if cf.is_base(k) else 0)
        fd[cf.name] = (cf, dl, DS, BS)
    # ---- (g): versions, timestamp lengths
    changed = [True] + [nnew[j] > 0 for j in range(1, Kmax + 1)]
    v_of, e_of = X.versions(changed)
    ts_len = [enc.ts_len(k, v_of[k])[0] for k in range(Kmax + 1)]
    TSS = [0]
    for x in ts_len:
        TSS.append(TSS[-1] + x)

    def obj_len(o):
        if o[0] == "D":
            return fd_cur[1][o[1]]
        return list_len[o[1]]

    rows, crow, reg = [], [], []
    for K in Kgrid:
        E = (K + 1) * L
        vK = v_of[K]
        sl = {v: enc.snap_len(v, e_of[v] * L, E)[0] for v in range(1, vK + 1)}
        dll = {v: enc.dl_len(v, e_of[v] * L, E, N[e_of[v]], HS[N[e_of[v]]])[0] for v in range(1, vK + 1)}
        g_att = lambda k: X.arr_len([ts_len[k], sl[v_of[k]], dll[v_of[k]]])  # noqa: E731
        nh = N[K]
        # chain / (e) values in E36 form (R-39-L); chain state_bytes is taken from E36 L_table.csv (not recomputed)
        cold = ec_len[K] + 12 + S[K + 1] + K
        mstar_e = ""
        for m in range(1, K + 2):
            if ec_len[K] + 12 + (S[K + 1] - S[K + 1 - m]) + (m - 1) > list_len[K]:
                mstar_e = m
                break
        cum_e = sum(list_len[:K + 1])
        reg.append({"lambda": lam_s, "rev0": rev0, "K": K, "entries_total": nh, "ec_K": ec_len[K],
                    "ec_K_body": ecb_len[K], "list_K": list_len[K], "list_K_body": list_blen[K],
                    "store_chain": S[K + 1], "cum_chain": S[K + 1], "cum_e": cum_e, "cold_chain": cold,
                    "m_star": mstar_e})

        def cc(m):
            return ec_len[K] + 12 + (S[K + 1] - S[K + 1 - m]) + (m - 1)
        base = {"lambda": lam_s, "rev0": rev0, "K": K, "entries_total": nh}
        rows.append(dict(base, method="chain", steady_K=ec_len[K], cum=S[K + 1], cum0=S[K + 1] - ec_len[0],
                         sign=S[K + 1], store=S[K + 1], join=cold, join_req=2, join_ver=K + 1, state="E036",
                         cum_req=K + 1, cum_ver=K + 1, m_star=""))
        rows.append(dict(base, method="e", steady_K=list_len[K], cum=cum_e, cum0=cum_e - list_len[0], sign=cum_e,
                         store=list_len[K], join=list_len[K], join_req=1, join_ver=1, state=list_len[K],
                         cum_req=K + 1, cum_ver=K + 1, m_star=mstar_e))
        for cf in fcs:
            fd_cur = fd[cf.name]
            _cf, dl, DS, BS = fd_cur
            cum = list_len[0] + DS[K]
            sign = DS[K] + BS[K]
            lb = max(j for j in range(K + 1) if cf.is_base(j)) if cf.M is not None else 0
            need = {("B", lb)}
            if K >= 1:
                need.add(("D", K))
                if not cf.is_base(K):
                    need.add(("B", cf.b(K)))
            store = sum(obj_len(o) for o in need)

            def fc(m):
                r = cf.resp(K, K - m)
                ls = [obj_len(o) for o in r]
                return (ls[0] if len(ls) == 1 else X.arr_len(ls)), len(r)
            jb, jv = fc(K + 1)
            ms = ""
            for m in range(1, K + 2):
                if cc(m) > fc(m)[0]:
                    ms = m
                    break
            rows.append(dict(base, method="f_" + cf.name, steady_K=dl[K], cum=cum, cum0=DS[K], sign=sign, store=store,
                             join=jb, join_req=1, join_ver=jv, state=list_blen[K], cum_req=K + 1, cum_ver=K + 1,
                             m_star=ms))
            for m in mgrid + ["cold"]:
                mm = K + 1 if m == "cold" else m
                if m != "cold" and m > K:
                    continue
                b_, v_ = fc(mm)
                crow.append({"lambda": lam_s, "rev0": rev0, "K": K, "m": m, "m_epochs": mm, "method": "f_" + cf.name,
                             "bytes": b_, "req": 1, "ver": v_, "req_multi": cf.req_f2(K, K - mm)})
        # (g)
        sumSD = sum(sl[v] + dll[v] for v in range(1, vK + 1))
        cum_g = TSS[K + 1] + sum(X.arr_len([0, sl[v], dll[v]]) for v in range(1, vK + 1))
        # arr_len([ts, S, D]) = ts + S + D + 4; written as arr_len([0, S, D]) + ts summed in TSS
        g0 = g_att(0)
        store_g = ts_len[K] + sl[vK] + dll[vK]

        def gc(m):
            have = K - m
            hv = v_of[have] if have >= 0 else 0
            if vK > hv:
                return g_att(K), 3, 3
            return ts_len[K], 1, 1
        jb, jv, jr = gc(K + 1)
        ms = ""
        for m in range(1, K + 2):
            if cc(m) > gc(m)[0]:
                ms = m
                break
        rows.append(dict(base, method="g", steady_K=(g_att(K) if (K == 0 or v_of[K] > v_of[K - 1]) else ts_len[K]),
                         cum=cum_g, cum0=cum_g - g0, sign=TSS[K + 1] + sumSD, store=store_g, join=jb, join_req=1,
                         join_ver=jv, state=store_g, cum_req=K + 1, cum_ver=(K + 1) + 2 * vK, m_star=ms))
        for m in mgrid + ["cold"]:
            mm = K + 1 if m == "cold" else m
            if m != "cold" and m > K:
                continue
            b_, v_, r3 = gc(mm)
            crow.append({"lambda": lam_s, "rev0": rev0, "K": K, "m": m, "m_epochs": mm, "method": "g",
                         "bytes": b_, "req": 1, "ver": v_, "req_multi": r3})
        for m in mgrid + ["cold"]:
            mm = K + 1 if m == "cold" else m
            if m != "cold" and m > K:
                continue
            crow.append({"lambda": lam_s, "rev0": rev0, "K": K, "m": m, "m_epochs": mm, "method": "chain",
                         "bytes": cc(mm), "req": 2, "ver": mm, "req_multi": ""})
            crow.append({"lambda": lam_s, "rev0": rev0, "K": K, "m": m, "m_epochs": mm, "method": "e",
                         "bytes": list_len[K], "req": 1, "ver": 1, "req_multi": ""})
    return lam_s, rev0, rows, crow, reg, chk


ROW_COLS = ["lambda", "rev0", "K", "method", "entries_total", "steady_K", "cum", "cum0", "sign", "store", "join",
            "join_req", "join_ver", "state", "cum_req", "cum_ver", "m_star"]
CROW_COLS = ["lambda", "rev0", "K", "m", "m_epochs", "method", "bytes", "req", "ver", "req_multi"]
REG_COLS = ["lambda", "rev0", "K", "entries_total", "ec_K", "ec_K_body", "list_K", "list_K_body", "store_chain",
            "cum_chain", "cum_e", "cold_chain", "m_star"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=None)
    args = ap.parse_args()
    cfg = C.load_config(os.path.join(HERE, args.config))
    out = os.path.join(HERE, args.out)
    os.makedirs(out, exist_ok=True)
    log = C.Logger(os.path.join(out, "log.txt"), "w")
    log("P7-E039 part L' start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    t0 = time.time()
    try:
        log("python %s · run_l39.py sha256 %s · e039enc.py sha256 %s · common39.py sha256 %s · config sha256 %s" % (
            sys.version.split()[0], C.sha_file(__file__), C.sha_file(os.path.join(HERE, "code", "e039enc.py")),
            C.sha_file(os.path.join(HERE, "code", "common39.py")), C.sha_file(os.path.join(HERE, args.config))))
        C.check_freshgate(cfg, log)
        jobs = [(cfg, lam, r0) for lam in cfg["L"]["lambda"] for r0 in cfg["rev0"]]
        res = {}
        with Pool(args.workers or cfg["workers"]) as pool:
            for lam_s, r0, rows, crow, reg, chk in pool.imap_unordered(job, jobs):
                res[(lam_s, r0)] = (rows, crow, reg, chk)
                log("done lambda %s rev0 %d (%.0f s)" % (lam_s, r0, time.time() - t0))
        rows, crow, reg, allc = [], [], [], {}
        for lam in cfg["L"]["lambda"]:
            for r0 in cfg["rev0"]:
                a, b, c, ch = res[(lam, r0)]
                rows += a; crow += b; reg += c
                for k, (n, p) in ch.items():
                    x = allc.setdefault(k, [0, 0]); x[0] += n; x[1] += p
        # R-39-L: chain / (e) against E36 L_table.csv / L_catchup.csv
        e36 = {(r["lambda"], r["rev0"], r["K"]): r for r in C.read_csv(C.P(cfg["e036_out_dir"], "L/L_table.csv"))}
        n = p = 0
        bad = []
        for r in reg:
            ref = e36.get((r["lambda"], str(r["rev0"]), str(r["K"])))
            for c in REG_COLS[3:]:
                n += 1
                ok = ref is not None and str(ref[c]) == str(r[c])
                p += int(ok)
                if not ok and len(bad) < 5:
                    bad.append("%s/%s/%s %s" % (r["lambda"], r["rev0"], r["K"], c))
        ch_rows = [{"check": "R-39-L chain/(e) values = E036 L_table.csv same key (%d columns)" % (len(REG_COLS) - 3),
                    "n": n, "pass": p, "ok": int(n == p and n > 0), "note": "; ".join(bad)}]
        e36c = {(r["lambda"], r["rev0"], r["K"], r["m"]): r for r in C.read_csv(C.P(cfg["e036_out_dir"], "L/L_catchup.csv"))}
        n = p = 0
        for r in crow:
            if r["method"] not in ("chain", "e"):
                continue
            ref = e36c.get((r["lambda"], str(r["rev0"]), str(r["K"]), str(r["m"])))
            n += 1
            col = "catchup_chain" if r["method"] == "chain" else "catchup_e"
            vcol = "ver_chain" if r["method"] == "chain" else "ver_e"
            p += int(ref is not None and str(ref[col]) == str(r["bytes"]) and str(ref[vcol]) == str(r["ver"]))
        ch_rows.append({"check": "R-39-L chain/(e) catch-up bytes and verifications = E036 L_catchup.csv same key",
                        "n": n, "pass": p, "ok": int(n == p and n > 0 and n == 2 * len(e36c)), "note": "E036 rows %d" % len(e36c)})
        # chain state from E36 (not recomputed)
        for r in rows:
            if r["method"] == "chain":
                r["state"] = e36[(r["lambda"], str(r["rev0"]), str(r["K"]))]["state_chain"]
        for k, (n, p) in sorted(allc.items()):
            ch_rows.append({"check": k, "n": n, "pass": p, "ok": int(n == p and n > 0), "note": ""})
        C.write_text(os.path.join(out, "L39_table.csv"), C.csv_text(ROW_COLS, rows))
        C.write_text(os.path.join(out, "L39_catchup.csv"), C.csv_text(CROW_COLS, crow))
        C.write_text(os.path.join(out, "R39_L.csv"), C.csv_text(REG_COLS, reg))
        C.write_text(os.path.join(out, "L39_checks.csv"), C.csv_text(["check", "n", "pass", "ok", "note"], ch_rows))
        for c in ch_rows:
            log("check %-90s n %8d pass %8d ok %d %s" % (c["check"], c["n"], c["pass"], c["ok"], c["note"]))
        log("rows %d catch-up rows %d" % (len(rows), len(crow)))
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E039 part L' end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E039 part L' end %s (elapsed %.0f s, bookkeeping)" % (datetime.now().isoformat(timespec="seconds"),
                                                                  time.time() - t0))


if __name__ == "__main__":
    main()
