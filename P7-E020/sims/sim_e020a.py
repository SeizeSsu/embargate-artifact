# P7-E020 (B06 4-A): copy of P7-E013/run.py (sha256 1e617a22bbb9956b16a9af91f4df8bd2832ac9b1992e2d0ee0fee81bdcffbf4c)
# + load variants W0-W3 in gen_workload + (b+) R-TUF port (P7-E011 PATCH, 5 entries) + timestamp expiry
# (P7-E008e, 5 places, as listed in P7-E011b README E11b-03). Built by make_sims.py; lines tagged.
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E013: D06 defect-fix check (decision P7-33 = A; design 02_설계.md 8절 P7-E013 row).
Copy of 연구/P7_MCP도구신선도/실험/P7-E012/run.py
(sha256 3201222f4aac63a932658d6fb7bc2c2d65a1c50414bbe12604e4799a2fcda712) with one new method:
  P_fix = P, but a held call is re-evaluated with the maturity epoch of the evaluation time,
          k*(now) = (now - d) // L, instead of the call time k*(t_call) (E13-01).
Simulator paths of P, e, e_rx are unchanged (regression = byte-identical to E012 rows, E13-03).
The E012 driver is replaced by the E013 driver (part A only; part B not run).
Usage: python run.py --config config.yaml

--- original E012 docstring ---
P7-E012 (B04): P versus the definition-hash CRL baseline (e), registry-outage axis.
Pre-registration 01_B04_사전등록.md (registered 2026-11-17, commit fcafa889); design 02_설계.md 8절 P7-E012 row.

Derived from 연구/P7_MCP도구신선도/실험/P7-E003/run.py
(sha256 0f9901bc96aa3e975da39ad154d18b9b688cb534a01f0a645a92a587c1d4cce1).
E012 adds, as separate branches (E003 code paths unchanged; regression = byte-identical E003 outputs):
  e     = (e)   definition-hash CRL, issued-time expiry kL + L + d, fail-closed, fetched at kL
  e_ph  = (e-ph) (e) with per-host random fetch phase (B02 I-02)
  e_rx  = (e-rx) (e) with MCPS receive-time age rule (age > L -> hold and refresh)
  outage = registry fully unreachable during [t_o, t_o + W) (part B, report only)
  late_max_mult = late-delay tail d + U[1, mult * L] (D06/D16 of P7-E008d; 1 elsewhere)

--- original E003 docstring ---
P7-E003: accounting / baseline-strength sensitivity (design 02_설계.md v1, 8절 P7-E003 row).

Derived from 연구/P7_MCP도구신선도/실험/P7-E002/run.py
(sha256 41fcaa33312aaa4dea54e87d58ba31f123e5ce9d2bac2e657ea13faf2bf1fb18).
The simulator code paths of the B02 methods (P, a, b, c1, c2, d) are unchanged;
new methods are added as separate branches:
  P_sig  = P + author tool-signature verification counted like (c) v_toolsig (6절)
  a_cache = (a') (a) + per-host response cache, max age L (6절, MCPS 8.9)
  b_plus = (b+) (b) trusting a new timestamp only after snapshot+targets arrive (6절)
Regression check (7절): grid rows of B02 methods for seeds 1-30 must be
byte-identical to P7-E002/results.csv.

Discrete-event simulation in logical integer ticks only. Wall-clock time is
never measured as a metric; the start/end timestamps written to log.txt are
bookkeeping only and are not used by any verdict.

Simulation: standard library only. Bootstrap (7절 통계 처리): numpy (already
installed, integer matrix products only). Usage: python run.py --config config.yaml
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
from multiprocessing import Pool

N_SERVERS = 5
TOOLS_PER_SERVER = 4
N_TOOLS = N_SERVERS * TOOLS_PER_SERVER
N_HOSTS = 10
RTUF = False    # P7-E011: R-TUF switch for (b+) (README E11-01). False = the source code path, unchanged.
RTUF_CLAUSE2 = True    # P7-E011: clause 2 on/off (off only in the E008 diagnostic variant asis_c1, E11-03)
TS_EXPIRY = True    # P7-E008e (E8e-01): (b+) rejects an expired new timestamp on arrival, as python-tuf 7.0.1 does
METHODS = ["P", "P_sig", "a", "a_cache", "b", "b_plus", "c1", "c2", "d"]
B02_METHODS = ["P", "a", "b", "c1", "c2", "d"]
E_METHODS = ["e", "e_ph", "e_rx"]                       # E012
ALL_METHODS = METHODS + E_METHODS + ["P_fix"]           # E012 (sort order) + E013 P_fix (last, so E012 order unchanged)

# same-tick event priority (README "구현 선택" I-03)
PRI_REVOKE, PRI_REG, PRI_SIGN, PRI_ARRIVE, PRI_SEND, PRI_CALL, PRI_TIMEOUT = 0, 1, 2, 3, 4, 5, 6

Q_COMPONENTS = ["q_cert", "q_status", "q_ts", "q_snap", "q_targets", "q_crl", "q_pp"]
V_COMPONENTS = ["v_cert", "v_status", "v_ts", "v_snap", "v_targets", "v_crl", "v_pp", "v_toolsig"]


def load_config(path):
    """config.yaml is written in the JSON subset of YAML; '#' lines are comments."""
    with open(path, encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.lstrip().startswith("#")]
    return json.loads("".join(lines))


# ---------------------------------------------------------------- workload
def gen_workload(seed, W, g, wv="W0", L=None):                          # P7-E020 (B06 4-A): + load variant wv, L for W2
    """Common random numbers: everything here comes from random.Random(seed).
    Draw order (I-01): updates (time, tool) x n -> revocation times -> f values
    -> revocation targets in chronological order -> calls host 0..9."""
    rng = random.Random(seed)
    if wv not in ("W0", "W1", "W2", "W3"):                               # P7-E020
        raise ValueError("unknown load variant %r" % (wv,))              # P7-E020
    T = W["T"]
    updates = [(rng.randint(W["upd_lo"], W["upd_hi"]), rng.randrange(N_TOOLS))
               for _ in range(W["n_updates"])]
    rev_times = [rng.randint(W["rev_lo"], W["rev_hi"]) for _ in range(W["n_revocations"])]
    if wv == "W3":                                                       # P7-E020 (B06 4-A W3): all four = the first draw
        rev_times = [rev_times[0]] * len(rev_times)                      # P7-E020 (no extra random draw)
    fs = [rng.randint(W["f_lo"], W["f_hi"]) for _ in range(W["n_revocations"])]

    vers = []
    timeline = [[] for _ in range(N_TOOLS)]
    cur = list(range(N_TOOLS))
    for x in range(N_TOOLS):
        vers.append({"tool": x, "kind": "initial", "pub": 0, "rev": None})
        timeline[x].append((0, 0, x))
    revoked = set()
    revs = [None] * W["n_revocations"]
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
            cands = [x for x in range(N_TOOLS) if cur[x] not in revoked]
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
    for _h in range(N_HOSTS):
        t = 0
        lst = []
        if wv == "W2":                                                   # P7-E020 (B06 4-A W2): on-off, pseudo-code as registered
            on = (rng.random() < 0.5)                                    # P7-E020
            end = t + max(1, math.ceil(rng.expovariate(1 / L)))          # P7-E020: end of the first interval
            while True:                                                  # P7-E020
                if on:                                                   # P7-E020
                    gap = max(1, math.ceil(rng.expovariate(2 / g)))      # P7-E020: gap inside an on interval, mean g/2
                    if t + gap < end:                                    # P7-E020
                        t = t + gap                                      # P7-E020
                        if t >= T:                                       # P7-E020
                            break                                        # P7-E020
                        lst.append((t, rng.randrange(N_TOOLS)))          # P7-E020
                        continue                                         # P7-E020
                    t = end                                              # P7-E020: a gap crossing the interval end is dropped
                else:                                                    # P7-E020
                    t = end                                              # P7-E020
                if t >= T:                                               # P7-E020
                    break                                                # P7-E020
                on = not on                                              # P7-E020
                end = t + max(1, math.ceil(rng.expovariate(1 / L)))      # P7-E020
            calls.append(lst)                                            # P7-E020
            continue                                                     # P7-E020
        while True:
            if wv == "W1":                                               # P7-E020 (B06 4-A W1): Pareto alpha 1.5, x_m = g/3
                t += max(1, math.ceil((g / 3) * rng.paretovariate(1.5)))  # P7-E020
            else:                                                        # P7-E020: W0 / W3 = the original exponential gap
                t += max(1, math.ceil(rng.expovariate(1.0 / g)))
            if t >= T:
                break
            lst.append((t, rng.randrange(N_TOOLS)))
        calls.append(lst)
    return {"vers": vers, "timeline": timeline, "revs": revs, "calls": calls}


def add_evasion(wl):
    """Evasion scenario (pre-reg 4절, pitch risk 9): right after tau the revoked
    server publishes h'' (new hash, not a normal update: never registered,
    never re-judged). Everything else in the workload is unchanged (I-12)."""
    vers = [dict(v) for v in wl["vers"]]
    timeline = [list(tl) for tl in wl["timeline"]]
    revs = [dict(r) for r in wl["revs"]]
    for i, rv in enumerate(revs):
        if rv["f"] <= 1:          # fix arrives at or before tau+1: h'' never served
            continue
        v = len(vers)
        vers.append({"tool": rv["tool"], "kind": "evasion", "pub": rv["tau"] + 1, "rev": i})
        timeline[rv["tool"]].append((rv["tau"] + 1, 0, v))   # sub-priority 0: legit publications at the same tick win
        rv["ev_v"] = v
    for tl in timeline:
        tl.sort()
    return {"vers": vers, "timeline": timeline, "revs": revs, "calls": wl["calls"]}


# --------------------------------------------------------------- simulator
class Host:
    __slots__ = ("k", "clist", "ts_ver", "ts_sign", "targets_ver", "targets",
                 "crl", "crl_sent", "crl_recv", "verified", "known_pp", "held",
                 "chan", "phase", "acache", "apend", "ek", "eclist", "erecv")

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
        self.ek = -1         # E012 (e): number k of the held CRL_k (-1 = none)
        self.eclist = frozenset()
        self.erecv = None    # E012 (e-rx): receive time of the held CRL


class Sim:
    _rtuf_ts = 0; _rtuf_ts_all = 0; _rtuf_snap = 0; _rtuf_snap_all = 0    # P7-E011 R-TUF counters
    _ts_expired_all = 0    # P7-E008e (E8e-02): expired new timestamps rejected on arrival, all ticks
    def __init__(self, method, cp, wl, seed):
        self.m = method
        self.L = cp["L"]; self.d = cp["d"]; self.r = cp["r"]
        self.p_late = cp["p_late"]; self.dist = cp["dist"]
        self.Delta = cp["Delta"]; self.rho = cp["rho"]
        self.T = cp["T"]; self.warm = cp["warm"]
        self.late_hi = cp["late_max_mult"] * cp["L"]     # E012 (E12-06): no default
        self.t_o = cp["t_o"]; self.W = cp["W"]           # E012 (E12-09): outage [t_o, t_o + W); t_o None = none
        self.ecrls = {}; self.ecrl_latest = -1           # E012 (e) family: k -> cumulative revoked set
        self.out_normal = 0; self.out_err = 0            # E012 (E12-10)
        self.first_allow = [None] * N_HOSTS
        self.wl = wl
        self.vers = wl["vers"]
        self.revs = wl["revs"]
        self.drng = [random.Random(seed * 1000 + h) for h in range(N_HOSTS)]
        self.H = [Host() for _ in range(N_HOSTS)]
        self.heap = []
        self.seq = 0
        # registry state
        self.R_revoked = {}           # v -> (tau, rev index)
        self.R_revlist = []           # processed revocation indices
        self.certs = {}
        self.cert_latest = -1
        self.ts_ver = 0; self.ts_sign = 0
        self.targets_ver = 0
        self.targets = set(range(N_TOOLS))
        self.pp_issued = set(range(N_TOOLS))   # c2: initial versions have passports at 0
        self.rev_pp = set()
        self.gen = {}                 # c1: ('t',x) / d: ('s',j) -> passport generation
        self.pending = {}
        if method == "c1":
            for x in range(N_TOOLS):
                self.gen[("t", x)] = 0
        if method == "d":
            for j in range(N_SERVERS):
                self.gen[("s", j)] = 0
        # channels: need -> channel name
        self.chan_of = {"P": {"fresh": "cert"}, "a": {}, "b": {"fresh": "tuf", "ny": "tuf"},
                        "c1": {"fresh": "crl"}, "c2": {"fresh": "crl", "ny": "pp"},
                        "d": {"fresh": "crl"},
                        "P_sig": {"fresh": "cert"}, "a_cache": {},
                        "b_plus": {"fresh": "tuf", "ny": "tuf"},
                        "e": {"fresh": "ecrl"}, "e_ph": {"fresh": "ecrl"}, "e_rx": {"fresh": "ecrl"},
                        "P_fix": {"fresh": "cert"}}[method]   # E013
        for h in self.H:
            for c in set(self.chan_of.values()):
                h.chan[c] = [False, False]   # inflight, scheduled requery
        # per-call arrays
        self.calls = []
        for h in range(N_HOSTS):
            arr = []
            for (t, x) in wl["calls"][h]:
                arr.append({"t": t, "x": x, "v": self.version_at(x, t)})
            self.calls.append(arr)
        # metrics
        self.cnt = {k: 0 for k in Q_COMPONENTS + V_COMPONENTS}
        self.n1 = [0] * len(self.revs)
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
        self.v_toolsig_init = 0       # E003: subset of v_toolsig for initial definitions (N3-core note)
        self.ts_times = [[tt for (tt, _s, _v) in tl] for tl in wl["timeline"]]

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
            return self.d + rng.randint(1, self.late_hi)
        if self.dist == "worst":
            return self.d
        return rng.randint(0, self.d)

    def q(self, comp, now):
        if now >= self.warm:
            self.cnt[comp] += 1

    def ver(self, comp, now):
        if now >= self.warm:
            self.cnt[comp] += 1

    def lost(self, now):
        """E012 (E12-09): a query sent at `now` is lost if the registry is unreachable."""
        return self.t_o is not None and self.t_o <= now < self.t_o + self.W

    # ---- schedule
    def setup(self):
        m, L, T = self.m, self.L, self.T
        for i, rv in enumerate(self.revs):
            self.push(rv["tau"], PRI_REVOKE, "revoke", i)
        if m in ("b", "c2", "b_plus"):
            for v, vi in enumerate(self.vers):
                if vi["kind"] in ("update", "fix"):
                    self.push(vi["pub"] + self.r, PRI_REG, "register", v)
        if m in ("P", "b", "P_sig", "b_plus", "e", "e_ph", "e_rx", "P_fix"):   # E013: + P_fix
            k = 0
            while k * L < T:
                self.push(k * L, PRI_SIGN, "sign", k)
                k += 1
        if m in ("P", "P_sig", "e", "e_rx", "P_fix"):                          # E013: + P_fix
            k = 0
            while k * L < T:
                for h in range(N_HOSTS):
                    self.push(k * L, PRI_SEND, "periodic", h)
                k += 1
        if m in ("b", "c1", "c2", "d", "b_plus", "e_ph"):
            for h in range(N_HOSTS):
                ph = self.drng[h].randrange(L)
                self.H[h].phase = ph
                t = ph
                while t < T:
                    self.push(t, PRI_SEND, "periodic", h)
                    t += L
        for h in range(N_HOSTS):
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
            ent = ("t", rv["tool"]) if m == "c1" else ("s", rv["tool"] // TOOLS_PER_SERVER)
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
        if self.m in ("P", "P_sig", "P_fix"):                                  # E013: + P_fix
            self.certs[k] = frozenset(self.R_revoked.keys())
            self.cert_latest = k
        elif self.m in ("b", "b_plus"):
            self.ts_ver += 1; self.ts_sign = now
        elif self.m in ("e", "e_ph", "e_rx"):
            # E012 (E12-01): CRL_k = cumulative revoked definition hashes, issued kL, expires kL + L + d
            self.ecrls[k] = frozenset(self.R_revoked.keys())
            self.ecrl_latest = k

    # ---- queries
    def send(self, h, chan, now, od):
        host = self.H[h]
        if od:
            host.chan[chan][0] = True
        if chan == "cert":
            self.q("q_cert", now)
            if self.lost(now):            # E012 (E12-09): no response, host notices after rho
                if od:
                    self.push(now + self.rho, PRI_SEND, "lost", h, chan)
                return
            k = self.cert_latest
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_cert", h, od, k, self.certs[k])
        elif chan == "ecrl":
            # E012 (e) family: response = latest CRL issued by R at the send time
            self.q("q_crl", now)
            if self.lost(now):
                if od:
                    self.push(now + self.rho, PRI_SEND, "lost", h, chan)
                return
            k = self.ecrl_latest
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_ecrl", h, od, k, self.ecrls[k])
        elif chan == "tuf":
            self.q("q_ts", now)
            content = (self.ts_ver, self.ts_sign, self.targets_ver, frozenset(self.targets))
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_ts", h, od, content, now)    # P7-E008e: + send tick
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

    def arr_cert(self, now, h, od, k, clist):
        host = self.H[h]
        self.ver("v_cert", now)
        if k > host.k:
            host.k = k; host.clist = clist
        if od:
            host.chan["cert"][0] = False
        self.process_holds(h, now, "cert" if od else None)

    def arr_ecrl(self, now, h, od, k, clist):
        """E012 (E12-01/03): (e)(e-ph) keep a CRL only if newer; (e-rx) also refreshes the
        receive time when the same CRL number is received again."""
        host = self.H[h]
        self.ver("v_crl", now)
        if self.m == "e_rx":
            if k >= host.ek:
                host.ek = k; host.eclist = clist; host.erecv = now
        elif k > host.ek:
            host.ek = k; host.eclist = clist
        if od:
            host.chan["ecrl"][0] = False
        self.process_holds(h, now, "ecrl" if od else None)

    def ev_lost(self, now, h, chan):
        """E012 (E12-09): an on-demand query was lost in the outage; clear in-flight and re-evaluate."""
        self.H[h].chan[chan][0] = False
        self.process_holds(h, now, None)

    def ev_lost_a(self, now, h, ci):
        """E012 (E12-09) (a): per-call status query lost; re-send while the call is still held."""
        host = self.H[h]
        if ci not in host.held:
            return
        v = self.calls[h][ci]["v"]
        self.q("q_status", now)
        if self.lost(now):
            self.push(now + self.rho, PRI_SEND, "lost_a", h, ci)
        else:
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_status", h, ci, v in self.R_revoked)

    def ev_lost_ac(self, now, h, v):
        """E012 (E12-09) (a'): per-(host, v) query lost; re-send if calls for v are still held."""
        host = self.H[h]
        host.apend.pop(v, None)
        if any(self.calls[h][ci]["v"] == v for ci in host.held):
            host.apend[v] = True
            self.q("q_status", now)
            if self.lost(now):
                self.push(now + self.rho, PRI_SEND, "lost_ac", h, v)
            else:
                self.push(now + self.delay(h), PRI_ARRIVE, "arr_status_c", h, v, v in self.R_revoked)

    def arr_ts(self, now, h, od, content, t_send=None):
        host = self.H[h]
        self.ver("v_ts", now)
        ts_ver, ts_sign, tg_ver, tg = content
        if self.m == "b_plus":
            # (b+) (design 6절): a new timestamp is not trusted until its snapshot and
            # targets have arrived (TUF 5.4-5.6 completed); trust is applied in arr_targets.
            if ts_ver > host.ts_ver:
                if TS_EXPIRY and t_send >= ts_sign + self.L + self.d:
                    # P7-E008e (E8e-01): python-tuf TrustedMetadataSet.update_timestamp checks the new timestamp's
                    # expiry (sign tick + L + d) against the fixed update start time (= send tick), boundary
                    # inclusive, after the version checks; expired -> the update cycle ends (baselines.py 240-244).
                    self._ts_expired_all += 1
                    if od:
                        host.chan["tuf"][0] = False
                    self.process_holds(h, now, "tuf" if od else None)
                    return
                if RTUF and tg_ver == host.targets_ver:
                    # P7-E011 R-TUF clause 1 (README E11-01/E11-02): the snapshot named by the new timestamp
                    # equals the local (committed) copy -> neither snapshot nor targets is downloaded.
                    self._rtuf_commit(now, h, od, content, "ts")
                    return
                self.q("q_snap", now)
                self.push(now + self.delay(h), PRI_ARRIVE, "arr_snap", h, od, content)
            else:
                if od:
                    host.chan["tuf"][0] = False
                self.process_holds(h, now, "tuf" if od else None)
            return
        if ts_ver > host.ts_ver:
            # TUF 5.4: new timestamp becomes trusted; then 5.5 snapshot, 5.6 targets
            host.ts_ver = ts_ver; host.ts_sign = ts_sign
            self.q("q_snap", now)
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_snap", h, od, content)
            self.process_holds(h, now, None)
        else:
            # equal version: abort cycle (5.4), nothing changed
            if od:
                host.chan["tuf"][0] = False
            self.process_holds(h, now, "tuf" if od else None)

    def _rtuf_commit(self, now, h, od, content, stage):
        """P7-E011 R-TUF: finish the update cycle with the local (committed) metadata instead of downloading
        it; commit rule = the (b+) branch of arr_targets (README E11-05). No query / verification is
        counted for metadata that is not received (E11-04)."""
        host = self.H[h]
        _tv, _ts, tg_ver, tg = content
        k = "_rtuf_" + stage
        setattr(self, k + "_all", getattr(self, k + "_all") + 1)
        if now >= self.warm:
            setattr(self, k, getattr(self, k) + 1)
        if _tv > host.ts_ver:
            host.ts_ver = _tv; host.ts_sign = _ts
            host.targets_ver = tg_ver; host.targets = tg
        if od:
            host.chan["tuf"][0] = False
        self.process_holds(h, now, "tuf" if od else None)

    def arr_snap(self, now, h, od, content):
        self.ver("v_snap", now)
        if RTUF and RTUF_CLAUSE2 and self.m == "b_plus" and content[2] == self.H[h].targets_ver:
            # P7-E011 R-TUF clause 2 (README E11-03): the targets named by the snapshot equal the local copy.
            self._rtuf_commit(now, h, od, content, "snap")
            return
        self.q("q_targets", now)
        self.push(now + self.delay(h), PRI_ARRIVE, "arr_targets", h, od, content)

    def arr_targets(self, now, h, od, content):
        host = self.H[h]
        self.ver("v_targets", now)
        _tv, _ts, tg_ver, tg = content
        if self.m == "b_plus":
            if _tv > host.ts_ver:        # complete cycle newer than the trusted one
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
            return            # already timed out: response discarded unverified
        self.ver("v_status", now)
        del host.held[ci]
        if revoked_flag:
            self.finalize(h, ci, now, "block", "rev")
        else:
            self.finalize(h, ci, now, "allow", None)

    def arr_status_c(self, now, h, v, revoked_flag):
        """(a') response: verify once, cache (receive time, flag), resolve every
        held call of this host for definition v (queries coalesced per (host, v))."""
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
        if m in ("P", "P_sig", "P_fix"):
            # E013 (E13-01): P_fix judges maturity at the evaluation time now, k*(now) = (now - d) // L.
            # At the call event now == c["t"], so only re-evaluation of held calls differs from P.
            t = now if m == "P_fix" else c["t"]
            kreq = (t - self.d) // self.L if t >= self.d else 0
            if host.k < kreq:
                return "hold", None, {"fresh"}
            if m == "P_sig":
                # P_sig (6절): author tool-signature check, counted by the (c) rule
                # (README I-13): once per host per newly seen signed definition, at the gate.
                key = (v, "author")
                if key not in host.verified:
                    host.verified.add(key)
                    self.ver("v_toolsig", now)
                    if now >= self.warm and self.vers[v]["kind"] == "initial":
                        self.v_toolsig_init += 1
            if v in host.clist:
                return "block", "rev", None
            return "allow", None, None
        if m in ("e", "e_ph", "e_rx"):
            # E012 (E12-01/03): freshness judged at evaluation time `now`
            if host.ek < 0:
                return "hold", None, {"fresh"}
            if m == "e_rx":
                if now - host.erecv > self.L:                       # receive-time age rule (MCPS 8.9)
                    return "hold", None, {"fresh"}
            elif now >= host.ek * self.L + self.L + self.d:         # issued-time expiry kL + L + d
                return "hold", None, {"fresh"}
            if v in host.eclist:
                return "block", "rev", None
            return "allow", None, None
        if m in ("b", "b_plus"):
            if host.ts_sign is None or now >= host.ts_sign + self.L + self.d:
                return "hold", None, {"fresh"}
            if v in host.targets:
                return "allow", None, None
            return "hold", None, {"ny"}
        # c1 / c2 / d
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
            pp = (("s", c["x"] // TOOLS_PER_SERVER), c["gen"])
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
        if self.t_o is not None:          # E012 (E12-10) outage metrics
            if dec == "allow" and now >= self.t_o + self.W and self.first_allow[h] is None:
                self.first_allow[h] = now - (self.t_o + self.W)
            if c["normal"] and self.t_o <= c["t"] < self.t_o + self.W + self.Delta:
                self.out_normal += 1
                if dec != "allow" or now - c["t"] > self.Delta:
                    self.out_err += 1
        # metrics on calls occurring after warm-up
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
            if tx != x and tx // TOOLS_PER_SERVER == x // TOOLS_PER_SERVER:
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
            if self.lost(now):            # E012 (E12-09)
                self.push(now + self.rho, PRI_SEND, "lost_a", h, ci)
            else:
                self.push(now + self.delay(h), PRI_ARRIVE, "arr_status", h, ci, v in self.R_revoked)
            self.push(now + self.Delta, PRI_TIMEOUT, "timeout", h, ci)
            return
        if m == "a_cache":
            ent = host.acache.get(v)
            if ent is not None and now - ent[0] <= self.L:     # cache age from receipt (MCPS 8.9)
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
                if self.lost(now):        # E012 (E12-09)
                    self.push(now + self.rho, PRI_SEND, "lost_ac", h, v)
                else:
                    self.push(now + self.delay(h), PRI_ARRIVE, "arr_status_c", h, v, v in self.R_revoked)
            return
        if m == "c1":
            c["gen"] = self.gen[("t", x)]
        elif m == "d":
            c["gen"] = self.gen[("s", x // TOOLS_PER_SERVER)]
        elif m == "c2" and v in self.pp_issued:
            host.known_pp.add(v)      # server presents the issued passport with the definition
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
                "P_sig": "cert", "b_plus": "tuf", "e": "ecrl", "e_ph": "ecrl", "e_rx": "ecrl",
                "P_fix": "cert"}[self.m]   # E013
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
            "arr_status_c": self.arr_status_c,
            "arr_ecrl": self.arr_ecrl, "lost": self.ev_lost, "lost_a": self.ev_lost_a,
            "lost_ac": self.ev_lost_ac,
        }
        while self.heap:
            t, _pri, _s, kind, args = heapq.heappop(self.heap)
            disp[kind](t, *args)
        undecided = sum(1 for h in range(N_HOSTS) for c in self.calls[h] if "dec" not in c)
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
        }
        for k in Q_COMPONENTS + V_COMPONENTS:
            out[k] = self.cnt[k]
        out["_hold_hist"] = self.hold_hist
        # E003 extras (kept out of the B02 results.csv columns so B02 rows stay byte-identical)
        out["_x_v_toolsig_init"] = self.v_toolsig_init
        out["_x_n3min_count"] = self.n3min_count()
        out["_x_n1_list"] = list(self.n1)
        if RTUF and self.m == "b_plus":    # P7-E011
            out["_x_rtuf_reuse_ts"] = self._rtuf_ts; out["_x_rtuf_reuse_ts_all"] = self._rtuf_ts_all
            out["_x_rtuf_reuse_snap"] = self._rtuf_snap; out["_x_rtuf_reuse_snap_all"] = self._rtuf_snap_all
        # E012 extras (E12-05 size, E12-10 outage)
        items = 0; epochs = 0
        if self.m in ("P", "P_sig", "e", "e_ph", "e_rx", "P_fix"):              # E013: + P_fix
            art = self.certs if self.m in ("P", "P_sig", "P_fix") else self.ecrls
            k = 0
            while k * self.L < self.T:
                if k * self.L >= self.warm:
                    epochs += 1
                    if self.m in ("P", "P_sig", "P_fix"):
                        items += len(art[k]) - (len(art[k - 1]) if k > 0 else 0)   # |Δlog_k|
                    else:
                        items += len(art[k])                                       # |CRL_k|
                k += 1
        out["_x_items"] = items; out["_x_epochs"] = epochs
        out["_x_out_normal"] = self.out_normal; out["_x_out_err"] = self.out_err
        fa = [x for x in self.first_allow if x is not None]
        out["_x_first_allow_max"] = max(fa) if (fa and self.t_o is not None) else None
        out["_x_first_allow_missing"] = (N_HOSTS - len(fa)) if self.t_o is not None else 0
        return out

    def n3min_count(self):
        """N3-min (7절, auxiliary, not used by any verdict): periodic-minimum count only,
        computed as in 재현.md A-1/A-2 -- (queries + verifications) of the scheduled
        periodic rounds sent at t >= warm-up, with no on-demand, hold, pp-status or
        tool-signature traffic. Per round: P/P_sig cert 1+1, b/b_plus ts+snap+targets 3+3,
        c1/c2/d CRL 1+1. (a): every call needs 1+1 (no periodic schedule; this is its floor).
        (a'): not applicable (None) -- no periodic schedule, and its query count depends on
        response delays (cache age runs from receipt), so no delay-free floor exists."""
        m, L, T, warm = self.m, self.L, self.T, self.warm
        if m in ("P", "P_sig", "e", "e_rx", "P_fix"):                          # E013: + P_fix
            k = 0; n = 0
            while k * L < T:
                if k * L >= warm:
                    n += 1
                k += 1
            return 2 * n * N_HOSTS
        if m in ("b", "b_plus", "c1", "c2", "d", "e_ph"):
            per = 6 if m in ("b", "b_plus") else 2
            n = 0
            for h in range(N_HOSTS):
                t = self.H[h].phase
                while t < T:
                    if t >= warm:
                        n += 1
                    t += L
            return per * n
        if m == "a":
            return 2 * sum(1 for h in range(N_HOSTS) for c in self.calls[h] if c["t"] >= warm)
        if m == "a_cache":
            return None
        raise ValueError(m)




# ------------------------------------------------------------------ driver (E012)
def run_task(task):
    setname, cell, method, seed, cp, W = task
    attempts = 0
    errs = []
    while attempts < 2:            # B02 8절: same-seed rerun once
        attempts += 1
        try:
            wl = gen_workload(seed, W, cp["g"])
            cp2 = dict(cp)
            if cp["outage"]:       # pre-reg 4절: t_o = random.Random(s*7 + 12), uniform integer [lo, hi]
                ob = cp["outage_rng"]
                cp2["t_o"] = random.Random(seed * ob["mul"] + ob["add"]).randint(ob["lo"], ob["hi"])
            else:
                cp2["t_o"] = None
            res = Sim(method, cp2, wl, seed).run()
            res["attempts"] = attempts
            res["status"] = "ok"
            res["_t_o"] = cp2["t_o"]
            return (setname, cell, method, seed, res, errs)
        except Exception:
            errs.append(traceback.format_exc())
    return (setname, cell, method, seed, {"status": "missing", "attempts": attempts}, errs)


def cell_params(base, **kw):
    cp = dict(base)
    cp.update(kw)
    return cp


def build_cells(cfg):
    W = cfg["workload"]
    base = {"T": W["T"], "warm": cfg["warmup_end"], "Delta": cfg["verdict"]["Delta"],
            "rho": cfg["rho"], "dist": "uniform", "late_max_mult": 1, "outage": False, "W": 0}
    cells = {}
    G = cfg["grid"]
    n = 0
    for d in G["d"]:                         # same G01-G16 numbering as P7-E002/E003
        for g in G["g"]:
            for r in G["r"]:
                for p in G["p_late"]:
                    n += 1
                    cells[("grid", "G%02d" % n)] = cell_params(base, L=G["L"], d=d, g=g, r=r, p_late=p)
    for cid, c in cfg["diag_cells"].items():  # E008d config.yaml 27-28
        cells[("diag", cid)] = cell_params(base, L=c["L"], d=c["d"], g=c["g"], r=c["r"], p_late=c["p_late"],
                                           dist=c["dist"], late_max_mult=c["late_max_mult"])
    B = cfg["partB"]
    n = 0
    for g in B["g"]:
        for Wl in B["W"]:
            n += 1
            cells[("outage", "B%02d" % n)] = cell_params(base, L=B["L"], d=B["d"], g=g, r=B["r"],
                                                         p_late=B["p_late"], outage=True, W=Wl,
                                                         outage_rng=B["t_o_rng"])
    return cells


def build_tasks(cfg, cells):
    W = cfg["workload"]
    seeds = cfg["seeds"]
    phase1 = []                              # regression: full E003 grid, all E003 methods
    for (setname, cid), cp in cells.items():
        if setname == "grid":
            for method in METHODS:
                for seed in seeds:
                    phase1.append((setname, cid, method, seed, cp, W))
    phase2 = []
    for (setname, cid), cp in cells.items():
        if setname == "grid":
            ms = E_METHODS                    # P reused from phase 1 (E12-08)
        elif setname == "diag":
            ms = cfg["partA_methods"]
        else:
            ms = cfg["partB_methods"]
        for method in ms:
            for seed in seeds:
                phase2.append((setname, cid, method, seed, cp, W))
    return phase1, phase2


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
X_COLS = ["part", "W", "t_o", "late_max_mult", "n3_full_count", "items_sum", "epochs", "out_normal", "out_err",
          "first_allow_max", "first_allow_missing"]


def result_row(cells, r):
    """Row exactly as P7-E002/E003 run.py wrote it (same columns, same formatting)."""
    setname, cid, method, seed, res, errs = r
    cp = cells[(setname, cid)]
    meth = "c" if method in ("c1", "c2") else method
    sub = method if method in ("c1", "c2") else "-"
    row = [setname, cid, cp["L"], cp["d"], cp["g"], cp["r"], cp["p_late"], cp["dist"], meth, sub, seed,
           res["status"], res["attempts"]]
    row += [res.get(c, "") for c in RES_COLS[len(row):]]
    return row


def extra_row_e003(r):
    """results_extra.csv row exactly as P7-E003 run.py wrote it."""
    setname, cid, method, seed, res, errs = r
    meth = "c" if method in ("c1", "c2") else method
    sub = method if method in ("c1", "c2") else "-"
    if res["status"] == "ok":
        full = res["q_total"] + res["v_total"]
        n3m = res["_x_n3min_count"]
        return [setname, cid, meth, sub, seed, "ok", res["_x_v_toolsig_init"], full,
                full - res["v_toolsig"], "" if n3m is None else n3m]
    return [setname, cid, meth, sub, seed, res["status"], "", "", "", ""]


def csv_line(row):
    buf = io.StringIO()
    csv.writer(buf).writerow(row)
    return buf.getvalue()


# ------------------------------------------------------------------ driver (E013)
# Everything above this line is the P7-E012 simulator plus the P_fix branch (E13-01).
# The E012 driver (main/_main/analyse/write_report) is replaced by the E013 driver below.
# result_row / csv_line / RES_COLS / X_COLS / run_task / cell_params above are E012 code unchanged.

E13_SCOLS = ["part", "set", "cell", "L", "d", "g", "r", "p_late", "late_max_mult", "W", "dist", "method",
             "seeds_ok", "seeds_missing",
             "N1", "N1_event_p50", "N1_event_p95", "N1_event_mean", "N2", "N2_num", "N2_den", "N2_upd",
             "N2_upd_den", "N2_sib", "N2_sib_den", "N2_block", "N2_timeout", "N3_full", "N3_core",
             "N3_queries_per1000", "N3_verifs_per1000", "messages_per1000"] + \
            [k + "_per1000" for k in Q_COMPONENTS + V_COMPONENTS] + \
            ["items_per_epoch", "items_sum", "epochs", "calls", "held", "hold_p50", "hold_p95", "hold_max",
             "wrongful_rev_blocks", "revoked_calls", "revoked_allowed",
             "N2_out", "N2_out_num", "N2_out_den", "first_allow_mean", "first_allow_p95", "first_allow_max",
             "first_allow_runs", "first_allow_missing_hosts"]          # = E012 summary.csv columns


def build_cells_A(cfg):
    """E012 build_cells restricted to part A (grid G01-G16 + diag D06/D16); part B not run (E13-06)."""
    W = cfg["workload"]
    base = {"T": W["T"], "warm": cfg["warmup_end"], "Delta": cfg["verdict"]["Delta"],
            "rho": cfg["rho"], "dist": "uniform", "late_max_mult": 1, "outage": False, "W": 0}
    cells = {}
    G = cfg["grid"]
    n = 0
    for d in G["d"]:
        for g in G["g"]:
            for r in G["r"]:
                for p in G["p_late"]:
                    n += 1
                    cells[("grid", "G%02d" % n)] = cell_params(base, L=G["L"], d=d, g=g, r=r, p_late=p)
    for cid, c in cfg["diag_cells"].items():
        cells[("diag", cid)] = cell_params(base, L=c["L"], d=c["d"], g=c["g"], r=c["r"], p_late=c["p_late"],
                                           dist=c["dist"], late_max_mult=c["late_max_mult"])
    return cells


SET_ORDER = {"grid": 0, "diag": 1, "outage": 2}


def sort_results(results):
    results.sort(key=lambda r: (SET_ORDER[r[0]], r[1], ALL_METHODS.index(r[2]), r[3]))   # = E012 analyse


def results_line(cells, r):
    """results.csv row exactly as the E012 analyse() wrote it (part A)."""
    setname, cid, method, seed, res, errs = r
    cp = cells[(setname, cid)]
    if res["status"] != "ok":
        return csv_line(result_row(cells, r) + ["B" if setname == "outage" else "A", cp["W"], "",
                                                cp["late_max_mult"]] + [""] * 7)
    fa = res["_x_first_allow_max"]
    return csv_line(result_row(cells, r) + [
        "B" if setname == "outage" else "A", cp["W"], "" if res["_t_o"] is None else res["_t_o"],
        cp["late_max_mult"], res["q_total"] + res["v_total"], res["_x_items"], res["_x_epochs"],
        res["_x_out_normal"] if cp["outage"] else "", res["_x_out_err"] if cp["outage"] else "",
        "" if fa is None else fa, res["_x_first_allow_missing"] if cp["outage"] else ""])


def summarise(cells, results, methods):
    """Per (cell, method) summary rows, computed with the E012 analyse() code (copied unchanged)."""
    set_of = {c: s for (s, c) in cells}
    ordered = sorted(cells, key=lambda k: (SET_ORDER[k[0]], k[1]))
    A_cells = [c for (s, c) in ordered]
    agg = {}
    for (setname, cid, method, seed, res, errs) in results:
        a = agg.setdefault((cid, method), {"ok": 0, "missing": 0, "hist": {}, "n1max": 0, "n1ev": [], "sums": {},
                                           "fa": [], "fa_missing": 0})
        if res["status"] != "ok":
            a["missing"] += 1
            continue
        a["ok"] += 1
        a["n1max"] = max(a["n1max"], res["N1_run"])
        a["n1ev"] += res["_x_n1_list"]
        for k, v in res.items():
            if isinstance(v, int) and not k.startswith("_") and k not in ("attempts", "N1_run", "ev_window_run"):
                a["sums"][k] = a["sums"].get(k, 0) + v
        for k in ("_x_items", "_x_epochs", "_x_out_normal", "_x_out_err"):
            a["sums"][k] = a["sums"].get(k, 0) + res[k]
        if res["_x_first_allow_max"] is not None:
            a["fa"].append(res["_x_first_allow_max"])
        a["fa_missing"] += res["_x_first_allow_missing"]
        for k, v in res["_hold_hist"].items():
            a["hist"][k] = a["hist"].get(k, 0) + v

    def ratio(x, y):
        return (x / y) if y else ""

    summary = {}
    lines = {}
    for cid in A_cells:
        for method in methods:
            a = agg[(cid, method)]
            s = a["sums"]
            cp = cells[(set_of[cid], cid)]
            calls = s.get("calls", 0)

            def p1(k, s=s, calls=calls):
                return (1000.0 * s.get(k, 0) / calls) if calls else ""
            ev = sorted(a["n1ev"])
            fa = sorted(a["fa"])
            row = {
                "part": "A", "set": set_of[cid], "cell": cid,
                "L": cp["L"], "d": cp["d"], "g": cp["g"], "r": cp["r"], "p_late": cp["p_late"],
                "late_max_mult": cp["late_max_mult"], "W": cp["W"], "dist": cp["dist"], "method": method,
                "seeds_ok": a["ok"], "seeds_missing": a["missing"],
                "N1": a["n1max"], "N1_event_p50": ev[(len(ev) - 1) // 2] if ev else "",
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
                "items_per_epoch": ratio(s.get("_x_items", 0), s.get("_x_epochs", 0)),
                "items_sum": s.get("_x_items", 0), "epochs": s.get("_x_epochs", 0),
                "calls": calls, "held": s.get("held", 0),
                "hold_p50": pct(a["hist"], 0.5), "hold_p95": pct(a["hist"], 0.95),
                "hold_max": max(a["hist"]) if a["hist"] else "",
                "wrongful_rev_blocks": s.get("wrongful_rev_blocks", 0),
                "revoked_calls": s.get("revoked_calls", 0), "revoked_allowed": s.get("revoked_allowed", 0),
                "N2_out": ratio(s.get("_x_out_err", 0), s.get("_x_out_normal", 0)) if cp["outage"] else "",
                "N2_out_num": s.get("_x_out_err", 0) if cp["outage"] else "",
                "N2_out_den": s.get("_x_out_normal", 0) if cp["outage"] else "",
                "first_allow_mean": (sum(fa) / len(fa)) if fa else "",
                "first_allow_p95": fa[max(0, math.ceil(0.95 * len(fa)) - 1)] if fa else "",
                "first_allow_max": fa[-1] if fa else "",
                "first_allow_runs": len(fa) if cp["outage"] else "",
                "first_allow_missing_hosts": a["fa_missing"] if cp["outage"] else "",
            }
            for k in Q_COMPONENTS + V_COMPONENTS:
                row[k + "_per1000"] = p1(k)
            summary[(cid, method)] = row
            lines[(cid, method)] = csv_line([row[c] for c in E13_SCOLS])
    return A_cells, set_of, summary, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=None)
    ap.add_argument("--seeds", default=None, help="smoke only: comma list overriding config seeds")
    ap.add_argument("--procs", type=int, default=None)
    ap.add_argument("--smoke", action="store_true",
                    help="smoke only: regression is compared by key only (a seed subset cannot match whole files)")
    args = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    cfg_path = args.config if os.path.isabs(args.config) else os.path.join(here, args.config)
    cfg = load_config(cfg_path)
    if args.seeds:
        cfg["seeds"] = [int(s) for s in args.seeds.split(",")]
    out = args.out or here
    os.makedirs(out, exist_ok=True)
    logf = open(os.path.join(out, "log.txt"), "w", encoding="utf-8")
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass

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
        log("P7-E013 end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
        logf.close()


def _main(cfg, cfg_path, here, out, args, log):
    log("P7-E013 start %s (wall-clock bookkeeping only; not used by any metric or verdict)"
        % datetime.now().isoformat(timespec="seconds"))
    with open(os.path.abspath(__file__), "rb") as fh:
        log("run.py sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    with open(cfg_path, "rb") as fh:
        log("config.yaml sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    log("python %s" % sys.version.replace("\n", " "))

    def sha(b):
        return hashlib.sha256(b).hexdigest()
    R = cfg["regression"]
    ref = {}
    for key in ("results", "summary"):
        pth = os.path.normpath(os.path.join(here, R["e012_" + key]))
        with open(pth, "rb") as fh:
            b = fh.read()
        log("E012 %s.csv sha256 %s (expected %s)" % (key, sha(b), R["e012_" + key + "_sha256"]))
        if sha(b) != R["e012_" + key + "_sha256"]:
            log("STOP: E012 %s.csv sha256 differs from config" % key)
            sys.exit(3)
        ref[key] = b.decode("utf-8").splitlines(keepends=True)

    cells = build_cells_A(cfg)
    seeds = cfg["seeds"]
    reg_methods = cfg["regression_methods"]          # P, e, e_rx
    new_methods = cfg["new_methods"]                 # P_fix
    methods = cfg["methods"]                         # P, P_fix, e, e_rx (summary order)
    W = cfg["workload"]
    ordered = sorted(cells, key=lambda k: (SET_ORDER[k[0]], k[1]))
    phase1 = [(s, c, m, sd, cells[(s, c)], W) for (s, c) in ordered for m in reg_methods for sd in seeds]
    phase2 = [(s, c, m, sd, cells[(s, c)], W) for (s, c) in ordered for m in new_methods for sd in seeds]
    log("cells: part A %d (grid %d, diag %d); part B not run; phase1 (regression vs E012: %s) %d runs, "
        "phase2 (%s) %d runs, seeds %d"
        % (len(cells), sum(1 for k in cells if k[0] == "grid"), sum(1 for k in cells if k[0] == "diag"),
           ",".join(reg_methods), len(phase1), ",".join(new_methods), len(phase2), len(seeds)))
    procs = args.procs or max(1, (os.cpu_count() or 2) - 2)
    log("processes %d" % procs)

    def run_batch(tasks, label):
        res = []
        with Pool(procs) as pool:
            for i, r in enumerate(pool.imap_unordered(run_task, tasks, chunksize=4)):
                res.append(r)
                setname, cid, method, seed, rr, errs = r
                for e in errs:
                    log("ERROR %s %s %s seed %d attempt-failure:\n%s" % (setname, cid, method, seed, e))
                if (i + 1) % 2000 == 0:
                    log("%s progress %d/%d" % (label, i + 1, len(tasks)))
        return res

    # ---- phase 1: regression P, (e), (e-rx) vs E012 (E13-03) -- stop if not byte-identical
    res1 = run_batch(phase1, "phase1")
    sort_results(res1)
    new_res_lines = [results_line(cells, r) for r in res1]
    seedset = set(str(s) for s in seeds)
    ref_res = []
    ref_res_key = {}
    for ln in ref["results"][1:]:
        f = next(csv.reader([ln]))
        if f[len(RES_COLS)] == "A" and f[8] in reg_methods:    # columns part, method
            ref_res_key[(f[1], f[8], f[10])] = ln
            if f[10] in seedset:
                ref_res.append(ln)
    hdr_ok = csv_line(RES_COLS + X_COLS) == ref["results"][0]
    reg_rows = []
    n_same = 0
    for ln, r in zip(new_res_lines, res1):
        key = (r[1], r[2], str(r[3]))
        same = int(ref_res_key.get(key) == ln)
        n_same += same
        reg_rows.append(["results", key[0], key[1], key[2], same])
    res_bytes_ok = hdr_ok and "".join(new_res_lines) == "".join(ref_res)
    A1, set_of1, summ1, slines1 = summarise(cells, res1, reg_methods)
    ref_sum_key = {}
    for ln in ref["summary"][1:]:
        f = next(csv.reader([ln]))
        if f[0] == "A" and f[11] in reg_methods:
            ref_sum_key[(f[2], f[11])] = ln
    shdr_ok = csv_line(E13_SCOLS) == ref["summary"][0]
    n_sum_same = 0
    new_sum = []
    ref_sum = []
    for c in A1:
        for m in reg_methods:
            same = int(ref_sum_key.get((c, m)) == slines1[(c, m)])
            n_sum_same += same
            reg_rows.append(["summary", c, m, "all", same])
            new_sum.append(slines1[(c, m)])
            ref_sum.append(ref_sum_key.get((c, m), ""))
    sum_bytes_ok = shdr_ok and "".join(new_sum) == "".join(ref_sum)
    with open(os.path.join(out, "regression.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "cell", "method", "seed", "row_byte_identical_to_E012"])
        for r in reg_rows:
            w.writerow(r)
    reg_ok = res_bytes_ok and sum_bytes_ok and n_same == len(res1) and n_sum_same == len(A1) * len(reg_methods)
    log("regression (E13-03): results rows %d, identical to E012 by key %d, concatenated bytes %s "
        "(sha256 E012-subset %s / E013 %s); summary rows %d, identical %d, concatenated bytes %s -> %s"
        % (len(res1), n_same, "same" if res_bytes_ok else "DIFF",
           sha("".join(ref_res).encode("utf-8")), sha("".join(new_res_lines).encode("utf-8")),
           len(A1) * len(reg_methods), n_sum_same, "same" if sum_bytes_ok else "DIFF",
           "PASS" if reg_ok else "FAIL"))
    if not reg_ok and not args.smoke:
        log("STOP: regression failed -- phase 2 (P_fix) not run (E13-03)")
        with open(os.path.join(out, "verdict.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# P7-E013 판정 보고\n\n- 상태: **중단 — 회귀 점검 실패** (results %d/%d행 · summary %d/%d행 일치). "
                     "P_fix 실행하지 않음.\n" % (n_same, len(res1), n_sum_same, len(A1) * len(reg_methods)))
        sys.exit(2)

    # ---- phase 2: P_fix
    res2 = run_batch(phase2, "phase2")
    results = res1 + res2
    sort_results(results)
    n_fail_attempts = sum(len(r[5]) for r in results)
    n_missing = sum(1 for r in results if r[4]["status"] != "ok")
    with open(os.path.join(out, "results.csv"), "w", newline="", encoding="utf-8") as fh:
        fh.write(csv_line(RES_COLS + X_COLS))
        for r in results:
            fh.write(results_line(cells, r))
    A_cells, set_of, summary, slines = summarise(cells, results, methods)
    with open(os.path.join(out, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        fh.write(csv_line(E13_SCOLS))
        for c in A_cells:
            for m in methods:
                fh.write(slines[(c, m)])

    # ---- success criteria (02_설계.md 8절 P7-E013 행, E13-04)
    Delta = cfg["verdict"]["Delta"]
    runs = {(r[1], r[2], r[3]): r[4] for r in results}
    c1_cells = [c for c in A_cells if summary[(c, "P_fix")]["N1"] <= Delta]
    c1 = len(c1_cells) == len(A_cells)
    G = [c for c in A_cells if set_of[c] == "grid"]
    c2_rows = []
    for c in G:
        sp, sf = summary[(c, "P")], summary[(c, "P_fix")]
        eqN1 = sf["N1"] == sp["N1"]
        eqN2 = sf["N2"] == sp["N2"] and sf["N2_num"] == sp["N2_num"] and sf["N2_den"] == sp["N2_den"]
        eqN3 = sf["N3_full"] == sp["N3_full"]
        nd = 0
        for s in seeds:
            a, b = runs[(c, "P", s)], runs[(c, "P_fix", s)]
            if any(a.get(k) != b.get(k) for k in ("N1_run", "n1_events", "normal_err", "normal", "q_total",
                                                   "v_total", "calls", "held")):
                nd += 1
        c2_rows.append((c, sp["N1"], sf["N1"], sp["N2"], sf["N2"], sp["N3_full"], sf["N3_full"],
                        sp["held"], sf["held"], int(eqN1), int(eqN2), int(eqN3), nd))
    c2 = all(r[9] and r[10] and r[11] for r in c2_rows)
    d58 = runs.get(("D06", "P_fix", 58))
    d58p = runs.get(("D06", "P", 58))
    c3 = d58 is not None and d58["status"] == "ok" and d58["N1_run"] < Delta
    ok_all = c1 and c2 and c3 and reg_ok and n_missing == 0

    with open(os.path.join(out, "criteria.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["criterion", "where", "value", "bound", "pass"])
        for c in A_cells:
            v = summary[(c, "P_fix")]["N1"]
            w.writerow(["C1 P_fix N1 <= Delta", c, v, Delta, int(v <= Delta)])
        for r in c2_rows:
            w.writerow(["C2 P_fix N1 = P N1", r[0], r[2], r[1], r[9]])
            w.writerow(["C2 P_fix N2 = P N2", r[0], r[4], r[3], r[10]])
            w.writerow(["C2 P_fix N3_full = P N3_full", r[0], r[6], r[5], r[11]])
        w.writerow(["C3 D06 seed 58 P_fix N1_run < Delta", "D06/seed58",
                    "" if d58 is None else d58.get("N1_run", ""), Delta, int(c3)])
        w.writerow(["regression P,e,e_rx byte-identical to E012", "results+summary", "PASS" if reg_ok else "FAIL",
                    "PASS", int(reg_ok)])

    # ---- P_fix versus (e): differences per cell (report only, no verdict -- E13-05)
    cmp_rows = []
    with open(os.path.join(out, "compare_Pfix_vs_e.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "N1_Pfix", "N1_e", "N1_diff", "N2_Pfix", "N2_e", "N2_diff", "N3_Pfix", "N3_e",
                    "N3_diff", "N3_rel_diff", "held_Pfix", "held_e", "held_diff",
                    "N1_P", "N2_P", "N3_P", "held_P"])
        for c in A_cells:
            f, e, p = summary[(c, "P_fix")], summary[(c, "e")], summary[(c, "P")]
            row = [c, f["N1"], e["N1"], f["N1"] - e["N1"], f["N2"], e["N2"], f["N2"] - e["N2"],
                   f["N3_full"], e["N3_full"], f["N3_full"] - e["N3_full"], f["N3_full"] / e["N3_full"] - 1.0,
                   f["held"], e["held"], f["held"] - e["held"], p["N1"], p["N2"], p["N3_full"], p["held"]]
            cmp_rows.append(row)
            w.writerow(row)

    vj = {"run_id": "P7-E013", "success": ok_all,
          "C1_PFix_N1_le_Delta_cells": len(c1_cells), "A_cells": len(A_cells), "C1": c1,
          "C1_fail_cells": [c for c in A_cells if c not in c1_cells],
          "C2_G_cells_equal_N1_N2_N3": sum(1 for r in c2_rows if r[9] and r[10] and r[11]), "C2": c2,
          "C2_runs_differing_reference": sum(r[12] for r in c2_rows),
          "C3_D06_seed58_N1_Pfix": None if d58 is None else d58.get("N1_run"),
          "C3_D06_seed58_N1_P": None if d58p is None else d58p.get("N1_run"), "C3": c3,
          "regression": "PASS" if reg_ok else "FAIL", "regression_results_rows": len(res1),
          "regression_results_rows_identical": n_same,
          "regression_summary_rows": len(A1) * len(reg_methods), "regression_summary_rows_identical": n_sum_same,
          "attempt_failures": n_fail_attempts, "missing_runs": n_missing, "runs": len(results)}
    with open(os.path.join(out, "verdict.json"), "w", encoding="utf-8") as fh:
        json.dump(vj, fh, ensure_ascii=False, indent=1)
    log("CRITERIA: C1 P_fix N1<=Delta %d/%d cells -> %s | C2 G-cells P_fix=P (N1,N2,N3) %d/%d -> %s | "
        "C3 D06 seed58 N1 P_fix %s (P %s) < %d -> %s | regression %s | success %s"
        % (len(c1_cells), len(A_cells), c1, vj["C2_G_cells_equal_N1_N2_N3"], len(G), c2,
           vj["C3_D06_seed58_N1_Pfix"], vj["C3_D06_seed58_N1_P"], Delta, c3, vj["regression"], ok_all))
    log("attempt failures %d, missing runs %d" % (n_fail_attempts, n_missing))
    write_report(cfg, cells, set_of, A_cells, methods, summary, c2_rows, cmp_rows, vj, out)


def write_report(cfg, cells, set_of, A_cells, methods, summary, c2_rows, cmp_rows, vj, out):
    """verdict.md generated from the computed values (no hand-written numbers)."""
    Delta = cfg["verdict"]["Delta"]
    L = []
    L.append("# P7-E013 판정 보고 (run.py가 생성 — 손으로 적은 수치 없음)\n")
    L.append("근거: `02_설계.md` 8절 P7-E013 행 성공 기준. 출처 파일: `summary.csv` · `criteria.csv` · "
             "`compare_Pfix_vs_e.csv` · `verdict.json` · `regression.csv`. 시드 %d–%d(%d개) 합산. N3 = N3_full(1000호출당). "
             "Δ = %d. 허용 오차 0.\n" % (min(cfg["seeds"]), max(cfg["seeds"]), len(cfg["seeds"]), Delta))
    L.append("## ① 성공 기준\n")
    L.append("- 종합: **%s**" % ("성공(세 기준 + 회귀 모두 충족)" if vj["success"] else "성공 아님"))
    L.append("- C1 P_fix 18칸 모두 N1 ≤ Δ: %s (%d / %d칸, 실패 칸 %s)"
             % ("충족" if vj["C1"] else "미충족", vj["C1_PFix_N1_le_Delta_cells"], vj["A_cells"],
                vj["C1_fail_cells"] or "없음"))
    L.append("- C2 G01–G16에서 P_fix와 P의 N1·N2·N3 같음: %s (%d / 16칸) · 참고: (N1_run·n1_events·normal_err·normal·"
             "q_total·v_total·calls·held 중 하나라도 다른 실행) %d건"
             % ("충족" if vj["C2"] else "미충족", vj["C2_G_cells_equal_N1_N2_N3"], vj["C2_runs_differing_reference"]))
    L.append("- C3 D06 시드 58 P_fix N1 < Δ: %s (P_fix %s · P %s)"
             % ("충족" if vj["C3"] else "미충족", vj["C3_D06_seed58_N1_Pfix"], vj["C3_D06_seed58_N1_P"]))
    L.append("- 회귀(P·(e)·(e-rx) 대 E012): %s — results %d행 중 %d행 · summary %d행 중 %d행 바이트 동일"
             % (vj["regression"], vj["regression_results_rows"], vj["regression_results_rows_identical"],
                vj["regression_summary_rows"], vj["regression_summary_rows_identical"]))
    L.append("- 실행 %d회 · 시도 실패 %d · 결측 %d\n" % (vj["runs"], vj["attempt_failures"], vj["missing_runs"]))
    L.append("## ② 18칸 × 방식 (N1 최댓값 · N2 · N3 · 보류 호출 수)\n")
    L.append("| 칸 | d,g,r,p_late,late×L | 방식 | N1 | N2 | N3 | 보류 |")
    L.append("|---|---|---|---|---|---|---|")
    for c in A_cells:
        cp = cells[(set_of[c], c)]
        for m in methods:
            s = summary[(c, m)]
            L.append("| %s | %s,%s,%s,%s,%s | %s | %d | %r | %r | %d |"
                     % (c, cp["d"], cp["g"], cp["r"], cp["p_late"], cp["late_max_mult"], m, s["N1"], s["N2"],
                        s["N3_full"], s["held"]))
    L.append("\n## ③ G01–G16 P 대 P_fix (C2)\n")
    L.append("| 칸 | N1 P | N1 P_fix | N2 P | N2 P_fix | N3 P | N3 P_fix | 보류 P | 보류 P_fix | 같음 N1·N2·N3 | 다른 실행(참고) |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in c2_rows:
        L.append("| %s | %d | %d | %r | %r | %r | %r | %d | %d | %d·%d·%d | %d |" % r)
    L.append("\n## ④ P_fix 대 (e) 칸별 차이 (보고용, 판정 아님)\n")
    L.append("| 칸 | N1 P_fix | N1 (e) | N1 차 | N2 P_fix | N2 (e) | N2 차 | N3 P_fix | N3 (e) | N3 차 | N3 상대 차 | 보류 P_fix | 보류 (e) | 보류 차 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in cmp_rows:
        L.append("| %s | %d | %d | %d | %r | %r | %r | %r | %r | %r | %r | %d | %d | %d |" % tuple(r[:14]))
    L.append("")
    with open(os.path.join(out, "verdict.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
