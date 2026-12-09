#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E018 cum_e018: byte copy of P7-E014/run.py (sha256 4c687601aa8f...) + CRN option only (B06 0절; off = original
path) + observer subclass CumObsSim (no behaviour change); lines tagged "P7-E018" (01_B06_사전등록.md v1.2 2절 N2).
The E014 driver below is not run by P7-E018 (run.py imports gen_workload / Sim / CumObsSim / cells / row helpers).
--- original E014 docstring ---
P7-E014 (B05): MCPS CRL cache-age readings (pre-registration 01_B05_사전등록.md, registered 14729e4c;
design 02_설계.md 8절 P7-E014 row). Copy of 연구/P7_MCP도구신선도/실험/P7-E013/run.py
(sha256 1e617a22bbb9956b16a9af91f4df8bd2832ac9b1992e2d0ee0fee81bdcffbf4c) with
  (가) new method branches (E14-01..): e_rx0 (R1-off), e_rq (R2-on), e_rq0 (R2-off), e_ua (R3), e_nc (R0, reference)
  (나) late_hi = int(late_max_mult * L), stop if not an integer (late_max_mult 0.5 cells).
Paths of P, P_fix, e, e_rx are unchanged (phase 1 = byte-identical regeneration of E013 results/summary).
The E013 driver (main/_main/write_report) is replaced by the E014 driver.
Usage: python run.py --config config.yaml

--- original E013 docstring ---
P7-E013: D06 defect-fix check (decision P7-33 = A; design 02_설계.md 8절 P7-E013 row).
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
METHODS = ["P", "P_sig", "a", "a_cache", "b", "b_plus", "c1", "c2", "d"]
B02_METHODS = ["P", "a", "b", "c1", "c2", "d"]
E_METHODS = ["e", "e_ph", "e_rx"]                       # E012
ALL_METHODS = METHODS + E_METHODS + ["P_fix"]           # E012 (sort order) + E013 P_fix (last, so E012 order unchanged)
NEW_E = ["e_rx0", "e_rq", "e_rq0", "e_ua", "e_nc"]      # E014 (E14-01..05): new CRL cache-age readings
ALL_METHODS = ALL_METHODS + NEW_E                       # E014: appended last, so E013 sort order unchanged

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
def gen_workload(seed, W, g):
    """Common random numbers: everything here comes from random.Random(seed).
    Draw order (I-01): updates (time, tool) x n -> revocation times -> f values
    -> revocation targets in chronological order -> calls host 0..9."""
    rng = random.Random(seed)
    T = W["T"]
    updates = [(rng.randint(W["upd_lo"], W["upd_hi"]), rng.randrange(N_TOOLS))
               for _ in range(W["n_updates"])]
    rev_times = [rng.randint(W["rev_lo"], W["rev_hi"]) for _ in range(W["n_revocations"])]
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
        while True:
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
                 "chan", "phase", "acache", "apend", "ek", "eclist", "erecv", "ebase")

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
        self.ebase = None    # E014: age basis time of the held CRL (e_rx0 / e_rq / e_rq0 / e_ua)


class Sim:
    def __init__(self, method, cp, wl, seed):
        self.m = method
        self.L = cp["L"]; self.d = cp["d"]; self.r = cp["r"]
        self.p_late = cp["p_late"]; self.dist = cp["dist"]
        self.Delta = cp["Delta"]; self.rho = cp["rho"]
        self.T = cp["T"]; self.warm = cp["warm"]
        _lh = cp["late_max_mult"] * cp["L"]              # E012 (E12-06): no default
        if _lh != int(_lh):                               # E014 (나): stop if not an integer
            raise ValueError("late_max_mult * L is not an integer: %r" % (_lh,))
        self.late_hi = int(_lh)                           # E014 (나)
        self.crn = bool(cp.get("crn", False))             # P7-E018 (B06 0절): common delay table; False = original path
        self.crn_seed = seed                              # P7-E018
        self.crn_n = {}                                   # P7-E018: (host, c) -> next label index j
        self.ua = {}                                      # E014 (e_ua): k -> updated_at of CRL_k
        self.n_base_same_k = 0                            # E014: basis changed by same-number re-receipt (e_rx, e_rq)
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
                        "P_fix": {"fresh": "cert"},           # E013
                        "e_rx0": {"fresh": "ecrl"}, "e_rq": {"fresh": "ecrl"}, "e_rq0": {"fresh": "ecrl"},
                        "e_ua": {"fresh": "ecrl"}, "e_nc": {"fresh": "ecrl"}}[method]   # E014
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

    def _lab(self, h, c, now):                                           # P7-E018 (B06 0절): CRN label (c, j)
        if c in (1, 4):                                                   # P7-E018: periodic request, j = epoch k
            if now % self.L:                                              # P7-E018
                raise RuntimeError("CRN: periodic request off the kL schedule")   # P7-E018
            return (c, now // self.L)                                     # P7-E018
        j = self.crn_n.get((h, c), 0)                                     # P7-E018: per-host order of c, from 0
        self.crn_n[(h, c)] = j + 1                                        # P7-E018
        return (c, j)                                                     # P7-E018

    def _crn_delay(self, h, lab):                                         # P7-E018 (B06 0절): delay from the label
        if lab is None:                                                   # P7-E018: unlabelled request kind
            raise RuntimeError("CRN: request kind without a label")       # P7-E018
        c, j = lab                                                        # P7-E018
        if j >= 10 ** 4:                                                  # P7-E018: key-collision guard -> stop
            raise RuntimeError("CRN: label index j >= 10^4 (host %d, c %d)" % (h, c))   # P7-E018
        rng = random.Random(self.crn_seed * 10 ** 7 + h * 10 ** 5 + c * 10 ** 4 + j)   # P7-E018
        u = rng.random()                                                  # P7-E018: same draw as link.draw_delay
        if u < self.p_late:                                               # P7-E018
            return self.d + rng.randint(1, self.late_hi)                  # P7-E018
        if self.dist == "worst":                                          # P7-E018 (as the sequential path)
            return self.d                                                 # P7-E018
        return rng.randint(0, self.d)                                     # P7-E018

    def delay(self, h, lab=None):                                         # P7-E018: + lab (used only with CRN on)
        if self.crn:                                                      # P7-E018: CRN on -> labelled draw
            return self._crn_delay(h, lab)                                # P7-E018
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
        if m in ("P", "b", "P_sig", "b_plus", "e", "e_ph", "e_rx", "P_fix") or m in NEW_E:   # E013: + P_fix; E014: + NEW_E
            k = 0
            while k * L < T:
                self.push(k * L, PRI_SIGN, "sign", k)
                k += 1
        if m in ("P", "P_sig", "e", "e_rx", "P_fix") or m in NEW_E:            # E013: + P_fix; E014: + NEW_E (kL)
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
        elif self.m in NEW_E:
            # E014: same CRL_k as (e) (E12-01). updated_at (R3, E14-04) = the kL that first carried the current
            # revoked set ("last modified", spec -00 1368-1369); 0 while no revocation has happened.
            self.ecrls[k] = frozenset(self.R_revoked.keys())
            self.ecrl_latest = k
            if k > 0 and self.ecrls[k] == self.ecrls[k - 1]:
                self.ua[k] = self.ua[k - 1]
            else:
                self.ua[k] = 0 if not self.ecrls[k] else k * self.L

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
            self.push(now + self.delay(h, self._lab(h, 2 if od else 1, now) if self.crn else None), PRI_ARRIVE, "arr_cert", h, od, k, self.certs[k])   # P7-E018: CRN label
        elif chan == "ecrl":
            # E012 (e) family: response = latest CRL issued by R at the send time
            self.q("q_crl", now)
            if self.lost(now):
                if od:
                    self.push(now + self.rho, PRI_SEND, "lost", h, chan)
                return
            k = self.ecrl_latest
            if self.m in NEW_E:          # E014: the response also carries its request (= generation) time (E12-01)
                self.push(now + self.delay(h, self._lab(h, 5 if od else 4, now) if self.crn else None), PRI_ARRIVE, "arr_ecrl", h, od, k, self.ecrls[k], now)   # P7-E018: CRN label
            else:
                self.push(now + self.delay(h, self._lab(h, 5 if od else 4, now) if self.crn else None), PRI_ARRIVE, "arr_ecrl", h, od, k, self.ecrls[k])   # P7-E018: CRN label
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

    def arr_cert(self, now, h, od, k, clist):
        host = self.H[h]
        self.ver("v_cert", now)
        if k > host.k:
            host.k = k; host.clist = clist
        if od:
            host.chan["cert"][0] = False
        self.process_holds(h, now, "cert" if od else None)

    def arr_ecrl(self, now, h, od, k, clist, sent=None):
        """E012 (E12-01/03): (e)(e-ph) keep a CRL only if newer; (e-rx) also refreshes the
        receive time when the same CRL number is received again.
        E014 (E14-01..05): new readings set the age basis host.ebase; after any response they
        re-evaluate holds with answered = "ecrl" (common requery rule now + rho, E14-06)."""
        host = self.H[h]
        self.ver("v_crl", now)
        if self.m in NEW_E:
            m = self.m
            if k > host.ek:
                host.ek = k; host.eclist = clist
                if m == "e_rx0":
                    host.ebase = now                         # R1 receive time, no same-number refresh
                elif m in ("e_rq", "e_rq0"):
                    host.ebase = sent                        # R2 request time
                elif m == "e_ua":
                    host.ebase = self.ua[k]                  # R3 updated_at
            elif k == host.ek and m == "e_rq":
                nb = max(host.ebase, sent)                   # R2-on: same number -> max(basis, request time)
                if nb != host.ebase:
                    self.n_base_same_k += 1
                    host.ebase = nb
            if od:
                host.chan["ecrl"][0] = False
            self.process_holds(h, now, "ecrl")
            return
        if self.m == "e_rx" and k == host.ek and host.erecv != now:   # E014: count only (no state change)
            self.n_base_same_k += 1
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

    def arr_ts(self, now, h, od, content):
        host = self.H[h]
        self.ver("v_ts", now)
        ts_ver, ts_sign, tg_ver, tg = content
        if self.m == "b_plus":
            # (b+) (design 6절): a new timestamp is not trusted until its snapshot and
            # targets have arrived (TUF 5.4-5.6 completed); trust is applied in arr_targets.
            if ts_ver > host.ts_ver:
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

    def arr_snap(self, now, h, od, content):
        self.ver("v_snap", now)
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
        if m in NEW_E:
            # E014 (E14-01..05): common gate -- age = now - basis > L -> hold and refresh; e_nc has no age check
            if host.ek < 0:
                return "hold", None, {"fresh"}
            if m != "e_nc" and now - host.ebase > self.L:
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
                if self.m in NEW_E and chan == answered:
                    # E014 (E14-06): after a response, still stale -> requery at now + rho (no same-tick chain)
                    if not st[1]:
                        st[1] = True
                        self.push(now + self.rho, PRI_SEND, "requery", h, chan)
                    continue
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
                "P_fix": "cert",           # E013
                "e_rx0": "ecrl", "e_rq": "ecrl", "e_rq0": "ecrl", "e_ua": "ecrl", "e_nc": "ecrl"}[self.m]   # E014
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
        # E012 extras (E12-05 size, E12-10 outage)
        items = 0; epochs = 0
        if self.m in ("P", "P_sig", "e", "e_ph", "e_rx", "P_fix") or self.m in NEW_E:   # E013: + P_fix; E014: + NEW_E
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
        out["_x_base_same_k"] = self.n_base_same_k                            # E014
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
        if m in ("P", "P_sig", "e", "e_rx", "P_fix") or m in NEW_E:            # E013: + P_fix; E014: + NEW_E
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


# P7-E018: observer subclass (B06 2절; no behaviour change)
class CumObsSim(Sim):
    """P7-E018 observer only (B06 2절 지표): registry requests (host, kind c, send tick, logical response bytes).
    No behaviour change. Cumulative-certificate body = the author's comparison encoding (B06 2절 부 C):
    cert {k, L, d, seq, revoked} + sig, revoked = sorted definition hashes of all revocations so far;
    CRL {k, issued, expires, revoked} + sig as in the implementation. Hash = 64 chars, sig = 88 chars."""
    cbytes = None
    HASH = "0" * 64
    SIG = "A" * 88

    def __init__(self, *a, **k):
        Sim.__init__(self, *a, **k)
        self.x_req = []
        self.x_arr = [[] for _ in range(N_HOSTS)]
        self._bl = {}

    def _len(self, key):
        if self.cbytes is None:
            return None
        b = self._bl.get(key)
        if b is None:
            k = key[1]
            if key[0] == "c":
                n = len(self.certs[k])
                obj = {"body": {"k": k, "L": self.L, "d": self.d, "seq": n, "revoked": [self.HASH] * n}, "sig": self.SIG}
            else:
                obj = {"body": {"k": k, "issued": k * self.L, "expires": k * self.L + self.L + self.d,
                                "revoked": [self.HASH] * len(self.ecrls[k])}, "sig": self.SIG}
            b = len(self.cbytes(obj))
            self._bl[key] = b
        return b

    def send(self, h, chan, now, od):
        if chan == "cert":
            self.x_req.append((h, 2 if od else 1, now, self._len(("c", self.cert_latest))))
        elif chan == "ecrl":
            self.x_req.append((h, 5 if od else 4, now, self._len(("e", self.ecrl_latest))))
        else:
            self.x_req.append((h, 0, now, None))
        Sim.send(self, h, chan, now, od)

    def arr_cert(self, now, h, od, k, clist):
        self.x_arr[h].append((now, "cert", k, self.H[h].k))
        Sim.arr_cert(self, now, h, od, k, clist)

    def arr_ecrl(self, now, h, od, k, clist, sent=None):
        self.x_arr[h].append((now, "ecrl", k, self.H[h].ek))
        Sim.arr_ecrl(self, now, h, od, k, clist, sent)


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


# ------------------------------------------------------------------ driver (E014)
# Everything above this line is the P7-E013 simulator plus the E014 branches (가)(나) and the E013 helpers
# build_cells_A / sort_results / results_line / summarise (unchanged). The E013 driver is replaced below.

EXTRA_RES_COLS = ["base_same_k"]                       # E014: basis changed by same-number re-receipt (e_rx, e_rq)
EXTRA_SUM_COLS = ["runs_N1_gt_Delta", "runs_N1_gt_L", "N1_max_seeds", "base_same_k_sum"]
TRACE_READINGS = ["e_rx", "e_rx0", "e_rq", "e_rq0", "e_ua", "e_nc"]


def build_cells_E14(cfg):
    """Pre-reg 4절: 10 late cells x late_max_mult {0.5, 1, 2, 4} + 8 synchronous cells = 48."""
    W = cfg["workload"]
    base = {"T": W["T"], "warm": cfg["warmup_end"], "Delta": cfg["verdict"]["Delta"],
            "rho": cfg["rho"], "dist": cfg["dist"], "late_max_mult": 1, "outage": False, "W": 0}
    cells = {}
    orig = {}                                          # E014 cell -> original E012/E013 cell (internal check)
    for cid, (d, g, r, p) in cfg["late_cells"].items():
        setname = "diag" if cid.startswith("D") else "grid"
        for mult in cfg["late_max_mult"]:
            name = "%sm%s" % (cid, mult)
            cells[(setname, name)] = cell_params(base, L=cfg["L"], d=d, g=g, r=r, p_late=p, late_max_mult=mult)
            if (setname == "grid" and mult == 1) or (setname == "diag" and mult == 2):
                orig[name] = cid
    for cid, (d, g, r, p) in cfg["sync_cells"].items():
        cells[("grid", cid)] = cell_params(base, L=cfg["L"], d=d, g=g, r=r, p_late=p, late_max_mult=1)
        orig[cid] = cid
    return cells, orig


class TraceSim(Sim):
    """Recording-only subclass (pre-reg 5절 원인 추적): simulator behaviour unchanged."""

    def __init__(self, *a, **k):
        Sim.__init__(self, *a, **k)
        self.rec = []

    def _base(self, host):
        if self.m in NEW_E:
            return host.ebase
        if self.m == "e_rx":
            return host.erecv
        return None

    def ev_revoke(self, now, i):
        Sim.ev_revoke(self, now, i)
        self.rec.append((now, None, "revoke", {"i": i, "v": self.revs[i]["v"]}))

    def ev_sign(self, now, k):
        Sim.ev_sign(self, now, k)
        if k in self.ecrls:
            self.rec.append((now, None, "sign", {"k": k, "set": sorted(self.ecrls[k]),
                                                 "updated_at": self.ua.get(k)}))

    def send(self, h, chan, now, od):
        self.rec.append((now, h, "send", {"od": od, "latest": self.ecrl_latest,
                                          "inflight": self.H[h].chan[chan][0]}))
        Sim.send(self, h, chan, now, od)

    def arr_ecrl(self, now, h, od, k, clist, sent=None):
        host = self.H[h]
        ekb, bb = host.ek, self._base(host)
        Sim.arr_ecrl(self, now, h, od, k, clist, sent)
        self.rec.append((now, h, "arr_ecrl", {"od": od, "k": k, "sent": sent, "ek_before": ekb, "base_before": bb,
                                              "ek_after": host.ek, "base_after": self._base(host),
                                              "same_k_base_change": (k == ekb and bb != self._base(host)),
                                              "latest_now": self.ecrl_latest}))

    def ev_requery(self, now, h, chan):
        self.rec.append((now, h, "requery", {}))
        Sim.ev_requery(self, now, h, chan)

    def finalize(self, h, ci, now, dec, reason):
        c = self.calls[h][ci]
        v = c["v"]
        if dec == "allow" and v in self.R_revoked:
            tau, i = self.R_revoked[v]
            host = self.H[h]
            b = self._base(host)
            self.rec.append((now, h, "ALLOW_REVOKED", {"ci": ci, "t_call": c["t"], "v": v, "i": i, "tau": tau,
                                                       "lag": now - tau, "ek": host.ek, "base": b,
                                                       "age": None if b is None else now - b}))
        Sim.finalize(self, h, ci, now, dec, reason)


def trace_run(cfg, cp, method, seed):
    wl = gen_workload(seed, cfg["workload"], cp["g"])
    cp2 = dict(cp)
    cp2["t_o"] = None
    s = TraceSim(method, cp2, wl, seed)
    res = s.run()
    return s, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=None)
    ap.add_argument("--seeds", default=None, help="smoke only: comma list overriding config seeds")
    ap.add_argument("--procs", type=int, default=None)
    ap.add_argument("--smoke", action="store_true",
                    help="smoke only: phase 1 restricted to --seeds, whole-file regression not meaningful")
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
        log("P7-E014 end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
        logf.close()


def _main(cfg, cfg_path, here, out, args, log):
    log("P7-E014 start %s (wall-clock bookkeeping only; not used by any metric or verdict)"
        % datetime.now().isoformat(timespec="seconds"))
    with open(os.path.abspath(__file__), "rb") as fh:
        log("run.py sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    with open(cfg_path, "rb") as fh:
        log("config.yaml sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    log("python %s" % sys.version.replace("\n", " "))
    import numpy as np
    log("numpy %s (bootstrap only)" % np.__version__)

    def sha(b):
        return hashlib.sha256(b).hexdigest()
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
                if (i + 1) % 4000 == 0:
                    log("%s progress %d/%d" % (label, i + 1, len(tasks)))
        return res

    # ================= phase 1: regenerate E013 (pre-reg 6절 1단계) =================
    R = cfg["phase1"]
    ref = {}
    for key in ("config", "results", "summary"):
        pth = os.path.normpath(os.path.join(here, R["e013_" + key]))
        with open(pth, "rb") as fh:
            b = fh.read()
        log("E013 %s sha256 %s (expected %s)" % (key, sha(b), R["e013_" + key + "_sha256"]))
        if sha(b) != R["e013_" + key + "_sha256"]:
            log("STOP: E013 %s sha256 differs from config" % key)
            sys.exit(3)
        ref[key] = b
    cfg13 = load_config(os.path.normpath(os.path.join(here, R["e013_config"])))
    if args.smoke:
        cfg13["seeds"] = cfg["seeds"]
    cells13 = build_cells_A(cfg13)
    m13 = cfg13["methods"]
    ord13 = sorted(cells13, key=lambda k: (SET_ORDER[k[0]], k[1]))
    phase1 = [(s, c, m, sd, cells13[(s, c)], cfg13["workload"]) for (s, c) in ord13 for m in m13
              for sd in cfg13["seeds"]]
    log("phase1: E013 config, %d cells x %s x %d seeds = %d runs" % (len(cells13), ",".join(m13),
                                                                     len(cfg13["seeds"]), len(phase1)))
    res1 = run_batch(phase1, "phase1")
    sort_results(res1)
    lines1 = [results_line(cells13, r) for r in res1]
    res_bytes = (csv_line(RES_COLS + X_COLS) + "".join(lines1)).encode("utf-8")
    A1, set_of1, summ1, sl1 = summarise(cells13, res1, m13)
    sum_bytes = (csv_line(E13_SCOLS) + "".join(sl1[(c, m)] for c in A1 for m in m13)).encode("utf-8")
    ref_res_lines = ref["results"].decode("utf-8").splitlines(keepends=True)
    ref_sum_lines = ref["summary"].decode("utf-8").splitlines(keepends=True)
    ref_res_key = {}
    for ln in ref_res_lines[1:]:
        f = next(csv.reader([ln]))
        ref_res_key[(f[1], f[8], f[10])] = ln
    ref_sum_key = {}
    for ln in ref_sum_lines[1:]:
        f = next(csv.reader([ln]))
        ref_sum_key[(f[2], f[11])] = ln
    reg_rows = []
    n1_same = 0
    for ln, r in zip(lines1, res1):
        key = (r[1], r[2], str(r[3]))
        same = int(ref_res_key.get(key) == ln)
        n1_same += same
        reg_rows.append(["phase1_results", key[0], key[1], key[2], same])
    n1s_same = 0
    for c in A1:
        for m in m13:
            same = int(ref_sum_key.get((c, m)) == sl1[(c, m)])
            n1s_same += same
            reg_rows.append(["phase1_summary", c, m, "all", same])
    res_sha, sum_sha = sha(res_bytes), sha(sum_bytes)
    reg1_ok = (res_sha == R["e013_results_sha256"] and sum_sha == R["e013_summary_sha256"]
               and n1_same == len(res1) and n1s_same == len(A1) * len(m13))
    log("phase1 regression: results.csv sha256 %s (E013 %s) %s; summary.csv sha256 %s (E013 %s) %s; "
        "rows by key %d/%d, summary rows %d/%d -> %s"
        % (res_sha, R["e013_results_sha256"], "same" if res_sha == R["e013_results_sha256"] else "DIFF",
           sum_sha, R["e013_summary_sha256"], "same" if sum_sha == R["e013_summary_sha256"] else "DIFF",
           n1_same, len(res1), n1s_same, len(A1) * len(m13), "PASS" if reg1_ok else "FAIL"))

    def write_regression():
        with open(os.path.join(out, "regression.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["check", "cell", "method", "seed", "row_byte_identical_to_E013"])
            for r in reg_rows:
                w.writerow(r)

    if not reg1_ok and not args.smoke:
        write_regression()
        log("STOP: phase 1 regression failed -- phase 2 not run (pre-reg 6절)")
        with open(os.path.join(out, "verdict.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# P7-E014 판정 보고\n\n- 판정 줄: **1. 무효 — 6절 1단계 회귀 실패** (results 행 %d/%d · summary 행 "
                     "%d/%d 일치, 파일 sha256 results %s · summary %s). 2단계 실행하지 않음.\n"
                     % (n1_same, len(res1), n1s_same, len(A1) * len(m13), res_sha, sum_sha))
        sys.exit(2)
    n_phase1 = len(res1)
    del res1

    # ================= phase 2: 48 cells x 8 methods x seeds =================
    cells, orig = build_cells_E14(cfg)
    # cell values must equal the E012/E013 cells they come from (pre-reg 4절)
    for name, oc in orig.items():
        sn = "diag" if oc.startswith("D") else "grid"
        cp, cp13 = cells[(sn, name)], cells13[(sn, oc)]
        for k in ("L", "d", "g", "r", "p_late", "dist", "late_max_mult", "T", "warm", "Delta", "rho"):
            if cp[k] != cp13[k]:
                log("STOP: cell %s field %s = %r differs from E013 cell %s (%r)" % (name, k, cp[k], oc, cp13[k]))
                sys.exit(4)
    for (sn, c), cp in cells.items():
        base_c = c.split("m")[0]
        if base_c in cfg["late_cells"]:
            cp13 = cells13[(sn, base_c)]
            for k in ("L", "d", "g", "r", "p_late", "dist", "T", "warm", "Delta", "rho"):
                if cp[k] != cp13[k]:
                    log("STOP: cell %s field %s differs from E013 cell %s" % (c, k, base_c))
                    sys.exit(4)
    seeds = cfg["seeds"]
    methods = cfg["methods"]
    W = cfg["workload"]
    ordered = sorted(cells, key=lambda k: (SET_ORDER[k[0]], k[1]))
    phase2 = [(s, c, m, sd, cells[(s, c)], W) for (s, c) in ordered for m in methods for sd in seeds]
    log("phase2: %d cells (late %d x mult %s + sync %d) x %d methods (%s) x %d seeds = %d runs"
        % (len(cells), len(cfg["late_cells"]), cfg["late_max_mult"], len(cfg["sync_cells"]), len(methods),
           ",".join(methods), len(seeds), len(phase2)))
    results = run_batch(phase2, "phase2")
    sort_results(results)
    n_fail_attempts = sum(len(r[5]) for r in results)
    n_missing = sum(1 for r in results if r[4]["status"] != "ok")
    with open(os.path.join(out, "results.csv"), "w", newline="", encoding="utf-8") as fh:
        fh.write(csv_line(RES_COLS + X_COLS + EXTRA_RES_COLS))
        for r in results:
            ln = results_line(cells, r)
            f = next(csv.reader([ln]))
            assert csv_line(f) == ln
            fh.write(csv_line(f + [r[4].get("_x_base_same_k", "")]))

    # ---- phase 2 internal check (pre-reg 6절 2단계): original 18 cells, e / P_fix / e_rx vs E013 rows
    cells_o = {}
    for (s, c), cp in cells.items():
        if c in orig:
            cells_o[(s, orig[c])] = cp
    n2_rows = 0
    n2_same = 0
    for r in results:
        s, c, m, sd, res, errs = r
        if c in orig and m in cfg["phase2_internal_methods"]:
            ln = results_line(cells_o, (s, orig[c], m, sd, res, errs))
            same = int(ref_res_key.get((orig[c], m, str(sd))) == ln)
            n2_rows += 1
            n2_same += same
            reg_rows.append(["phase2_internal", c + "=" + orig[c], m, sd, same])
    reg2_ok = n2_rows == len(orig) * len(cfg["phase2_internal_methods"]) * len(seeds) and n2_same == n2_rows
    log("phase2 internal check vs E013 rows (%s, %d cells): %d/%d identical -> %s"
        % (",".join(cfg["phase2_internal_methods"]), len(orig), n2_same, n2_rows, "PASS" if reg2_ok else "FAIL"))
    write_regression()

    # ---- summary
    A_cells, set_of, summary, slines = summarise(cells, results, methods)
    Delta = cfg["verdict"]["Delta"]
    Lp = cfg["L"]
    runs = {(r[1], r[2], r[3]): r[4] for r in results}
    ext = {}
    for c in A_cells:
        for m in methods:
            ok = [(sd, runs[(c, m, sd)]) for sd in seeds if runs[(c, m, sd)]["status"] == "ok"]
            mx = summary[(c, m)]["N1"]
            ext[(c, m)] = {"gtD": sum(1 for sd, x in ok if x["N1_run"] > Delta),
                           "gtL": sum(1 for sd, x in ok if x["N1_run"] > Lp),
                           "seeds": [sd for sd, x in ok if x["N1_run"] == mx],
                           "bsk": sum(x["_x_base_same_k"] for sd, x in ok)}
    with open(os.path.join(out, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        fh.write(csv_line(E13_SCOLS + EXTRA_SUM_COLS))
        for c in A_cells:
            for m in methods:
                e = ext[(c, m)]
                f = next(csv.reader([slines[(c, m)]]))
                fh.write(csv_line(f + [e["gtD"], e["gtL"], ";".join(str(x) for x in e["seeds"]), e["bsk"]]))

    # ---- seed bootstrap vs (e) (pre-reg 5절 = E12-13)
    BS = cfg["bootstrap"]
    ss = sorted(seeds)
    sidx = {s: i for i, s in enumerate(ss)}
    nS = len(ss)
    brng = random.Random(BS["seed"])
    C = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            C[b, brng.randrange(nS)] += 1
    boot = {}
    for c in A_cells:
        for m in methods:
            if summary[(c, m)]["seeds_missing"]:
                continue
            arr = np.zeros((nS, 4), dtype=np.int64)
            for sd in ss:
                x = runs[(c, m, sd)]
                arr[sidx[sd]] = [x["normal_err"], x["normal"], x["q_total"] + x["v_total"], x["calls"]]
            Sm = C @ arr
            boot[(c, m)] = {"N2": Sm[:, 0] / Sm[:, 1], "N3_full": 1000.0 * Sm[:, 2] / Sm[:, 3]}

    def ci(x):
        lo, hi = np.percentile(x, [BS["ci_low_pct"], BS["ci_high_pct"]])
        return float(lo), float(hi)
    e2, e3 = cfg["verdict"]["eps2"], cfg["verdict"]["eps3"]
    comp = {}
    with open(os.path.join(out, "compare_vs_e.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "late_max_mult", "method", "N1_method", "N1_e", "runs_N1_gt_Delta",
                    "N2_method", "N2_e", "N2_diff_point", "N2_diff_lo", "N2_diff_hi", "N2_ci_rule",
                    "N3_method", "N3_e", "N3_rel_point", "N3_rel_lo", "N3_rel_hi", "N3_ci_rule",
                    "held_method", "held_e"])
        for c in A_cells:
            for m in methods:
                if m == "e":
                    continue
                sm, se = summary[(c, m)], summary[(c, "e")]
                if (c, m) not in boot or (c, "e") not in boot:
                    w.writerow([c, sm["late_max_mult"], m, sm["N1"], se["N1"], ext[(c, m)]["gtD"]] + [""] * 14)
                    continue
                d2lo, d2hi = ci(boot[(c, m)]["N2"] - boot[(c, "e")]["N2"])
                rlo, rhi = ci(boot[(c, m)]["N3_full"] / boot[(c, "e")]["N3_full"] - 1.0)
                row = [c, sm["late_max_mult"], m, sm["N1"], se["N1"], ext[(c, m)]["gtD"],
                       sm["N2"], se["N2"], sm["N2"] - se["N2"], d2lo, d2hi, int(d2lo > e2),
                       sm["N3_full"], se["N3_full"], sm["N3_full"] / se["N3_full"] - 1.0, rlo, rhi, int(rlo > e3),
                       sm["held"], se["held"]]
                comp[(c, m)] = row
                w.writerow(row)

    # ---- invariants (pre-reg 7절 줄 1): p_late 0 cells, (e) and P_fix N1 < L + d
    inv = []
    for c in A_cells:
        cp = cells[(set_of[c], c)]
        if cp["p_late"] == 0:
            for m in cfg["invariant_methods"]:
                v = summary[(c, m)]["N1"]
                inv.append(["N1 < L + d", c, m, v, cp["L"] + cp["d"], int(v < cp["L"] + cp["d"])])
    inv_fail = [r for r in inv if not r[5]]
    missing_cells = [(c, m) for c in A_cells for m in methods if summary[(c, m)]["seeds_missing"]]

    # ---- failure shape per reading (pre-reg 7절)
    shapes = {}
    for m in methods:
        exc = [c for c in A_cells if summary[(c, m)]["N1"] > Delta]
        cost = [c for c in A_cells if (c, m) in comp and (comp[(c, m)][11] or comp[(c, m)][17])]
        if exc:
            sh = "Δ초과형"
        elif cost:
            sh = "비용형"
        else:
            sh = "동등형"
        mults = sorted(set(cells[(set_of[c], c)]["late_max_mult"] for c in exc))
        shapes[m] = {"shape": sh, "exceed_cells": exc, "n_exceed": len(exc), "exceed_mults": mults,
                     "cost_cells": cost, "N1_max": max(summary[(c, m)]["N1"] for c in A_cells),
                     "runs_gt_Delta_total": sum(ext[(c, m)]["gtD"] for c in A_cells)}
    judged = cfg["judged_readings"]
    r1on = cfg["r1_on"]
    evidence = cfg.get("practice_evidence")
    if not reg1_ok or not reg2_ok or inv_fail or missing_cells or n_missing:
        line = "1. 무효"
        why = "회귀 1단계 %s · 2단계 내부 대조 %s · 불변식 위반 %d · 결측 칸 %d" % (
            "PASS" if reg1_ok else "FAIL", "PASS" if reg2_ok else "FAIL", len(inv_fail), len(missing_cells))
    elif any(shapes[m]["shape"] == "Δ초과형" for m in judged):
        jm = [m for m in judged if shapes[m]["shape"] == "Δ초과형"]
        allm = sorted(set(x for m in jm for x in shapes[m]["exceed_mults"]))
        line = "2. C3 성립(강, 4L 꼬리 한정)" if allm == [4] else "2. C3 성립(강)"
        why = "판정 대상 읽기 중 Δ초과형: %s (초과 칸 배수 %s)" % (", ".join(jm), allm)
    elif shapes[r1on]["shape"] == "Δ초과형" and evidence:
        line = "3. C3 성립(조건부)"
        why = "판정 대상 4개 Δ초과형 아님 · R1-켬만 Δ초과형 · 관행 근거 %s" % evidence
    else:
        line = "4. C3 보조 관찰로 낮춤"
        if shapes[r1on]["shape"] == "Δ초과형":
            why = ("판정 대상 4개 Δ초과형 아님 · R1-켬만 Δ초과형 · 줄 3 관행 근거: 실행 시점 config practice_evidence = %r"
                   % (evidence,))
        else:
            why = "어느 읽기도 Δ초과형 아님(R1-켬 포함)"
    log("VERDICT (pre-reg 7절): %s | %s" % (line, why))
    for m in methods:
        sh = shapes[m]
        log("  %s: %s, exceed cells %d %s (mults %s), N1 max %d, runs N1>Delta %d, cost cells %d"
            % (m, sh["shape"], sh["n_exceed"], sh["exceed_cells"], sh["exceed_mults"], sh["N1_max"],
               sh["runs_gt_Delta_total"], len(sh["cost_cells"])))

    # ---- exceed table (cell x method with N1 > Delta, seeds of the max-N1 runs)
    exc_rows = []
    for m in methods:
        for c in A_cells:
            if summary[(c, m)]["N1"] > Delta:
                cp = cells[(set_of[c], c)]
                exc_rows.append([m, c, cp["late_max_mult"], summary[(c, m)]["N1"], ext[(c, m)]["gtD"],
                                 ext[(c, m)]["gtL"], ";".join(str(x) for x in ext[(c, m)]["seeds"])])
    with open(os.path.join(out, "exceed_cells.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "cell", "late_max_mult", "N1", "runs_N1_gt_Delta", "runs_N1_gt_L", "N1_max_seeds"])
        for r in exc_rows:
            w.writerow(r)

    # ---- cause trace (pre-reg 5절): per reading, the run with the largest N1 (first cell in order, smallest seed)
    tr = []
    trace_meta = {}
    for m in TRACE_READINGS:
        if m not in methods:
            continue
        best = None
        for c in A_cells:
            n1 = summary[(c, m)]["N1"]
            if best is None or n1 > best[0]:
                best = (n1, c, ext[(c, m)]["seeds"][0] if ext[(c, m)]["seeds"] else None)
        n1, c, sd = best
        cp = cells[(set_of[c], c)]
        s, res = trace_run(cfg, cp, m, sd)
        i = max(range(len(s.n1)), key=lambda j: s.n1[j])
        tau = s.revs[i]["tau"]
        vv = s.revs[i]["v"]
        allow = [x for x in s.rec if x[2] == "ALLOW_REVOKED" and x[3]["i"] == i and x[3]["lag"] == s.n1[i]]
        trace_meta[m] = {"cell": c, "seed": sd, "N1_run_results": runs[(c, m, sd)]["N1_run"],
                         "N1_run_trace": res["N1_run"], "event": i, "tau": tau, "v": vv}
        tr.append("=== %s %s seed %s N1_run %s (results.csv %s) n1 %s ; event i=%d tau=%d v=%d"
                  % (m, c, sd, res["N1_run"], runs[(c, m, sd)]["N1_run"], s.n1, i, tau, vv))
        if allow and s.n1[i] > 0:
            a = allow[0]
            h = a[1]
            tr.append("allow: %r" % (a,))
            lo = tau - 2 * cp["L"]
            for x in s.rec:
                if lo <= x[0] <= a[0] and (x[1] == h or x[2] in ("sign", "revoke")):
                    if x[2] == "sign":
                        tr.append("  %d sign k=%d contains_v=%s updated_at=%s"
                                  % (x[0], x[3]["k"], vv in x[3]["set"], x[3]["updated_at"]))
                    elif x[2] == "revoke":
                        tr.append("  %d revoke i=%d v=%d" % (x[0], x[3]["i"], x[3]["v"]))
                    elif x[2] == "ALLOW_REVOKED" and x[3]["v"] != vv:
                        continue
                    else:
                        tr.append("  %r" % (x,))
        else:
            tr.append("allow: (none -- N1 = 0)")
        e_same = runs.get((c, "e", sd))
        tr.append("(e) same cell/seed N1_run %s n1_events %s" % (e_same["N1_run"], e_same["n1_events"]))
    with open(os.path.join(out, "trace_out.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(tr) + "\n")
    trace_ok = all(v["N1_run_trace"] == v["N1_run_results"] for v in trace_meta.values())
    log("trace: %d runs, trace N1_run equals results.csv: %s" % (len(trace_meta), trace_ok))

    vj = {"run_id": "P7-E014", "verdict_line": line, "verdict_reason": why,
          "phase1_regression": "PASS" if reg1_ok else "FAIL", "phase1_results_sha256": res_sha,
          "phase1_summary_sha256": sum_sha, "phase1_rows_identical": n1_same, "phase1_rows": n_phase1,
          "phase1_summary_rows_identical": n1s_same, "phase1_summary_rows": len(A1) * len(m13),
          "phase2_internal": "PASS" if reg2_ok else "FAIL", "phase2_internal_rows": n2_rows,
          "phase2_internal_identical": n2_same,
          "invariant_checks": len(inv), "invariant_failures": len(inv_fail), "missing_cells": len(missing_cells),
          "attempt_failures": n_fail_attempts, "missing_runs": n_missing, "phase2_runs": len(results),
          "cells": len(A_cells), "practice_evidence": evidence,
          "shapes": shapes, "trace": trace_meta, "trace_reproduces_results": trace_ok,
          "Delta": Delta, "L": Lp, "eps2": e2, "eps3": e3, "bootstrap": BS}
    with open(os.path.join(out, "verdict.json"), "w", encoding="utf-8") as fh:
        json.dump(vj, fh, ensure_ascii=False, indent=1)
    log("attempt failures %d, missing runs %d" % (n_fail_attempts, n_missing))
    write_report(cfg, cells, set_of, A_cells, methods, summary, ext, comp, shapes, inv, exc_rows, vj, out)


def write_report(cfg, cells, set_of, A_cells, methods, summary, ext, comp, shapes, inv, exc_rows, vj, out):
    """verdict.md generated from the computed values (no hand-written numbers)."""
    V = cfg["verdict"]
    lab = cfg["method_labels"]
    L = []
    L.append("# P7-E014 (B05) 판정 보고 (run.py가 생성 — 손으로 적은 수치 없음)\n")
    L.append("사전 등록 `01_B05_사전등록.md`(등록 14729e4c) 7절 판정 줄. 출처: `summary.csv` · `compare_vs_e.csv` · "
             "`exceed_cells.csv` · `verdict.json` · `regression.csv` · `trace_out.txt`. 시드 %d–%d(%d개). "
             "N3 = N3_full(= core). Δ = %s · L = %s · ε2 = %s · ε3 = %s. 초과 칸 = 칸 N1(시드 최댓값) > Δ.\n"
             % (min(cfg["seeds"]), max(cfg["seeds"]), len(cfg["seeds"]), V["Delta"], cfg["L"], V["eps2"], V["eps3"]))
    L.append("## ① 판정 줄\n")
    L.append("- 판정: **%s**" % vj["verdict_line"])
    L.append("- 근거: %s" % vj["verdict_reason"])
    L.append("- 판정 대상 읽기: %s · R1-켬(재측정): %s · R0(판정 미사용): %s"
             % (", ".join(lab[m] for m in cfg["judged_readings"]), lab[cfg["r1_on"]], lab[cfg["reference"]]))
    L.append("- 줄 3(조건부)은 표준·명세 원문 관행 근거가 판정 메모 전에 `자료/공개수집/`에 있어야 한다. 실행 시점 config "
             "`practice_evidence` = %r." % (vj["practice_evidence"],))
    L.append("- 회귀 1단계: %s (results %d/%d행 · summary %d/%d행, 파일 sha256 results %s · summary %s) · 2단계 내부 대조: "
             "%s (%d/%d행) · 불변식 %d건 중 위반 %d · 결측 칸 %d · 시도 실패 %d · 결측 실행 %d · 2단계 실행 %d회\n"
             % (vj["phase1_regression"], vj["phase1_rows_identical"], vj["phase1_rows"],
                vj["phase1_summary_rows_identical"], vj["phase1_summary_rows"], vj["phase1_results_sha256"],
                vj["phase1_summary_sha256"], vj["phase2_internal"], vj["phase2_internal_identical"],
                vj["phase2_internal_rows"], vj["invariant_checks"], vj["invariant_failures"], vj["missing_cells"],
                vj["attempt_failures"], vj["missing_runs"], vj["phase2_runs"]))
    L.append("## ② 읽기별 실패 모양 (48칸)\n")
    L.append("| 방식 | 모양 | 초과 칸 수 | 초과 칸 | 초과 칸 배수 | N1 최댓값 | N1>Δ 실행 합 | 비용 칸 수(CI 규칙) |")
    L.append("|---|---|---|---|---|---|---|---|")
    for m in methods:
        s = shapes[m]
        L.append("| %s | %s | %d / %d | %s | %s | %d | %d | %s |"
                 % (lab[m], s["shape"] if m != "e" else "(기준)", s["n_exceed"], len(A_cells),
                    " ".join(s["exceed_cells"]) or "—", s["exceed_mults"] or "—", s["N1_max"],
                    s["runs_gt_Delta_total"], len(s["cost_cells"]) if m != "e" else "—"))
    L.append("\n## ③ 초과 칸 표 (칸 N1 > Δ, 최대 N1 실행의 시드)\n")
    L.append("| 방식 | 칸 | 배수 | N1 | N1>Δ 실행 | N1>L 실행 | 최대 N1 시드 |")
    L.append("|---|---|---|---|---|---|---|")
    for r in exc_rows:
        L.append("| %s | %s | %s | %d | %d | %d | %s |" % (lab[r[0]], r[1], r[2], r[3], r[4], r[5], r[6]))
    if not exc_rows:
        L.append("| — | — | — | — | — | — | — |")
    L.append("\n## ④ 48칸 × 8방식 (N1 · N1>Δ 실행 · N1>L 실행 · N1 사건 p95 · N2 · N3 · 보류 · 같은 번호 기준 변경)\n")
    L.append("| 칸 | d,g,r,p_late,배수 | 방식 | N1 | >Δ | >L | p95 | N2 | N3 | 보류 | 기준 변경 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for c in A_cells:
        cp = cells[(set_of[c], c)]
        for m in methods:
            s = summary[(c, m)]
            e = ext[(c, m)]
            L.append("| %s | %s,%s,%s,%s,%s | %s | %d | %d | %d | %s | %.6f | %.3f | %d | %s |"
                     % (c, cp["d"], cp["g"], cp["r"], cp["p_late"], cp["late_max_mult"], lab[m], s["N1"], e["gtD"],
                        e["gtL"], s["N1_event_p95"], s["N2"], s["N3_full"], s["held"],
                        e["bsk"] if m in cfg["refresh_on_methods"] else "—"))
    L.append("\n## ⑤ 대 (e) 차이 · 시드 부트스트랩 95%% CI (E12-13: Random(%d), 재표집 %d)\n"
             % (cfg["bootstrap"]["seed"], cfg["bootstrap"]["resamples"]))
    L.append("| 칸 | 방식 | N1 (방식 / e) | N2 차 [CI] | N3 상대 차 [CI] | CI 규칙(N2,N3) |")
    L.append("|---|---|---|---|---|---|")
    for c in A_cells:
        for m in methods:
            r = comp.get((c, m))
            if r:
                L.append("| %s | %s | %d / %d | %.5f [%.5f, %.5f] | %.4f [%.4f, %.4f] | %d,%d |"
                         % (c, lab[m], r[3], r[4], r[8], r[9], r[10], r[14], r[15], r[16], r[11], r[17]))
    L.append("\n## ⑥ 불변식 (7절 줄 1: p_late 0 칸 (e)·P_fix N1 < L + d)\n")
    L.append("| 점검 | 칸 | 방식 | 값 | 한계 | 통과 |")
    L.append("|---|---|---|---|---|---|")
    for r in inv:
        L.append("| %s | %s | %s | %s | %s | %s |" % (r[0], r[1], lab[r[2]], r[3], r[4], "예" if r[5] else "아니오"))
    L.append("\n## ⑦ 원인 추적 (읽기별 N1 최대 실행, 상세 `trace_out.txt`)\n")
    L.append("| 방식 | 칸 | 시드 | N1_run (추적 / results) | 사건 i | τ | v |")
    L.append("|---|---|---|---|---|---|---|")
    for m, t in vj["trace"].items():
        L.append("| %s | %s | %s | %s / %s | %s | %s | %s |" % (lab[m], t["cell"], t["seed"], t["N1_run_trace"],
                                                              t["N1_run_results"], t["event"], t["tau"], t["v"]))
    L.append("")
    with open(os.path.join(out, "verdict.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
