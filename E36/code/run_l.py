# -*- coding: utf-8 -*-
"""E36 part L: long-history computation (01_B10_사전등록.md v1, 3-4, 4-5 rows 'part L', E36-5). No simulation.

Objects are built with the registry's own encoder and signer (freshgate canon.cbytes, crypto.sign_obj, registry.cert_hash,
Registry.handle for range bodies). Certificate bodies follow registry.py _sign_event 155-159 (k, L, d, seq, dlog, prev);
CRL bodies follow registry.py 164 (k, issued, expires, revoked sorted). Because Registry._sign_event filters the whole log
at every epoch (O(log size) per epoch), the per-epoch objects are built by the same three lines here, and a self-check
builds the first CHECK_K epochs through the real Registry._sign_event / Registry.handle and compares the bytes (L-chk-1..3).
Long arrays (full lists at every epoch, cold-join ranges) use the additive JCS array rule (P0-3); the rule is checked
against the full serialisation at every grid K for lists and at K <= 1000 for ranges (L-chk-4, L-chk-5).

Usage (E08-freeze venv): python -B run_l.py --config config.yaml --out out/L
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402
from fractions import Fraction  # noqa: E402
from multiprocessing import Pool  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common36 as C  # noqa: E402

CFG = None


def setup_path(cfg):
    p = os.path.normpath(os.path.join(HERE, cfg["L"]["freshgate_parent"]))
    if p not in sys.path:
        sys.path.insert(0, p)


def l_hash(seq):
    import hashlib
    return hashlib.sha256(("p7e036-L-%d" % seq).encode()).hexdigest()


def one_combo(args):
    cfg, lam_s, rev0 = args
    setup_path(cfg)
    random.seed(cfg["global_random_seed"])
    from freshgate import canon, crypto
    from freshgate.registry import GENESIS, Registry, cert_hash
    LC = cfg["L"]
    L, d = LC["L"], LC["d"]
    Kgrid = LC["K"]
    Kmax = max(Kgrid)
    mgrid = LC["m"]
    check_K = LC["check_K"]
    lam = Fraction(lam_s)
    sk = crypto.derive_key("registry-cert", LC["key_seed"])
    cell = {"L": L, "d": d, "r": 0}
    checks = {"L-chk-1 cert bytes = Registry._sign_event": [0, 0], "L-chk-2 CRL bytes = Registry._sign_event": [0, 0],
              "L-chk-3 range bytes = Registry.handle": [0, 0], "L-chk-4 additive list length = full list": [0, 0],
              "L-chk-5 additive range length = full range": [0, 0], "L-chk-6 additive deny in state = full state": [0, 0]}

    def chk(name, ok):
        checks[name][0] += 1
        checks[name][1] += int(bool(ok))

    # real registry objects for the self-check (first check_K epochs)
    regP = Registry("P_fix", cell, None, None, LC["key_seed"], None, None)
    regE = Registry("e", cell, None, None, LC["key_seed"], None, None)
    pre = C.pre_entries(rev0)
    regP.entries = list(pre)
    regE.ecrl_h = set(e["target"] for e in pre)
    all_hashes = [e["target"] for e in pre]            # every revoked hash so far (for full lists / state)
    seq = rev0
    prev = GENESIS
    ec_len = []          # |EC_j| (response body of /epoch/latest = cbytes(signed cert))
    ecb_len = []         # |body of EC_j| (verified bytes)
    keep = {}            # j -> signed cert for j <= max(check range, 1000) (range checks)
    hsum = 0             # sum of cbytes(hash) over all revoked hashes (list additive rule)
    rows, crow = [], []
    cur = None
    S = [0]              # prefix sums of ec_len: S[j+1] = sum_{i<=j} ec_len[i]
    cum_e = 0
    for h in all_hashes:
        hsum += len(canon.cbytes(h))
    for j in range(0, Kmax + 1):
        n_new = int((j + 1) * lam) - int(j * lam)          # floor((j+1) lam) - floor(j lam), exact (Fraction)
        new = []
        for _ in range(n_new):
            seq += 1
            e = {"seq": seq, "kind": C.PRE_KIND, "target": l_hash(seq), "t_judged": j * L}
            new.append(e)
            all_hashes.append(e["target"])
            hsum += len(canon.cbytes(e["target"]))
        dlog = (pre + new) if j == 0 else new
        body = {"k": j, "L": L, "d": d, "seq": seq, "dlog": dlog, "prev": prev}
        cur = crypto.sign_obj(sk, body)
        cb = canon.cbytes(cur)
        ec_len.append(len(cb))
        ecb_len.append(len(canon.cbytes(body)))
        S.append(S[-1] + len(cb))
        prev = cert_hash(cur)
        if j <= 1000:
            keep[j] = cur
        # list frame (additive): signed {k, issued, expires, revoked: []}
        fr = len(canon.cbytes(crypto.sign_obj(sk, {"k": j, "issued": j * L, "expires": j * L + L + d, "revoked": []})))
        n_all = len(all_hashes)
        list_j = fr + (hsum + n_all - 1 if n_all else 0)
        cum_e += list_j
        if j < check_K:
            regP.entries.extend(new)
            regP._sign_event(j)
            chk("L-chk-1 cert bytes = Registry._sign_event", canon.cbytes(regP.certs[j]) == cb)
            regE.ecrl_h.update(e["target"] for e in new)
            regE._sign_event(j)
            chk("L-chk-2 CRL bytes = Registry._sign_event", len(canon.cbytes(regE.ecrls[j])) == list_j)
            if j >= 1:
                a = max(0, j - 3)
                rb = regP.handle("/epoch/range", {"from": str(a), "to": str(j)})
                pred = 12 + (S[j + 1] - S[a]) + (j - a)
                chk("L-chk-3 range bytes = Registry.handle", len(rb) == pred)
        if j in Kgrid:
            K = j
            full_list = crypto.sign_obj(sk, {"k": K, "issued": K * L, "expires": K * L + L + d,
                                             "revoked": sorted(all_hashes)})
            list_K = len(canon.cbytes(full_list))
            list_body = len(canon.cbytes(full_list["body"]))
            chk("L-chk-4 additive list length = full list", list_K == list_j)
            del full_list
            # chain gate state (E34-12 checkpoint form): {k, last_hash, cert, deny, rev_servers, quarantine, approved}
            st0 = {"k": K, "last_hash": prev, "cert": cur, "deny": [], "rev_servers": [], "quarantine": [], "approved": []}
            base = len(json.dumps(st0, sort_keys=True, separators=(",", ":")).encode("utf-8"))
            nh = len(all_hashes)
            state_chain = base + (sum(len(json.dumps(h)) for h in all_hashes) + nh - 1 if nh else 0)
            if nh <= LC["state_full_check_max"]:
                st0["deny"] = sorted(all_hashes)
                full = len(json.dumps(st0, sort_keys=True, separators=(",", ":")).encode("utf-8"))
                chk("L-chk-6 additive deny in state = full state", full == state_chain)
            store_chain = S[K + 1]
            cold = ec_len[K] + 12 + S[K + 1] + K          # |EC_K| + |range(0..K)| (K+1 certs)
            if K <= 1000:
                rb = len(canon.cbytes({"certs": [keep[i] for i in range(0, K + 1)]}))
                chk("L-chk-5 additive range length = full range", rb == 12 + S[K + 1] + K)
            # exact m*: smallest m in 1..K+1 with |EC_K| + |range(K-m+1..K)| > |list_K|
            mstar = ""
            for m in range(1, K + 2):
                v = ec_len[K] + 12 + (S[K + 1] - S[K + 1 - m]) + (m - 1)
                if v > list_K:
                    mstar = m
                    break
            rows.append({"lambda": lam_s, "rev0": rev0, "K": K, "entries_total": nh, "ec_K": ec_len[K],
                         "ec_K_body": ecb_len[K], "list_K": list_K, "list_K_body": list_body,
                         "store_chain": store_chain, "store_e": list_K, "cum_chain": store_chain, "cum_e": cum_e,
                         "cum_ratio_chain_over_e": "%.6f" % (store_chain / cum_e),
                         "state_chain": state_chain, "state_e": list_K,
                         "catchup_e": list_K, "ver_e": 1, "cold_chain": cold, "cold_ver_chain": K + 1,
                         "cold_chain_gt_e": int(cold > list_K), "m_star": mstar})
            for m in mgrid + ["cold"]:
                mm = K + 1 if m == "cold" else m
                if m != "cold" and m > K:
                    continue
                v = ec_len[K] + 12 + (S[K + 1] - S[K + 1 - mm]) + (mm - 1)
                crow.append({"lambda": lam_s, "rev0": rev0, "K": K, "m": m, "m_epochs": mm, "catchup_chain": v,
                             "ver_chain": mm, "catchup_e": list_K, "ver_e": 1, "chain_gt_e": int(v > list_K),
                             "ratio_chain_over_e": "%.6f" % (v / list_K)})
    return lam_s, rev0, rows, crow, checks


ROW_COLS = ["lambda", "rev0", "K", "entries_total", "ec_K", "ec_K_body", "list_K", "list_K_body", "store_chain",
            "store_e", "cum_chain", "cum_e", "cum_ratio_chain_over_e", "state_chain", "state_e", "catchup_e", "ver_e",
            "cold_chain", "cold_ver_chain", "cold_chain_gt_e", "m_star"]
CROW_COLS = ["lambda", "rev0", "K", "m", "m_epochs", "catchup_chain", "ver_chain", "catchup_e", "ver_e", "chain_gt_e",
             "ratio_chain_over_e"]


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
    log("P7-E036 part L start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    t0 = time.time()
    try:
        log("python %s · run_l.py sha256 %s · config sha256 %s" % (sys.version.split()[0], C.sha_file(__file__),
                                                                   C.sha_file(os.path.join(HERE, args.config))))
        setup_path(cfg)
        fg = os.path.normpath(os.path.join(HERE, cfg["L"]["freshgate_parent"], "freshgate"))
        for f, want in sorted(cfg["freshgate_sha256"].items()):
            got = C.sha_file(os.path.join(fg, f))
            log("freshgate %s sha256 %s %s" % (f, got, "ok" if got == want else "MISMATCH (config %s)" % want))
            if got != want:
                raise RuntimeError("freshgate file sha256 mismatch: %s" % f)
        jobs = [(cfg, lam, rev0) for lam in cfg["L"]["lambda"] for rev0 in C.REV0_VALUES]
        res = {}
        with Pool(args.workers or cfg["workers"]) as pool:
            for lam_s, rev0, rows, crow, checks in pool.imap_unordered(one_combo, jobs):
                res[(lam_s, rev0)] = (rows, crow, checks)
                log("done lambda %s rev0 %d: rows %d catch-up rows %d  (%.0f s)" % (lam_s, rev0, len(rows), len(crow),
                                                                                   time.time() - t0))
        rows, crow, allc = [], [], {}
        for lam in cfg["L"]["lambda"]:
            for rev0 in C.REV0_VALUES:
                r, c, ch = res[(lam, rev0)]
                rows += r; crow += c
                for k, (n, p) in ch.items():
                    a = allc.setdefault(k, [0, 0]); a[0] += n; a[1] += p
        # K*: smallest grid K with cold join chain > one list of (e), per (lambda, rev0)
        kst = []
        for lam in cfg["L"]["lambda"]:
            for rev0 in C.REV0_VALUES:
                rs = [r for r in rows if r["lambda"] == lam and r["rev0"] == rev0]
                ks = [r["K"] for r in rs if r["cold_chain_gt_e"] == 1]
                kst.append({"lambda": lam, "rev0": rev0, "K_star": min(ks) if ks else "없음",
                            "grid": ";".join(str(r["K"]) for r in rs)})
        C.write_text(os.path.join(out, "L_table.csv"), C.csv_text(ROW_COLS, rows))
        C.write_text(os.path.join(out, "L_catchup.csv"), C.csv_text(CROW_COLS, crow))
        C.write_text(os.path.join(out, "L_kstar.csv"), C.csv_text(["lambda", "rev0", "K_star", "grid"], kst))
        ck = [{"check": k, "n": v[0], "pass": v[1], "ok": int(v[0] == v[1] and v[0] > 0)} for k, v in sorted(allc.items())]
        C.write_text(os.path.join(out, "L_checks.csv"), C.csv_text(["check", "n", "pass", "ok"], ck))
        for c in ck:
            log("check %-50s n %6d pass %6d ok %d" % (c["check"], c["n"], c["pass"], c["ok"]))
        log("rows %d catch-up rows %d K* rows %d" % (len(rows), len(crow), len(kst)))
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E036 part L end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E036 part L end %s (elapsed %.0f s, bookkeeping)" % (datetime.now().isoformat(timespec="seconds"),
                                                                 time.time() - t0))


if __name__ == "__main__":
    main()
