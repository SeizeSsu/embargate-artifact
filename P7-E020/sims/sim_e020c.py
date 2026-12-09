# P7-E020 (B06 4-C): copy of P7-E005/run.py (sha256 436997a13c8692cd4fbbf1bc6493b70c1385c281fcc55bb67d148665ec66017f)
# + method P_fix (same lines as P7-E017 run_py_vs_E004b.diff) + per-cell normal-update count n_updates.
# Built by make_sims.py; lines tagged "P7-E020".
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E005: scale, multiple-revocation and clock-skew sweep (report only, no verdict).
Design 02_설계.md v1.1, 8절 P7-E005 row (270행), 2절 H1-H3, 4-2/4-3, 7절 (N3-full, N3-core), 8-1 (Delta 360, rho 30).

Derived from P7-E004b/run.py (sha256 f1e8572ea90c947d63cbc24f45dcfe520eeb71124985fa374d1a706dfe3bc32a):
the simulator (Sim, cert model with Dlog_k + prev hash, Alg.2 catch-up, all baseline paths) is copied.
Changes (README C-E01..C-E12), each a no-op at the base point so that base rows stay byte-identical:
  * topology (servers, tools per server, hosts) is a per-run parameter instead of module constants;
  * burst workload option: revocations come in bursts of `burst_size` on one server within one epoch;
  * host clock offset theta_h (uniform integer in [-sigma, sigma], fixed per host and run, separate RNG):
    every host-side clock reading (P maturity k*(t), (b+) timestamp expiry, periodic schedule) uses t + theta_h;
    R and the event queue use true time; N1 is measured in true time;
  * per-run certificate size (|Dlog_k| for every signed cert_k) for P;
  * per-revocation attribution of the N1 maximum (for the alarm trace only).
Methods: P, (a') a_cache, (b+) b_plus, (c1), (c2), (d). Single process, logical integer ticks only.
Simulation: standard library only. Bootstrap: numpy (already installed). Usage: python run.py --config config.yaml
"""
import argparse
import bisect
import csv
import hashlib
import io
import heapq
import json
import math
import os
import random
import sys
import traceback
from datetime import datetime

METHODS = ["P", "a_cache", "b_plus", "c1", "c2", "d", "P_fix"]   # P7-E020: + P_fix (last: E005 order kept)

# same-tick event priority (B02 README I-03)
PRI_REVOKE, PRI_REG, PRI_SIGN, PRI_ARRIVE, PRI_SEND, PRI_CALL, PRI_TIMEOUT = 0, 1, 2, 3, 4, 5, 6

Q_COMPONENTS = ["q_cert", "q_status", "q_ts", "q_snap", "q_targets", "q_crl", "q_pp"]
V_COMPONENTS = ["v_cert", "v_status", "v_ts", "v_snap", "v_targets", "v_crl", "v_pp", "v_toolsig"]


def load_config(path):
    """config.yaml is written in the JSON subset of YAML; '#' lines are comments."""
    with open(path, encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.lstrip().startswith("#")]
    return json.loads("".join(lines))


# ---------------------------------------------------------------- workload
def gen_workload(seed, W, cp):
    """Common random numbers: everything here comes from random.Random(seed).
    Draw order (B02 I-01): updates (time, tool) x n -> revocation times -> f values
    -> revocation targets in chronological order -> calls host 0..H-1.
    E005 burst option (README C-E04): revocation times are drawn as bursts (epoch k, server j,
    then burst_size times in (kL, (k+1)L]); targets are drawn among the burst server's tools."""
    rng = random.Random(seed)
    T = W["T"]
    NS, TPS, NH = cp["servers"], cp["tools_per_server"], cp["hosts"]
    NT = NS * TPS
    g, L = cp["g"], cp["L"]
    nrev = cp["n_revocations"]
    updates = [(rng.randint(W["upd_lo"], W["upd_hi"]), rng.randrange(NT))
               for _ in range(cp["n_updates"])]                               # P7-E020 (B06 4-C): per-cell normal updates (was W["n_updates"])
    if cp["burst"] == "none":
        rev_times = [rng.randint(W["rev_lo"], W["rev_hi"]) for _ in range(nrev)]
        rev_server = None
    else:
        B = cp["burst_size"]
        if nrev % B:
            raise ValueError("n_revocations not a multiple of burst_size")
        k_lo = -(-(W["rev_lo"] - 1) // L)          # smallest k with kL + 1 >= rev_lo
        k_hi = W["rev_hi"] // L - 1                 # largest k with (k + 1)L <= rev_hi
        rev_times, rev_server = [], []
        for _b in range(nrev // B):
            k = rng.randint(k_lo, k_hi)
            j = rng.randrange(NS)
            for _ in range(B):
                rev_times.append(rng.randint(k * L + 1, (k + 1) * L))
                rev_server.append(j)
    fs = [rng.randint(W["f_lo"], W["f_hi"]) for _ in range(nrev)]

    vers = []
    timeline = [[] for _ in range(NT)]
    cur = list(range(NT))
    for x in range(NT):
        vers.append({"tool": x, "kind": "initial", "pub": 0, "rev": None})
        timeline[x].append((0, 0, x))
    revoked = set()
    revs = [None] * nrev
    heap = []
    seq = 0
    for (u, x) in updates:
        heap.append((u, 1, seq, "upd", x, None)); seq += 1
    for i, tau in enumerate(rev_times):
        heap.append((tau, 0, seq, "rev", i, None)); seq += 1
    heapq.heapify(heap)
    while heap:
        t, _pri, _s, kind, a, b = heapq.heappop(heap)
        if kind == "rev":
            if rev_server is None:
                cands = [x for x in range(NT) if cur[x] not in revoked]
            else:
                j = rev_server[a]
                cands = [x for x in range(j * TPS, (j + 1) * TPS) if cur[x] not in revoked]
            x = rng.choice(cands)
            v = cur[x]
            revoked.add(v)
            revs[a] = {"tau": t, "tool": x, "v": v, "f": fs[a], "fix_v": None, "ev_v": None}
            heapq.heappush(heap, (t + fs[a], 1, seq, "fix", x, a)); seq += 1
        else:
            v = len(vers)
            vers.append({"tool": a, "kind": "update" if kind == "upd" else "fix", "pub": t, "rev": b})
            timeline[a].append((t, 1, v))
            cur[a] = v
            if kind == "fix":
                revs[b]["fix_v"] = v

    calls = []
    for _h in range(NH):
        t = 0
        lst = []
        while True:
            t += max(1, math.ceil(rng.expovariate(1.0 / g)))
            if t >= T:
                break
            lst.append((t, rng.randrange(NT)))
        calls.append(lst)
    return {"vers": vers, "timeline": timeline, "revs": revs, "calls": calls}


def host_offsets(seed, cp, fmt):
    """README C-E05: theta_h ~ uniform integer [-sigma, sigma], one per host, fixed for the run,
    from a separate RNG per (seed, host) so that workload and delay streams are untouched."""
    s = cp["sigma"]
    if s == 0:
        return [0] * cp["hosts"]
    return [random.Random(fmt % (seed, h)).randint(-s, s) for h in range(cp["hosts"])]


# --------------------------------------------------------------- simulator
class Host:
    __slots__ = ("k", "clist", "ts_ver", "ts_sign", "targets_ver", "targets",
                 "crl", "crl_sent", "crl_recv", "verified", "known_pp", "held",
                 "chan", "phase", "acache", "apend", "cu", "cbuf")

    def __init__(self):
        self.k = -1
        self.clist = frozenset()
        self.ts_ver = -1
        self.ts_sign = None
        self.targets_ver = -1
        self.targets = frozenset()
        self.crl = None
        self.crl_sent = -1
        self.crl_recv = None
        self.verified = set()
        self.known_pp = set()
        self.held = {}
        self.chan = {}
        self.phase = 0
        self.acache = {}     # a_cache: v -> (receive time, revoked flag)
        self.apend = {}      # a_cache: v -> True while a status query for v is in flight
        self.cu = None       # E004b: (target c.k) while an Alg.2 catch-up range request is in flight
        self.cbuf = []       # E004b: cert responses that arrived during a catch-up


class Sim:
    def __init__(self, method, cp, wl, seed, theta):
        self.m = method
        self.L = cp["L"]; self.d = cp["d"]; self.r = cp["r"]
        self.p_late = cp["p_late"]; self.dist = cp["dist"]
        self.Delta = cp["Delta"]; self.rho = cp["rho"]
        self.T = cp["T"]; self.warm = cp["warm"]
        self.NS = cp["servers"]; self.TPS = cp["tools_per_server"]; self.NH = cp["hosts"]
        self.NT = self.NS * self.TPS
        self.theta = theta
        self.wl = wl
        self.vers = wl["vers"]
        self.revs = wl["revs"]
        self.drng = [random.Random(seed * 1000 + h) for h in range(self.NH)]
        self.H = [Host() for _ in range(self.NH)]
        self.heap = []
        self.seq = 0
        # registry state
        self.R_revoked = {}           # v -> (tau, rev index)
        self.R_revlist = []           # processed revocation indices
        self.certs = {}               # k -> (Dlog_k frozenset, prev) ; prev = k-1 stands for H(cert_{k-1})
        self.cert_latest = -1
        self.signed_set = frozenset()
        self.cert_sizes = []          # E005: |Dlog_k| of every signed cert_k (P only)
        self.cu_q = 0
        self.cu_v = 0
        self.ts_ver = 0; self.ts_sign = 0
        self.targets_ver = 0
        self.targets = set(range(self.NT))
        self.pp_issued = set(range(self.NT))   # c2: initial versions have passports at 0
        self.rev_pp = set()
        self.gen = {}                 # c1: ('t',x) / d: ('s',j) -> passport generation
        self.pending = {}
        if method == "c1":
            for x in range(self.NT):
                self.gen[("t", x)] = 0
        if method == "d":
            for j in range(self.NS):
                self.gen[("s", j)] = 0
        self.chan_of = {"P": {"fresh": "cert"}, "a": {}, "b": {"fresh": "tuf", "ny": "tuf"},
                        "c1": {"fresh": "crl"}, "c2": {"fresh": "crl", "ny": "pp"},
                        "d": {"fresh": "crl"},
                        "P_sig": {"fresh": "cert"}, "a_cache": {},
                        "b_plus": {"fresh": "tuf", "ny": "tuf"},
                        "P_od": {"fresh": "cert"},
                        "P_fix": {"fresh": "cert"}}[method]                       # P7-E020 (= P7-E017)
        for h in self.H:
            for c in set(self.chan_of.values()):
                h.chan[c] = [False, False]   # inflight, scheduled requery
        self.calls = []
        for h in range(self.NH):
            arr = []
            for (t, x) in wl["calls"][h]:
                arr.append({"t": t, "x": x, "v": self.version_at(x, t)})
            self.calls.append(arr)
        self.cnt = {k: 0 for k in Q_COMPONENTS + V_COMPONENTS}
        self.n1 = [0] * len(self.revs)
        self.n1_at = [None] * len(self.revs)   # E005: attribution of the N1 maximum (alarm trace only)
        self.ev_win = [0] * len(self.revs)
        self.ev_calls = 0
        self.ev_allowed = 0
        self.wrongful = 0
        self.m_calls = 0; self.m_normal = 0; self.m_err = 0
        self.m_err_block = 0; self.m_err_timeout = 0
        self.m_upd = 0; self.m_upd_err = 0
        self.m_sib = 0; self.m_sib_err = 0
        self.m_revcalls = 0; self.m_rev_allowed = 0
        self.m_held = 0
        self.hold_hist = {}
        self.v_toolsig_init = 0

    # ---- helpers
    def version_at(self, x, t):
        tl = self.wl["timeline"][x]
        times = [tt for (tt, _s, _v) in tl]
        i = bisect.bisect_right(times, t) - 1
        return tl[i][2]

    def push(self, t, pri, kind, *args):
        heapq.heappush(self.heap, (t, pri, self.seq, kind, args))
        self.seq += 1

    def delay(self, h):
        rng = self.drng[h]
        u = rng.random()
        if u < self.p_late:
            return self.d + rng.randint(1, self.L)
        if self.dist == "worst":
            return self.d
        return rng.randint(0, self.d)

    def q(self, comp, now):
        if now >= self.warm:
            self.cnt[comp] += 1

    def ver(self, comp, now):
        if now >= self.warm:
            self.cnt[comp] += 1

    # ---- schedule
    def setup(self):
        m, L, T = self.m, self.L, self.T
        NH = self.NH
        for i, rv in enumerate(self.revs):
            self.push(rv["tau"], PRI_REVOKE, "revoke", i)
        if m in ("b", "c2", "b_plus"):
            for v, vi in enumerate(self.vers):
                if vi["kind"] in ("update", "fix"):
                    self.push(vi["pub"] + self.r, PRI_REG, "register", v)
        if m in ("P", "b", "P_sig", "b_plus", "P_od", "P_fix"):              # P7-E020 (= P7-E017): + P_fix
            k = 0
            while k * L < T:
                self.push(k * L, PRI_SIGN, "sign", k)
                k += 1
        if m in ("P", "P_sig", "P_fix"):                                     # P7-E020 (= P7-E017): + P_fix (kL, phase 0)
            # E005 C-E06: host h fetches when its own clock reads kL, i.e. at true time kL - theta_h.
            # Sends before true time 0 or at/after T are dropped. theta = 0: same events, same push order.
            tmax = max(self.theta) if self.theta else 0
            k = 0
            while k * L - tmax < T:
                for h in range(NH):
                    ts = k * L - self.theta[h]
                    if 0 <= ts < T:
                        self.push(ts, PRI_SEND, "periodic", h)
                k += 1
        if m in ("b", "c1", "c2", "d", "b_plus"):
            for h in range(NH):
                ph = self.drng[h].randrange(L)
                self.H[h].phase = ph
                t = ph - self.theta[h]          # E005 C-E06: local phase ph -> true ph - theta_h
                while t < T:
                    if t >= 0:
                        self.push(t, PRI_SEND, "periodic", h)
                    t += L
        for h in range(NH):
            for ci, c in enumerate(self.calls[h]):
                self.push(c["t"], PRI_CALL, "call", h, ci)

    # ---- registry events
    def ev_revoke(self, now, i):
        rv = self.revs[i]
        v = rv["v"]
        self.R_revoked[v] = (now, i)
        self.R_revlist.append(i)
        m = self.m
        if m in ("b", "b_plus"):
            self.targets.discard(v)
            self.targets_ver += 1
            self.ts_ver += 1; self.ts_sign = now
        elif m == "c2":
            self.rev_pp.add(("v", v))
        elif m in ("c1", "d"):
            ent = ("t", rv["tool"]) if m == "c1" else ("s", rv["tool"] // self.TPS)
            pp = (ent, self.gen[ent])
            t_re = now + rv["f"] + self.r
            if pp not in self.rev_pp:
                self.rev_pp.add(pp)
                self.pending[ent] = t_re
            else:
                self.pending[ent] = max(self.pending[ent], t_re)
            self.push(self.pending[ent], PRI_REG, "reissue", ent)

    def ev_reissue(self, now, ent):
        if self.pending.get(ent) == now:
            self.gen[ent] += 1
            del self.pending[ent]

    def ev_register(self, now, v):
        if self.m in ("b", "b_plus"):
            if v not in self.R_revoked:
                self.targets.add(v)
                self.targets_ver += 1
                self.ts_ver += 1; self.ts_sign = now
        elif self.m == "c2":
            self.pp_issued.add(v)

    def ev_sign(self, now, k):
        if self.m in ("P", "P_sig", "P_od", "P_fix"):                        # P7-E020 (= P7-E017): + P_fix
            cur = frozenset(self.R_revoked.keys())
            delta = cur - self.signed_set
            self.certs[k] = (delta, k - 1)
            self.cert_sizes.append(len(delta))
            self.signed_set = cur
            self.cert_latest = k
        elif self.m in ("b", "b_plus"):
            self.ts_ver += 1; self.ts_sign = now

    # ---- queries
    def send(self, h, chan, now, od):
        host = self.H[h]
        if od:
            host.chan[chan][0] = True
        if chan == "cert":
            self.q("q_cert", now)
            k = self.cert_latest
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_cert", h, od, k)
        elif chan == "tuf":
            self.q("q_ts", now)
            content = (self.ts_ver, self.ts_sign, self.targets_ver, frozenset(self.targets))
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_ts", h, od, content)
        elif chan == "crl":
            self.q("q_crl", now)
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_crl", h, od, now, frozenset(self.rev_pp))
        elif chan == "pp":
            self.q("q_pp", now)
            pend = set()
            for ci in host.held:
                v = self.calls[h][ci]["v"]
                if v not in host.known_pp:
                    pend.add(v)
            issued = frozenset(v for v in pend if v in self.pp_issued)
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_pp", h, od, issued)

    def arr_cert(self, now, h, od, k):
        host = self.H[h]
        self.ver("v_cert", now)
        if host.cu is not None:
            host.cbuf.append(k)
            return
        if self.accept_cert(now, h, k):
            return
        if od:
            host.chan["cert"][0] = False
        self.process_holds(h, now, "cert" if od else None)

    def accept_cert(self, now, h, k):
        host = self.H[h]
        if k <= host.k:
            return False
        delta, prev = self.certs[k]
        if prev == host.k:
            host.clist = host.clist | delta
            host.k = k
            return False
        host.cu = k
        host.chan["cert"][0] = True
        self.q("q_cert", now)
        if now >= self.warm:
            self.cu_q += 1
        self.push(now + self.delay(h), PRI_ARRIVE, "arr_range", h, k)
        return True

    def arr_range(self, now, h, k):
        host = self.H[h]
        for j in range(host.k + 1, k):
            self.ver("v_cert", now)
            if now >= self.warm:
                self.cu_v += 1
        cl = host.clist
        for j in range(host.k + 1, k + 1):
            cl = cl | self.certs[j][0]
        host.clist = cl
        host.k = k
        host.cu = None
        host.chan["cert"][0] = False
        buf = host.cbuf
        host.cbuf = []
        for i, k2 in enumerate(buf):
            if self.accept_cert(now, h, k2):
                host.cbuf = buf[i + 1:]
                return
        self.process_holds(h, now, "cert")

    def arr_ts(self, now, h, od, content):
        host = self.H[h]
        self.ver("v_ts", now)
        ts_ver, ts_sign, tg_ver, tg = content
        if self.m == "b_plus":
            if ts_ver > host.ts_ver:
                self.q("q_snap", now)
                self.push(now + self.delay(h), PRI_ARRIVE, "arr_snap", h, od, content)
            else:
                if od:
                    host.chan["tuf"][0] = False
                self.process_holds(h, now, "tuf" if od else None)
            return
        if ts_ver > host.ts_ver:
            host.ts_ver = ts_ver; host.ts_sign = ts_sign
            self.q("q_snap", now)
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_snap", h, od, content)
            self.process_holds(h, now, None)
        else:
            if od:
                host.chan["tuf"][0] = False
            self.process_holds(h, now, "tuf" if od else None)

    def arr_snap(self, now, h, od, content):
        self.ver("v_snap", now)
        self.q("q_targets", now)
        self.push(now + self.delay(h), PRI_ARRIVE, "arr_targets", h, od, content)

    def arr_targets(self, now, h, od, content):
        host = self.H[h]
        self.ver("v_targets", now)
        _tv, _ts, tg_ver, tg = content
        if self.m == "b_plus":
            if _tv > host.ts_ver:
                host.ts_ver = _tv; host.ts_sign = _ts
                host.targets_ver = tg_ver; host.targets = tg
        elif tg_ver >= host.targets_ver:
            host.targets_ver = tg_ver; host.targets = tg
        if od:
            host.chan["tuf"][0] = False
        self.process_holds(h, now, "tuf" if od else None)

    def arr_crl(self, now, h, od, sent, crl):
        host = self.H[h]
        self.ver("v_crl", now)
        if sent >= host.crl_sent:
            host.crl = crl; host.crl_sent = sent; host.crl_recv = now
        if od:
            host.chan["crl"][0] = False
        self.process_holds(h, now, "crl" if od else None)

    def arr_pp(self, now, h, od, issued):
        host = self.H[h]
        self.ver("v_pp", now)
        host.known_pp |= issued
        if od:
            host.chan["pp"][0] = False
        self.process_holds(h, now, "pp" if od else None)

    def arr_status(self, now, h, ci, revoked_flag):
        host = self.H[h]
        if ci not in host.held:
            return
        self.ver("v_status", now)
        del host.held[ci]
        if revoked_flag:
            self.finalize(h, ci, now, "block", "rev")
        else:
            self.finalize(h, ci, now, "allow", None)

    def arr_status_c(self, now, h, v, revoked_flag):
        host = self.H[h]
        self.ver("v_status", now)
        host.acache[v] = (now, revoked_flag)
        host.apend.pop(v, None)
        for ci in list(host.held.keys()):
            if self.calls[h][ci]["v"] == v:
                del host.held[ci]
                if revoked_flag:
                    self.finalize(h, ci, now, "block", "rev")
                else:
                    self.finalize(h, ci, now, "allow", None)

    # ---- gate
    def evaluate(self, h, ci, now):
        host = self.H[h]
        c = self.calls[h][ci]
        v = c["v"]; m = self.m
        if m in ("P", "P_sig", "P_od", "P_fix"):                               # P7-E020 (= P7-E017): + P_fix
            t = (now if m == "P_fix" else c["t"]) + self.theta[h]   # P7-E020 (E13-01 = P7-E017 line; E005 C-E06 theta kept)
            kreq = (t - self.d) // self.L if t >= self.d else 0
            if host.k < kreq:
                return "hold", None, {"fresh"}
            if m == "P_sig":
                key = (v, "author")
                if key not in host.verified:
                    host.verified.add(key)
                    self.ver("v_toolsig", now)
                    if now >= self.warm and self.vers[v]["kind"] == "initial":
                        self.v_toolsig_init += 1
            if v in host.clist:
                return "block", "rev", None
            return "allow", None, None
        if m in ("b", "b_plus"):
            # E005 C-E06: expiry compares the host clock (now + theta_h) with the signed R time
            if host.ts_sign is None or now + self.theta[h] >= host.ts_sign + self.L + self.d:
                return "hold", None, {"fresh"}
            if v in host.targets:
                return "allow", None, None
            return "hold", None, {"ny"}
        # c1 / c2 / d (cache age = host now - host receipt: the offset cancels, C-E07)
        needs = set()
        stale = host.crl is None or now - host.crl_recv > self.L
        if stale:
            needs.add("fresh")
        if m == "c2" and v not in host.known_pp:
            needs.add("ny")
        if needs:
            return "hold", None, needs
        if m == "c1":
            pp = (("t", c["x"]), c["gen"])
        elif m == "c2":
            pp = ("v", v)
        else:
            pp = (("s", c["x"] // self.TPS), c["gen"])
        if m in ("c1", "c2"):
            key = (v, pp)
            if key not in host.verified:
                host.verified.add(key)
                self.ver("v_toolsig", now)
                if now >= self.warm and self.vers[v]["kind"] == "initial":
                    self.v_toolsig_init += 1
        if pp in host.crl:
            return "block", "rev", None
        return "allow", None, None

    def trigger(self, h, now, needs, answered):
        if not needs:
            return
        host = self.H[h]
        by_chan = {}
        for n in needs:
            by_chan.setdefault(self.chan_of[n], set()).add(n)
        for chan in sorted(by_chan):
            ns = by_chan[chan]
            st = host.chan[chan]
            if st[0]:
                continue
            if "fresh" in ns:
                self.send(h, chan, now, True)
                continue
            if st[1]:
                continue
            if chan == answered:
                st[1] = True
                self.push(now + self.rho, PRI_SEND, "requery", h, chan)
            else:
                self.send(h, chan, now, True)

    def process_holds(self, h, now, answered):
        host = self.H[h]
        if not host.held:
            return
        needs = set()
        for ci in list(host.held.keys()):
            dec, reason, need = self.evaluate(h, ci, now)
            if dec == "hold":
                needs |= need
            else:
                del host.held[ci]
                self.finalize(h, ci, now, dec, reason)
        self.trigger(h, now, needs, answered)

    def finalize(self, h, ci, now, dec, reason):
        c = self.calls[h][ci]
        c["dec"] = dec; c["reason"] = reason; c["at"] = now
        v = c["v"]
        if dec == "allow":
            if v in self.R_revoked:
                tau, i = self.R_revoked[v]
                if now - tau > self.n1[i]:
                    self.n1[i] = now - tau
                    self.n1_at[i] = {"host": h, "call_index": ci, "t_call": c["t"], "t_allow": now,
                                     "host_k": self.H[h].k, "theta_h": self.theta[h]}
                self.m_rev_allowed += 1
            vi = self.vers[v]
            if vi["kind"] == "evasion":
                i = vi["rev"]
                w = now - self.revs[i]["tau"]
                if w > self.ev_win[i]:
                    self.ev_win[i] = w
                self.ev_allowed += 1
        elif dec == "block" and reason == "rev" and v not in self.R_revoked:
            self.wrongful += 1
        if c["t"] >= self.warm:
            hl = now - c["t"]
            if c.get("entered_hold"):
                self.m_held += 1
                self.hold_hist[hl] = self.hold_hist.get(hl, 0) + 1
            if c["normal"]:
                err = dec != "allow" or hl > self.Delta
                if err:
                    self.m_err += 1
                    if dec == "block":
                        self.m_err_block += 1
                    elif dec == "reject":
                        self.m_err_timeout += 1
                if c["upd"]:
                    self.m_upd_err += err
                if c["sib"]:
                    self.m_sib_err += err

    # ---- call
    def ev_call(self, now, h, ci):
        host = self.H[h]
        c = self.calls[h][ci]
        v = c["v"]; x = c["x"]
        c["normal"] = v not in self.R_revoked
        c["upd"] = self.vers[v]["kind"] in ("update", "fix")
        sib = False
        for i in self.R_revlist:
            tx = self.revs[i]["tool"]
            if tx != x and tx // self.TPS == x // self.TPS:
                sib = True
                break
        c["sib"] = sib
        if self.vers[v]["kind"] == "evasion":
            self.ev_calls += 1
        if now >= self.warm:
            self.m_calls += 1
            if c["normal"]:
                self.m_normal += 1
                if c["upd"]:
                    self.m_upd += 1
                if sib:
                    self.m_sib += 1
            else:
                self.m_revcalls += 1
        m = self.m
        if m == "a":
            c["entered_hold"] = True
            host.held[ci] = True
            self.q("q_status", now)
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_status", h, ci, v in self.R_revoked)
            self.push(now + self.Delta, PRI_TIMEOUT, "timeout", h, ci)
            return
        if m == "a_cache":
            ent = host.acache.get(v)
            if ent is not None and now - ent[0] <= self.L:     # cache age from receipt (offset cancels)
                if ent[1]:
                    self.finalize(h, ci, now, "block", "rev")
                else:
                    self.finalize(h, ci, now, "allow", None)
                return
            c["entered_hold"] = True
            host.held[ci] = True
            self.push(now + self.Delta, PRI_TIMEOUT, "timeout", h, ci)
            if v not in host.apend:
                host.apend[v] = True
                self.q("q_status", now)
                self.push(now + self.delay(h), PRI_ARRIVE, "arr_status_c", h, v, v in self.R_revoked)
            return
        if m == "c1":
            c["gen"] = self.gen[("t", x)]
        elif m == "d":
            c["gen"] = self.gen[("s", x // self.TPS)]
        elif m == "c2" and v in self.pp_issued:
            host.known_pp.add(v)
        dec, reason, need = self.evaluate(h, ci, now)
        if dec == "hold":
            c["entered_hold"] = True
            host.held[ci] = True
            self.push(now + self.Delta, PRI_TIMEOUT, "timeout", h, ci)
            self.trigger(h, now, need, None)
        else:
            self.finalize(h, ci, now, dec, reason)

    def ev_timeout(self, now, h, ci):
        host = self.H[h]
        if ci in host.held:
            del host.held[ci]
            self.finalize(h, ci, now, "reject", "timeout")

    def ev_periodic(self, now, h):
        chan = {"P": "cert", "b": "tuf", "c1": "crl", "c2": "crl", "d": "crl",
                "P_sig": "cert", "b_plus": "tuf",
                "P_fix": "cert"}[self.m]                                          # P7-E020 (= P7-E017)
        self.send(h, chan, now, False)

    def ev_requery(self, now, h, chan):
        self.H[h].chan[chan][1] = False
        self.process_holds(h, now, None)

    def run(self):
        self.setup()
        disp = {
            "revoke": self.ev_revoke, "reissue": self.ev_reissue, "register": self.ev_register,
            "sign": self.ev_sign, "arr_cert": self.arr_cert, "arr_ts": self.arr_ts,
            "arr_snap": self.arr_snap, "arr_targets": self.arr_targets, "arr_crl": self.arr_crl,
            "arr_pp": self.arr_pp, "arr_status": self.arr_status, "periodic": self.ev_periodic,
            "requery": self.ev_requery, "call": self.ev_call, "timeout": self.ev_timeout,
            "arr_status_c": self.arr_status_c, "arr_range": self.arr_range,
        }
        while self.heap:
            t, _pri, _s, kind, args = heapq.heappop(self.heap)
            disp[kind](t, *args)
        undecided = sum(1 for h in range(self.NH) for c in self.calls[h] if "dec" not in c)
        if undecided:
            raise RuntimeError("undecided calls: %d" % undecided)
        q_total = sum(self.cnt[k] for k in Q_COMPONENTS)
        v_total = sum(self.cnt[k] for k in V_COMPONENTS)
        out = {
            "calls": self.m_calls, "normal": self.m_normal, "normal_err": self.m_err,
            "normal_err_block": self.m_err_block, "normal_err_timeout": self.m_err_timeout,
            "upd_normal": self.m_upd, "upd_err": self.m_upd_err,
            "sib_normal": self.m_sib, "sib_err": self.m_sib_err,
            "revoked_calls": self.m_revcalls, "revoked_allowed": self.m_rev_allowed,
            "N1_run": max(self.n1) if self.n1 else 0,
            "n1_events": ";".join(str(x) for x in self.n1),
            "q_total": q_total, "v_total": v_total, "messages": 2 * q_total,
            "held": self.m_held, "wrongful_rev_blocks": self.wrongful,
            "ev_calls": self.ev_calls, "ev_allowed": self.ev_allowed,
            "ev_window_run": max(self.ev_win) if self.ev_win else 0,
            "ev_windows": ";".join(str(x) for x in self.ev_win),
            "catchup_queries": self.cu_q, "catchup_certs": self.cu_v,
        }
        for k in Q_COMPONENTS + V_COMPONENTS:
            out[k] = self.cnt[k]
        out["_hold_hist"] = self.hold_hist
        out["_x_v_toolsig_init"] = self.v_toolsig_init
        out["_x_n3min_count"] = self.n3min_count()
        out["_x_n1_list"] = list(self.n1)
        out["_x_n1_at"] = self.n1_at
        out["_x_cert_sizes"] = list(self.cert_sizes) if self.m in ("P", "P_sig", "P_od") else None
        return out

    def n3min_count(self):
        """N3-min (7절 auxiliary, kept only for the results_extra.csv regression format; not summarised).
        E005: periodic sends are counted at their true send time (C-E06); theta = 0 gives the E003 value."""
        m, L, T, warm = self.m, self.L, self.T, self.warm
        if m in ("P", "P_sig", "P_fix"):                                     # P7-E020 (= P7-E017): + P_fix
            n = 0
            tmax = max(self.theta) if self.theta else 0
            k = 0
            while k * L - tmax < T:
                for h in range(self.NH):
                    ts = k * L - self.theta[h]
                    if 0 <= ts < T and ts >= warm:
                        n += 1
                k += 1
            return 2 * n
        if m in ("b", "b_plus", "c1", "c2", "d"):
            per = 6 if m in ("b", "b_plus") else 2
            n = 0
            for h in range(self.NH):
                t = self.H[h].phase - self.theta[h]
                while t < T:
                    if t >= warm and t >= 0:
                        n += 1
                    t += L
            return per * n
        if m == "a":
            return 2 * sum(1 for h in range(self.NH) for c in self.calls[h] if c["t"] >= warm)
        if m in ("a_cache", "P_od"):
            return None
        raise ValueError(m)


# ------------------------------------------------------------------ driver
def run_task(task):
    setname, cell, method, seed, cp, W, fmt = task
    attempts = 0
    errs = []
    while attempts < 2:            # 7절 / B02 8절: same-seed rerun once, then missing
        attempts += 1
        try:
            wl = gen_workload(seed, W, cp)
            theta = host_offsets(seed, cp, fmt)
            res = Sim(method, cp, wl, seed, theta).run()
            res["attempts"] = attempts
            res["status"] = "ok"
            res["_x_theta"] = theta
            res["_x_revs"] = [{"tau": rv["tau"], "tool": rv["tool"], "v": rv["v"]} for rv in wl["revs"]]
            return (setname, cell, method, seed, res, errs)
        except Exception:
            errs.append(traceback.format_exc())
    return (setname, cell, method, seed, {"status": "missing", "attempts": attempts}, errs)


VARS = ["servers", "tools_per_server", "hosts", "n_revocations", "burst", "sigma"]


def build_cells(cfg):
    """C00 = base point; then one variable at a time, non-base values in config order (README C-E01)."""
    W = cfg["workload"]
    b = cfg["base"]
    common = {"T": W["T"], "warm": cfg["warmup_end"], "Delta": cfg["Delta"], "rho": cfg["rho"],
              "burst_size": cfg["burst_size"]}
    cells = {}
    meta = {}
    base = dict(common); base.update(b)
    cells[("e005", "C00")] = base
    meta["C00"] = ("base", "base")
    n = 0
    for var in VARS:
        for val in cfg["sweep"][var]:
            if val == b[var]:
                continue
            n += 1
            cid = "C%02d" % n
            cp = dict(base); cp[var] = val
            cells[("e005", cid)] = cp
            meta[cid] = (var, val)
    return cells, meta


def pct(hist, q):
    tot = sum(hist.values())
    if tot == 0:
        return ""
    need = q * tot
    acc = 0
    for k in sorted(hist):
        acc += hist[k]
        if acc >= need:
            return k
    return max(hist)


RES_COLS = ["set", "cell", "L", "d", "g", "r", "p_late", "dist", "method", "sub", "seed", "status", "attempts",
            "calls", "normal", "normal_err", "normal_err_block", "normal_err_timeout",
            "upd_normal", "upd_err", "sib_normal", "sib_err", "revoked_calls", "revoked_allowed",
            "N1_run", "n1_events", "q_total", "v_total", "messages"] + Q_COMPONENTS + V_COMPONENTS + \
           ["held", "wrongful_rev_blocks", "ev_calls", "ev_allowed", "ev_window_run", "ev_windows"]
CU_COLS = ["catchup_queries", "catchup_certs"]
E5_COLS = ["var", "val", "servers", "tools_per_server", "hosts", "n_revocations", "burst", "sigma",
           "host_offsets", "cert_count", "cert_dlog_total", "cert_dlog_max", "cert_dlog_sizes"]
RES_COLS_E5 = RES_COLS + CU_COLS + E5_COLS
EXTRA_COLS = ["set", "cell", "method", "sub", "seed", "status", "v_toolsig_init", "n3_full_count",
              "n3_core_count", "n3_min_count"]


def ms(method):
    return ("c" if method in ("c1", "c2") else method), (method if method in ("c1", "c2") else "-")


def result_row(cells, r, setname=None, cid=None):
    """Row in the P7-E002/E003 format (same columns, same formatting)."""
    sn, c0, method, seed, res, errs = r
    cp = cells[(sn, c0)]
    meth, sub = ms(method)
    row = [setname or sn, cid or c0, cp["L"], cp["d"], cp["g"], cp["r"], cp["p_late"], cp["dist"], meth, sub, seed,
           res["status"], res["attempts"]]
    row += [res.get(c, "") for c in RES_COLS[len(row):]]
    return row


def result_row_b(cells, r, setname=None, cid=None):
    """P7-E004b results.csv row format: E003-format row + catch-up counters."""
    res = r[4]
    return result_row(cells, r, setname, cid) + [res.get(c, "") for c in CU_COLS]


def result_row_e5(cells, meta, r):
    sn, c0, method, seed, res, errs = r
    cp = cells[(sn, c0)]
    var, val = meta[c0]
    cs = res.get("_x_cert_sizes")
    th = res.get("_x_theta")
    row = result_row_b(cells, r) + [var, val, cp["servers"], cp["tools_per_server"], cp["hosts"],
                                    cp["n_revocations"], cp["burst"], cp["sigma"],
                                    "" if th is None or cp["sigma"] == 0 else ";".join(str(x) for x in th)]
    if cs is None:
        row += ["", "", "", ""]
    else:
        row += [len(cs), sum(cs), max(cs) if cs else "", ";".join(str(x) for x in cs)]
    return row


def extra_row(r, setname=None, cid=None):
    sn, c0, method, seed, res, errs = r
    meth, sub = ms(method)
    if res["status"] == "ok":
        full = res["q_total"] + res["v_total"]
        n3m = res["_x_n3min_count"]
        return [setname or sn, cid or c0, meth, sub, seed, "ok", res["_x_v_toolsig_init"], full,
                full - res["v_toolsig"], "" if n3m is None else n3m]
    return [setname or sn, cid or c0, meth, sub, seed, res["status"], "", "", "", ""]


def csv_line(row):
    buf = io.StringIO()
    csv.writer(buf).writerow(row)
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=None)
    ap.add_argument("--seeds", default=None, help="smoke only: comma list overriding config seeds")
    ap.add_argument("--cells", default=None, help="smoke only: comma list of cell ids")
    args = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    cfg_path = args.config if os.path.isabs(args.config) else os.path.join(here, args.config)
    cfg = load_config(cfg_path)
    if args.seeds:
        cfg["seeds"] = [int(s) for s in args.seeds.split(",")]
    out = args.out or here
    os.makedirs(out, exist_ok=True)
    logf = open(os.path.join(out, "log.txt"), "w", encoding="utf-8")

    def log(msg):
        print(msg, flush=True)
        logf.write(msg + "\n")
        logf.flush()

    try:
        _main(cfg, cfg_path, here, out, args, log)
    except SystemExit:
        raise
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        raise
    finally:
        log("P7-E005 end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
        logf.close()


def _main(cfg, cfg_path, here, out, args, log):
    log("P7-E005 start %s (wall-clock bookkeeping only; not used by any metric)"
        % datetime.now().isoformat(timespec="seconds"))
    with open(os.path.abspath(__file__), "rb") as fh:
        log("run.py sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    with open(cfg_path, "rb") as fh:
        log("config.yaml sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    log("python %s" % sys.version.replace("\n", " "))
    if args.seeds or args.cells:
        log("SMOKE: seeds %s cells %s (not a design run)" % (args.seeds, args.cells))
    R = cfg["regression"]
    ref = {}
    for key in ("e003_results", "e003_results_extra", "e004b_results", "e004b_results_extra"):
        pth = os.path.normpath(os.path.join(here, R[key]))
        with open(pth, "rb") as fh:
            b = fh.read()
        sha = hashlib.sha256(b).hexdigest()
        log("%s sha256 %s (expected %s)" % (R[key], sha, R[key + "_sha256"]))
        if sha != R[key + "_sha256"]:
            log("STOP: regression input sha256 differs from config")
            sys.exit(3)
        ref[key] = b.decode("utf-8").splitlines(keepends=True)
    cells, meta = build_cells(cfg)
    if args.cells:
        keep = set(args.cells.split(","))
        cells = {k: v for k, v in cells.items() if k[1] in keep}
    W = cfg["workload"]
    fmt = cfg["skew_seed_format"]
    phase1, phase2 = [], []
    for (sn, cid), cp in cells.items():
        for m in cfg["methods"]:
            for s in cfg["seeds"]:
                t = (sn, cid, m, s, cp, W, fmt)
                (phase1 if cid == "C00" else phase2).append(t)
    log("cells %d: %s" % (len(cells), json.dumps({c: meta[c] for (_s, c) in sorted(cells)})))
    log("tasks %d (cells %d x methods %d x seeds %d); phase1 base cell %d, phase2 %d"
        % (len(phase1) + len(phase2), len(cells), len(cfg["methods"]), len(cfg["seeds"]), len(phase1), len(phase2)))
    results = []

    def run_batch(tasks, label):
        for i, t in enumerate(tasks):
            r = run_task(t)
            results.append(r)
            setname, cid, method, seed, res, errs = r
            for e in errs:
                log("ERROR %s %s %s seed %d attempt-failure:\n%s" % (setname, cid, method, seed, e))
            if (i + 1) % 300 == 0 or i + 1 == len(tasks):
                log("%s progress %d/%d (last %s %s seed %d; %s, wall-clock bookkeeping only)"
                    % (label, i + 1, len(tasks), cid, method, seed, datetime.now().isoformat(timespec="seconds")))

    run_batch(phase1, "phase1")
    reg = regression(cfg, cells, results, ref, out, log) if phase1 else {"ok": None}
    if reg["ok"] is False:
        log("REGRESSION FAIL -- continuing to report the difference (run invalid per 7절)")
    run_batch(phase2, "phase2")
    analyse(cfg, cells, meta, results, out, log, reg)


def regression(cfg, cells, results, ref, out, log):
    """Base cell C00 rows relabelled to P7-E003 G15 and P7-E004b S10, byte comparison (tolerance 0)."""
    R = cfg["regression"]

    def index(lines, kpos, setname, cell):
        mp = {}
        for ln in lines[1:]:
            f = next(csv.reader([ln]))
            if f[0] == setname and f[kpos[0]] == cell:
                mp[(f[kpos[1]], f[kpos[2]], int(f[kpos[3]]))] = ln
        return mp
    rows = []
    summ = {}
    ok_all = True
    for ref_name, setname, cell, methods, kres, kext, fmt_row in (
            ("P7-E003", R["e003_set"], R["e003_cell"], R["e003_methods"], "e003_results", "e003_results_extra",
             result_row),
            ("P7-E004b", R["e004b_set"], R["e004b_cell"], R["e004b_methods"], "e004b_results",
             "e004b_results_extra", result_row_b)):
        hdr_ok = ref[kext][0] == csv_line(EXTRA_COLS) and (
            ref[kres][0] == csv_line(RES_COLS) if fmt_row is result_row else ref[kres][0] == csv_line(RES_COLS + CU_COLS))
        e_res = index(ref[kres], (1, 8, 9, 10), setname, cell)
        e_ext = index(ref[kext], (1, 2, 3, 4), setname, cell)
        mine_res, mine_ext = {}, {}
        for r in results:
            sn, cid, method, seed, res, errs = r
            if cid != "C00" or method not in methods:
                continue
            meth, sub = ms(method)
            key = (meth, sub, seed)
            mine_res[key] = csv_line(fmt_row(cells, r, setname, cell))
            mine_ext[key] = csv_line(extra_row(r, setname, cell))
        order = sorted(mine_res)
        n_res = n_ext = 0
        for k in order:
            a = int(k in e_res and mine_res[k] == e_res[k])
            b = int(k in e_ext and mine_ext[k] == e_ext[k])
            n_res += a; n_ext += b
            rows.append([ref_name, setname, cell, "C00", k[0], k[1], k[2], a, b])
        blk_e = "".join(e_res.get(k, "") for k in order).encode("utf-8")
        blk_m = "".join(mine_res[k] for k in order).encode("utf-8")
        bxe = "".join(e_ext.get(k, "") for k in order).encode("utf-8")
        bxm = "".join(mine_ext[k] for k in order).encode("utf-8")
        n_expected = len(methods) * len(cfg["seeds"])
        ok = (hdr_ok and len(order) == n_expected and n_res == n_expected and n_ext == n_expected
              and blk_e == blk_m and bxe == bxm)
        ok_all = ok_all and ok
        summ[ref_name] = {"rows": len(order), "expected": n_expected, "results_identical": n_res,
                          "extra_identical": n_ext, "header_ok": hdr_ok,
                          "block_sha256_ref": hashlib.sha256(blk_e).hexdigest(),
                          "block_sha256_E005": hashlib.sha256(blk_m).hexdigest(),
                          "extra_sha256_ref": hashlib.sha256(bxe).hexdigest(),
                          "extra_sha256_E005": hashlib.sha256(bxm).hexdigest(),
                          "pass": ok}
        log("regression vs %s (%s %s, methods %s, seeds %d): rows %d, results identical %d, extra identical %d, "
            "header %s; block sha256 ref %s / E005 %s; extra ref %s / E005 %s -> %s"
            % (ref_name, setname, cell, methods, len(cfg["seeds"]), len(order), n_res, n_ext, hdr_ok,
               summ[ref_name]["block_sha256_ref"], summ[ref_name]["block_sha256_E005"],
               summ[ref_name]["extra_sha256_ref"], summ[ref_name]["extra_sha256_E005"], "PASS" if ok else "FAIL"))
    with open(os.path.join(out, "regression.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["reference", "ref_set", "ref_cell", "cell", "method", "sub", "seed", "results_byte_identical",
                    "extra_byte_identical"])
        for row in rows:
            w.writerow(row)
    return {"ok": ok_all, "by_ref": summ}


def analyse(cfg, cells, meta, results, out, log, reg):
    import numpy as np
    log("numpy %s (bootstrap only)" % np.__version__)
    seeds = sorted(cfg["seeds"])
    sidx = {s: i for i, s in enumerate(seeds)}
    cids = sorted(c for (_s, c) in cells)
    cp_of = {c: cells[("e005", c)] for c in cids}
    methods = cfg["methods"]
    results.sort(key=lambda r: (r[1], methods.index(r[2]), r[3]))

    n_fail_attempts = sum(len(r[5]) for r in results)
    n_missing = sum(1 for r in results if r[4]["status"] != "ok")
    with open(os.path.join(out, "results.csv"), "w", newline="", encoding="utf-8") as fh, \
            open(os.path.join(out, "results_extra.csv"), "w", newline="", encoding="utf-8") as fx:
        w = csv.writer(fh)
        w.writerow(RES_COLS_E5)
        wx = csv.writer(fx)
        wx.writerow(EXTRA_COLS)
        for r in results:
            w.writerow(result_row_e5(cells, meta, r))
            wx.writerow(extra_row(r))

    per = {}
    agg = {}
    alarm_events = []
    for (setname, cid, method, seed, res, errs) in results:
        a = agg.setdefault((cid, method), {"ok": 0, "missing": 0, "hist": {}, "n1max": 0, "n1ev": [], "sums": {},
                                           "cert_n": 0, "cert_tot": 0, "cert_max": None})
        if res["status"] != "ok":
            a["missing"] += 1
            continue
        a["ok"] += 1
        a["n1max"] = max(a["n1max"], res["N1_run"])
        a["n1ev"] += res["_x_n1_list"]
        for k, v in res.items():
            if isinstance(v, int) and not k.startswith("_") and k not in ("attempts", "N1_run", "ev_window_run"):
                a["sums"][k] = a["sums"].get(k, 0) + v
        a["sums"]["_vti"] = a["sums"].get("_vti", 0) + res["_x_v_toolsig_init"]
        for k, v in res["_hold_hist"].items():
            a["hist"][k] = a["hist"].get(k, 0) + v
        cs = res["_x_cert_sizes"]
        if cs is not None:
            a["cert_n"] += len(cs); a["cert_tot"] += sum(cs)
            if cs:
                a["cert_max"] = max(cs) if a["cert_max"] is None else max(a["cert_max"], max(cs))
        arr = per.setdefault((cid, method), np.zeros((len(seeds), 5), dtype=np.int64))
        full = res["q_total"] + res["v_total"]
        arr[sidx[seed]] = [res["normal_err"], res["normal"], full, full - res["v_toolsig"], res["calls"]]
        cp = cp_of[cid]
        nominal = cp["L"] + cp["d"] + cp["sigma"]
        if method == "P" and cp["p_late"] == 0:
            for i, n1 in enumerate(res["_x_n1_list"]):
                if n1 >= nominal:
                    alarm_events.append({"cell": cid, "var": meta[cid][0], "val": meta[cid][1], "seed": seed,
                                         "rev_index": i, "N1_event": n1, "nominal_L_d_sigma": nominal,
                                         "revocation": res["_x_revs"][i], "attribution": res["_x_n1_at"][i],
                                         "host_offsets": res["_x_theta"]})

    def ratio(x, y):
        return (x / y) if y else ""

    scols = ["set", "cell", "var", "val", "L", "d", "g", "r", "p_late", "dist", "servers", "tools_per_server",
             "hosts", "n_revocations", "burst", "sigma", "method", "sub", "seeds_ok", "seeds_missing",
             "N1", "N1_nominal_L_d_sigma", "N1_minus_nominal", "N1_ge_nominal", "N1_lt_L_plus_d",
             "N1_event_p50", "N1_event_p95", "N1_event_mean",
             "N2", "N2_num", "N2_den", "N2_upd", "N2_upd_den", "N2_sib", "N2_sib_den", "N2_block", "N2_timeout",
             "N3_full", "N3_core", "N3_queries_per1000", "N3_verifs_per1000", "messages_per1000"] + \
            [k + "_per1000" for k in Q_COMPONENTS + V_COMPONENTS] + \
            ["v_toolsig_init_per1000", "calls", "held", "hold_p50", "hold_p95", "hold_max", "wrongful_rev_blocks",
             "revoked_calls", "revoked_allowed", "catchup_queries", "catchup_certs",
             "cert_count", "cert_dlog_total", "cert_dlog_mean_per_epoch", "cert_dlog_max"]
    summary = {}
    with open(os.path.join(out, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(scols)
        for cid in cids:
            for method in methods:
                a = agg[(cid, method)]
                s = a["sums"]
                cp = cp_of[cid]
                calls = s.get("calls", 0)

                def p1(k, s=s, calls=calls):
                    return (1000.0 * s.get(k, 0) / calls) if calls else ""
                ev = sorted(a["n1ev"])
                meth, sub = ms(method)
                nominal = cp["L"] + cp["d"] + cp["sigma"]
                row = {
                    "set": "e005", "cell": cid, "var": meta[cid][0], "val": meta[cid][1],
                    "L": cp["L"], "d": cp["d"], "g": cp["g"], "r": cp["r"],
                    "p_late": cp["p_late"], "dist": cp["dist"], "servers": cp["servers"],
                    "tools_per_server": cp["tools_per_server"], "hosts": cp["hosts"],
                    "n_revocations": cp["n_revocations"], "burst": cp["burst"], "sigma": cp["sigma"],
                    "method": meth, "sub": sub, "seeds_ok": a["ok"], "seeds_missing": a["missing"],
                    "N1": a["n1max"], "N1_nominal_L_d_sigma": nominal, "N1_minus_nominal": a["n1max"] - nominal,
                    "N1_ge_nominal": int(a["n1max"] >= nominal),
                    "N1_lt_L_plus_d": int(a["n1max"] < cp["L"] + cp["d"]),
                    "N1_event_p50": ev[(len(ev) - 1) // 2] if ev else "",
                    "N1_event_p95": ev[max(0, math.ceil(0.95 * len(ev)) - 1)] if ev else "",
                    "N1_event_mean": (sum(ev) / len(ev)) if ev else "",
                    "N2": ratio(s.get("normal_err", 0), s.get("normal", 0)),
                    "N2_num": s.get("normal_err", 0), "N2_den": s.get("normal", 0),
                    "N2_upd": ratio(s.get("upd_err", 0), s.get("upd_normal", 0)),
                    "N2_upd_den": s.get("upd_normal", 0),
                    "N2_sib": ratio(s.get("sib_err", 0), s.get("sib_normal", 0)),
                    "N2_sib_den": s.get("sib_normal", 0),
                    "N2_block": s.get("normal_err_block", 0), "N2_timeout": s.get("normal_err_timeout", 0),
                    "N3_full": (1000.0 * (s.get("q_total", 0) + s.get("v_total", 0)) / calls) if calls else "",
                    "N3_core": (1000.0 * (s.get("q_total", 0) + s.get("v_total", 0) - s.get("v_toolsig", 0))
                                / calls) if calls else "",
                    "N3_queries_per1000": p1("q_total"), "N3_verifs_per1000": p1("v_total"),
                    "messages_per1000": p1("messages"),
                    "v_toolsig_init_per1000": p1("_vti"),
                    "calls": calls, "held": s.get("held", 0),
                    "hold_p50": pct(a["hist"], 0.5), "hold_p95": pct(a["hist"], 0.95),
                    "hold_max": max(a["hist"]) if a["hist"] else "",
                    "wrongful_rev_blocks": s.get("wrongful_rev_blocks", 0),
                    "revoked_calls": s.get("revoked_calls", 0), "revoked_allowed": s.get("revoked_allowed", 0),
                    "catchup_queries": s.get("catchup_queries", 0), "catchup_certs": s.get("catchup_certs", 0),
                    "cert_count": a["cert_n"] if a["cert_n"] else "",
                    "cert_dlog_total": a["cert_tot"] if a["cert_n"] else "",
                    "cert_dlog_mean_per_epoch": (a["cert_tot"] / a["cert_n"]) if a["cert_n"] else "",
                    "cert_dlog_max": a["cert_max"] if a["cert_max"] is not None else "",
                }
                for k in Q_COMPONENTS + V_COMPONENTS:
                    row[k + "_per1000"] = p1(k)
                summary[(cid, method)] = row
                w.writerow([row[c] for c in scols])

    # ---- seed-level bootstrap (7절), same construction as E003 README E-06 (100 seeds here)
    BS = cfg["bootstrap"]
    brng = random.Random(BS["seed"])
    nS = len(seeds)
    C = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            C[b, brng.randrange(nS)] += 1
    q_lo, q_hi = BS["ci_low_pct"], BS["ci_high_pct"]
    cis = {}
    with open(os.path.join(out, "ci.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "var", "val", "method", "metric", "point", "ci_lo", "ci_hi"])
        for cid in cids:
            for m in methods:
                arr = per.get((cid, m))
                ok = arr is not None and not agg[(cid, m)]["missing"]
                if ok:
                    Sm = C @ arr
                    with np.errstate(divide="ignore", invalid="ignore"):
                        bs = {"N2": Sm[:, 0] / Sm[:, 1], "N3_full": 1000.0 * Sm[:, 2] / Sm[:, 4],
                              "N3_core": 1000.0 * Sm[:, 3] / Sm[:, 4]}
                for met in ("N2", "N3_full", "N3_core"):
                    if ok:
                        lo, hi = np.percentile(bs[met], [q_lo, q_hi])
                        lo, hi = float(lo), float(hi)
                    else:
                        lo, hi = "", ""
                    cis[(cid, m, met)] = (lo, hi)
                    w.writerow([cid, meta[cid][0], meta[cid][1], m, met, summary[(cid, m)][met], lo, hi])

    # ---- invariants (7절) and the design alarm (8절 P7-E005 row)
    inv = []
    for c in cids:
        cp = cp_of[c]
        if cp["p_late"] == 0:
            n1 = summary[(c, "P")]["N1"]
            if cp["sigma"] == 0:
                inv.append(("P N1 < L+d (sync cell, sigma 0)", c, n1, cp["L"] + cp["d"], n1 < cp["L"] + cp["d"]))
            nom = cp["L"] + cp["d"] + cp["sigma"]
            inv.append(("ALARM check: P N1 < L+d+sigma (sync cell)", c, n1, nom, n1 < nom))
        for m in methods:
            if m in ("c1", "d"):
                continue
            wr = summary[(c, m)]["wrongful_rev_blocks"]
            inv.append(("wrongful revocation blocks = 0 (methods other than c1, d)", "%s/%s" % (c, m), wr, 0,
                        wr == 0))
    for ref_name, rs in reg.get("by_ref", {}).items():
        inv.append(("regression vs %s byte-identical" % ref_name, "C00", "PASS" if rs["pass"] else "FAIL", "PASS",
                    rs["pass"]))
    with open(os.path.join(out, "invariants.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "where", "value", "bound", "pass"])
        for r in inv:
            w.writerow(list(r[:4]) + [int(r[4])])
    inv_fail = [r for r in inv if not r[4]]
    log("invariants: %d checks, %d fail" % (len(inv), len(inv_fail)))
    for r in inv_fail:
        log("INVARIANT FAIL %s" % (r,))
    alarm_cells = sorted(set(e["cell"] for e in alarm_events))
    if alarm_events:
        for c in alarm_cells:
            evs = sorted([e for e in alarm_events if e["cell"] == c], key=lambda e: (e["seed"], e["rev_index"]))
            with open(os.path.join(out, "alarm_%s.json" % c), "w", encoding="utf-8") as fh:
                json.dump({"rule": "design 8절 P7-E005: sync cell, P N1 >= L + d + sigma",
                           "cell_params": cp_of[c], "minimal_trace_first_event": evs[0],
                           "n_events": len(evs), "all_events": evs}, fh, ensure_ascii=False, indent=1)
        log("ALARM: P N1 >= L+d+sigma in sync cells %s (%d events); traces alarm_<cell>.json"
            % (alarm_cells, len(alarm_events)))
    else:
        log("alarm: none (P N1 < L+d+sigma in every sync cell)")

    # ---- figure data (pgfplots): one file per variable, rows = values incl. base
    fm = [("P", "P"), ("acache", "a_cache"), ("bplus", "b_plus"), ("cone", "c1"), ("ctwo", "c2"), ("d", "d")]
    base_id = "C00"
    for var in VARS:
        ids = [base_id] + [c for c in cids if meta[c][0] == var]
        vals = [(cfg["base"][var], base_id)] + [(meta[c][1], c) for c in cids if meta[c][0] == var]
        order_vals = cfg["sweep"][var]
        vals.sort(key=lambda x: order_vals.index(x[0]))
        hdr = ["value", "value_index", "N1_nominal"]
        for nm, _m in fm:
            hdr += ["N1_%s" % nm, "N2_%s" % nm, "N3full_%s" % nm, "N3full_%s_lo" % nm, "N3full_%s_hi" % nm,
                    "N3core_%s" % nm]
        hdr += ["certmean_P", "certmax_P"]
        with open(os.path.join(out, "fig_%s.csv" % var), "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(hdr)
            for idx, (val, c) in enumerate(vals):
                row = [val, idx, summary[(c, "P")]["N1_nominal_L_d_sigma"]]
                for _nm, m in fm:
                    s = summary[(c, m)]
                    lo, hi = cis[(c, m, "N3_full")]
                    row += [s["N1"], s["N2"], s["N3_full"], lo, hi, s["N3_core"]]
                row += [summary[(c, "P")]["cert_dlog_mean_per_epoch"], summary[(c, "P")]["cert_dlog_max"]]
                w.writerow(row)

    vj = {"run_id": cfg["run_id"], "verdict": "none (report only, design 8절 P7-E005 row)",
          "alarm": bool(alarm_events), "alarm_cells": alarm_cells, "alarm_events": len(alarm_events),
          "regression": reg, "invariant_checks": len(inv), "invariant_failures": len(inv_fail),
          "attempt_failures": n_fail_attempts, "missing_runs": n_missing,
          "runs": len(results), "cells": {c: list(meta[c]) for c in cids}}
    with open(os.path.join(out, "status.json"), "w", encoding="utf-8") as fh:
        json.dump(vj, fh, ensure_ascii=False, indent=1)
    log("attempt failures %d, missing runs %d, runs %d" % (n_fail_attempts, n_missing, len(results)))
    write_report(cfg, cids, meta, cp_of, summary, cis, vj, inv_fail, out)


def write_report(cfg, cids, meta, cp_of, summary, cis, vj, inv_fail, out):
    """report.md generated from computed values (no hand-written numbers, no verdict)."""
    methods = cfg["methods"]
    lab = cfg["method_labels"]
    L = []
    if vj["alarm"]:
        L.append("**경보**: 동기 칸에서 P N1 ≥ L + d + σ — 칸 %s, 사건 %d건. 최소 대본 `alarm_<칸>.json`.\n"
                 % (vj["alarm_cells"], vj["alarm_events"]))
    L.append("# P7-E005 요약 (run.py가 생성 — 손으로 적은 수치 없음, 판정 없음)\n")
    L.append("설계서 `02_설계.md` v1.1 8절 P7-E005 행(보고용). 기준점 = B02 S-base. 시드 1–%d 합산. "
             "출처 파일: `summary.csv` · `ci.csv` · `fig_<변수>.csv` · `regression.csv` · `invariants.csv` · `status.json`.\n"
             % len(cfg["seeds"]))
    L.append("## ⓪ 점검\n")
    reg = vj["regression"]
    for k, v in reg.get("by_ref", {}).items():
        L.append("- 회귀 vs %s: %s (행 %d/%d, results 동일 %d, extra 동일 %d)"
                 % (k, "PASS" if v["pass"] else "FAIL", v["rows"], v["expected"], v["results_identical"],
                    v["extra_identical"]))
    L.append("- 경보(P N1 ≥ L + d + σ, 동기 칸): %s" % ("있음 %s" % vj["alarm_cells"] if vj["alarm"] else "없음"))
    L.append("- 불변식 %d건 중 위반 %d · 시도 실패 %d · 결측 %d · 실행 %d"
             % (vj["invariant_checks"], vj["invariant_failures"], vj["attempt_failures"], vj["missing_runs"],
                vj["runs"]))
    for r in inv_fail:
        L.append("  - 위반: %s" % (r,))
    L.append("")
    names = {"servers": "서버 수", "tools_per_server": "도구/서버", "hosts": "호스트 수",
             "n_revocations": "철회/실행", "burst": "같은 서버 연쇄 철회(버스트)", "sigma": "시계 오차 σ"}
    for n, var in enumerate(VARS, 1):
        vals = [(cfg["base"][var], "C00")] + [(meta[c][1], c) for c in cids if meta[c][0] == var]
        vals.sort(key=lambda x: cfg["sweep"][var].index(x[0]))
        L.append("## %d. %s (기준점 값 %s)\n" % (n, names[var], cfg["base"][var]))
        L.append("| 값 | 칸 | 방식 | N1 | L+d+σ | N1 p95(사건) | N2 [95%% CI] | N3-full [95%% CI] | N3-core | 인증서 Δlog 평균/에폭 | 최대 |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|")
        for val, c in vals:
            for m in methods:
                s = summary[(c, m)]
                n2lo, n2hi = cis[(c, m, "N2")]
                n3lo, n3hi = cis[(c, m, "N3_full")]

                def f(x, p):
                    return ("%." + str(p) + "f") % x if isinstance(x, float) else str(x)
                L.append("| %s | %s | %s | %s | %s | %s | %s [%s, %s] | %s [%s, %s] | %s | %s | %s |"
                         % (val, c, lab[m], s["N1"], s["N1_nominal_L_d_sigma"], s["N1_event_p95"],
                            f(s["N2"], 6), f(n2lo, 6), f(n2hi, 6), f(s["N3_full"], 3), f(n3lo, 3), f(n3hi, 3),
                            f(s["N3_core"], 3), f(s["cert_dlog_mean_per_epoch"], 4) if s["cert_dlog_mean_per_epoch"] != "" else "—",
                            s["cert_dlog_max"] if s["cert_dlog_max"] != "" else "—"))
        L.append("")
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
