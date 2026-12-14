# -*- coding: utf-8 -*-
"""E39 re-encoding helpers shared by parts S' and O' (01_B12_사전등록.md v1, 3-2, 3-3, 4, 6 I-39-1).

Given the cumulative revoked set of every epoch of one run (the (e) lists of that run) and |Rev_0|, Tables gives the
logical byte length of every (e), (f1) and (g1) response, the number of signed objects a host verifies in it and their
body bytes (ER36-4: body without the signature). Shadow hosts rebuild (k_H, Rev) of (f1) / (g1) from the objects of each
response and compare them with the (e) host state after the same response (I-39-1)."""
import e039enc as X


class Tables:
    def __init__(self, enc, sets, rev0, PH, ih, fcs, E_long):
        self.enc, self.sets, self.rev0, self.ih = enc, sets, rev0, ih
        self.fcs = fcs
        L = enc.L
        ks = sorted(sets)
        assert ks == list(range(len(ks)))
        self.Kmax = ks[-1]
        pre_n, pre_s = rev0, PH[rev0]
        self.ll = {}
        for k in ks:
            n = len(sets[k])
            self.ll[k] = enc.list_len(k, n + pre_n, n * ih + pre_s)
        changed = [True] + [sets[j] != sets[j - 1] for j in range(1, len(ks))]
        self.v_of, self.e_of = X.versions(changed)
        self.ts = {k: enc.ts_len(k, self.v_of[k]) for k in ks}
        self.sn = {}
        self.dl = {}
        for v, e in self.e_of.items():
            self.sn[v] = enc.snap_len(v, e * L, E_long)
            n = len(sets[e])
            self.dl[v] = enc.dl_len(v, e * L, E_long, n + pre_n, n * ih + pre_s)
        self._d = {}
        self._fc = {}
        self._gc = {}

    def delta(self, k, b):
        r = self._d.get((k, b))
        if r is None:
            n = len(self.sets[k] - self.sets[b])
            r = self.enc.delta_len(k, b, n, n * self.ih)
            self._d[(k, b)] = r
        return r

    def obj(self, o):
        return self.ll[o[1]] if o[0] == "B" else self.delta(o[1], self.cur_cf.b(o[1]))

    def e_resp(self, K):
        s, b = self.ll[K]
        return s, 1, b

    def f_resp(self, cf, K, have):
        r = cf.resp(K, have)
        key = (cf.name, r)
        x = self._fc.get(key)
        if x is None:
            self.cur_cf = cf
            ls = [self.obj(o) for o in r]
            s = ls[0][0] if len(ls) == 1 else X.arr_len([a for a, _b in ls])
            x = (s, len(ls), sum(b for _a, b in ls))
            self._fc[key] = x
        return x

    def g_attach(self, K, have):
        hv = self.v_of[have] if have >= 0 else 0
        return self.v_of[K] > hv

    def g_resp(self, K, have):
        att = self.g_attach(K, have)
        key = (K, att)
        x = self._gc.get(key)
        if x is None:
            t = self.ts[K]
            if att:
                v = self.v_of[K]
                s = X.arr_len([t[0], self.sn[v][0], self.dl[v][0]])
                x = (s, 3, t[1] + self.sn[v][1] + self.dl[v][1])
            else:
                x = (t[0], 1, t[1])
            self._gc[key] = x
        return x

    def e_state(self, k):
        return self.ll[k][0] if k >= 0 else 0

    def f_state(self, k):
        """(f) state_bytes: the locally constructed list in the (e) list body form {k, issued, expires, revoked}."""
        return self.ll[k][1] if k >= 0 else 0

    def g_state(self, k):
        """(g) state_bytes: held signed TS_k + snapshot + list (the objects the host keeps)."""
        if k < 0:
            return 0
        v = self.v_of[k]
        return self.ts[k][0] + self.sn[v][0] + self.dl[v][0]


class ShadowF:
    """(f1) host: local number k_H and set Rev rebuilt from base / delta objects (RFC 5280 5.2.4 combination rule)."""

    def __init__(self, cf, sets):
        self.cf, self.sets = cf, sets
        self.k = -1
        self.rev = frozenset()
        self.viol = 0

    def on(self, K, have, post):
        cf = self.cf
        if K > self.k:
            r = cf.resp(K, have)
            if r[0][0] == "B":
                x = r[0][1]
                rev = self.sets[x]
                if len(r) == 2:
                    rev = rev | (self.sets[K] - self.sets[cf.b(K)])
                self.rev, self.k = rev, K
            elif self.k >= cf.b(K):
                self.rev = self.rev | (self.sets[K] - self.sets[cf.b(K)])
                self.k = K
            else:
                self.viol += 1                         # delta that cannot be merged (must not happen)
        ok = self.k == post and (post < 0 or self.rev == self.sets[post])
        self.viol += int(not ok)


class ShadowG:
    """(g1) host: holds the newest snapshot / list versions received; applies TS_K only when it holds the versions TS_K
    names (otherwise keeps TS_K in a buffer)."""

    def __init__(self, tab, sets):
        self.t, self.sets = tab, sets
        self.k = -1
        self.hv = 0
        self.rev = frozenset()
        self.buf = []
        self.viol = 0

    def on(self, K, have, post):
        t = self.t
        if t.g_attach(K, have):
            v = t.v_of[K]
            if v > self.hv:
                self.hv = v
        self.buf.append(K)
        keep = []
        for k2 in sorted(self.buf):
            if k2 <= self.k:
                continue
            if self.hv == t.v_of[k2]:
                self.rev = self.sets[t.e_of[self.hv]]
                self.k = k2
            elif self.hv < t.v_of[k2]:
                keep.append(k2)
        self.buf = keep
        ok = self.k == post and (post < 0 or self.rev == self.sets[post])
        self.viol += int(not ok)
