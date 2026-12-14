# -*- coding: utf-8 -*-
"""E39 part V: real objects against the additive lengths (01_B12_사전등록.md v1, 3-4, 6 V-1' / V-2' / V-3').

  V-L  (V-1'): K in {20, 10^2, 10^3} x every lambda x |Rev_0| in {0, 10^3}, and one line K = 10^4, |Rev_0| = 10^4,
       lambda = 1. Every (e) list, (f) base / delta of the 12 configurations and (g) timestamp / snapshot / list is built
       with real hashes and signed with crypto.sign_obj (E36 part L key); per-object lengths and the part L' totals
       (cum, sign, store, join, catch-up at every grid m) are compared with out/L/L39_table.csv and L39_catchup.csv.
  V-S  (V-2'): cells G15 · D06m2 · D16m2 x sequential delays x seeds 1-5 x |Rev_0| in {10^3, 10^5} x {(f1) M = 1, M = 16,
       w = 16, (g1)}: the simulator (e) run is repeated with the E39-2 wrapper, every response is built as real JSON
       (identical responses serialised once and reused), the bytes are compared with out/S/results.csv, and each host
       state is rebuilt by parsing and verifying the real objects; the rebuilt set is compared with the real (e) list.
  V-O  (V-3'): D16m2 x {O4, C4} x seeds 1-3 x |Rev_0| in {10^4, 10^5} x {(f1) M = 16, (g1)}: the implementation (e) run
       with the pre-loaded registry (E36-2, real pre-loaded hashes); rec_bytes, join_bytes, state_bytes from real objects
       against out/O/hosts_reenc.csv.

Usage (E08-freeze venv, PYTHONUTF8=1): python -B run_v39.py --config config.yaml --mode vl|vs|vo|cmp --out out/V
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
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

G = {}


def sha(b):
    return hashlib.sha256(b).hexdigest()


class SetHist:
    """Cumulative item sets given as frozensets per epoch (parts V-S, V-O)."""

    def __init__(self, sets):
        self.s = sets
        self.K = max(sets)

    def all(self, k):
        return sorted(self.s[k])

    def diff(self, k, b):
        return sorted(self.s[k] - self.s[b])

    def n(self, k):
        return len(self.s[k])

    def changed(self, j):
        return self.s[j] != self.s[j - 1]

    def fs(self, k):
        return self.s[k]


class PrefixHist:
    """Cumulative item sets as prefixes of one insertion-ordered list (part V-L: items are only added)."""

    def __init__(self, items, N):
        self.items, self.N = items, N
        self.K = len(N) - 1

    def all(self, k):
        return sorted(self.items[:self.N[k]])

    def diff(self, k, b):
        return sorted(self.items[self.N[b]:self.N[k]])

    def n(self, k):
        return self.N[k]

    def changed(self, j):
        return self.N[j] != self.N[j - 1]


class Real:
    """Real signed objects of one history (hash strings, pre-loaded items included). Objects with item arrays are
    cached as lengths only when keep_big is False (part V-L) and rebuilt when a response needs them."""

    def __init__(self, cb, crypto, sk, L, d, hist, E_long, fcs, keep_big=True):
        self.cb, self.crypto, self.sk = cb, crypto, sk
        self.enc = X.Enc(cb, L, d)
        self.L = L
        self.h = hist
        self.E = E_long
        self.keep_big = keep_big
        self.fcs = {cf.name: cf for cf in fcs}
        changed = [True] + [hist.changed(j) for j in range(1, hist.K + 1)]
        self.v_of, self.e_of = X.versions(changed)
        self._o = {}
        self._vh = {}

    def body(self, key):
        enc, h = self.enc, self.h
        if key[0] == "L":
            return enc.list_body(key[1], h.all(key[1]))
        if key[0] == "D":
            return enc.delta_body(key[1], key[2], h.diff(key[1], key[2]))
        if key[0] == "V":
            e = self.e_of[key[1]]
            return enc.dl_body(key[1], e * self.L, self.E, h.all(e))
        if key[0] == "S":
            v = key[1]
            e = self.e_of[v]
            if v not in self._vh:
                self.signed(("V", v))
            return enc.snap_body(v, e * self.L, self.E, self._vh[v])
        if key[0] == "T":
            k = key[1]
            v = self.v_of[k]
            return enc.ts_body(k, v, sha(self.cb(self.signed(("S", v))[0]["body"])))
        raise KeyError(key)

    def signed(self, key):
        o = self._o.get(key)
        if o is not None:
            if o[0] is None:
                return (self.crypto.sign_obj(self.sk, self.body(key)), o[1], o[2])
            return o
        body = self.body(key)
        bb = self.cb(body)
        if key[0] == "V":
            self._vh[key[1]] = sha(bb)
        s = self.crypto.sign_obj(self.sk, body)
        o = (s, len(self.cb(s)), len(bb))
        self._o[key] = o if (self.keep_big or key[0] in ("S", "T")) else (None, o[1], o[2])
        return o

    def f_objs(self, cf, K, have):
        return [("L", o[1]) if o[0] == "B" else ("D", o[1], cf.b(o[1])) for o in cf.resp(K, have)]

    def g_objs(self, K, have):
        hv = self.v_of[have] if have >= 0 else 0
        v = self.v_of[K]
        return [("T", K), ("S", v), ("V", v)] if v > hv else [("T", K)]

    def resp_bytes(self, keys):
        """Real response body: the object, or the JCS array of the objects (serialised for real)."""
        objs = [self.signed(k)[0] for k in keys]
        b = self.cb(objs[0] if len(objs) == 1 else objs)
        return b


# ------------------------------------------------------------------ V-L
def l_hash(seq):
    return sha(("p7e036-L-%d" % seq).encode())


def vl_job(args):
    cfg, lam_s, rev0, Ks, only = args
    C.setup_freshgate(cfg)
    from freshgate import canon, crypto
    LC = cfg["L"]
    L, d = LC["L"], LC["d"]
    sk = crypto.derive_key("registry-cert", LC["key_seed"])
    fcs = [X.FConf(n, M, w) for n, M, w in cfg["f_configs"]]
    lam = Fraction(lam_s)
    hs = [C.pre_hash(i) for i in range(1, rev0 + 1)]
    seq = rev0
    Kmax = max(Ks)
    N = []
    cur = list(hs)
    for j in range(Kmax + 1):
        n_new = int((j + 1) * lam) - int(j * lam)
        for _ in range(n_new):
            seq += 1
            cur.append(l_hash(seq))
        N.append(len(cur))
    out = []
    for K in Ks:
        R = Real(canon.cbytes, crypto, sk, L, d, PrefixHist(cur, N[:K + 1]), (K + 1) * L, fcs, keep_big=False)
        vals = {}
        names = [cf.name for cf in fcs] + ["g"] if only is None else only
        for name in names:
            if name == "g":
                cum = sum(len(R.resp_bytes(R.g_objs(k, k - 1))) for k in range(K + 1))
                vK = R.v_of[K]
                sign = sum(R.signed(("T", k))[1] for k in range(K + 1)) + \
                    sum(R.signed(("S", v))[1] + R.signed(("V", v))[1] for v in range(1, vK + 1))
                store = R.signed(("T", K))[1] + R.signed(("S", vK))[1] + R.signed(("V", vK))[1]
                cat = {}
                for m in LC["m"] + ["cold"]:
                    mm = K + 1 if m == "cold" else m
                    if m != "cold" and m > K:
                        continue
                    cat[str(m)] = len(R.resp_bytes(R.g_objs(K, K - mm)))
                vals["g"] = {"cum": cum, "sign": sign, "store": store, "join": cat["cold"], "state": store, "cat": cat}
                continue
            cf = R.fcs[name]
            cum = len(R.resp_bytes([("L", 0)])) + sum(len(R.resp_bytes(R.f_objs(cf, k, k - 1))) for k in range(1, K + 1))
            sign = sum(R.signed(("D", k, cf.b(k)))[1] for k in range(1, K + 1)) + \
                sum(R.signed(("L", j))[1] for j in range(K + 1) if cf.is_base(j))
            lb = max(j for j in range(K + 1) if cf.is_base(j)) if cf.M is not None else 0
            need = {("L", lb)}
            if K >= 1:
                need.add(("D", K, cf.b(K)))
                if not cf.is_base(K):
                    need.add(("L", cf.b(K)))
            store = sum(R.signed(k)[1] for k in need)
            cat = {}
            for m in LC["m"] + ["cold"]:
                mm = K + 1 if m == "cold" else m
                if m != "cold" and m > K:
                    continue
                cat[str(m)] = len(R.resp_bytes(R.f_objs(cf, K, K - mm)))
            vals["f_" + name] = {"cum": cum, "sign": sign, "store": store, "join": cat["cold"],
                                 "state": R.signed(("L", K))[2], "cat": cat}
        # per-object additive check (V-1' objects): every built object against e039enc lengths
        enc = X.Enc(canon.cbytes, L, d, sign=lambda b: crypto.sign_obj(sk, b))
        ih = len(canon.cbytes(X.HASH_PH))
        n_ok = n_all = 0
        for key, (s, ls, lb_) in R._o.items():
            if key[0] == "L":
                n = N[key[1]]; a = enc.list_len(key[1], n, n * ih)
            elif key[0] == "D":
                n = N[key[1]] - N[key[2]]; a = enc.delta_len(key[1], key[2], n, n * ih)
            elif key[0] == "V":
                e = R.e_of[key[1]]; n = N[e]; a = enc.dl_len(key[1], e * L, (K + 1) * L, n, n * ih)
            elif key[0] == "S":
                e = R.e_of[key[1]]; a = enc.snap_len(key[1], e * L, (K + 1) * L)
            else:
                a = enc.ts_len(key[1], R.v_of[key[1]])
            n_all += 1
            n_ok += int(a == (ls, lb_))
        out.append((lam_s, rev0, K, vals, n_all, n_ok))
    return out


def run_vl(cfg, out, log, pool):
    V = cfg["V"]
    jobs = [(cfg, lam, r0, V["L_K"], None) for lam in cfg["L"]["lambda"] for r0 in V["L_rev0"]]
    big = V["L_big"]
    names = [n for n, _M, _w in cfg["f_configs"]] + ["g"]
    jobs += [(cfg, big["lambda"], big["rev0"], [big["K"]], [nm]) for nm in names]
    tab = {(r["lambda"], r["rev0"], r["K"], r["method"]): r for r in C.read_csv(os.path.join(HERE, "out", "L", "L39_table.csv"))}
    cat = {(r["lambda"], r["rev0"], r["K"], r["m"], r["method"]): r
           for r in C.read_csv(os.path.join(HERE, "out", "L", "L39_catchup.csv"))}
    rows = []
    n_obj = p_obj = 0
    t0 = time.time()
    for res in pool.imap_unordered(vl_job, jobs):
        for lam_s, r0, K, vals, na, no in res:
            n_obj += na; p_obj += no
            for m, v in vals.items():
                ref = tab[(lam_s, str(r0), str(K), m)]
                for col in ("cum", "sign", "store", "join", "state"):
                    rows.append({"lambda": lam_s, "rev0": r0, "K": K, "method": m, "metric": col, "real": v[col],
                                 "computed": ref[col], "equal": int(str(v[col]) == ref[col])})
                for mm, b in v["cat"].items():
                    ref2 = cat[(lam_s, str(r0), str(K), mm, m)]
                    rows.append({"lambda": lam_s, "rev0": r0, "K": K, "method": m, "metric": "catchup_m" + mm,
                                 "real": b, "computed": ref2["bytes"], "equal": int(str(b) == ref2["bytes"])})
        log("V-L job done (%.0f s)" % (time.time() - t0))
    cols = ["lambda", "rev0", "K", "method", "metric", "real", "computed", "equal"]
    C.write_text(os.path.join(out, "vl_results.csv"), C.csv_text(cols, rows))
    chk = [{"check": "V-1' L' totals (cum, sign, store, join, state, catch-up) real = additive", "n": len(rows),
            "pass": sum(r["equal"] for r in rows)},
           {"check": "V-1' every real object length = e039enc additive length (signed and body)", "n": n_obj,
            "pass": p_obj}]
    return chk


# ------------------------------------------------------------------ V-S
def vs_init(cfg):
    if "rs" in G:
        return
    import run_s39 as S39
    S39.init_worker(cfg)
    G["rs"] = S39.G["rs"]
    G["S39"] = S39
    C.setup_freshgate(cfg)


def vs_job(args):
    cfg, cell, seed, rev0 = args
    vs_init(cfg)
    from freshgate import canon, crypto
    rs = G["rs"]
    rr, s = rs.run_one(cell, "e", seed, cfg["V"]["S_delay"], 0)
    sk = crypto.derive_key("registry-cert", 1)
    pk = sk.public_key()
    pre = [C.pre_hash(i) for i in range(1, rev0 + 1)]

    def dh(v):
        return sha(("p7e039-def-%d" % v).encode())
    sets = {k: frozenset(pre) | frozenset(dh(v) for v in st) for k, st in s.ecrls.items()}
    fcs = [X.FConf(n, M, w) for n, M, w in cfg["f_configs"]]
    R = Real(canon.cbytes, crypto, sk, s.L, s.d, SetHist(sets), s.T + s.L, fcs)
    warm = s.warm
    res = {}
    viol = {}
    rlen = {}
    for name in cfg["V"]["S_methods"]:
        cf = R.fcs.get(name)
        objs = (lambda K, have: R.f_objs(cf, K, have)) if cf is not None else (lambda K, have: R.g_objs(K, have))
        by = vb = 0
        for idx, r in enumerate(s.t39_req):
            h, c, ts, K, have, ai = r
            keys = tuple(objs(K, have))
            if keys not in rlen:
                rlen[keys] = len(R.resp_bytes(list(keys)))
            if ts >= warm:
                by += rlen[keys]
            if s.t39_arr[ai][1] >= warm:
                vb += sum(R.signed(k)[2] for k in keys)
        # V-2': host state rebuilt from parsed, verified real objects vs the real (e) list at the same response
        st = {}
        parsed = {}
        bad = 0
        for idx, t, pre_, post in s.t39_arr:
            h, c, ts, K, have, _ai = s.t39_req[idx]
            keys = tuple(objs(K, have))
            if keys not in parsed:
                body = json.loads(R.resp_bytes(list(keys)))
                lst = body if isinstance(body, list) else [body]
                for o in lst:
                    crypto.verify_obj(pk, o)
                parsed[keys] = [o["body"] for o in lst]
            bodies = parsed[keys]
            hs = st.setdefault(h, {"k": -1, "rev": frozenset(), "S": None, "D": None})
            if cf is not None:
                if K > hs["k"]:
                    if "base" not in bodies[0]:                       # base (= (e) list) first
                        rev = frozenset(bodies[0]["revoked"])
                        if len(bodies) == 2:
                            rev = rev | frozenset(bodies[1]["revoked"])
                        hs["rev"], hs["k"] = rev, K
                    elif hs["k"] >= bodies[0]["base"]:
                        hs["rev"] = hs["rev"] | frozenset(bodies[0]["revoked"])
                        hs["k"] = K
            else:
                tsb = bodies[0]
                if len(bodies) == 3:
                    sb, db = bodies[1], bodies[2]
                    ok_chain = tsb["snapshot"]["hash"] == sha(canon.cbytes(sb)) and \
                        sb["denylist"]["hash"] == sha(canon.cbytes(db))
                    bad += int(not ok_chain)
                    if hs["D"] is None or db["version"] > hs["D"]["version"]:
                        hs["S"], hs["D"] = sb, db
                if K > hs["k"] and hs["S"] is not None and hs["S"]["version"] == tsb["snapshot"]["version"]:
                    hs["rev"], hs["k"] = frozenset(hs["D"]["revoked"]), K
            real_e = frozenset(R.signed(("L", post))[0]["body"]["revoked"]) if post >= 0 else frozenset()
            bad += int(hs["k"] != post or hs["rev"] != real_e)
        res[name] = (by, vb)
        viol[name] = bad
    return cell, seed, rev0, res, viol


def run_vs(cfg, out, log, pool):
    V = cfg["V"]
    jobs = [(cfg, c, sd, r0) for c in V["S_cells"] for sd in V["S_seeds"] for r0 in V["S_rev0"]]
    sref = {(r["delay"], r["cell"], r["seed"], r["rev0"]): r for r in C.read_csv(os.path.join(HERE, "out", "S", "results.csv"))
            if r["delay"] == V["S_delay"] and r["cell"] in V["S_cells"] and int(r["seed"]) in V["S_seeds"]}
    rows = []
    t0 = time.time()
    for cell, seed, rev0, res, viol in pool.imap_unordered(vs_job, jobs):
        ref = sref[(V["S_delay"], cell, str(seed), str(rev0))]
        for name, (by, vb) in res.items():
            m = name if name == "g" else "f_" + name
            rows.append({"cell": cell, "seed": seed, "rev0": rev0, "method": m, "bytes_real": by,
                         "bytes_S": ref["bytes_" + m], "ver_bytes_real": vb, "ver_bytes_S": ref["ver_bytes_" + m],
                         "bytes_equal": int(str(by) == ref["bytes_" + m]),
                         "ver_bytes_equal": int(str(vb) == ref["ver_bytes_" + m]), "state_mismatch": viol[name]})
    log("V-S %d runs (%.0f s)" % (len(jobs), time.time() - t0))
    cols = ["cell", "seed", "rev0", "method", "bytes_real", "bytes_S", "ver_bytes_real", "ver_bytes_S", "bytes_equal",
            "ver_bytes_equal", "state_mismatch"]
    rows.sort(key=lambda r: (r["cell"], r["seed"], r["rev0"], r["method"]))
    C.write_text(os.path.join(out, "vs_results.csv"), C.csv_text(cols, rows))
    return [{"check": "V-2' S' response bytes (real objects) = S' results.csv", "n": len(rows),
             "pass": sum(r["bytes_equal"] for r in rows)},
            {"check": "V-2' S' verified body bytes (real objects) = S' results.csv", "n": len(rows),
             "pass": sum(r["ver_bytes_equal"] for r in rows)},
            {"check": "V-2' rebuilt host state (parsed, verified real objects) = real (e) list set, every response",
             "n": len(rows), "pass": sum(1 for r in rows if r["state_mismatch"] == 0)}]


# ------------------------------------------------------------------ V-O
def vo_job(args):
    cfg, cond, cell_id, seed, rev0 = args
    import run_o39 as O39
    O39.init_worker(cfg)
    ro = O39.G["ro"]
    from freshgate import canon, crypto
    del O39.G["inst"][:]
    row, hrows = ro.run_one(O39.G["c36"], cond, "e", cell_id, seed, None, rev0)
    links = list(O39.G["inst"])
    reg = links[0].registry
    cell = O39.G["cells"][cell_id]
    T = O39.G["consts"]["T"]
    sets = {k: frozenset(c["body"]["revoked"]) for k, c in enumerate(reg.ecrls)}
    fcs = [X.FConf(n, M, w) for n, M, w in cfg["f_configs"]]
    R = Real(canon.cbytes, crypto, reg.sk, cell["L"], cell["d"], SetHist(sets), T + cell["L"], fcs)
    # the real (e) list equals the registry's own CRL bytes
    e_ok = all(len(canon.cbytes(reg.ecrls[k])) == R.signed(("L", k))[1] for k in sets)
    res = []
    rlen = {}
    for name in cfg["V"]["O_methods"]:
        cf = R.fcs.get(name)
        objs = (lambda K, have: R.f_objs(cf, K, have)) if cf is not None else (lambda K, have: R.g_objs(K, have))
        for h, ln in enumerate(links):
            hr = hrows[h]
            t_e = int(hr["t_e"])
            hi = min(int(hr["t_fresh"]), T)
            items = [x for x in ln.rec if x[6] == 1 and t_e <= x[4] <= hi]

            def blen(x):
                keys = tuple(objs(int(x[2]), x[7]))
                if keys not in rlen:
                    rlen[keys] = len(R.resp_bytes(list(keys)))
                return rlen[keys]
            rb = sum(blen(x) for x in items)
            jb = sum(blen(x) for x in items if x[0] >= 1) if cond[0] == "C" else ""
            k = int(hr["state_k"])
            if k < 0:
                sb = 0
            elif cf is not None:
                sb = R.signed(("L", k))[2]
            else:
                v = R.v_of[k]
                sb = R.signed(("T", k))[1] + R.signed(("S", v))[1] + R.signed(("V", v))[1]
            res.append((h, "g" if name == "g" else "f_" + name, rb, jb, sb, hr["established"]))
    return cond, cell_id, seed, rev0, res, int(e_ok), row["proj_sha256"]


def run_vo(cfg, out, log, pool):
    V = cfg["V"]
    jobs = [(cfg, cd, V["O_cell"], sd, r0) for cd in V["O_conds"] for sd in V["O_seeds"] for r0 in V["O_rev0"]]
    oref = {}
    for r in C.read_csv(os.path.join(HERE, "out", "O", "hosts_reenc.csv")):
        if r["cell"] == V["O_cell"] and r["cond"] in V["O_conds"] and int(r["seed"]) in V["O_seeds"]:
            oref[(r["cond"], r["seed"], r["host"], r["rev0"])] = r
    proj0 = {(r["cond"], r["seed"]): r["proj_sha256"] for r in C.read_csv(os.path.join(HERE, "out", "O", "rerun_e_results.csv"))
             if r["cell"] == V["O_cell"]}
    rows = []
    e_ok = proj_ok = 0
    t0 = time.time()
    for cond, cell, seed, rev0, res, eok, proj in pool.imap_unordered(vo_job, jobs):
        e_ok += eok
        proj_ok += int(proj == proj0[(cond, str(seed))])
        for h, m, rb, jb, sb, est in res:
            ref = oref[(cond, str(seed), str(h), str(rev0))]
            rows.append({"cond": cond, "cell": cell, "seed": seed, "host": h, "rev0": rev0, "method": m,
                         "established": est, "rec_real": rb, "rec_O": ref["rec_bytes_" + m], "join_real": jb,
                         "join_O": ref["join_bytes_" + m], "state_real": sb, "state_O": ref["state_bytes_" + m],
                         "equal": int(str(rb) == ref["rec_bytes_" + m] and str(jb) == ref["join_bytes_" + m]
                                      and str(sb) == ref["state_bytes_" + m])})
    log("V-O %d runs (%.0f s)" % (len(jobs), time.time() - t0))
    rows.sort(key=lambda r: (r["cond"], r["seed"], r["rev0"], r["method"], r["host"]))
    cols = ["cond", "cell", "seed", "host", "rev0", "method", "established", "rec_real", "rec_O", "join_real", "join_O",
            "state_real", "state_O", "equal"]
    C.write_text(os.path.join(out, "vo_results.csv"), C.csv_text(cols, rows))
    return [{"check": "V-3' O' rec_bytes / join_bytes / state_bytes (real objects, pre-loaded registry) = O' re-encoding",
             "n": len(rows), "pass": sum(r["equal"] for r in rows)},
            {"check": "V-3' real (e) list built here = the registry's signed CRL bytes", "n": len(jobs), "pass": e_ok},
            {"check": "V-3' decision projection with real pre-loaded entries = O' |Rev_0| = 0 run (I-36-1 form)",
             "n": len(jobs), "pass": proj_ok}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--mode", required=True, choices=["vl", "vs", "vo"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=None)
    args = ap.parse_args()
    cfg = C.load_config(os.path.join(HERE, args.config))
    out = os.path.join(HERE, args.out)
    os.makedirs(out, exist_ok=True)
    log = C.Logger(os.path.join(out, "log_%s.txt" % args.mode), "w")
    t0 = time.time()
    log("P7-E039 part V (%s) start %s (wall clock, bookkeeping only)" % (args.mode, datetime.now().isoformat(timespec="seconds")))
    try:
        log("python %s · run_v39.py sha256 %s · config %s" % (sys.version.split()[0], C.sha_file(__file__),
                                                             C.sha_file(os.path.join(HERE, args.config))))
        C.check_freshgate(cfg, log)
        with Pool(args.workers or cfg["workers"]) as pool:
            chk = {"vl": run_vl, "vs": run_vs, "vo": run_vo}[args.mode](cfg, out, log, pool)
        for c in chk:
            c["ok"] = int(c["n"] == c["pass"] and c["n"] > 0)
            log("check %-110s n %7d pass %7d ok %d" % (c["check"], c["n"], c["pass"], c["ok"]))
        C.write_text(os.path.join(out, "checks_%s.csv" % args.mode), C.csv_text(["check", "n", "pass", "ok"], chk))
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        log("P7-E039 part V (%s) end (failed) %s" % (args.mode, datetime.now().isoformat(timespec="seconds")))
        sys.exit(1)
    log("P7-E039 part V (%s) end %s (elapsed %.0f s, bookkeeping)" % (
        args.mode, datetime.now().isoformat(timespec="seconds"), time.time() - t0))


if __name__ == "__main__":
    main()
