#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E004b: P7-E004 re-run with the design's epoch-certificate model and Alg.2 catch-up
(user decision P7-18 = A, 2026-11-13). Design 02_설계.md v1.1: 4-2 cert_k = Sig_R(k, L, d, seq_k,
Dlog_k, H(cert_{k-1})), 4-3 Alg.1/Alg.2 HostSync/Alg.3, 4-4 cost table, 7절, 8절 P7-E004 row, 2절 H3/H4.

Changes versus P7-E004/run.py (sha256 b9835f09ca1add392d8f090f44d1106c703b768dad378341788e8d1d1e3048b5),
applied identically to P, P_sig and P_od (same Alg.2 code path; README C-01..C-08):
  * ev_sign: cert_k carries only Dlog_k (revocations judged since the previous signing) and
    the previous-certificate hash, not the cumulative deny set.
  * arr_cert: verify c (1 verification). If c.k <= k_H: stale, nothing applied. If c.prev = H(cert_{k_H}):
    Apply(c.Dlog), k_H <- c.k. Otherwise (chain break): send ONE range request GET /epoch/{k_H+1..c.k}
    (1 registry query) with the same delay distribution; k_H is not advanced until the range
    response arrives; then each missing certificate k_H+1..c.k-1 is verified (1 verification each)
    and all Dlogs are applied in epoch order, then k_H <- c.k.
  * new per-run counters catchup_queries / catchup_certs (subsets of q_cert / v_cert), appended as
    extra columns after the E003-format columns.

E004 header follows.
P7-E004: call-interval sweep and on-demand mode P_od (design 02_설계.md v1.1, 8절 P7-E004 row,
2절 H3/H4, 4-2 P_od, 7절, 8-1 Delta/rho, decision D3).

Derived from 연구/P7_MCP도구신선도/실험/P7-E003/run.py
(sha256 0f9901bc96aa3e975da39ad154d18b9b688cb534a01f0a645a92a587c1d4cce1), which itself
extends P7-E002/run.py. Simulator code paths of all E003 methods are unchanged; one new
method is added as a separate branch:
  P_od = on-demand synchronisation (4-2): no periodic cert fetch. At call time t the gate
         holds the call iff k_H < k*(t) and fetches latest; in-flight fetches are coalesced
         to one per host and channel (B02 README I-07). Gate otherwise identical to P.
Regression check (7절): rows of the sweep cells that coincide with E003 grid cells
(g in {10, 60} x r in {0, 300}, d 60, p_late 0 = G09/G11/G13/G15) for E003 methods
(P, a, a_cache, b_plus, c2), seeds 1-200, must be byte-identical to P7-E003/results.csv
and results_extra.csv (apart from the set/cell label columns).
Single process (no multiprocessing).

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

N_SERVERS = 5
TOOLS_PER_SERVER = 4
N_TOOLS = N_SERVERS * TOOLS_PER_SERVER
N_HOSTS = 10
METHODS = ["P", "P_od", "a", "a_cache", "b_plus", "c2"]
E003_METHODS = ["P", "a", "a_cache", "b_plus", "c2"]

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
        self.cbuf = []       # E004b: cert responses that arrived during a catch-up (README C-04)


class Sim:
    def __init__(self, method, cp, wl, seed):
        self.m = method
        self.L = cp["L"]; self.d = cp["d"]; self.r = cp["r"]
        self.p_late = cp["p_late"]; self.dist = cp["dist"]
        self.Delta = cp["Delta"]; self.rho = cp["rho"]
        self.T = cp["T"]; self.warm = cp["warm"]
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
        self.certs = {}               # E004b: k -> (Dlog_k frozenset, prev) ; prev = k-1 stands for H(cert_{k-1})
        self.cert_latest = -1
        self.signed_set = frozenset() # E004b: deny entries already placed in some cert (seq_{k-1} boundary)
        self.cu_q = 0                 # E004b: catch-up range requests sent at t >= warm
        self.cu_v = 0                 # E004b: missing certificates verified at t >= warm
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
                        "P_od": {"fresh": "cert"}}[method]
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
        for i, rv in enumerate(self.revs):
            self.push(rv["tau"], PRI_REVOKE, "revoke", i)
        if m in ("b", "c2", "b_plus"):
            for v, vi in enumerate(self.vers):
                if vi["kind"] in ("update", "fix"):
                    self.push(vi["pub"] + self.r, PRI_REG, "register", v)
        if m in ("P", "b", "P_sig", "b_plus", "P_od"):
            k = 0
            while k * L < T:
                self.push(k * L, PRI_SIGN, "sign", k)
                k += 1
        if m in ("P", "P_sig"):
            k = 0
            while k * L < T:
                for h in range(N_HOSTS):
                    self.push(k * L, PRI_SEND, "periodic", h)
                k += 1
        if m in ("b", "c1", "c2", "d", "b_plus"):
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
        if self.m in ("P", "P_sig", "P_od"):
            # E004b (4-2 cert_k, Alg.1): Dlog_k = log entries after seq_{k-1}; prev = H(cert_{k-1})
            # modelled as the token k-1 (honest R, unforgeable signatures -- README C-06).
            cur = frozenset(self.R_revoked.keys())
            self.certs[k] = (cur - self.signed_set, k - 1)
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
        """Alg.2 'on response c' (E004b). Verify c; chain check c.prev = H(cert_{k_H})."""
        host = self.H[h]
        self.ver("v_cert", now)
        if host.cu is not None:
            # a catch-up is in flight: keep c and handle it after the catch-up (README C-04)
            host.cbuf.append(k)
            return
        if self.accept_cert(now, h, k):
            return                     # catch-up started; holds wait for its completion
        if od:
            host.chan["cert"][0] = False
        self.process_holds(h, now, "cert" if od else None)

    def accept_cert(self, now, h, k):
        """Apply a verified response c = cert_k. Returns True iff a catch-up range request was sent."""
        host = self.H[h]
        if k <= host.k:
            return False               # not newer than k_H: nothing to apply
        delta, prev = self.certs[k]
        if prev == host.k:             # c.prev = H(cert_{k_H}): Apply(c.Dlog); k_H <- c.k
            host.clist = host.clist | delta
            host.k = k
            return False
        # chain break: GET /epoch/{k_H+1..c.k} (README C-01, C-02)
        host.cu = k
        host.chan["cert"][0] = True    # the Fetch stays in progress until k_H <- c.k (C-03)
        self.q("q_cert", now)
        if now >= self.warm:
            self.cu_q += 1
        self.push(now + self.delay(h), PRI_ARRIVE, "arr_range", h, k)
        return True

    def arr_range(self, now, h, k):
        """Range response for a catch-up to c.k: verify each missing cert k_H+1..c.k-1, apply all
        Dlogs in epoch order (missing ones, then c), k_H <- c.k; then buffered responses."""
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
                host.cbuf = buf[i + 1:]  # new catch-up in flight: keep the rest buffered
                return
        self.process_holds(h, now, "cert")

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
        if m in ("P", "P_sig", "P_od"):
            # P_od (4-2, decision D3) uses the same gate; it differs from P only in that
            # setup() schedules no periodic fetch, so certificates arrive only via holds.
            t = c["t"]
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
                "P_sig": "cert", "b_plus": "tuf"}[self.m]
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
            "catchup_queries": self.cu_q, "catchup_certs": self.cu_v,
        }
        for k in Q_COMPONENTS + V_COMPONENTS:
            out[k] = self.cnt[k]
        out["_hold_hist"] = self.hold_hist
        # E003 extras (kept out of the B02 results.csv columns so B02 rows stay byte-identical)
        out["_x_v_toolsig_init"] = self.v_toolsig_init
        out["_x_n3min_count"] = self.n3min_count()
        out["_x_n1_list"] = list(self.n1)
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
        if m in ("P", "P_sig"):
            k = 0; n = 0
            while k * L < T:
                if k * L >= warm:
                    n += 1
                k += 1
            return 2 * n * N_HOSTS
        if m in ("b", "b_plus", "c1", "c2", "d"):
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
        if m in ("a_cache", "P_od"):
            return None      # P_od: no periodic schedule either (README C-05)
        raise ValueError(m)


# ------------------------------------------------------------------ driver
def run_task(task):
    setname, cell, method, seed, cp, W = task
    attempts = 0
    errs = []
    while attempts < 2:            # 7절 아웃라이어 규칙 / B02 8절: same-seed rerun once
        attempts += 1
        try:
            wl = gen_workload(seed, W, cp["g"])
            res = Sim(method, cp, wl, seed).run()
            res["attempts"] = attempts
            res["status"] = "ok"
            return (setname, cell, method, seed, res, errs)
        except Exception:
            errs.append(traceback.format_exc())
    return (setname, cell, method, seed, {"status": "missing", "attempts": attempts}, errs)


def cell_params(base, **kw):
    cp = dict(base)
    cp.update(kw)
    return cp


def build_tasks(cfg):
    """E004 sweep: g x r at fixed d, p_late (8절 P7-E004 row). Cell ids S01.. in g-major order."""
    W = cfg["workload"]
    S = cfg["sweep"]
    base = {"T": W["T"], "warm": cfg["warmup_end"], "Delta": cfg["verdict"]["Delta"],
            "rho": cfg["rho"], "dist": S["dist"]}
    cells = {}
    n = 0
    for g in S["g"]:
        for r in S["r"]:
            n += 1
            cid = "S%02d" % n
            cells[("sweep_g", cid)] = cell_params(base, L=S["L"], d=S["d"], g=g, r=r, p_late=S["p_late"])
    regmap = {}
    for ent in cfg["regression"]["cell_map"]:
        for (sn, cid), cp in cells.items():
            if cp["g"] == ent["g"] and cp["r"] == ent["r"] and cp["d"] == ent["d"] and cp["p_late"] == ent["p_late"]:
                regmap[cid] = ent["e003_cell"]
    phase1, phase2 = [], []
    for (setname, cid), cp in cells.items():
        for method in METHODS:
            for seed in cfg["seeds"]:
                t = (setname, cid, method, seed, cp, W)
                if cid in regmap and method in E003_METHODS:
                    phase1.append(t)
                else:
                    phase2.append(t)
    return phase1, phase2, cells, regmap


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
# E004b: results.csv = E003/E004 columns + catch-up counters (subsets of q_cert / v_cert). Regression rows
# are built from the E003-format prefix RES_COLS only.
CU_COLS = ["catchup_queries", "catchup_certs"]
RES_COLS_B = RES_COLS + CU_COLS
EXTRA_COLS = ["set", "cell", "method", "sub", "seed", "status", "v_toolsig_init", "n3_full_count",
              "n3_core_count", "n3_min_count"]
BASE = ["a", "a_cache", "b_plus", "c2"]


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


def result_row_b(cells, r):
    """E004b results.csv row: E003-format row + catch-up counters."""
    res = r[4]
    return result_row(cells, r) + [res.get(c, "") for c in CU_COLS]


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
        log("P7-E004b end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
        logf.close()


def _main(cfg, cfg_path, here, out, args, log):
    log("P7-E004b start %s (wall-clock bookkeeping only; not used by any metric or verdict)"
        % datetime.now().isoformat(timespec="seconds"))
    with open(os.path.abspath(__file__), "rb") as fh:
        log("run.py sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    with open(cfg_path, "rb") as fh:
        log("config.yaml sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    log("python %s" % sys.version.replace("\n", " "))
    if args.seeds:
        log("SMOKE: seeds overridden by --seeds %s (not a design run)" % args.seeds)
    R = cfg["regression"]
    ref = {}
    for key in ("e003_results", "e003_results_extra", "e004_results", "e004_results_extra", "e004_summary",
                "e004_h4", "e004_probe_catchup"):
        pth = os.path.normpath(os.path.join(here, R[key]))
        with open(pth, "rb") as fh:
            b = fh.read()
        sha = hashlib.sha256(b).hexdigest()
        log("%s sha256 %s (expected %s)" % (R[key], sha, R[key + "_sha256"]))
        if sha != R[key + "_sha256"]:
            log("STOP: regression input sha256 differs from config")
            sys.exit(3)
        ref[key] = b.decode("utf-8").splitlines(keepends=True)
    phase1, phase2, cells, regmap = build_tasks(cfg)
    log("tasks %d (cells %d x methods %d x seeds %d); phase1 regression %d, phase2 %d; regression cell map %s"
        % (len(phase1) + len(phase2), len(cells), len(METHODS), len(cfg["seeds"]), len(phase1), len(phase2),
           json.dumps(regmap, sort_keys=True)))
    results = []

    def run_batch(tasks, label):
        for i, t in enumerate(tasks):
            r = run_task(t)
            results.append(r)
            setname, cid, method, seed, res, errs = r
            for e in errs:
                log("ERROR %s %s %s seed %d attempt-failure:\n%s" % (setname, cid, method, seed, e))
            if (i + 1) % 1000 == 0 or i + 1 == len(tasks):
                log("%s progress %d/%d (%s, wall-clock bookkeeping only)"
                    % (label, i + 1, len(tasks), datetime.now().isoformat(timespec="seconds")))

    # ---- phase 1: regression check against E003 (7절). E004b instruction: a difference is reported, not a stop;
    # design 7절 still marks the run invalid via the invariant table if it fails.
    run_batch(phase1, "phase1")
    ok = regression(cfg, cells, regmap, results, ref, out, log)
    if not ok:
        log("REGRESSION FAIL vs E003 -- continuing to phase 2 to report the difference (run invalid per 7절)")
    # ---- phase 2
    run_batch(phase2, "phase2")
    analyse(cfg, cells, results, out, log, ref, ok)


def regression(cfg, cells, regmap, results, ref, out, log):
    """Compare E004 rows of overlapping cells with E003 rows (set/cell relabelled to E003's)."""
    hdr_res, hdr_ext = ref["e003_results"][0], ref["e003_results_extra"][0]
    if hdr_res != csv_line(RES_COLS) or hdr_ext != csv_line(EXTRA_COLS):
        log("STOP: header differs from E003")
        return False
    want = set()
    for cid, gcell in regmap.items():
        for m in E003_METHODS:
            meth, sub = ms(m)
            for s in cfg["seeds"]:
                want.add((gcell, meth, sub, s))

    def index(lines, kpos):
        mp = {}
        for ln in lines[1:]:
            f = next(csv.reader([ln]))
            key = (f[kpos[0]], f[kpos[1]], f[kpos[2]], int(f[kpos[3]]))
            if key in want:
                mp[key] = ln
        return mp
    e_res = index(ref["e003_results"], (1, 8, 9, 10))
    e_ext = index(ref["e003_results_extra"], (1, 2, 3, 4))
    mine_res, mine_ext = {}, {}
    for r in results:
        sn, cid, method, seed, res, errs = r
        if cid not in regmap or method not in E003_METHODS:
            continue
        meth, sub = ms(method)
        key = (regmap[cid], meth, sub, seed)
        mine_res[key] = csv_line(result_row(cells, r, "grid", regmap[cid]))
        mine_ext[key] = csv_line(extra_row(r, "grid", regmap[cid]))
    order = sorted(want)
    rows = []
    n_res = n_ext = 0
    for k in order:
        a = int(k in e_res and mine_res.get(k) == e_res[k])
        b = int(k in e_ext and mine_ext.get(k) == e_ext[k])
        n_res += a
        n_ext += b
        rows.append(list(k) + [a, b])
    blk_e = "".join(e_res.get(k, "") for k in order).encode("utf-8")
    blk_m = "".join(mine_res.get(k, "") for k in order).encode("utf-8")
    bxe = "".join(e_ext.get(k, "") for k in order).encode("utf-8")
    bxm = "".join(mine_ext.get(k, "") for k in order).encode("utf-8")
    ok = (n_res == len(order) and n_ext == len(order) and len(e_res) == len(order) and blk_e == blk_m
          and bxe == bxm)
    inv_map = {v: k for k, v in regmap.items()}
    with open(os.path.join(out, "regression.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["reference", "ref_cell", "cell", "method", "sub", "seed", "results_byte_identical",
                    "extra_byte_identical"])
        for r in rows:
            w.writerow(["P7-E003", r[0], inv_map[r[0]]] + r[1:])
    log("regression check (7절, vs P7-E003): rows %d (E003 cells %s x methods %s x seeds %d); results.csv "
        "identical %d, results_extra.csv identical %d; block sha256 results E003 %s / E004b %s; extra E003 %s / "
        "E004b %s -> %s"
        % (len(order), sorted(regmap.values()), E003_METHODS, len(cfg["seeds"]), n_res, n_ext,
           hashlib.sha256(blk_e).hexdigest(), hashlib.sha256(blk_m).hexdigest(),
           hashlib.sha256(bxe).hexdigest(), hashlib.sha256(bxm).hexdigest(), "PASS" if ok else "FAIL"))
    return ok


def regression_e004(cfg, results, cells, ref, out, log):
    """E004b instruction step 3: rows of every method other than P_od must equal P7-E004 rows
    (E003-format columns of results.csv, and results_extra.csv), all 20 cells x seeds 1-200.
    P_od rows are expected to change (the catch-up is the point of this run); their identity count
    is logged for information only. Appends to regression.csv."""
    def index(lines, kpos):
        mp = {}
        for ln in lines[1:]:
            f = next(csv.reader([ln]))
            mp[(f[kpos[0]], f[kpos[1]], f[kpos[2]], int(f[kpos[3]]))] = ln
        return mp
    e_res = index(ref["e004_results"], (1, 8, 9, 10))
    e_ext = index(ref["e004_results_extra"], (1, 2, 3, 4))
    rows = []
    n = n_res = n_ext = 0
    pod_n = pod_res = pod_ext = 0
    for r in sorted(results, key=lambda r: (r[1], METHODS.index(r[2]), r[3])):
        sn, cid, method, seed, res, errs = r
        meth, sub = ms(method)
        key = (cid, meth, sub, seed)
        a = int(e_res.get(key) == csv_line(result_row(cells, r)))
        b = int(e_ext.get(key) == csv_line(extra_row(r)))
        if method == "P_od":
            pod_n += 1; pod_res += a; pod_ext += b
            continue
        n += 1; n_res += a; n_ext += b
        rows.append(["P7-E004", cid, cid, meth, sub, seed, a, b])
    with open(os.path.join(out, "regression.csv"), "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        for row in rows:
            w.writerow(row)
    ok = n_res == n and n_ext == n
    by_m = {}
    for row in rows:
        k = row[3] if row[4] == "-" else row[4]
        t = by_m.setdefault(k, [0, 0, 0])
        t[0] += 1; t[1] += row[6]; t[2] += row[7]
    log("regression check (step 3, vs P7-E004, methods other than P_od, 20 cells x seeds %d): rows %d; "
        "results.csv (E003-format columns) identical %d, results_extra.csv identical %d -> %s; by method %s"
        % (len(cfg["seeds"]), n, n_res, n_ext, "PASS" if ok else "FAIL", json.dumps(by_m, sort_keys=True)))
    log("P_od rows identical to P7-E004 (information only, change expected): results %d/%d, extra %d/%d"
        % (pod_res, pod_n, pod_ext, pod_n))
    return ok, {"rows": n, "results_identical": n_res, "extra_identical": n_ext, "by_method": by_m,
                "P_od_rows": pod_n, "P_od_results_identical": pod_res, "P_od_extra_identical": pod_ext}


def analyse(cfg, cells, results, out, log, ref, reg_e003_ok):
    import numpy as np
    reg_e004_ok, reg_e004 = regression_e004(cfg, results, cells, ref, out, log)
    log("numpy %s (bootstrap only)" % np.__version__)
    seeds = sorted(cfg["seeds"])
    sidx = {s: i for i, s in enumerate(seeds)}
    cids = sorted(c for (s, c) in cells)
    cp_of = {c: cells[("sweep_g", c)] for c in cids}
    results.sort(key=lambda r: (r[1], METHODS.index(r[2]), r[3]))

    n_fail_attempts = 0
    n_missing = 0
    with open(os.path.join(out, "results.csv"), "w", newline="", encoding="utf-8") as fh, \
            open(os.path.join(out, "results_extra.csv"), "w", newline="", encoding="utf-8") as fx:
        w = csv.writer(fh)
        w.writerow(RES_COLS_B)
        wx = csv.writer(fx)
        wx.writerow(EXTRA_COLS)
        for r in results:
            n_fail_attempts += len(r[5])
            if r[4]["status"] != "ok":
                n_missing += 1
            w.writerow(result_row_b(cells, r))
            wx.writerow(extra_row(r))

    per = {}
    agg = {}
    for (setname, cid, method, seed, res, errs) in results:
        a = agg.setdefault((cid, method), {"ok": 0, "missing": 0, "hist": {}, "n1max": 0, "n1ev": [], "sums": {}})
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
        if res["_x_n3min_count"] is not None:
            a["sums"]["_n3min"] = a["sums"].get("_n3min", 0) + res["_x_n3min_count"]
        for k, v in res["_hold_hist"].items():
            a["hist"][k] = a["hist"].get(k, 0) + v
        arr = per.setdefault((cid, method), np.zeros((len(seeds), 5), dtype=np.int64))
        full = res["q_total"] + res["v_total"]
        arr[sidx[seed]] = [res["normal_err"], res["normal"], full, full - res["v_toolsig"], res["calls"]]

    def ratio(x, y):
        return (x / y) if y else ""

    scols = ["set", "cell", "L", "d", "g", "r", "p_late", "dist", "method", "sub", "seeds_ok", "seeds_missing",
             "N1", "N1_event_p50", "N1_event_p95", "N1_event_mean", "N2", "N2_num", "N2_den", "N2_upd",
             "N2_upd_den", "N2_sib", "N2_sib_den", "N2_block", "N2_timeout", "N3_full", "N3_core", "N3_min",
             "N3_queries_per1000", "N3_verifs_per1000", "messages_per1000"] + \
            [k + "_per1000" for k in Q_COMPONENTS + V_COMPONENTS] + \
            ["v_toolsig_init_per1000", "calls", "held", "hold_p50", "hold_p95", "hold_max", "wrongful_rev_blocks",
             "revoked_calls", "revoked_allowed", "catchup_queries", "catchup_certs", "catchup_queries_per1000",
             "catchup_certs_per1000"]
    summary = {}
    with open(os.path.join(out, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(scols)
        for cid in cids:
            for method in METHODS:
                a = agg[(cid, method)]
                s = a["sums"]
                cp = cp_of[cid]
                calls = s.get("calls", 0)

                def p1(k, s=s, calls=calls):
                    return (1000.0 * s.get(k, 0) / calls) if calls else ""
                ev = sorted(a["n1ev"])
                meth, sub = ms(method)
                row = {
                    "set": "sweep_g", "cell": cid, "L": cp["L"], "d": cp["d"], "g": cp["g"], "r": cp["r"],
                    "p_late": cp["p_late"], "dist": cp["dist"], "method": meth, "sub": sub,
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
                    "N3_min": p1("_n3min") if "_n3min" in s else "",
                    "N3_queries_per1000": p1("q_total"), "N3_verifs_per1000": p1("v_total"),
                    "messages_per1000": p1("messages"),
                    "v_toolsig_init_per1000": p1("_vti"),
                    "calls": calls, "held": s.get("held", 0),
                    "hold_p50": pct(a["hist"], 0.5), "hold_p95": pct(a["hist"], 0.95),
                    "hold_max": max(a["hist"]) if a["hist"] else "",
                    "wrongful_rev_blocks": s.get("wrongful_rev_blocks", 0),
                    "revoked_calls": s.get("revoked_calls", 0), "revoked_allowed": s.get("revoked_allowed", 0),
                    "catchup_queries": s.get("catchup_queries", 0), "catchup_certs": s.get("catchup_certs", 0),
                    "catchup_queries_per1000": p1("catchup_queries"), "catchup_certs_per1000": p1("catchup_certs"),
                }
                for k in Q_COMPONENTS + V_COMPONENTS:
                    row[k + "_per1000"] = p1(k)
                summary[(cid, method)] = row
                w.writerow([row[c] for c in scols])

    # ---- seed-level bootstrap (7절), same construction as E003 README E-06
    BS = cfg["bootstrap"]
    brng = random.Random(BS["seed"])
    nS = len(seeds)
    C = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            C[b, brng.randrange(nS)] += 1
    q_lo, q_hi = BS["ci_low_pct"], BS["ci_high_pct"]
    boot = {}
    for k, arr in per.items():
        if agg[k]["missing"]:
            continue
        Sm = C @ arr
        boot[k] = {"N2": Sm[:, 0] / Sm[:, 1], "N3_full": 1000.0 * Sm[:, 2] / Sm[:, 4],
                   "N3_core": 1000.0 * Sm[:, 3] / Sm[:, 4]}

    def ci(x):
        lo, hi = np.percentile(x, [q_lo, q_hi])
        return float(lo), float(hi)

    cis = {}
    with open(os.path.join(out, "ci.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "g", "r", "method", "metric", "point", "ci_lo", "ci_hi"])
        for cid in cids:
            for m in METHODS:
                for met in ("N2", "N3_full", "N3_core"):
                    lo, hi = ci(boot[(cid, m)][met]) if (cid, m) in boot else ("", "")
                    cis[(cid, m, met)] = (lo, hi)
                    w.writerow([cid, cp_of[cid]["g"], cp_of[cid]["r"], m, met, summary[(cid, m)][met], lo, hi])

    V = cfg["verdict"]
    e2, e3 = V["eps2"], V["eps3"]
    comp = {}
    pairs = [("P", B) for B in BASE] + [("P_od", B) for B in ["P"] + BASE]
    with open(os.path.join(out, "compare.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "g", "r", "baseline", "versus", "N2_diff_point", "N2_diff_lo", "N2_diff_hi",
                    "claim_N2_better", "N3full_rel_point", "N3full_rel_lo", "N3full_rel_hi", "claim_N3full_better",
                    "N3core_rel_point", "N3core_rel_lo", "N3core_rel_hi", "claim_N3core_better"])
        for cid in cids:
            for vs, B in pairs:
                cp = cp_of[cid]
                if (cid, B) not in boot or (cid, vs) not in boot:
                    w.writerow([cid, cp["g"], cp["r"], B, vs] + [""] * 12)
                    continue
                bp, bb = boot[(cid, vs)], boot[(cid, B)]
                sp, sb = summary[(cid, vs)], summary[(cid, B)]
                d2lo, d2hi = ci(bb["N2"] - bp["N2"])
                rflo, rfhi = ci(bb["N3_full"] / bp["N3_full"] - 1.0)
                rclo, rchi = ci(bb["N3_core"] / bp["N3_core"] - 1.0)
                row = [cid, cp["g"], cp["r"], B, vs, sb["N2"] - sp["N2"], d2lo, d2hi, int(d2lo > e2),
                       sb["N3_full"] / sp["N3_full"] - 1.0, rflo, rfhi, int(rflo > e3),
                       sb["N3_core"] / sp["N3_core"] - 1.0, rclo, rchi, int(rclo > e3)]
                comp[(cid, B, vs)] = row
                w.writerow(row)

    # ---- H4 (2절, 8절 P7-E004 row): N3_P_od <= 1.1 * min(N3_P, N3_a) and N1_P_od < L + d, every g (and r)
    h4rows = []
    h4_fail = []
    scope_bad = {}
    with open(os.path.join(out, "h4.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "g", "r", "accounting", "N3_P_od", "N3_P", "N3_a", "min_P_a", "ratio_Pod_over_min",
                    "ratio_lo", "ratio_hi", "pass_N3", "N1_P_od", "L_plus_d", "pass_N1", "pass_H4",
                    "Pod_vs_a_rel", "Pod_worse_than_a_by_gt_eps3", "Pod_held", "Pod_hold_p50", "Pod_hold_p95",
                    "Pod_hold_max", "Pod_N2", "Pod_catchup_queries", "Pod_catchup_certs"])
        for cid in cids:
            cp = cp_of[cid]
            for acc in ("full", "core"):
                col = "N3_" + acc
                po, pp, pa = summary[(cid, "P_od")], summary[(cid, "P")], summary[(cid, "a")]
                mn = min(pp[col], pa[col])
                if all((cid, m) in boot for m in ("P_od", "P", "a")):
                    rb = boot[(cid, "P_od")][col] / np.minimum(boot[(cid, "P")][col], boot[(cid, "a")][col])
                    rlo, rhi = ci(rb)
                else:
                    rlo, rhi = "", ""
                pass3 = po[col] <= (1 + e3) * mn
                pass1 = po["N1"] < cp["L"] + cp["d"]
                worse_a = po[col] > (1 + e3) * pa[col]
                row = [cid, cp["g"], cp["r"], acc, po[col], pp[col], pa[col], mn, po[col] / mn, rlo, rhi, int(pass3),
                       po["N1"], cp["L"] + cp["d"], int(pass1), int(pass3 and pass1), po[col] / pa[col] - 1.0,
                       int(worse_a), po["held"], po["hold_p50"], po["hold_p95"], po["hold_max"], po["N2"],
                       po["catchup_queries"], po["catchup_certs"]]
                h4rows.append(row)
                w.writerow(row)
                if acc == "full":
                    if not (pass3 and pass1):
                        h4_fail.append({"cell": cid, "g": cp["g"], "r": cp["r"], "fail_N3": not pass3,
                                        "fail_N1": not pass1})
                    if worse_a:
                        scope_bad.setdefault(cp["r"], []).append(cp["g"])
    h4_core_differs = any(r1[11] != r2[11] or r1[15] != r2[15] for r1, r2 in zip(h4rows[0::2], h4rows[1::2]))
    scope = {str(r): {"g_where_Pod_N3_gt_1.1x_a": sorted(v), "out_of_scope_from_g": min(v)} for r, v in
             sorted(scope_bad.items())}
    scope_overall = min(min(v) for v in scope_bad.values()) if scope_bad else None

    # ---- H3 (2절): region g <= L. P's N3 must be > 10% lower: fail if N3_P > N3_B/(1+eps3).
    # (c2): claim only where both accountings hold.
    h3 = {}
    with open(os.path.join(out, "h3.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "g", "r", "baseline", "N3full_P", "N3full_B", "pass_full", "N3core_P", "N3core_B",
                    "pass_core", "pass_H3", "ci_claim_full", "ci_claim_core"])
        for cid in cids:
            cp = cp_of[cid]
            if cp["g"] > cp["L"]:
                continue
            for B in BASE:
                sp, sb = summary[(cid, "P")], summary[(cid, B)]
                pf = not (sp["N3_full"] > sb["N3_full"] / (1 + e3))
                pc = not (sp["N3_core"] > sb["N3_core"] / (1 + e3))
                ph = (pf and pc) if B == "c2" else pf
                cr = comp.get((cid, B, "P"))
                w.writerow([cid, cp["g"], cp["r"], B, sp["N3_full"], sb["N3_full"], int(pf), sp["N3_core"],
                            sb["N3_core"], int(pc), int(ph), cr[12] if cr else "", cr[16] if cr else ""])
                h3[(cid, B)] = (pf, pc, ph, cr[12] if cr else None, cr[16] if cr else None)
    h3_fail = {B: [{"cell": c, "g": cp_of[c]["g"], "r": cp_of[c]["r"]} for c in cids
                   if (c, B) in h3 and not h3[(c, B)][2]] for B in BASE}
    h3_fail_full_only = {B: [c for c in cids if (c, B) in h3 and not h3[(c, B)][0]] for B in BASE}
    h3_fail_core_only = {B: [c for c in cids if (c, B) in h3 and not h3[(c, B)][1]] for B in BASE}
    h3_ci_notclaim = {B: [c for c in cids if (c, B) in h3 and not (h3[(c, B)][3] and
                                                                   (h3[(c, B)][4] if B == "c2" else True))]
                      for B in BASE}
    n_h3_cells = sum(1 for c in cids if cp_of[c]["g"] <= cp_of[c]["L"])

    # ---- crossover table: where N3 curves of P_od, P, (a) cross (bracket between grid g values)
    xrows = []
    rs = sorted(set(cp_of[c]["r"] for c in cids))

    def order(x, y, X, Y):
        s = (x > y) - (x < y)
        return "%s<%s" % (X, Y) if s < 0 else ("%s>%s" % (X, Y) if s > 0 else "equal")
    for acc in ("full", "core"):
        col = "N3_" + acc
        for r in rs:
            cs = sorted([c for c in cids if cp_of[c]["r"] == r], key=lambda c: cp_of[c]["g"])
            for X, Y in (("P", "a"), ("P_od", "a"), ("P_od", "P")):
                pts = [(cp_of[c]["g"], summary[(c, X)][col], summary[(c, Y)][col]) for c in cs]
                found = False
                for (g1, x1, y1), (g2, x2, y2) in zip(pts, pts[1:]):
                    o1, o2 = order(x1, y1, X, Y), order(x2, y2, X, Y)
                    if o1 != o2:
                        found = True
                        xrows.append([acc, r, X, Y, g1, g2, x1, y1, x2, y2, o1, o2])
                if not found:
                    xrows.append([acc, r, X, Y, "", "", "", "", "", "", "no crossing in g range",
                                  order(pts[0][1], pts[0][2], X, Y)])
    with open(os.path.join(out, "crossover.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["accounting", "r", "X", "Y", "g_lo", "g_hi", "N3_X_at_g_lo", "N3_Y_at_g_lo", "N3_X_at_g_hi",
                    "N3_Y_at_g_hi", "order_at_g_lo", "order_at_g_hi"])
        for r in xrows:
            w.writerow(r)

    # ---- figure data (pgfplots): N3 vs g, one row per (r, g)
    fm = [("P", "P"), ("Pod", "P_od"), ("a", "a"), ("acache", "a_cache"), ("bplus", "b_plus"), ("ctwo", "c2")]
    with open(os.path.join(out, "fig_n3_vs_g.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        hdr = ["r", "g", "calls_per_epoch_nominal"]
        for nm, _m in fm:
            hdr += ["N3_%s" % nm, "N3_%s_lo" % nm, "N3_%s_hi" % nm]
        hdr += ["N3core_ctwo", "N3core_ctwo_lo", "N3core_ctwo_hi"]
        w.writerow(hdr)
        for r in rs:
            for c in sorted([c for c in cids if cp_of[c]["r"] == r], key=lambda c: cp_of[c]["g"]):
                row = [r, cp_of[c]["g"], cp_of[c]["L"] / cp_of[c]["g"]]
                for _nm, m in fm:
                    lo, hi = cis[(c, m, "N3_full")]
                    row += [summary[(c, m)]["N3_full"], lo, hi]
                lo, hi = cis[(c, "c2", "N3_core")]
                row += [summary[(c, "c2")]["N3_core"], lo, hi]
                w.writerow(row)

    # ---- invariants (7절)
    inv = []
    for c in cids:
        cp = cp_of[c]
        if cp["p_late"] == 0:
            for m in ("P", "P_od"):
                n1 = summary[(c, m)]["N1"]
                inv.append(("%s N1 < L+d (sync cell)" % m, c, n1, cp["L"] + cp["d"], n1 < cp["L"] + cp["d"]))
            an1 = summary[(c, "a")]["N1"]
            inv.append(("(a) N1 <= d", c, an1, cp["d"], an1 <= cp["d"]))
        for m in METHODS:
            wr = summary[(c, m)]["wrongful_rev_blocks"]
            inv.append(("wrongful revocation blocks = 0", "%s/%s" % (c, m), wr, 0, wr == 0))
    inv.append(("regression vs E003 byte-identical", "g10,g60 x r0,r300", "PASS" if reg_e003_ok else "FAIL",
                "PASS", reg_e003_ok))
    inv.append(("regression vs E004 byte-identical (methods other than P_od)", "all 20 cells",
                "PASS" if reg_e004_ok else "FAIL", "PASS", reg_e004_ok))
    with open(os.path.join(out, "invariants.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "where", "value", "bound", "pass"])
        for r in inv:
            w.writerow(list(r[:4]) + [int(r[4])])
    inv_fail = [r for r in inv if not r[4]]
    log("invariants: %d checks, %d fail" % (len(inv), len(inv_fail)))
    for r in inv_fail:
        log("INVARIANT FAIL %s" % (r,))
    missing = any(agg[(c, m)]["missing"] for c in cids for m in METHODS)

    # ---- E004b: cell-by-cell difference to P7-E004 (summary.csv and h4.csv of P7-E004, sha256 in config)
    e4s = {}
    rd = csv.DictReader(ref["e004_summary"])
    for row in rd:
        e4s[(row["cell"], row["method"], row["sub"])] = row
    e4h = {}
    for row in csv.DictReader(ref["e004_h4"]):
        e4h[(row["cell"], row["accounting"])] = row
    cmp_metrics = ["N1", "N1_event_p95", "N2", "N3_full", "N3_core", "N3_queries_per1000", "N3_verifs_per1000",
                   "calls", "held", "hold_p50", "hold_p95", "hold_max"]

    def num(x):
        if x == "" or x is None:
            return None
        return float(x)
    cmp_rows = []
    for c in cids:
        for m in METHODS:
            meth, sub = ms(m)
            old = e4s[(c, meth, sub)]
            new = summary[(c, m)]
            for met in cmp_metrics:
                a, b = num(old[met]), num(new[met] if new[met] != "" else None)
                ident = (old[met] == ("%r" % new[met] if isinstance(new[met], float) else str(new[met])))
                cmp_rows.append([c, cp_of[c]["g"], cp_of[c]["r"], m, met, old[met], new[met],
                                 "" if a is None or b is None else b - a, int(ident)])
        for acc in ("full", "core"):
            old = e4h[(c, acc)]
            hn = [r_ for r_ in h4rows if r_[0] == c and r_[3] == acc][0]
            for met, idx in (("H4_ratio_Pod_over_min", 8), ("H4_pass", 15), ("Pod_worse_than_a_by_gt_eps3", 17)):
                okey = {"H4_ratio_Pod_over_min": "ratio_Pod_over_min", "H4_pass": "pass_H4",
                        "Pod_worse_than_a_by_gt_eps3": "Pod_worse_than_a_by_gt_eps3"}[met]
                a, b = num(old[okey]), float(hn[idx])
                ident = old[okey] == ("%r" % hn[idx] if isinstance(hn[idx], float) else str(hn[idx]))
                cmp_rows.append([c, cp_of[c]["g"], cp_of[c]["r"], "H4_" + acc, met, old[okey], hn[idx], b - a,
                                 int(ident)])
    with open(os.path.join(out, "compare_E004.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "g", "r", "method", "metric", "E004", "E004b", "diff_E004b_minus_E004", "identical"])
        for row in cmp_rows:
            w.writerow(row)
    changed = sorted(set((row[3], row[4]) for row in cmp_rows if not row[8]))
    changed_methods = sorted(set(row[3] for row in cmp_rows if not row[8]))
    log("compare_E004: %d rows, %d differ; methods/blocks with any difference: %s"
        % (len(cmp_rows), sum(1 for row in cmp_rows if not row[8]), changed_methods))

    # ---- E004b: reference comparison with the verifier probe of P7-E004 (catch-up counts, r = 0, P and P_od)
    probe = {}
    for row in csv.DictReader(ref["e004_probe_catchup"]):
        probe[(int(row["g"]), row["method"])] = row
    probe_rows = []
    for c in cids:
        cp = cp_of[c]
        if cp["r"] != 0:
            continue
        for m in ("P", "P_od"):
            pr = probe.get((cp["g"], m))
            s = summary[(c, m)]
            probe_rows.append({"g": cp["g"], "r": 0, "method": m,
                               "probe_miss_certs": int(pr["miss_certs"]) if pr else None,
                               "probe_range_reqs": int(pr["range_reqs"]) if pr else None,
                               "E004b_catchup_certs": s["catchup_certs"],
                               "E004b_catchup_queries": s["catchup_queries"]})
    log("catch-up vs E004 probe (reference only, r 0, seeds summed): %s" % json.dumps(probe_rows))

    if inv_fail:
        h4_verdict = "무효(불변식 위반)"
    elif missing:
        h4_verdict = "판정 보류(결측)"
    elif not h4_fail:
        h4_verdict = "H4 성립"
    else:
        h4_verdict = "H4 기각"
    h4_raw = "H4 성립" if not h4_fail else "H4 기각"
    pod_rows_full = [r_ for r_ in h4rows if r_[3] == "full"]
    vj = {
        "run_id": cfg["run_id"],
        "H4_verdict": h4_verdict,
        "H4_rule_result_ignoring_validity": h4_raw,
        "H4_ratio_Pod_over_min_full_by_cell": [{"cell": r_[0], "g": r_[1], "r": r_[2], "ratio": r_[8],
                                                "N1_P_od": r_[12], "pass_H4": r_[15]} for r_ in pod_rows_full],
        "H4_failing_cells_N3full": h4_fail,
        "H4_core_differs_from_full": h4_core_differs,
        "scope_rule_Pod_N3_gt_1.1x_a_by_r": scope,
        "scope_rule_out_of_scope_from_g_any_r": scope_overall,
        "H3_region_cells_g_le_L": n_h3_cells,
        "H3_failing_cells_by_baseline_point_rule": h3_fail,
        "H3_fail_full_cells": h3_fail_full_only,
        "H3_fail_core_cells": h3_fail_core_only,
        "H3_not_claimable_by_CI_rule": h3_ci_notclaim,
        "crossover_rows_full": [r for r in xrows if r[0] == "full"],
        "invariant_failures": len(inv_fail),
        "attempt_failures": n_fail_attempts, "missing_runs": n_missing,
        "regression": "PASS" if (reg_e003_ok and reg_e004_ok) else "FAIL",
        "regression_vs_E003": "PASS" if reg_e003_ok else "FAIL",
        "regression_vs_E004": reg_e004,
        "regression_vs_E004_pass": reg_e004_ok,
        "compare_E004_methods_with_any_difference": changed_methods,
        "compare_E004_rows_differing": sum(1 for row in cmp_rows if not row[8]),
        "catchup_vs_E004_probe_reference_only": probe_rows,
        "catchup_totals_by_method": {m: {"queries": sum(summary[(c, m)]["catchup_queries"] for c in cids),
                                         "certs": sum(summary[(c, m)]["catchup_certs"] for c in cids)}
                                     for m in ("P", "P_od")},
        "bootstrap": BS,
    }
    with open(os.path.join(out, "verdict.json"), "w", encoding="utf-8") as fh:
        json.dump(vj, fh, ensure_ascii=False, indent=1)
    log("H4: %s (rule result ignoring validity: %s); failing cells (N3-full) %s; core differs %s"
        % (h4_verdict, h4_raw, json.dumps(h4_fail), h4_core_differs))
    for r_ in pod_rows_full:
        log("H4 cell %s g %s r %s ratio N3_P_od/min %.6f N1_P_od %s pass %s catch-up q %s certs %s"
            % (r_[0], r_[1], r_[2], r_[8], r_[12], r_[15], r_[23], r_[24]))
    log("scope rule (P_od N3 > 1.1 x (a)): %s; overall out-of-scope from g = %s"
        % (json.dumps(scope), scope_overall))
    log("H3 failing cells (point rule, %d cells g<=L): %s" % (n_h3_cells, json.dumps(h3_fail)))
    log("H3 not claimable by CI rule: %s" % json.dumps(h3_ci_notclaim))
    for r in xrows:
        log("crossover %s" % (r,))
    log("attempt failures %d, missing runs %d" % (n_fail_attempts, n_missing))
    write_report(cfg, cids, cp_of, summary, vj, h4rows, xrows, h3, out)


def write_report(cfg, cids, cp_of, summary, vj, h4rows, xrows, h3, out):
    """verdict.md generated from computed values (no hand-written numbers)."""
    L = []
    L.append("# P7-E004b 판정 보고 (run.py가 생성 — 손으로 적은 수치 없음)\n")
    L.append("설계서 `02_설계.md` v1.1 8절 P7-E004 행 · 2절 H3·H4 · 4-2 cert_k · 4-3 Alg.2 · 7절. 사용자 결정 P7-18 = A. "
             "출처 파일: `summary.csv` · `h4.csv` · `h3.csv` · `crossover.csv` · `compare.csv` · `compare_E004.csv` · "
             "`regression.csv` · `verdict.json`. 시드 1–200 합산.\n")
    L.append("## ⓪ 회귀 · 따라잡기\n")
    L.append("- 회귀 vs P7-E003(4칸 × 5방식 × 200): %s" % vj["regression_vs_E003"])
    L.append("- 회귀 vs P7-E004(P_od 밖 5방식 × 20칸 × 200): %s · %s"
             % ("PASS" if vj["regression_vs_E004_pass"] else "FAIL",
                json.dumps(vj["regression_vs_E004"], ensure_ascii=False)))
    L.append("- compare_E004에서 값이 달라진 방식: %s (다른 행 %d)"
             % (vj["compare_E004_methods_with_any_difference"], vj["compare_E004_rows_differing"]))
    L.append("- 따라잡기 합계(데우기 뒤, 20칸 합): %s" % json.dumps(vj["catchup_totals_by_method"], ensure_ascii=False))
    L.append("\n| g | r | 방식 | 탐침 누락 인증서(E004 탐침, 참고) | 탐침 범위 요청 | E004b 누락 인증서 검증 | E004b 범위 조회 |")
    L.append("|---|---|---|---|---|---|---|")
    for p in vj["catchup_vs_E004_probe_reference_only"]:
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (p["g"], p["r"], p["method"], p["probe_miss_certs"],
                                                         p["probe_range_reqs"], p["E004b_catchup_certs"],
                                                         p["E004b_catchup_queries"]))
    L.append("")
    L.append("## ① H4 (N3_P_od ≤ 1.1 · min(N3_P, N3_a) ∧ N1_P_od < L + d, 모든 g·r)\n")
    L.append("- 판정: **%s** (유효성 무시 규칙 결과: %s)" % (vj["H4_verdict"], vj["H4_rule_result_ignoring_validity"]))
    L.append("- 어긋난 칸(N3-full): %s" % json.dumps(vj["H4_failing_cells_N3full"], ensure_ascii=False))
    L.append("- N3-core에서 판정이 달라지는가: %s" % vj["H4_core_differs_from_full"])
    L.append("- 범위 축소 규칙(P_od N3 > 1.1 · N3_a인 g, r별): %s · 전체(어느 r이든) 적용 범위 밖 시작 g = %s\n"
             % (json.dumps(vj["scope_rule_Pod_N3_gt_1.1x_a_by_r"], ensure_ascii=False),
                vj["scope_rule_out_of_scope_from_g_any_r"]))
    L.append("| g | r | N3 P_od | N3 P | N3 (a) | P_od/min [95% CI] | N1 P_od | 보류 수 | 보류 p50/p95/max | N2 P_od | H4 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for row in h4rows:
        if row[3] != "full":
            continue
        L.append("| %s | %s | %.3f | %.3f | %.3f | %.4f [%.4f, %.4f] | %d | %d | %s/%s/%s | %.6f | %s |"
                 % (row[1], row[2], row[4], row[5], row[6], row[8], row[9], row[10], row[12], row[18], row[19],
                    row[20], row[21], row[22], "성립" if row[15] else "어김"))
    L.append("\n## ② H3 (g ≤ L 영역, N3_P > N3_B/(1 + ε3)이면 그 칸 축소; (c2)는 두 셈법 모두)\n")
    L.append("- 영역 칸 수: %d" % vj["H3_region_cells_g_le_L"])
    L.append("- 점 규칙으로 어긋난 칸: %s" % json.dumps(vj["H3_failing_cells_by_baseline_point_rule"],
                                                ensure_ascii=False))
    L.append("- 7절 CI 규칙(상대 차이 하한 > ε3)으로 주장 못 하는 칸: %s\n"
             % json.dumps(vj["H3_not_claimable_by_CI_rule"], ensure_ascii=False))
    L.append("| g | r | 기준선 | N3 P (full) | N3 B (full) | N3 P (core) | N3 B (core) | 점 규칙 | CI full | CI core |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for c in cids:
        for B in BASE:
            if (c, B) not in h3:
                continue
            sp, sb = summary[(c, "P")], summary[(c, B)]
            pf, pc, ph, cf, cc = h3[(c, B)]
            L.append("| %s | %s | %s | %.3f | %.3f | %.3f | %.3f | %s | %s | %s |"
                     % (cp_of[c]["g"], cp_of[c]["r"], B, sp["N3_full"], sb["N3_full"], sp["N3_core"], sb["N3_core"],
                        "성립" if ph else "어김", cf, cc))
    L.append("\n## ③ 교차점 (N3-full, 격자 g 사이 구간)\n")
    L.append("| r | X | Y | g 구간 | X, Y at g_lo | X, Y at g_hi | 순서 lo → hi |")
    L.append("|---|---|---|---|---|---|---|")
    for r in xrows:
        if r[0] != "full":
            continue
        if r[4] == "":
            L.append("| %s | %s | %s | 교차 없음 | — | — | %s |" % (r[1], r[2], r[3], r[11]))
        else:
            L.append("| %s | %s | %s | (%s, %s] | %.3f, %.3f | %.3f, %.3f | %s → %s |"
                     % (r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11]))
    L.append("\n## ④ 칸 × 방식 (N1 · N1 p95 · N2 · N3-full · N3-core · 보류 수 · 보류 p95)\n")
    L.append("| g | r | 방식 | N1 | N1 p95 | N2 | N3-full | N3-core | 보류 수 | 보류 p95 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for c in cids:
        for m in METHODS:
            s = summary[(c, m)]
            L.append("| %s | %s | %s | %d | %s | %.6f | %.3f | %.3f | %d | %s |"
                     % (cp_of[c]["g"], cp_of[c]["r"], m, s["N1"], s["N1_event_p95"], s["N2"], s["N3_full"],
                        s["N3_core"], s["held"], s["hold_p95"]))
    L.append("\n## ⑤ 점검\n")
    L.append("- 회귀 점검: %s · 불변식 위반 %d · 시도 실패 %d · 결측 %d"
             % (vj["regression"], vj["invariant_failures"], vj["attempt_failures"], vj["missing_runs"]))
    with open(os.path.join(out, "verdict.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
