#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E026 (01_B06_사전등록.md v1.2 9-1절, T4, D-P7M-5 = B): worst-case fixed clock offset for CallGate.
Copy of P7-E005/run.py (sha256 436997a13c8692cd4fbbf1bc6493b70c1385c281fcc55bb67d148665ec66017f) with the
three changes allowed by 9-1절 (every changed simulator line is tagged "P7-E026"):
  1. method P_fix = the P_fix lines of P7-E017 run_py_vs_E004b.diff (k*(now), held calls re-judged);
     with a clock offset the judgement time is the host clock now + theta_h (9-1절: k*(now + theta_h));
  2. method e = the (e) items of P7-E016 sims/sim_e016_vs_e004b.diff (host ek/eclist, CRL signing, ecrl
     channel, arr_ecrl, evaluate branch); host clock: expiry now + theta_h >= ek*L + L + d, periodic CRL
     fetch at host clock kL (true time kL - theta_h), as E005 C-E06 1-2;
  3. offset model "fixed": every host theta_h = sign * sigma (registry clock = reference 0); the E005
     "uniform" model is kept for the regression.
The driver / analysis below the simulator is new (E026 cells, conditions, regression, metrics); the per-call
decision difference is computed after Sim.run() from self.calls (no change to the decision path).
P7-E005 docstring follows.
P7-E005: scale, multiple-revocation and clock-skew sweep (report only, no verdict).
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

METHODS = ["P", "a_cache", "b_plus", "c1", "c2", "d"]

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
               for _ in range(W["n_updates"])]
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
    if cp.get("offset_model", "uniform") == "fixed":                  # P7-E026 (9-1절 change 3)
        return [cp["theta_sign"] * s] * cp["hosts"]                  # P7-E026: all hosts +sigma or -sigma
    return [random.Random(fmt % (seed, h)).randint(-s, s) for h in range(cp["hosts"])]


# --------------------------------------------------------------- simulator
class Host:
    __slots__ = ("k", "clist", "ts_ver", "ts_sign", "targets_ver", "targets",
                 "crl", "crl_sent", "crl_recv", "verified", "known_pp", "held",
                 "chan", "phase", "acache", "apend", "cu", "cbuf",
                 "ek", "eclist")                                   # P7-E026 (from P7-E016): (e) held CRL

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
        self.ek = -1         # P7-E026 (from P7-E016 (e), E12-01): number k of the held CRL_k (-1 = none)
        self.eclist = frozenset()   # P7-E026 (from P7-E016 (e)): revoked definition set of the held CRL_k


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
        self.ecrls = {}; self.ecrl_latest = -1   # P7-E026 (from P7-E016 (e), E12-01): k -> cumulative revoked set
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
                        "P_fix": {"fresh": "cert"}, "e": {"fresh": "ecrl"}}[method]   # P7-E026 (E017 P_fix, E016 e)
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
        if m in ("P", "b", "P_sig", "b_plus", "P_od", "P_fix", "e"):      # P7-E026: + P_fix (E017), e (E016)
            k = 0
            while k * L < T:
                self.push(k * L, PRI_SIGN, "sign", k)
                k += 1
        if m in ("P", "P_sig", "P_fix", "e"):                              # P7-E026: + P_fix, e (host clock kL, C-E06 2)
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
        if self.m in ("P", "P_sig", "P_od", "P_fix"):                     # P7-E026: + P_fix (E017)
            cur = frozenset(self.R_revoked.keys())
            delta = cur - self.signed_set
            self.certs[k] = (delta, k - 1)
            self.cert_sizes.append(len(delta))
            self.signed_set = cur
            self.cert_latest = k
        elif self.m in ("b", "b_plus"):
            self.ts_ver += 1; self.ts_sign = now
        elif self.m == "e":                                                # P7-E026 (from P7-E016, E12-01)
            # CRL_k = cumulative revoked definition hashes, issued kL, expires kL + L + d     # P7-E026
            self.ecrls[k] = frozenset(self.R_revoked.keys())                # P7-E026
            self.ecrl_latest = k                                            # P7-E026

    # ---- queries
    def send(self, h, chan, now, od):
        host = self.H[h]
        if od:
            host.chan[chan][0] = True
        if chan == "cert":
            self.q("q_cert", now)
            k = self.cert_latest
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_cert", h, od, k)
        elif chan == "ecrl":                                                # P7-E026 (from P7-E016, E12-01)
            # response = latest CRL issued by R at the send time            # P7-E026
            self.q("q_crl", now)                                            # P7-E026
            k = self.ecrl_latest                                            # P7-E026
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_ecrl", h, od, k, self.ecrls[k])   # P7-E026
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

    def arr_ecrl(self, now, h, od, k, clist):                               # P7-E026 (from P7-E016)
        """P7-E016 (e) (E12-01): verify; keep the CRL only if its number is larger; then re-evaluate holds."""
        host = self.H[h]                                                    # P7-E026
        self.ver("v_crl", now)                                              # P7-E026
        if k > host.ek:                                                     # P7-E026
            host.ek = k; host.eclist = clist                                # P7-E026
        if od:                                                              # P7-E026
            host.chan["ecrl"][0] = False                                    # P7-E026
        self.process_holds(h, now, "ecrl" if od else None)                  # P7-E026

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
        if m in ("P", "P_sig", "P_od", "P_fix"):                               # P7-E026: + P_fix (E017)
            # E005 C-E06: host clock reading of the call time; P7-E026 (E017 E13-01): P_fix uses the host
            # clock at the judgement time, k*(now + theta_h) (9-1절)
            t = (now if m == "P_fix" else c["t"]) + self.theta[h]              # P7-E026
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
        if m == "e":                                                        # P7-E026 (from P7-E016, E12-01)
            # freshness judged at evaluation time; issued-time expiry kL + L + d read on the host clock
            # now + theta_h (9-1절 change 2, E005 C-E06 1)                    # P7-E026
            if host.ek < 0:                                                 # P7-E026
                return "hold", None, {"fresh"}                              # P7-E026
            if now + self.theta[h] >= host.ek * self.L + self.L + self.d:   # P7-E026
                return "hold", None, {"fresh"}                              # P7-E026
            if v in host.eclist:                                            # P7-E026
                return "block", "rev", None                                 # P7-E026
            return "allow", None, None                                      # P7-E026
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
                "P_fix": "cert", "e": "ecrl"}[self.m]                      # P7-E026 (E017, E016)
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
            "arr_ecrl": self.arr_ecrl,                                     # P7-E026 (from P7-E016)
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
        if m in ("P", "P_sig", "P_fix", "e"):                              # P7-E026: + P_fix, e (E017, E016)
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




# ===================================================================== P7-E026 driver (new code)
# Everything below is new for P7-E026 (cells, conditions, regression, metrics). The simulator above is the
# E005 copy with the 9-1절 changes 1-3 only. Per-call decision records are read from Sim.calls after run().
RANK_NAMES = {0: "allow_immediate", 1: "allow_after_hold", 2: "block_or_reject"}
E026_COLS = ["cond", "offset_model", "theta", "n_compared", "add_allow", "add_allow_stale", "add_hold_deny"] + \
            ["tr_%d%d" % (a, b) for a in range(3) for b in range(3)]
RES_COLS_E26 = RES_COLS_E5 + E026_COLS


def call_record(sim):
    """README E26-04: per call with t >= warm, in (host, call index) order: rank 0 = allowed without hold,
    1 = allowed after hold, 2 = blocked or rejected (timeout); stale = allowed while its definition was
    revoked at the decision time (tau <= at; revoke events run first in a tick, PRI_REVOKE)."""
    ranks = bytearray()
    stale = bytearray()
    for h in range(sim.NH):
        for c in sim.calls[h]:
            if c["t"] < sim.warm:
                continue
            if c["dec"] == "allow":
                ranks.append(1 if c.get("entered_hold") else 0)
                rv = sim.R_revoked.get(c["v"])
                stale.append(1 if (rv is not None and rv[0] <= c["at"]) else 0)
            else:
                ranks.append(2)
                stale.append(0)
    return bytes(ranks), bytes(stale)


def run_task_e026(method, seed, cp, W, fmt):
    """Same retry rule as E005 run_task (7절 / 0절: same input once more, then missing)."""
    attempts = 0
    errs = []
    while attempts < 2:
        attempts += 1
        try:
            wl = gen_workload(seed, W, cp)
            theta = host_offsets(seed, cp, fmt)
            sim = Sim(method, cp, wl, seed, theta)
            res = sim.run()
            res["attempts"] = attempts
            res["status"] = "ok"
            res["_x_theta"] = theta
            res["_x_revs"] = [{"tau": rv["tau"], "tool": rv["tool"], "v": rv["v"]} for rv in wl["revs"]]
            res["_x_rec"] = call_record(sim)
            return res, errs
        except Exception:
            errs.append(traceback.format_exc())
    return {"status": "missing", "attempts": attempts}, errs


def first_ok(res):
    """0절 W7: only first-attempt successes enter the main values."""
    return res["status"] == "ok" and res["attempts"] == 1


def decision_diff(base, other):
    """README E26-04: pair calls of the same seed with the sigma = 0 run."""
    rb, sb = base["_x_rec"]
    ro, so = other["_x_rec"]
    if len(rb) != len(ro):
        raise RuntimeError("call lists differ in length: %d vs %d" % (len(rb), len(ro)))
    tr = [[0] * 3 for _ in range(3)]
    add_allow = add_allow_stale = add_hold = 0
    for i in range(len(rb)):
        a, b = rb[i], ro[i]
        tr[a][b] += 1
        if b < a:
            add_allow += 1
            if so[i]:
                add_allow_stale += 1
        elif b > a:
            add_hold += 1
    d = {"n_compared": len(rb), "add_allow": add_allow, "add_allow_stale": add_allow_stale,
         "add_hold_deny": add_hold}
    for a in range(3):
        for b in range(3):
            d["tr_%d%d" % (a, b)] = tr[a][b]
    return d


def run_group(g):
    """One (cell, method, seed): all conditions in config order (sigma = 0 first), then the decision diff."""
    cid, method, seed, cps, conds, W, fmt = g
    out = {}
    for cond in conds:
        out[cond] = run_task_e026(method, seed, cps[cond], W, fmt)
    diffs = {}
    base = out[conds[0]][0]
    for cond in conds[1:]:
        o = out[cond][0]
        diffs[cond] = decision_diff(base, o) if (first_ok(base) and first_ok(o)) else None
    for cond in conds:
        out[cond][0].pop("_x_rec", None)
    return cid, method, seed, out, diffs


def run_reg_task(t):
    """Regression run in the E005 cell exactly as E005 run_task (uniform offsets)."""
    sn, cid, method, seed, cp, W, fmt = t
    res, errs = run_task_e026(method, seed, cp, W, fmt)
    res.pop("_x_rec", None)
    return (sn, cid, method, seed, res, errs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=None)
    ap.add_argument("--seeds", default=None, help="smoke only: comma list overriding config seeds")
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

    code = 0
    try:
        code = _main(cfg, cfg_path, here, out, args, log)
    except SystemExit:
        raise
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        raise
    finally:
        log("P7-E026 end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
        logf.close()
    sys.exit(code)


def read_ref(here, R, key, log):
    pth = os.path.normpath(os.path.join(here, R[key]))
    with open(pth, "rb") as fh:
        b = fh.read()
    sha = hashlib.sha256(b).hexdigest()
    log("%s sha256 %s (expected %s)" % (R[key], sha, R[key + "_sha256"]))
    if sha != R[key + "_sha256"]:
        return None
    return b


def index_lines(lines, kpos, setname, cells, method):
    """key (cell, seed) -> raw csv line, for rows of one set / method."""
    mp = {}
    for ln in lines[1:]:
        f = next(csv.reader([ln]))
        if f[0] == setname and f[kpos[0]] in cells and f[kpos[1]] == method:
            mp[(f[kpos[0]], int(f[kpos[2]]))] = ln
    return mp


def compare_block(name, mine_res, mine_ext, ref_res, ref_ext, n_expected, rows, log):
    """Byte comparison, tolerance 0. mine_*: key -> csv line."""
    order = sorted(mine_res)
    n_res = n_ext = 0
    for k in order:
        a = int(k in ref_res and mine_res[k] == ref_res[k])
        b = int(k in ref_ext and mine_ext[k] == ref_ext[k])
        n_res += a; n_ext += b
        rows.append([name, k[0], k[1], a, b])
    blk_r = hashlib.sha256("".join(ref_res.get(k, "") for k in order).encode("utf-8")).hexdigest()
    blk_m = hashlib.sha256("".join(mine_res[k] for k in order).encode("utf-8")).hexdigest()
    bxr = hashlib.sha256("".join(ref_ext.get(k, "") for k in order).encode("utf-8")).hexdigest()
    bxm = hashlib.sha256("".join(mine_ext[k] for k in order).encode("utf-8")).hexdigest()
    ok = len(order) == n_expected and n_res == n_expected and n_ext == n_expected and blk_r == blk_m and bxr == bxm
    log("regression %s: rows %d (expected %d), results identical %d, extra identical %d; block sha256 ref %s / "
        "E026 %s; extra ref %s / E026 %s -> %s" % (name, len(order), n_expected, n_res, n_ext, blk_r, blk_m, bxr, bxm,
                                                  "PASS" if ok else "FAIL"))
    return {"rows": len(order), "expected": n_expected, "results_identical": n_res, "extra_identical": n_ext,
            "block_sha256_ref": blk_r, "block_sha256_E026": blk_m, "extra_sha256_ref": bxr,
            "extra_sha256_E026": bxm, "pass": ok}


def e026_cells(cfg):
    """Cells x conditions (README E26-01)."""
    W = cfg["workload"]
    common = {"T": W["T"], "warm": cfg["warmup_end"], "Delta": cfg["Delta"], "rho": cfg["rho"],
              "burst_size": cfg["burst_size"]}
    cps = {}
    for cell in cfg["cells"]:
        for cond in cfg["conditions"]:
            cp = dict(common)
            cp.update(cfg["base"])
            cp.update(cell["params"])
            cp["sigma"] = cond["sigma"]
            cp["offset_model"] = cfg["offset_model"]
            cp["theta_sign"] = cond["sign"]
            cps[(cell["id"], cond["id"])] = cp
    return cps


def _main(cfg, cfg_path, here, out, args, log):
    from multiprocessing import Pool
    log("P7-E026 start %s (wall-clock bookkeeping only; not used by any metric)"
        % datetime.now().isoformat(timespec="seconds"))
    with open(os.path.abspath(__file__), "rb") as fh:
        log("run.py sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    with open(cfg_path, "rb") as fh:
        log("config.yaml sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    log("python %s" % sys.version.replace("\n", " "))
    if args.seeds:
        log("SMOKE: seeds %s (not a design run)" % args.seeds)
    R = cfg["regression"]
    ref = {}
    for key in ("e005_config", "e005_results", "e005_results_extra", "e017_results", "e017_results_extra"):
        b = read_ref(here, R, key, log)
        if b is None:
            log("STOP: regression input sha256 differs from config (harness invalid)")
            write_status(out, {"run_id": cfg["run_id"], "state": "invalid: input sha256"})
            return 3
        ref[key] = b.decode("utf-8").splitlines(keepends=True)
    seeds = sorted(cfg["seeds"])
    W = cfg["workload"]
    fmt = cfg["skew_seed_format"]
    workers = cfg["workers"]
    status = {"run_id": cfg["run_id"], "state": "running", "regression": {}}
    reg_rows = []

    # ---- phase R: E005 C00 / C09 / C10, method P, seeds 1-100 (uniform model, E005 cells) -- 300 runs
    e5cfg = json.loads("".join(ln for ln in ref["e005_config"] if not ln.lstrip().startswith("#")))
    e5cells, e5meta = build_cells(e5cfg)
    rseeds = [s for s in R["e005_seeds"] if s in seeds]
    rtasks = []
    for cid in R["e005_cells"]:
        cp = e5cells[("e005", cid)]
        for s in rseeds:
            rtasks.append(("e005", cid, "P", s, cp, e5cfg["workload"], e5cfg["skew_seed_format"]))
    log("phase R: %d regression runs (E005 cells %s, method P, seeds %d)" % (len(rtasks), R["e005_cells"], len(rseeds)))
    with Pool(workers) as pool:
        rres = list(pool.imap(run_reg_task, rtasks, chunksize=4))
    n_reg_fail = sum(len(r[5]) for r in rres)
    for r in rres:
        for e in r[5]:
            log("ERROR regression %s %s seed %d attempt-failure:\n%s" % (r[1], r[2], r[3], e))
    hdr5 = next(csv.reader([ref["e005_results"][0]]))
    e5res = index_lines(ref["e005_results"], (hdr5.index("cell"), hdr5.index("method"), hdr5.index("seed")),
                        "e005", set(R["e005_cells"]), "P")
    e5ext = index_lines(ref["e005_results_extra"], (1, 2, 4), "e005", set(R["e005_cells"]), "P")
    mr, mx = {}, {}
    for r in rres:
        mr[(r[1], r[3])] = csv_line(result_row_e5(e5cells, e5meta, r))
        mx[(r[1], r[3])] = csv_line(extra_row(r))
    hdr_ok = (ref["e005_results"][0] == csv_line(RES_COLS_E5) and ref["e005_results_extra"][0] == csv_line(EXTRA_COLS))
    log("E005 header match: %s" % hdr_ok)
    k1 = "R1_E005_uniform_C00_C09_C10_P"
    status["regression"][k1] = compare_block("R1 E005 C00/C09/C10 P (phase R, uniform)", mr, mx, e5res, e5ext,
                                             len(rtasks), reg_rows, log)
    status["regression"][k1]["pass"] = status["regression"][k1]["pass"] and hdr_ok
    status["regression_runs"] = len(rtasks)
    status["regression_attempt_failures"] = n_reg_fail
    if not status["regression"][k1]["pass"]:
        return stop_invalid(cfg, out, status, reg_rows, log, "R1")

    # ---- E026 groups
    cps = e026_cells(cfg)
    conds = [c["id"] for c in cfg["conditions"]]
    cell_ids = [c["id"] for c in cfg["cells"]]
    methods = cfg["methods"]
    reg_cell = R["e026_regression_cell"]
    groups1, groups2 = [], []
    for cid in cell_ids:
        for m in methods:
            for s in seeds:
                g = (cid, m, s, {cd: cps[(cid, cd)] for cd in conds}, conds, W, fmt)
                (groups1 if (cid == reg_cell and m in ("P", "P_fix")) else groups2).append(g)
    log("E026 groups %d (cells %d x methods %d x seeds %d) x conditions %d = %d runs; phase 1 (%s x {P, P_fix}) %d "
        "groups, phase 2 %d groups" % (len(groups1) + len(groups2), len(cell_ids), len(methods), len(seeds),
                                       len(conds), (len(groups1) + len(groups2)) * len(conds), reg_cell,
                                       len(groups1), len(groups2)))
    results = []

    def run_phase(groups, label):
        with Pool(workers) as pool:
            for i, gr in enumerate(pool.imap(run_group, groups, chunksize=2)):
                results.append(gr)
                cid, m, s, o, _d = gr
                for cd in conds:
                    for e in o[cd][1]:
                        log("ERROR %s %s %s seed %d attempt-failure:\n%s" % (cid, cd, m, s, e))
                if (i + 1) % 100 == 0 or i + 1 == len(groups):
                    log("%s progress %d/%d groups (last %s %s seed %d; %s, wall-clock bookkeeping only)"
                        % (label, i + 1, len(groups), cid, m, s, datetime.now().isoformat(timespec="seconds")))

    run_phase(groups1, "phase1")
    # R2: sigma = 0, regression cell, P rows (seeds 1-100) = E005 C00 P rows (E005 format, relabelled)
    # R3: sigma = 0, regression cell, P_fix rows (seeds 1-200) = E017 sweep_g S10 P_fix rows (E004b format)
    s0 = conds[0]
    tmpc = {("e005", "C00"): cps[(reg_cell, s0)]}
    tmpm = {"C00": ("base", "base")}
    tc = {(R["e017_set"], R["e017_cell"]): cps[(reg_cell, s0)]}
    mr, mx, pr, px = {}, {}, {}, {}
    for cid, m, s, o, _d in results:
        res = o[s0][0]
        if m == "P" and s in R["e005_seeds"]:
            r = ("e005", "C00", m, s, res, o[s0][1])
            mr[("C00", s)] = csv_line(result_row_e5(tmpc, tmpm, r))
            mx[("C00", s)] = csv_line(extra_row(r))
        if m == "P_fix" and s in R["e017_seeds"]:
            r2 = (R["e017_set"], R["e017_cell"], m, s, res, o[s0][1])
            pr[(R["e017_cell"], s)] = csv_line(result_row_b(tc, r2))
            px[(R["e017_cell"], s)] = csv_line(extra_row(r2))
    e5c00 = {k: v for k, v in e5res.items() if k[0] == "C00"}
    e5c00x = {k: v for k, v in e5ext.items() if k[0] == "C00"}
    k2 = "R2_sigma0_%s_P_vs_E005_C00" % reg_cell
    status["regression"][k2] = compare_block(k2, mr, mx, e5c00, e5c00x,
                                             len([s for s in R["e005_seeds"] if s in seeds]), reg_rows, log)
    hdr17 = next(csv.reader([ref["e017_results"][0]]))
    e17r = index_lines(ref["e017_results"], (hdr17.index("cell"), hdr17.index("method"), hdr17.index("seed")),
                       R["e017_set"], {R["e017_cell"]}, "P_fix")
    e17x = index_lines(ref["e017_results_extra"], (1, 2, 4), R["e017_set"], {R["e017_cell"]}, "P_fix")
    hdr17_ok = (ref["e017_results"][0] == csv_line(RES_COLS + CU_COLS)
                and ref["e017_results_extra"][0] == csv_line(EXTRA_COLS))
    log("E017 header match: %s" % hdr17_ok)
    k3 = "R3_sigma0_%s_Pfix_vs_E017_%s" % (reg_cell, R["e017_cell"])
    status["regression"][k3] = compare_block(k3, pr, px, e17r, e17x,
                                             len([s for s in R["e017_seeds"] if s in seeds]), reg_rows, log)
    status["regression"][k3]["pass"] = status["regression"][k3]["pass"] and hdr17_ok
    if not (status["regression"][k2]["pass"] and status["regression"][k3]["pass"]):
        write_results(cfg, cps, results, conds, os.path.join(out, "results_phase1_invalid.csv"))
        return stop_invalid(cfg, out, status, reg_rows, log, "R2/R3")
    write_regression(out, reg_rows)
    log("regression R1-R3 PASS -> phase 2")
    run_phase(groups2, "phase2")
    analyse_e026(cfg, cps, results, conds, cell_ids, methods, seeds, out, log, status)
    return 0


def write_status(out, st):
    with open(os.path.join(out, "status.json"), "w", encoding="utf-8") as fh:
        json.dump(st, fh, ensure_ascii=False, indent=1)


def write_regression(out, rows):
    with open(os.path.join(out, "regression.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "cell", "seed", "results_byte_identical", "extra_byte_identical"])
        for r in rows:
            w.writerow(r)


def stop_invalid(cfg, out, status, rows, log, which):
    write_regression(out, rows)
    status["state"] = "invalid: regression %s failed -- main run stopped (0절 harness invalid)" % which
    write_status(out, status)
    log("REGRESSION FAIL (%s): harness invalid, main run stopped" % which)
    return 4


def write_results(cfg, cps, results, conds, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(RES_COLS_E26)
        for cid, m, s, o, diffs in sorted(results, key=lambda x: (x[0], cfg["methods"].index(x[1]), x[2])):
            for cd in conds:
                res, errs = o[cd]
                cp = cps[(cid, cd)]
                r = ("e026", cid, m, s, res, errs)
                row = result_row_e5({("e026", cid): cp}, {cid: ("cond", cd)}, r)
                th = cp["theta_sign"] * cp["sigma"]
                row += [cd, cp["offset_model"], th]
                d = diffs.get(cd)
                row += ["" if d is None else d[k] for k in E026_COLS[3:]]
                w.writerow(row)


def q_nearest(vals, q):
    """0절: sorted ascending, index max(0, ceil(q n) - 1); empty -> undefined ('')."""
    if not vals:
        return ""
    v = sorted(vals)
    return v[max(0, math.ceil(q * len(v)) - 1)]


def verdict3(lo, hi, eps):
    """0절 three-step comparison wording (fixed before results)."""
    if lo == "" or hi == "":
        return "정의 안 됨"
    if lo > eps or hi < -eps:
        return "다르다"
    if lo >= -eps and hi <= eps:
        return "작다"
    return "미결정"


def analyse_e026(cfg, cps, results, conds, cell_ids, methods, seeds, out, log, status):
    import numpy as np
    log("numpy %s (bootstrap only)" % np.__version__)
    results.sort(key=lambda x: (x[0], methods.index(x[1]), x[2]))
    write_results(cfg, cps, results, conds, os.path.join(out, "results.csv"))
    nS = len(seeds)
    sidx = {s: i for i, s in enumerate(seeds)}
    acc = {}
    n_first_fail = n_retry_ok = n_missing = n_attempt_err = 0
    for cid in cell_ids:
        for cd in conds:
            for m in methods:
                acc[(cid, cd, m)] = {"used": 0, "first_fail": 0, "retry_ok": 0, "missing": 0, "sums": {},
                                     "hist": {}, "n1max": 0, "n1runs": [], "n1ev": [], "n1seeds": [],
                                     "arr": np.zeros((nS, 6), dtype=np.int64), "ok": np.zeros(nS, dtype=bool),
                                     "dsum": {}, "dseeds": 0}
    for cid, m, s, o, diffs in results:
        for cd in conds:
            res, errs = o[cd]
            n_attempt_err += len(errs)
            a = acc[(cid, cd, m)]
            if res["status"] != "ok":
                a["first_fail"] += 1; a["missing"] += 1; n_first_fail += 1; n_missing += 1
                continue
            if res["attempts"] != 1:
                a["first_fail"] += 1; a["retry_ok"] += 1; n_first_fail += 1; n_retry_ok += 1
                continue
            a["used"] += 1
            if res["N1_run"] > a["n1max"]:
                a["n1max"] = res["N1_run"]; a["n1seeds"] = [s]
            elif res["N1_run"] == a["n1max"] and res["N1_run"] > 0:
                a["n1seeds"].append(s)
            a["n1runs"].append(res["N1_run"])
            a["n1ev"] += res["_x_n1_list"]
            for k, v in res.items():
                if isinstance(v, int) and not k.startswith("_") and k not in ("attempts", "N1_run", "ev_window_run"):
                    a["sums"][k] = a["sums"].get(k, 0) + v
            for k, v in res["_hold_hist"].items():
                a["hist"][k] = a["hist"].get(k, 0) + v
            full = res["q_total"] + res["v_total"]
            a["arr"][sidx[s]] = [res["normal_err"], res["normal"], full, full - res["v_toolsig"], res["calls"],
                                 res["held"]]
            a["ok"][sidx[s]] = True
            d = diffs.get(cd)
            if d is not None:
                a["dseeds"] += 1
                for k, v in d.items():
                    a["dsum"][k] = a["dsum"].get(k, 0) + v

    def ratio(x, y):
        return (x / y) if y else ""

    cond_of = {c["id"]: c for c in cfg["conditions"]}
    contrast = set(cfg["bound_contrast_methods"])
    dkeys = ["n_compared", "add_allow", "add_allow_stale", "add_hold_deny"] + \
            ["tr_%d%d" % (x, y) for x in range(3) for y in range(3)]
    scols = ["cell", "L", "d", "g", "r", "p_late", "dist", "cond", "sigma", "theta", "offset_model", "method",
             "seeds_planned", "seeds_used", "first_attempt_fail", "retry_ok", "missing",
             "N1", "N1_seeds_at_max", "N1_run_p50", "N1_run_p95", "N1_event_p50", "N1_event_p95", "N1_gt_Delta",
             "B_theta", "N1_minus_B_theta", "N1_gt_B_theta",
             "N2", "N2_num", "N2_den", "N2_block", "N2_timeout", "N2_late", "N2_upd", "N2_upd_den", "N2_sib",
             "N2_sib_den", "N3_full", "N3_core", "N3_queries_per1000", "N3_verifs_per1000",
             "q_cert_per1000", "q_crl_per1000", "v_cert_per1000", "v_crl_per1000",
             "calls", "held", "hold_p50", "hold_p95", "hold_max", "revoked_calls", "revoked_allowed",
             "wrongful_rev_blocks", "catchup_queries", "catchup_certs", "diff_seeds"] + dkeys
    summary = {}
    for cid in cell_ids:
        for cd in conds:
            for m in methods:
                a = acc[(cid, cd, m)]
                s_ = a["sums"]
                cp = cps[(cid, cd)]
                calls = s_.get("calls", 0)
                th = cond_of[cd]["sign"] * cond_of[cd]["sigma"]
                B = cp["L"] + cp["d"] - th - 2
                n2num = s_.get("normal_err", 0)
                row = {"cell": cid, "L": cp["L"], "d": cp["d"], "g": cp["g"], "r": cp["r"], "p_late": cp["p_late"],
                       "dist": cp["dist"], "cond": cd, "sigma": cp["sigma"], "theta": th,
                       "offset_model": cp["offset_model"], "method": m, "seeds_planned": nS, "seeds_used": a["used"],
                       "first_attempt_fail": a["first_fail"], "retry_ok": a["retry_ok"], "missing": a["missing"],
                       "N1": a["n1max"], "N1_seeds_at_max": ";".join(str(x) for x in a["n1seeds"]),
                       "N1_run_p50": q_nearest(a["n1runs"], 0.5), "N1_run_p95": q_nearest(a["n1runs"], 0.95),
                       "N1_event_p50": q_nearest(a["n1ev"], 0.5), "N1_event_p95": q_nearest(a["n1ev"], 0.95),
                       "N1_gt_Delta": int(a["n1max"] > cp["Delta"]),
                       "B_theta": B, "N1_minus_B_theta": a["n1max"] - B, "N1_gt_B_theta": int(a["n1max"] > B),
                       "N2": ratio(n2num, s_.get("normal", 0)), "N2_num": n2num, "N2_den": s_.get("normal", 0),
                       "N2_block": s_.get("normal_err_block", 0), "N2_timeout": s_.get("normal_err_timeout", 0),
                       "N2_late": n2num - s_.get("normal_err_block", 0) - s_.get("normal_err_timeout", 0),
                       "N2_upd": ratio(s_.get("upd_err", 0), s_.get("upd_normal", 0)),
                       "N2_upd_den": s_.get("upd_normal", 0),
                       "N2_sib": ratio(s_.get("sib_err", 0), s_.get("sib_normal", 0)),
                       "N2_sib_den": s_.get("sib_normal", 0),
                       "N3_full": ratio(1000.0 * (s_.get("q_total", 0) + s_.get("v_total", 0)), calls),
                       "N3_core": ratio(1000.0 * (s_.get("q_total", 0) + s_.get("v_total", 0) - s_.get("v_toolsig", 0)),
                                        calls),
                       "N3_queries_per1000": ratio(1000.0 * s_.get("q_total", 0), calls),
                       "N3_verifs_per1000": ratio(1000.0 * s_.get("v_total", 0), calls),
                       "q_cert_per1000": ratio(1000.0 * s_.get("q_cert", 0), calls),
                       "q_crl_per1000": ratio(1000.0 * s_.get("q_crl", 0), calls),
                       "v_cert_per1000": ratio(1000.0 * s_.get("v_cert", 0), calls),
                       "v_crl_per1000": ratio(1000.0 * s_.get("v_crl", 0), calls),
                       "calls": calls, "held": s_.get("held", 0),
                       "hold_p50": pct(a["hist"], 0.5), "hold_p95": pct(a["hist"], 0.95),
                       "hold_max": max(a["hist"]) if a["hist"] else "",
                       "revoked_calls": s_.get("revoked_calls", 0), "revoked_allowed": s_.get("revoked_allowed", 0),
                       "wrongful_rev_blocks": s_.get("wrongful_rev_blocks", 0),
                       "catchup_queries": s_.get("catchup_queries", 0), "catchup_certs": s_.get("catchup_certs", 0),
                       "diff_seeds": a["dseeds"] if cd != conds[0] else ""}
                for k in dkeys:
                    row[k] = a["dsum"].get(k, 0) if cd != conds[0] else ""
                summary[(cid, cd, m)] = row
    with open(os.path.join(out, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(scols)
        for cid in cell_ids:
            for cd in conds:
                for m in methods:
                    w.writerow([summary[(cid, cd, m)][c] for c in scols])

    # ---- paired seed bootstrap (0절): one count matrix, the same rows for both conditions
    BS = cfg["bootstrap"]
    brng = random.Random(BS["seed"])
    C = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            C[b, brng.randrange(nS)] += 1
    e2, e3 = cfg["eps2"], cfg["eps3"]
    ccols = ["cell", "method", "cond", "sigma", "theta", "metric", "value_cond", "value_sigma0", "diff", "ci_lo",
             "ci_hi", "eps", "wording", "paired_seeds", "note"]
    crow = []
    for cid in cell_ids:
        for m in methods:
            a0 = acc[(cid, conds[0], m)]
            for cd in conds[1:]:
                a1 = acc[(cid, cd, m)]
                th = cond_of[cd]["sign"] * cond_of[cd]["sigma"]
                both = a0["ok"] & a1["ok"]
                npair = int(both.sum())
                s0r, s1r = summary[(cid, conds[0], m)], summary[(cid, cd, m)]
                base = [cid, m, cd, cond_of[cd]["sigma"], th]
                crow.append(base + ["N1", s1r["N1"], s0r["N1"], s1r["N1"] - s0r["N1"], "", "", "", "value only", npair,
                                    "0절: N1 deterministic max, no CI"])
                crow.append(base + ["held", s1r["held"], s0r["held"], s1r["held"] - s0r["held"], "", "", "",
                                    "value only", npair, "no registered threshold"])
                A0 = np.where(both[:, None], a0["arr"], 0)
                A1 = np.where(both[:, None], a1["arr"], 0)
                S0, S1 = C @ A0, C @ A1
                t0, t1 = A0.sum(axis=0), A1.sum(axis=0)
                p0 = float(t0[0]) / float(t0[1]) if t0[1] else None
                p1 = float(t1[0]) / float(t1[1]) if t1[1] else None
                if p0 is None or p1 is None:
                    crow.append(base + ["N2_abs", "" if p1 is None else p1, "" if p0 is None else p0, "", "", "", e2,
                                        "정의 안 됨", npair, "denominator 0"])
                else:
                    with np.errstate(divide="ignore", invalid="ignore"):
                        bs = S1[:, 0] / S1[:, 1] - S0[:, 0] / S0[:, 1]
                    lo, hi = (float(x) for x in np.percentile(bs, [BS["ci_low_pct"], BS["ci_high_pct"]]))
                    crow.append(base + ["N2_abs", p1, p0, p1 - p0, lo, hi, e2, verdict3(lo, hi, e2), npair, ""])
                n0 = 1000.0 * float(t0[2]) / float(t0[4]) if t0[4] else None
                n1 = 1000.0 * float(t1[2]) / float(t1[4]) if t1[4] else None
                if not n0 or n1 is None:
                    crow.append(base + ["N3_full_rel", "" if n1 is None else n1, "" if n0 is None else n0,
                                        "" if (n0 is None or n1 is None) else n1 - n0, "", "", e3, "정의 안 됨",
                                        npair, "기준 0: absolute difference only"])
                else:
                    with np.errstate(divide="ignore", invalid="ignore"):
                        bs = (S1[:, 2] / S1[:, 4]) / (S0[:, 2] / S0[:, 4]) - 1.0
                    lo, hi = (float(x) for x in np.percentile(bs, [BS["ci_low_pct"], BS["ci_high_pct"]]))
                    crow.append(base + ["N3_full_rel", n1, n0, n1 / n0 - 1.0, lo, hi, e3, verdict3(lo, hi, e3),
                                        npair, ""])
    with open(os.path.join(out, "compare.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(ccols)
        for r in crow:
            w.writerow(r)

    # ---- 17절 bound table (B_theta = L + d - theta - 2, theta = host clock - registry clock)
    bcols = ["cell", "p_late", "L", "d", "cond", "sigma", "theta", "method", "in_17_contrast_set", "B_theta",
             "N1_max", "N1_minus_B_theta", "N1_gt_B_theta", "B_theta_minus_N1", "N1_seeds_at_max"]
    brows = []
    for cid in cell_ids:
        for cd in conds:
            for m in methods:
                s_ = summary[(cid, cd, m)]
                brows.append([cid, s_["p_late"], s_["L"], s_["d"], cd, s_["sigma"], s_["theta"], m,
                              int(m in contrast), s_["B_theta"], s_["N1"], s_["N1_minus_B_theta"],
                              s_["N1_gt_B_theta"], s_["B_theta"] - s_["N1"], s_["N1_seeds_at_max"]])
    with open(os.path.join(out, "bound_s17.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(bcols)
        for r in brows:
            w.writerow(r)
    over = [r for r in brows if r[8] == 1 and r[12] == 1]
    log("17절 bound: contrast rows %d, rows with N1 > B_theta %d" % (sum(1 for r in brows if r[8] == 1), len(over)))
    for r in over:
        log("BOUND EXCEEDED %s" % (dict(zip(bcols, r)),))

    # ---- figure data (pgfplots): theta on x, one file per cell
    for cid in cell_ids:
        with open(os.path.join(out, "fig_n1_theta_%s.csv" % cid), "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["theta", "B_theta", "N1_Pfix", "N1_e", "N1_P", "N2_Pfix", "N2_e", "N2_P",
                        "N3full_Pfix", "N3full_e", "N3full_P", "addallow_Pfix", "addhold_Pfix", "addallow_e",
                        "addhold_e"])
            rows = []
            for cd in conds:
                def g(m, k, cd=cd):
                    return summary[(cid, cd, m)][k]
                z = cd == conds[0]
                rows.append([g("P_fix", "theta"), g("P_fix", "B_theta"), g("P_fix", "N1"), g("e", "N1"), g("P", "N1"),
                             g("P_fix", "N2"), g("e", "N2"), g("P", "N2"), g("P_fix", "N3_full"), g("e", "N3_full"),
                             g("P", "N3_full"),
                             0 if z else g("P_fix", "add_allow"), 0 if z else g("P_fix", "add_hold_deny"),
                             0 if z else g("e", "add_allow"), 0 if z else g("e", "add_hold_deny")])
            for r in sorted(rows, key=lambda x: x[0]):
                w.writerow(r)

    status.update({"state": "complete", "runs_planned": len(cell_ids) * len(conds) * len(methods) * nS,
                   "runs_first_attempt_ok": sum(a["used"] for a in acc.values()),
                   "first_attempt_fail": n_first_fail, "retry_ok": n_retry_ok, "missing": n_missing,
                   "attempt_errors": n_attempt_err, "excluded": 0,
                   "bound_contrast_rows": sum(1 for r in brows if r[8] == 1),
                   "bound_exceeded_rows": [dict(zip(bcols, r)) for r in over]})
    write_status(out, status)
    log("runs planned %d, first-attempt ok %d, first-attempt fail %d (retry ok %d, missing %d), attempt errors %d"
        % (status["runs_planned"], status["runs_first_attempt_ok"], n_first_fail, n_retry_ok, n_missing,
           n_attempt_err))
    write_report_e026(cfg, cell_ids, conds, methods, summary, crow, ccols, brows, bcols, status, out)


def write_report_e026(cfg, cell_ids, conds, methods, summary, crow, ccols, brows, bcols, status, out):
    """report.md generated from computed values (no hand-written numbers)."""
    def f(x, p=6):
        return ("%." + str(p) + "f") % x if isinstance(x, float) else str(x)
    L = ["# P7-E026 요약 (run.py가 생성 — 손으로 적은 수치 없음)\n",
         "등록서 `01_B06_사전등록.md` v1.2 9-1절 · 17절. 시드 %d개. 출처: `summary.csv` · `compare.csv` · `bound_s17.csv` · "
         "`regression.csv` · `status.json`. 칸별 CI는 개별 구간이고 탐색적이다(0절). 시뮬레이터 결과만이다.\n"
         % len(cfg["seeds"]),
         "## ⓪ 점검\n"]
    for k, v in status["regression"].items():
        L.append("- 회귀 %s: %s (행 %d/%d, results 동일 %d, extra 동일 %d)" % (
            k, "PASS" if v["pass"] else "FAIL", v["rows"], v["expected"], v["results_identical"], v["extra_identical"]))
    L.append("- 계획 %d · 첫 시도 완료 %d · 첫 시도 실패 %d(재시도 완료 %d · 결측 %d) · 제외 0\n" % (
        status["runs_planned"], status["runs_first_attempt_ok"], status["first_attempt_fail"], status["retry_ok"],
        status["missing"]))
    L.append("## ① 칸 × 조건 × 방식\n")
    L.append("| 칸 | 조건 | θ | 방식 | N1 | B_θ | N1−B_θ | N2 | block/timeout/late | N3-full | 보류 | 추가 허용(묵은) | 추가 보류·거부 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for cid in cell_ids:
        for cd in conds:
            for m in methods:
                s = summary[(cid, cd, m)]
                L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s/%s/%s | %s | %s | %s(%s) | %s |" % (
                    cid, cd, s["theta"], m, s["N1"], s["B_theta"], s["N1_minus_B_theta"], f(s["N2"]), s["N2_block"],
                    s["N2_timeout"], s["N2_late"], f(s["N3_full"], 3), s["held"],
                    s["add_allow"] if s["add_allow"] != "" else "—",
                    s["add_allow_stale"] if s["add_allow_stale"] != "" else "—",
                    s["add_hold_deny"] if s["add_hold_deny"] != "" else "—"))
    L.append("\n## ② σ = 0 대비 차 (0절 3단계, 짝 시드 부트스트랩)\n")
    L.append("| 칸 | 방식 | 조건 | 지표 | 조건 값 | σ0 값 | 차 | CI | ε | 문구 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in crow:
        d = dict(zip(ccols, r))
        if d["metric"] in ("N2_abs", "N3_full_rel"):
            L.append("| %s | %s | %s | %s | %s | %s | %s | [%s, %s] | %s | %s |" % (
                d["cell"], d["method"], d["cond"], d["metric"], f(d["value_cond"]), f(d["value_sigma0"]),
                f(d["diff"]), f(d["ci_lo"]), f(d["ci_hi"]), d["eps"], d["wording"]))
    L.append("\n## ③ 17절 상한 대비 (B_θ = L + d − θ − 2)\n")
    L.append("| 칸 | 조건 | θ | 방식 | 17절 대조 대상 | B_θ | N1 최댓값 | N1 − B_θ | 넘음 | 최댓값 시드 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in brows:
        d = dict(zip(bcols, r))
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            d["cell"], d["cond"], d["theta"], d["method"], "예" if d["in_17_contrast_set"] else "아니오(P, 참고)",
            d["B_theta"], d["N1_max"], d["N1_minus_B_theta"], d["N1_gt_B_theta"], d["N1_seeds_at_max"]))
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
