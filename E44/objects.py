# -*- coding: utf-8 -*-
"""E44 input objects (01_B13 4-5). Part Z: one message of exactly n bytes per size. Part O: the signed objects that the
registry has at epoch K for the chained form, (e), the 12 (f) configurations and (g). No timing here.

Bodies are the registry's own forms (registry.py _sign_event) and the builders of e039enc.py (byte copy of E39).
Item schedule = E39 run_v39.py vl_job: pre-loaded hashes p7e036-pre-i, later hashes p7e036-L-seq, t_judged = jL."""
import csv
import hashlib
import json
from fractions import Fraction

import common36 as C36
import e039enc as X
from freshgate import canon, crypto
from freshgate.registry import GENESIS, cert_hash


def sha(b):
    return hashlib.sha256(b).hexdigest()


def ref_bytes(v):
    """Second serialiser for the functional checks (ASCII strings and integers only: equal to JCS)."""
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------- part Z
def z_body(cfg, n):
    """Body with len(canon.cbytes(body)) == n: as many items as fit, the rest in one 'pad' string."""
    L, d, K = cfg["L"], cfg["d"], cfg["O"]["K"]

    def tgt(i):
        return sha(("p7e044-Z-%d" % i).encode())

    if cfg["Z"]["body_form"] == "cert":
        def frame(q, items):
            return {"k": K, "L": L, "d": d, "seq": q, "dlog": items, "prev": GENESIS, "pad": ""}

        def item(i):
            return {"seq": i, "kind": C36.PRE_KIND, "target": tgt(i), "t_judged": K * L}
    elif cfg["Z"]["body_form"] == "list":
        def frame(q, items):
            return {"k": K, "issued": K * L, "expires": K * L + L + d, "revoked": sorted(items), "pad": ""}

        def item(i):
            return tgt(i)
    else:
        raise ValueError(cfg["Z"]["body_form"])
    items, isum = [], 0
    while True:
        q = len(items) + 1
        it = item(q)
        ln = len(canon.cbytes(it))
        if len(canon.cbytes(frame(q, []))) + X.items_add(isum + ln, q) > n:
            break
        items.append(it)
        isum += ln
    body = frame(len(items), items)
    body["pad"] = "x" * (n - len(canon.cbytes(body)))
    if len(canon.cbytes(body)) != n:
        raise RuntimeError("part Z body is not %d bytes" % n)
    return body, len(items)


# ---------------------------------------------------------------- part O
class Combo:
    """All distinct objects at epoch K for one (lambda, |Rev_0|). self.o[name] = signed object."""

    def __init__(self, cfg, lam_s, rev0, sk):
        K, L, d = cfg["O"]["K"], cfg["L"], cfg["d"]
        lam = Fraction(lam_s)
        enc = X.Enc(canon.cbytes, L, d)
        pre = C36.pre_entries(rev0)
        hs = [e["target"] for e in pre]
        seq, prev, N, ec = rev0, GENESIS, [], None
        for j in range(K + 1):
            new = []
            for _ in range(int((j + 1) * lam) - int(j * lam)):
                seq += 1
                new.append({"seq": seq, "kind": C36.PRE_KIND, "target": sha(("p7e036-L-%d" % seq).encode()),
                            "t_judged": j * L})
            hs.extend(e["target"] for e in new)
            body = {"k": j, "L": L, "d": d, "seq": seq, "dlog": (pre + new) if j == 0 else new, "prev": prev}
            ec = crypto.sign_obj(sk, body)
            prev = cert_hash(ec)
            N.append(len(hs))
        self.o, self.length = {}, {}
        ih = len(canon.cbytes(X.HASH_PH))

        def put(name, body, ln):
            s = crypto.sign_obj(sk, body)
            self.o[name] = s
            self.length[name] = (len(canon.cbytes(s)), len(canon.cbytes(body)))
            if ln is not None and ln != self.length[name]:
                raise RuntimeError("%s length differs from e039enc: %r %r" % (name, self.length[name], ln))

        def put_list(j):
            if "B%d" % j not in self.o:
                put("B%d" % j, enc.list_body(j, sorted(hs[:N[j]])), enc.list_len(j, N[j], N[j] * ih))
        put("EC", ec["body"], None)
        put_list(K)                                           # list_K of (e) = base B_K of (f)
        self.fmap = []
        for name, M, w in cfg["f_configs"]:
            cf = X.FConf(name, M, w)
            b = cf.b(K)
            last = 0 if M is None else (K // M) * M
            if "D%d" % b not in self.o:
                n = N[K] - N[b]
                put("D%d" % b, enc.delta_body(K, b, sorted(hs[N[b]:N[K]])), enc.delta_len(K, b, n, n * ih))
            put_list(b)
            put_list(last)
            self.fmap.append({"config": name, "M": M, "w": w, "delta": "D%d" % b, "base_of_delta": "B%d" % b,
                              "latest_base": "B%d" % last, "K_is_base_epoch": int(cf.is_base(K))})
        v_of, e_of = X.versions([True] + [N[j] != N[j - 1] for j in range(1, K + 1)])
        v = v_of[K]
        e, E = e_of[v], (K + 1) * L
        vb = enc.dl_body(v, e * L, E, sorted(hs[:N[e]]))
        sb = enc.snap_body(v, e * L, E, sha(canon.cbytes(vb)))
        put("LIST_g", vb, enc.dl_len(v, e * L, E, N[e], N[e] * ih))
        put("SNAP_g", sb, enc.snap_len(v, e * L, E))
        put("TS_g", enc.ts_body(K, v, sha(canon.cbytes(sb))), enc.ts_len(K, v))
        self.reissued_at_K = int(e == K)

    def check_e039(self, table, cfg, lam_s, rev0):
        """Byte lengths against E39 out/L/L39_table.csv: steady_K of every method, store of (g)."""
        K = str(cfg["O"]["K"])
        row = {r["method"]: r for r in table if (r["lambda"], r["rev0"], r["K"]) == (lam_s, str(rev0), K)}
        ln = {k: v[0] for k, v in self.length.items()}
        g3 = [ln["TS_g"], ln["SNAP_g"], ln["LIST_g"]]
        want = [("chain", ln["EC"]), ("e", ln["B" + K]), ("g", X.arr_len(g3))]
        want += [("f_" + f["config"], ln[f["delta"]]) for f in self.fmap]
        return [(m, x, int(row[m]["steady_K"])) for m, x in want] + [("g store", sum(g3), int(row["g"]["store"]))]


def object_names(cfg):
    """Distinct object names of one combination, in table order (the same for every combination)."""
    K = cfg["O"]["K"]
    names = ["EC", "B%d" % K]
    for name, M, w in cfg["f_configs"]:
        b = X.FConf(name, M, w).b(K)
        for x in ("D%d" % b, "B%d" % b, "B%d" % (0 if M is None else (K // M) * M)):
            if x not in names:
                names.append(x)
    return names + ["TS_g", "SNAP_g", "LIST_g"]


def read_table(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))
