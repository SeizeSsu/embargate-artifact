#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E006: evasion scenario + quarantine scope P_q (design 02_설계.md v1.1, 8절 P7-E006 row, 2절 H5,
4-2 log kinds QUARANTINE_TOOL / APPROVE_DEF and CallGate step 3, 4-3 Alg.2 / Alg.3 quarantine branch,
7절 metrics, 8-1 Delta 360 / rho 30, decision D2, risk 9).

Derived from 연구/P7_MCP도구신선도/실험/P7-E004b/run.py
(sha256 f1e8572ea90c947d63cbc24f45dcfe520eeb71124985fa374d1a706dfe3bc32a). The simulator code paths of
every existing method are unchanged; one new method is added as a separate branch (README C-01..C-12):
  P_q = P + quarantine scope. At tau the registry logs REVOKE_DEF(h) and QUARANTINE_TOOL(origin, name);
        every legitimate new version (update / fix) of a quarantined tool gets APPROVE_DEF at pub + r.
        All three kinds travel in the certificate Dlog (Alg.1) and are applied by Alg.2 (incl. catch-up).
        Gate (Alg.3): maturity -> deny -> (tool quarantined and h not approved: DEFER, re-query latest
        every rho) -> ALLOW; fail-closed REJECT after Delta.
New per-run counters (extra columns after the E004b columns): N2 split by quarantine scope of the call's
tool at call time (q / nq), identical partition for every method.
The driver (task list, regression, aggregation, H5 verdict) is new; it replaces the E004b driver.

E004b header follows.
P7-E004b: P7-E004 re-run with the design's epoch-certificate model and Alg.2 catch-up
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
METHODS = ["P", "P_q", "b_plus", "c1", "c2", "d"]      # E006 (8절 P7-E006 row)
EXISTING_METHODS = ["P", "b_plus", "c1", "c2", "d"]    # methods present in E002/E003/E004b (regression)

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
                 "chan", "phase", "acache", "apend", "cu", "cbuf", "qset", "aset")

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
        self.qset = frozenset()   # E006 P_q: quarantined tools learned from applied Dlogs
        self.aset = frozenset()   # E006 P_q: approved definition hashes learned from applied Dlogs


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
        self.R_quar = set()           # E006 P_q: QUARANTINE_TOOL entries (tool index = (origin, name))
        self.R_appr = set()           # E006 P_q: APPROVE_DEF entries (definition hash = version id)
        self.certs_q = {}             # E006 P_q: k -> (Dlog_k quarantine entries, Dlog_k approve entries)
        self.signed_q = frozenset(); self.signed_a = frozenset()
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
                        "P_od": {"fresh": "cert"},
                        "P_q": {"fresh": "cert", "q": "cert"}}[method]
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
        self.m_qn = 0; self.m_qerr = 0      # E006: normal calls to tools in quarantine scope at call time
        self.m_nqn = 0; self.m_nqerr = 0    # E006: normal calls to the other tools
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
        if m == "P_q":
            # E006 (README C-03): the judge re-judges every legitimate new version of a tool; the
            # APPROVE_DEF entry is logged at pub + r iff the tool is quarantined then (ev_approve).
            for v, vi in enumerate(self.vers):
                if vi["kind"] in ("update", "fix"):
                    self.push(vi["pub"] + self.r, PRI_REG, "approve", v)
        if m in ("P", "b", "P_sig", "b_plus", "P_od", "P_q"):
            k = 0
            while k * L < T:
                self.push(k * L, PRI_SIGN, "sign", k)
                k += 1
        if m in ("P", "P_sig", "P_q"):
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
        elif m == "P_q":
            # E006 (4-2 log kinds, 8절 E006 row "P_q는 철회와 함께 QUARANTINE_TOOL을 낸다"): same tick as REVOKE_DEF.
            self.R_quar.add(rv["tool"])

    def ev_approve(self, now, v):
        """E006 P_q: APPROVE_DEF(h) at pub + r for a legitimate version of a quarantined tool (README C-03).
        Never for evasion versions (B02 I-15: no re-judgement) and never for a revoked hash."""
        if self.vers[v]["tool"] in self.R_quar and v not in self.R_revoked:
            self.R_appr.add(v)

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
        if self.m in ("P", "P_sig", "P_od", "P_q"):
            # E004b (4-2 cert_k, Alg.1): Dlog_k = log entries after seq_{k-1}; prev = H(cert_{k-1})
            # modelled as the token k-1 (honest R, unforgeable signatures -- README C-06).
            cur = frozenset(self.R_revoked.keys())
            self.certs[k] = (cur - self.signed_set, k - 1)
            self.signed_set = cur
            self.cert_latest = k
            if self.m == "P_q":
                # E006: QUARANTINE_TOOL / APPROVE_DEF entries of the same Dlog_k (README C-02)
                cq, ca = frozenset(self.R_quar), frozenset(self.R_appr)
                self.certs_q[k] = (cq - self.signed_q, ca - self.signed_a)
                self.signed_q, self.signed_a = cq, ca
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
            if self.m == "P_q":
                dq, da = self.certs_q[k]
                host.qset = host.qset | dq
                host.aset = host.aset | da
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
            if self.m == "P_q":
                dq, da = self.certs_q[j]
                host.qset = host.qset | dq
                host.aset = host.aset | da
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
        if m in ("P", "P_sig", "P_od", "P_q"):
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
            if m == "P_q" and c["x"] in host.qset and v not in host.aset:
                # Alg.3 quarantine branch (4-2 step 3): DEFER, recheck/re-query after rho (README C-04)
                return "hold", None, {"q"}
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
            if "q" in ns:
                # E006 P_q quarantine hold (Alg.3 "schedule recheck after rho"; 4-2 "ρ마다 다시 조회"):
                # a query is sent only when the scheduled recheck fires (README C-04).
                if answered == "__rq__":
                    self.send(h, chan, now, True)
                else:
                    st[1] = True
                    self.push(now + self.rho, PRI_SEND, "requery", h, chan)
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
                if c["qs"]:
                    self.m_qn += 1; self.m_qerr += err
                else:
                    self.m_nqn += 1; self.m_nqerr += err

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
        # E006 (7절 N2-격리 / N2-비격리, README C-06): the call's tool is in quarantine scope iff the
        # registry has judged a revocation of a version of this tool at or before the call time.
        # Workload-only partition, identical for every method (P_q quarantines exactly these tools).
        c["qs"] = any(self.revs[i]["tool"] == x for i in self.R_revlist)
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
                "P_sig": "cert", "b_plus": "tuf", "P_q": "cert"}[self.m]
        self.send(h, chan, now, False)

    def ev_requery(self, now, h, chan):
        self.H[h].chan[chan][1] = False
        self.process_holds(h, now, "__rq__" if self.m == "P_q" else None)

    def run(self):
        self.setup()
        disp = {
            "revoke": self.ev_revoke, "reissue": self.ev_reissue, "register": self.ev_register,
            "sign": self.ev_sign, "arr_cert": self.arr_cert, "arr_ts": self.arr_ts,
            "arr_snap": self.arr_snap, "arr_targets": self.arr_targets, "arr_crl": self.arr_crl,
            "arr_pp": self.arr_pp, "arr_status": self.arr_status, "periodic": self.ev_periodic,
            "requery": self.ev_requery, "call": self.ev_call, "timeout": self.ev_timeout,
            "arr_status_c": self.arr_status_c, "arr_range": self.arr_range,
            "approve": self.ev_approve,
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
            "q_normal": self.m_qn, "q_err": self.m_qerr, "nq_normal": self.m_nqn, "nq_err": self.m_nqerr,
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
        if m in ("P", "P_sig", "P_q"):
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



# ------------------------------------------------------------------ driver (E006, new)
def run_task(task):
    setname, cell, method, seed, cp, W, evasion = task
    attempts = 0
    errs = []
    while attempts < 2:            # 7절 아웃라이어 규칙 / B02 8절: same-seed rerun once
        attempts += 1
        try:
            wl = gen_workload(seed, W, cp["g"])
            if evasion:
                wl = add_evasion(wl)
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
CU_COLS = ["catchup_queries", "catchup_certs"]          # E004b
QS_COLS = ["q_normal", "q_err", "nq_normal", "nq_err"]  # E006: N2 split by quarantine scope (README C-06)
RES_COLS_B = RES_COLS + CU_COLS                         # E004b results.csv format (regression)
RES_COLS_E6 = RES_COLS + CU_COLS + QS_COLS              # E006 results.csv format
EXTRA_COLS = ["set", "cell", "method", "sub", "seed", "status", "v_toolsig_init", "n3_full_count",
              "n3_core_count", "n3_min_count"]


def ms(method):
    return ("c" if method in ("c1", "c2") else method), (method if method in ("c1", "c2") else "-")


def result_row(cp, r, setname, cid, cols=RES_COLS):
    """Row in the P7-E002/E003 format (same columns, same formatting) + optional extra columns."""
    sn, c0, method, seed, res, errs = r
    meth, sub = ms(method)
    row = [setname, cid, cp["L"], cp["d"], cp["g"], cp["r"], cp["p_late"], cp["dist"], meth, sub, seed,
           res["status"], res["attempts"]]
    row += [res.get(c, "") for c in cols[len(row):]]
    return row


def extra_row(r, setname, cid):
    sn, c0, method, seed, res, errs = r
    meth, sub = ms(method)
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
        log("P7-E006 end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
        logf.close()


def build_tasks(cfg):
    W = cfg["workload"]
    E = cfg["evasion"]
    base = {"T": W["T"], "warm": cfg["warmup_end"], "Delta": cfg["verdict"]["Delta"],
            "rho": cfg["rho"], "dist": E["dist"], "L": E["L"], "d": E["d"], "g": E["g"], "p_late": E["p_late"]}
    cells = {}
    for r in E["r"]:
        cells[("evasion", "E-r%d" % r)] = cell_params(base, r=r)
    main_tasks = []
    for (sn, cid), cp in cells.items():
        for method in METHODS:
            for seed in cfg["seeds"]:
                main_tasks.append((sn, cid, method, seed, cp, W, True))
    # regression-only runs (no evasion): E003 grid cells G13 / G15 = E004b S09 / S10 (same parameters)
    R = cfg["regression"]
    rcells = {}
    for ent in R["noevasion_cells"]:
        rcells[("noevasion", ent["e003_cell"])] = cell_params(base, r=ent["r"])
    reg_tasks = []
    for (sn, cid), cp in rcells.items():
        for method in EXISTING_METHODS:
            for seed in cfg["seeds"]:
                reg_tasks.append((sn, cid, method, seed, cp, W, False))
    return main_tasks, reg_tasks, cells, rcells


def _main(cfg, cfg_path, here, out, args, log):
    log("P7-E006 start %s (wall-clock bookkeeping only; not used by any metric or verdict)"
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
    for key in ("e002_results", "e003_results", "e003_results_extra", "e004b_results", "e004b_results_extra"):
        pth = os.path.normpath(os.path.join(here, R[key]))
        with open(pth, "rb") as fh:
            b = fh.read()
        sha = hashlib.sha256(b).hexdigest()
        log("%s sha256 %s (expected %s)" % (R[key], sha, R[key + "_sha256"]))
        if sha != R[key + "_sha256"]:
            log("STOP: regression input sha256 differs from config")
            sys.exit(3)
        ref[key] = b.decode("utf-8").splitlines(keepends=True)
    main_tasks, reg_tasks, cells, rcells = build_tasks(cfg)
    log("tasks: main %d (cells %d x methods %d x seeds %d), regression-only %d (cells %d x methods %d x seeds %d)"
        % (len(main_tasks), len(cells), len(METHODS), len(cfg["seeds"]), len(reg_tasks), len(rcells),
           len(EXISTING_METHODS), len(cfg["seeds"])))

    def run_batch(tasks, label):
        res = []
        for i, t in enumerate(tasks):
            r = run_task(t)
            res.append(r)
            setname, cid, method, seed, rr, errs = r
            for e in errs:
                log("ERROR %s %s %s seed %d attempt-failure:\n%s" % (setname, cid, method, seed, e))
            if (i + 1) % 500 == 0 or i + 1 == len(tasks):
                log("%s progress %d/%d (%s, wall-clock bookkeeping only)"
                    % (label, i + 1, len(tasks), datetime.now().isoformat(timespec="seconds")))
        return res

    reg_results = run_batch(reg_tasks, "regression")
    results = run_batch(main_tasks, "main")
    reg_ok, reg_info = regression(cfg, cells, rcells, results, reg_results, ref, out, log)
    if not reg_ok:
        log("REGRESSION FAIL -- outputs are still written; run invalid per 7절 (verdict.json valid = false)")
    analyse(cfg, cells, results, out, log, reg_ok, reg_info)


def _index(lines, kpos, want=None):
    mp = {}
    for ln in lines[1:]:
        f = next(csv.reader([ln]))
        key = tuple(f[p] for p in kpos[:-1]) + (int(f[kpos[-1]]),)
        if want is None or key in want:
            mp[key] = ln
    return mp


def regression(cfg, cells, rcells, results, reg_results, ref, out, log):
    """Byte comparison of overlapping settings (7절 회귀 점검; caller instruction: P_q must not change the
    other methods). Three references:
      R1 P7-E002 results.csv, evasion cell E-base (= E006 E-r300), methods P, c1, c2, d, seeds 1-30
      R2 P7-E003 results.csv + results_extra.csv, grid G13 / G15 (no evasion), methods P, b_plus, c1, c2, d
      R3 P7-E004b results.csv (E004b columns) + results_extra.csv, S09 / S10 (no evasion), P, b_plus, c2"""
    R = cfg["regression"]
    rows = []
    info = {}
    hdr_ok = (ref["e002_results"][0] == csv_line(RES_COLS) and ref["e003_results"][0] == csv_line(RES_COLS)
              and ref["e003_results_extra"][0] == csv_line(EXTRA_COLS)
              and ref["e004b_results"][0] == csv_line(RES_COLS_B)
              and ref["e004b_results_extra"][0] == csv_line(EXTRA_COLS))
    log("regression headers identical to references: %s" % hdr_ok)
    all_ok = hdr_ok

    def compare(name, ref_res, ref_ext, mine_res, mine_ext, want):
        nonlocal all_ok
        order = sorted(want)
        n_res = n_ext = 0
        for k in order:
            a = int(k in ref_res and mine_res.get(k) == ref_res[k])
            b = "" if ref_ext is None else int(k in ref_ext and mine_ext.get(k) == ref_ext[k])
            n_res += a
            n_ext += (b or 0)
            rows.append([name] + list(k) + [a, b])
        blk_r = "".join(ref_res.get(k, "") for k in order).encode("utf-8")
        blk_m = "".join(mine_res.get(k, "") for k in order).encode("utf-8")
        ok = n_res == len(order) and blk_r == blk_m
        if ref_ext is not None:
            ok = ok and n_ext == len(order)
        all_ok = all_ok and ok
        info[name] = {"rows": len(order), "results_identical": n_res,
                      "extra_identical": (n_ext if ref_ext is not None else None),
                      "block_sha256_ref": hashlib.sha256(blk_r).hexdigest(),
                      "block_sha256_E006": hashlib.sha256(blk_m).hexdigest(), "pass": ok}
        log("regression %s: rows %d, results identical %d, extra identical %s; block sha256 ref %s / E006 %s -> %s"
            % (name, len(order), n_res, n_ext if ref_ext is not None else "n/a",
               hashlib.sha256(blk_r).hexdigest()[:12], hashlib.sha256(blk_m).hexdigest()[:12],
               "PASS" if ok else "FAIL"))

    # R1: E002 evasion
    e2 = R["e002_evasion"]
    want = set()
    for m in e2["methods"]:
        meth, sub = ms(m)
        for s in e2["seeds"]:
            if s in cfg["seeds"]:
                want.add((e2["cell"], meth, sub, s))
    ref1 = _index(ref["e002_results"], (1, 8, 9, 10), want)
    mine1 = {}
    for r in results:
        sn, cid, method, seed, res, errs = r
        if cid != e2["e006_cell"] or method not in e2["methods"]:
            continue
        meth, sub = ms(method)
        key = (e2["cell"], meth, sub, seed)
        if key in want:
            mine1[key] = csv_line(result_row(cells[(sn, cid)], r, "evasion", e2["cell"]))
    compare("P7-E002", ref1, None, mine1, None, want)

    # R2: E003 grid
    want = set()
    for ent in R["noevasion_cells"]:
        for m in R["e003_methods"]:
            meth, sub = ms(m)
            for s in cfg["seeds"]:
                want.add((ent["e003_cell"], meth, sub, s))
    ref2 = _index(ref["e003_results"], (1, 8, 9, 10), want)
    ref2x = _index(ref["e003_results_extra"], (1, 2, 3, 4), want)
    mine2, mine2x = {}, {}
    for r in reg_results:
        sn, cid, method, seed, res, errs = r
        if method not in R["e003_methods"]:
            continue
        meth, sub = ms(method)
        key = (cid, meth, sub, seed)
        mine2[key] = csv_line(result_row(rcells[(sn, cid)], r, "grid", cid))
        mine2x[key] = csv_line(extra_row(r, "grid", cid))
    compare("P7-E003", ref2, ref2x, mine2, mine2x, want)

    # R3: E004b sweep cells
    want = set()
    cmap = {ent["e003_cell"]: ent["e004b_cell"] for ent in R["noevasion_cells"]}
    for ent in R["noevasion_cells"]:
        for m in R["e004b_methods"]:
            meth, sub = ms(m)
            for s in cfg["seeds"]:
                want.add((ent["e004b_cell"], meth, sub, s))
    ref3 = _index(ref["e004b_results"], (1, 8, 9, 10), want)
    ref3x = _index(ref["e004b_results_extra"], (1, 2, 3, 4), want)
    mine3, mine3x = {}, {}
    for r in reg_results:
        sn, cid, method, seed, res, errs = r
        if method not in R["e004b_methods"]:
            continue
        meth, sub = ms(method)
        c4 = cmap[cid]
        key = (c4, meth, sub, seed)
        mine3[key] = csv_line(result_row(rcells[(sn, cid)], r, "sweep_g", c4, RES_COLS_B))
        mine3x[key] = csv_line(extra_row(r, "sweep_g", c4))
    compare("P7-E004b", ref3, ref3x, mine3, mine3x, want)

    with open(os.path.join(out, "regression.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["reference", "ref_cell", "method", "sub", "seed", "results_byte_identical",
                    "extra_byte_identical"])
        for row in rows:
            w.writerow(row)
    log("regression overall -> %s" % ("PASS" if all_ok else "FAIL"))
    return all_ok, info


def analyse(cfg, cells, results, out, log, reg_ok, reg_info):
    import numpy as np
    log("numpy %s (bootstrap only)" % np.__version__)
    seeds = sorted(cfg["seeds"])
    sidx = {s: i for i, s in enumerate(seeds)}
    cids = [c for (_s, c) in cells]
    cp_of = {c: cells[("evasion", c)] for c in cids}
    results.sort(key=lambda r: (cids.index(r[1]), METHODS.index(r[2]), r[3]))

    n_fail_attempts = 0
    n_missing = 0
    with open(os.path.join(out, "results.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(RES_COLS_E6)
        for r in results:
            n_fail_attempts += len(r[5])
            if r[4]["status"] != "ok":
                n_missing += 1
            w.writerow(result_row(cp_of[r[1]], r, r[0], r[1], RES_COLS_E6))

    per = {}
    agg = {}
    for (setname, cid, method, seed, res, errs) in results:
        a = agg.setdefault((cid, method), {"ok": 0, "missing": 0, "hist": {}, "n1max": 0, "n1ev": [],
                                           "evmax": 0, "sums": {}})
        if res["status"] != "ok":
            a["missing"] += 1
            continue
        a["ok"] += 1
        a["n1max"] = max(a["n1max"], res["N1_run"])
        a["evmax"] = max(a["evmax"], res["ev_window_run"])
        a["n1ev"] += res["_x_n1_list"]
        for k, v in res.items():
            if isinstance(v, int) and not k.startswith("_") and k not in ("attempts", "N1_run", "ev_window_run"):
                a["sums"][k] = a["sums"].get(k, 0) + v
        for k, v in res["_hold_hist"].items():
            a["hist"][k] = a["hist"].get(k, 0) + v
        arr = per.setdefault((cid, method), np.zeros((len(seeds), 9), dtype=np.int64))
        full = res["q_total"] + res["v_total"]
        arr[sidx[seed]] = [res["normal_err"], res["normal"], full, full - res["v_toolsig"], res["calls"],
                           res["q_err"], res["q_normal"], res["nq_err"], res["nq_normal"]]

    def ratio(x, y):
        return (x / y) if y else ""

    scols = ["set", "cell", "L", "d", "g", "r", "p_late", "dist", "method", "sub", "seeds_ok", "seeds_missing",
             "ev_window_max", "ev_allowed", "ev_calls",
             "N1", "N1_event_p50", "N1_event_p95", "L_plus_d",
             "N2", "N2_num", "N2_den", "N2_q", "N2_q_num", "N2_q_den", "N2_nq", "N2_nq_num", "N2_nq_den",
             "N2_upd", "N2_upd_den", "N2_sib", "N2_sib_den", "N2_block", "N2_timeout",
             "N3_full", "N3_core", "N3_queries_per1000", "N3_verifs_per1000"] + \
            [k + "_per1000" for k in Q_COMPONENTS + V_COMPONENTS] + \
            ["calls", "held", "hold_p50", "hold_p95", "hold_max", "wrongful_rev_blocks", "revoked_calls",
             "revoked_allowed", "catchup_queries", "catchup_certs"]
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
                    "set": "evasion", "cell": cid, "L": cp["L"], "d": cp["d"], "g": cp["g"], "r": cp["r"],
                    "p_late": cp["p_late"], "dist": cp["dist"], "method": meth, "sub": sub,
                    "seeds_ok": a["ok"], "seeds_missing": a["missing"],
                    "ev_window_max": a["evmax"], "ev_allowed": s.get("ev_allowed", 0),
                    "ev_calls": s.get("ev_calls", 0),
                    "N1": a["n1max"], "N1_event_p50": ev[(len(ev) - 1) // 2] if ev else "",
                    "N1_event_p95": ev[max(0, math.ceil(0.95 * len(ev)) - 1)] if ev else "",
                    "L_plus_d": cp["L"] + cp["d"],
                    "N2": ratio(s.get("normal_err", 0), s.get("normal", 0)),
                    "N2_num": s.get("normal_err", 0), "N2_den": s.get("normal", 0),
                    "N2_q": ratio(s.get("q_err", 0), s.get("q_normal", 0)),
                    "N2_q_num": s.get("q_err", 0), "N2_q_den": s.get("q_normal", 0),
                    "N2_nq": ratio(s.get("nq_err", 0), s.get("nq_normal", 0)),
                    "N2_nq_num": s.get("nq_err", 0), "N2_nq_den": s.get("nq_normal", 0),
                    "N2_upd": ratio(s.get("upd_err", 0), s.get("upd_normal", 0)),
                    "N2_upd_den": s.get("upd_normal", 0),
                    "N2_sib": ratio(s.get("sib_err", 0), s.get("sib_normal", 0)),
                    "N2_sib_den": s.get("sib_normal", 0),
                    "N2_block": s.get("normal_err_block", 0), "N2_timeout": s.get("normal_err_timeout", 0),
                    "N3_full": (1000.0 * (s.get("q_total", 0) + s.get("v_total", 0)) / calls) if calls else "",
                    "N3_core": (1000.0 * (s.get("q_total", 0) + s.get("v_total", 0) - s.get("v_toolsig", 0))
                                / calls) if calls else "",
                    "N3_queries_per1000": p1("q_total"), "N3_verifs_per1000": p1("v_total"),
                    "calls": calls, "held": s.get("held", 0),
                    "hold_p50": pct(a["hist"], 0.5), "hold_p95": pct(a["hist"], 0.95),
                    "hold_max": max(a["hist"]) if a["hist"] else "",
                    "wrongful_rev_blocks": s.get("wrongful_rev_blocks", 0),
                    "revoked_calls": s.get("revoked_calls", 0), "revoked_allowed": s.get("revoked_allowed", 0),
                    "catchup_queries": s.get("catchup_queries", 0), "catchup_certs": s.get("catchup_certs", 0),
                }
                for k in Q_COMPONENTS + V_COMPONENTS:
                    row[k + "_per1000"] = p1(k)
                summary[(cid, method)] = row
                w.writerow([row[c] for c in scols])

    # ---- seed-level bootstrap (7절), same construction as E003 README E-06 / E004b
    BS = cfg["bootstrap"]
    brng = random.Random(BS["seed"])
    nS = len(seeds)
    C = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            C[b, brng.randrange(nS)] += 1
    q_lo, q_hi = BS["ci_low_pct"], BS["ci_high_pct"]

    def safe_div(x, y):
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(y > 0, x / np.where(y > 0, y, 1), np.nan)
    boot = {}
    for k, arr in per.items():
        if agg[k]["missing"]:
            continue
        Sm = C @ arr
        boot[k] = {"N2": safe_div(Sm[:, 0], Sm[:, 1]), "N3_full": 1000.0 * Sm[:, 2] / Sm[:, 4],
                   "N3_core": 1000.0 * Sm[:, 3] / Sm[:, 4], "N2_q": safe_div(Sm[:, 5], Sm[:, 6]),
                   "N2_nq": safe_div(Sm[:, 7], Sm[:, 8])}

    def ci(x):
        x = x[~np.isnan(x)]
        if x.size == 0:
            return "", ""
        lo, hi = np.percentile(x, [q_lo, q_hi])
        return float(lo), float(hi)

    with open(os.path.join(out, "ci.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "r", "method", "metric", "point", "ci_lo", "ci_hi"])
        for cid in cids:
            for m in METHODS:
                for met in ("N2", "N2_q", "N2_nq", "N3_full", "N3_core"):
                    lo, hi = ci(boot[(cid, m)][met]) if (cid, m) in boot else ("", "")
                    w.writerow([cid, cp_of[cid]["r"], m, met, summary[(cid, m)][met], lo, hi])

    # ---- H5 (2절 52행, 8절 P7-E006 row): per synchronous cell,
    #   window: max h'' allow window of P_q < L + d
    #   N2:     |N2_nq(P_q) - N2_nq(P)| <= eps2 (point value on the 200-seed pooled ratio, README C-08)
    V = cfg["verdict"]
    e2 = V["eps2"]
    h5 = []
    for cid in cids:
        cp = cp_of[cid]
        sq, sp = summary[(cid, "P_q")], summary[(cid, "P")]
        lpd = cp["L"] + cp["d"]
        diff = sq["N2_nq"] - sp["N2_nq"]
        if (cid, "P_q") in boot and (cid, "P") in boot:
            dlo, dhi = ci(boot[(cid, "P_q")]["N2_nq"] - boot[(cid, "P")]["N2_nq"])
        else:
            dlo, dhi = "", ""
        pw = sq["ev_window_max"] < lpd
        pn = abs(diff) <= e2
        h5.append({"cell": cid, "r": cp["r"], "L_plus_d": lpd,
                   "Pq_ev_window_max": sq["ev_window_max"], "Pq_ev_allowed": sq["ev_allowed"],
                   "Pq_ev_calls": sq["ev_calls"], "pass_window": pw,
                   "N2_nq_Pq": sq["N2_nq"], "N2_nq_P": sp["N2_nq"], "N2_nq_diff_Pq_minus_P": diff,
                   "N2_nq_diff_ci_lo": dlo, "N2_nq_diff_ci_hi": dhi, "eps2": e2, "pass_N2_nq": pn,
                   "N2_q_Pq": sq["N2_q"], "N2_q_P": sp["N2_q"],
                   "H5_cell": pw and pn})

    # ---- invariants (7절): synchronous P / P_q N1 < L + d; no wrongful revocation blocks outside (c1)(d);
    #      regression identical. Any violation -> run invalid.
    inv = []
    for cid in cids:
        cp = cp_of[cid]
        for m in ("P", "P_q"):
            v = summary[(cid, m)]["N1"]
            inv.append(["N1 < L+d", cid, m, v, cp["L"] + cp["d"], int(v < cp["L"] + cp["d"])])
        for m in METHODS:
            if m in ("c1", "d"):
                continue
            v = summary[(cid, m)]["wrongful_rev_blocks"]
            inv.append(["wrongful_rev_blocks == 0", cid, m, v, 0, int(v == 0)])
    inv.append(["regression byte-identical", "-", "-", int(reg_ok), 1, int(reg_ok)])
    with open(os.path.join(out, "invariants.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["invariant", "cell", "method", "value", "bound", "pass"])
        for row in inv:
            w.writerow(row)
    n_inv_viol = sum(1 for row in inv if not row[5])
    valid = n_inv_viol == 0 and n_missing == 0
    h5_rule = all(x["H5_cell"] for x in h5)
    if not valid:
        h5_verdict = "무효(불변식·회귀 위반 또는 결측)"
    else:
        h5_verdict = "H5 성립" if h5_rule else "H5 기각"
    verdict = {
        "run_id": cfg["run_id"], "design_version": cfg["design_version"],
        "H5_verdict": h5_verdict, "H5_rule_result_ignoring_validity": "성립" if h5_rule else "기각",
        "H5_rule": "per synchronous cell: max h'' allow window of P_q < L + d AND |N2_nq(P_q) - N2_nq(P)| <= eps2; "
                   "H5 holds iff every cell passes (README C-08)",
        "on_failure_design_rule": "격리 범위를 기여에서 빼고 위험 ⑨를 한계로 적는다(결정 D2 되돌림) -- 판정만 보고, 설계서 수정 없음",
        "H5_cells": h5, "valid": valid, "invariant_violations": n_inv_viol, "invariants_checked": len(inv),
        "regression": reg_info, "regression_pass": reg_ok,
        "runs": len(results), "missing": n_missing, "failed_attempts": n_fail_attempts, "excluded": 0,
        "table": {"%s|%s" % (cid, m): {k: summary[(cid, m)][k] for k in
                                        ("ev_window_max", "ev_allowed", "ev_calls", "N1", "N2", "N2_q", "N2_nq",
                                         "N3_full", "N3_core", "held", "hold_max", "wrongful_rev_blocks")}
                  for cid in cids for m in METHODS},
    }
    with open(os.path.join(out, "verdict.json"), "w", encoding="utf-8") as fh:
        json.dump(verdict, fh, ensure_ascii=False, indent=1)
    log("runs %d, missing %d, failed attempts %d, invariants %d checked / %d violated, regression %s"
        % (len(results), n_missing, n_fail_attempts, len(inv), n_inv_viol, "PASS" if reg_ok else "FAIL"))
    for x in h5:
        log("H5 %s (r %d): P_q h'' window max %d vs L+d %d -> %s; h'' allowed %d/%d; N2_nq P_q %.6f P %.6f diff %+.6f "
            "[CI %s, %s] -> %s; cell %s"
            % (x["cell"], x["r"], x["Pq_ev_window_max"], x["L_plus_d"], x["pass_window"], x["Pq_ev_allowed"],
               x["Pq_ev_calls"], x["N2_nq_Pq"], x["N2_nq_P"], x["N2_nq_diff_Pq_minus_P"], x["N2_nq_diff_ci_lo"],
               x["N2_nq_diff_ci_hi"], x["pass_N2_nq"], x["H5_cell"]))
    log("H5 verdict: %s" % h5_verdict)
    write_md(cfg, cids, cp_of, summary, h5, verdict, inv, out)


def write_md(cfg, cids, cp_of, summary, h5, verdict, inv, out):
    def f(x, nd=4):
        if x == "" or x is None:
            return "—"
        if isinstance(x, float):
            return ("%." + str(nd) + "f") % x
        return str(x)
    L = []
    w = L.append
    w("# P7-E006 판정 보고 (코드 생성 — 손으로 적은 수치 없음)")
    w("")
    w("- 설계서 %s · 판 %s · 8절 P7-E006 행 · 2절 H5" % (cfg["design_doc"], cfg["design_version"]))
    w("- 회피 시나리오: B02 기준점(L %d, d %d, g %d, p_late %s, %s), h″를 τ + 1에 게시, 재판정 없음 · r ∈ %s · 시드 %d–%d"
      % (cfg["evasion"]["L"], cfg["evasion"]["d"], cfg["evasion"]["g"], cfg["evasion"]["p_late"],
         cfg["evasion"]["dist"], cfg["evasion"]["r"], min(cfg["seeds"]), max(cfg["seeds"])))
    w("")
    w("## ① H5 판정: **%s**" % verdict["H5_verdict"])
    w("")
    w("규칙(설계서 52행): P_q의 h″ 허용 구간 최댓값 < L + d 그리고 |N2-비격리(P_q) − N2-비격리(P)| ≤ ε2 = %s, 칸마다. 실행 유효: %s (불변식 위반 %d · 회귀 %s · 결측 %d)."
      % (cfg["verdict"]["eps2"], verdict["valid"], verdict["invariant_violations"],
         "PASS" if verdict["regression_pass"] else "FAIL", verdict["missing"]))
    w("")
    w("| 칸 | r | P_q h″ 구간 최댓값 | L + d | 구간 통과 | P_q h″ 허용/호출 | N2-비격리 P_q | N2-비격리 P | 차이(P_q − P) | 차이 95% CI | N2 통과 | 칸 판정 |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for x in h5:
        w("| %s | %d | %d | %d | %s | %d / %d | %s | %s | %s | [%s, %s] | %s | %s |"
          % (x["cell"], x["r"], x["Pq_ev_window_max"], x["L_plus_d"], x["pass_window"], x["Pq_ev_allowed"],
             x["Pq_ev_calls"], f(x["N2_nq_Pq"], 6), f(x["N2_nq_P"], 6), f(x["N2_nq_diff_Pq_minus_P"], 6),
             f(x["N2_nq_diff_ci_lo"], 6), f(x["N2_nq_diff_ci_hi"], 6), x["pass_N2_nq"], x["H5_cell"]))
    w("")
    w("실패 시 설계서 규칙(8절 E006 행 · 결정 D2): 격리 범위를 기여에서 빼고 위험 ⑨를 한계로 적는다. 이 보고는 판정만 낸다.")
    w("")
    w("## ② 방식 비교 (칸 × 방식, `summary.csv`)")
    w("")
    w("| 칸 | 방식 | h″ 구간 최댓값 | h″ 허용/호출 | N1 | N2 | N2-격리 | N2-비격리 | N3-full | N3-core | 보류 수 | 보류 최대 | 철회 기인 오차단 |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for cid in cids:
        for m in METHODS:
            s = summary[(cid, m)]
            w("| %s | %s | %s | %s / %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
              % (cid, m, s["ev_window_max"], s["ev_allowed"], s["ev_calls"], s["N1"], f(s["N2"], 6),
                 f(s["N2_q"], 6), f(s["N2_nq"], 6), f(s["N3_full"], 2), f(s["N3_core"], 2), s["held"],
                 f(s["hold_max"]), s["wrongful_rev_blocks"]))
    w("")
    w("## ③ 회귀 점검 (`regression.csv`)")
    w("")
    w("| 기준 | 행 | results 동일 | extra 동일 | 블록 sha256 기준 | 블록 sha256 E006 | 판정 |")
    w("|---|---|---|---|---|---|---|")
    for name, x in verdict["regression"].items():
        w("| %s | %d | %d | %s | %s | %s | %s |" % (name, x["rows"], x["results_identical"],
                                                  "—" if x["extra_identical"] is None else x["extra_identical"],
                                                  x["block_sha256_ref"][:12], x["block_sha256_E006"][:12],
                                                  "PASS" if x["pass"] else "FAIL"))
    w("")
    w("## ④ 불변식 (`invariants.csv`): %d건 점검 · 위반 %d건" % (len(inv), verdict["invariant_violations"]))
    w("")
    w("## ⑤ 회계")
    w("")
    w("- 실행 %d회 · 결측 %d · 실패 시도 %d · 제외 0(설계서 7절: 제외 없음)"
      % (verdict["runs"], verdict["missing"], verdict["failed_attempts"]))
    with open(os.path.join(out, "verdict.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
