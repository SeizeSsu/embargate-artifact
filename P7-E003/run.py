#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E003: accounting / baseline-strength sensitivity (design 02_설계.md v1, 8절 P7-E003 row).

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
                 "chan", "phase", "acache", "apend")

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
                        "b_plus": {"fresh": "tuf", "ny": "tuf"}}[method]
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
        if m in ("P", "b", "P_sig", "b_plus"):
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
        if self.m in ("P", "P_sig"):
            self.certs[k] = frozenset(self.R_revoked.keys())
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
            self.push(now + self.delay(h), PRI_ARRIVE, "arr_cert", h, od, k, self.certs[k])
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
        if m in ("P", "P_sig"):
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
            "arr_status_c": self.arr_status_c,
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
        if m == "a_cache":
            return None
        raise ValueError(m)


# ------------------------------------------------------------------ driver
def run_task(task):
    setname, cell, method, seed, cp, W, evasion = task
    attempts = 0
    errs = []
    while attempts < 2:            # pre-reg 8절: same-seed rerun once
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


def build_tasks(cfg):
    """E003: B02 decision grid only (16 cells, same G01-G16 numbering as P7-E002)."""
    W = cfg["workload"]
    base = {"T": W["T"], "warm": cfg["warmup_end"], "Delta": cfg["verdict"]["Delta"],
            "rho": cfg["rho"], "dist": "uniform"}
    cells = {}
    G = cfg["grid"]
    n = 0
    for d in G["d"]:
        for g in G["g"]:
            for r in G["r"]:
                for p in G["p_late"]:
                    n += 1
                    cid = "G%02d" % n
                    cells[("grid", cid)] = cell_params(base, L=G["L"], d=d, g=g, r=r, p_late=p)
    reg_seeds = set(cfg["regression"]["seeds"])
    phase1, phase2 = [], []
    for (setname, cid), cp in cells.items():
        for method in METHODS:
            for seed in cfg["seeds"]:
                t = (setname, cid, method, seed, cp, W, False)
                if method in B02_METHODS and seed in reg_seeds:
                    phase1.append(t)
                else:
                    phase2.append(t)
    return phase1, phase2, cells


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
BASE = ["a", "a_cache", "b", "b_plus", "c1", "c2", "d"]


def result_row(cells, r):
    """Row exactly as P7-E002 run.py wrote it (same columns, same formatting)."""
    setname, cid, method, seed, res, errs = r
    cp = cells[(setname, cid)]
    meth = "c" if method in ("c1", "c2") else method
    sub = method if method in ("c1", "c2") else "-"
    row = [setname, cid, cp["L"], cp["d"], cp["g"], cp["r"], cp["p_late"], cp["dist"], meth, sub, seed,
           res["status"], res["attempts"]]
    row += [res.get(c, "") for c in RES_COLS[len(row):]]
    return row


def csv_line(row):
    buf = io.StringIO()
    csv.writer(buf).writerow(row)
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=None)
    ap.add_argument("--seeds", default=None, help="smoke only: comma list overriding config seeds")
    ap.add_argument("--procs", type=int, default=None)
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
        print(msg)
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
        log("P7-E003 end %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
        logf.close()


def _main(cfg, cfg_path, here, out, args, log):
    log("P7-E003 start %s (wall-clock bookkeeping only; not used by any metric or verdict)"
        % datetime.now().isoformat(timespec="seconds"))
    with open(os.path.abspath(__file__), "rb") as fh:
        log("run.py sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    with open(cfg_path, "rb") as fh:
        log("config.yaml sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    log("python %s" % sys.version.replace("\n", " "))
    reg_path = os.path.normpath(os.path.join(here, cfg["regression"]["b02_results"]))
    with open(reg_path, "rb") as fh:
        b02_bytes = fh.read()
    b02_sha = hashlib.sha256(b02_bytes).hexdigest()
    log("B02 results.csv sha256 %s (expected %s)" % (b02_sha, cfg["regression"]["b02_results_sha256"]))
    if b02_sha != cfg["regression"]["b02_results_sha256"]:
        log("STOP: B02 results.csv sha256 differs from config")
        sys.exit(3)
    phase1, phase2, cells = build_tasks(cfg)
    log("tasks %d (cells %d x methods %d x seeds %d); phase1 regression %d, phase2 %d"
        % (len(phase1) + len(phase2), len(cells), len(METHODS), len(cfg["seeds"]), len(phase1), len(phase2)))
    procs = args.procs or max(1, (os.cpu_count() or 2) - 2)
    results = []

    def run_batch(tasks, label):
        with Pool(procs) as pool:
            for i, r in enumerate(pool.imap_unordered(run_task, tasks, chunksize=4)):
                results.append(r)
                setname, cid, method, seed, res, errs = r
                for e in errs:
                    log("ERROR %s %s %s seed %d attempt-failure:\n%s" % (setname, cid, method, seed, e))
                if (i + 1) % 2000 == 0:
                    log("%s progress %d/%d" % (label, i + 1, len(tasks)))

    # ---- phase 1: regression check (7절) -- stop if not byte-identical
    run_batch(phase1, "phase1")
    b02_lines = b02_bytes.decode("utf-8").splitlines(keepends=True)
    if b02_lines[0] != csv_line(RES_COLS):
        log("STOP: results.csv header differs from B02")
        sys.exit(4)
    b02_map = {}
    b02_order = []
    for ln in b02_lines[1:]:
        f = next(csv.reader([ln]))
        if f[0] != "grid":
            continue
        key = (f[1], f[8], f[9], int(f[10]))
        b02_map[key] = ln
        b02_order.append(key)
    mine = {}
    for r in results:
        setname, cid, method, seed, res, errs = r
        meth = "c" if method in ("c1", "c2") else method
        sub = method if method in ("c1", "c2") else "-"
        mine[(cid, meth, sub, seed)] = csv_line(result_row(cells, r))
    reg_rows = []
    n_same = 0
    for key in b02_order:
        same = mine.get(key) == b02_map[key]
        n_same += same
        reg_rows.append(list(key) + [int(same)])
    blk_b02 = "".join(b02_map[k] for k in b02_order).encode("utf-8")
    blk_new = "".join(mine.get(k, "") for k in b02_order).encode("utf-8")
    reg_ok = (n_same == len(b02_order)) and len(b02_order) == len(phase1) and blk_b02 == blk_new
    with open(os.path.join(out, "regression.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "method", "sub", "seed", "byte_identical"])
        for r in reg_rows:
            w.writerow(r)
    log("regression check (7절): B02 grid rows %d, E003 phase1 rows %d, byte-identical %d; "
        "block sha256 B02 %s / E003 %s -> %s"
        % (len(b02_order), len(phase1), n_same, hashlib.sha256(blk_b02).hexdigest(),
           hashlib.sha256(blk_new).hexdigest(), "PASS" if reg_ok else "FAIL"))
    if not reg_ok:
        log("STOP: regression check failed -- phase 2 not run (design 7절: run invalid)")
        with open(os.path.join(out, "verdict.json"), "w", encoding="utf-8") as fh:
            json.dump({"status": "STOP regression failed", "byte_identical": n_same, "rows": len(b02_order)},
                      fh, ensure_ascii=False, indent=1)
        sys.exit(2)

    # ---- phase 2
    run_batch(phase2, "phase2")
    analyse(cfg, cells, results, out, log)


def analyse(cfg, cells, results, out, log):
    import numpy as np
    log("numpy %s (bootstrap only)" % np.__version__)
    seeds = sorted(cfg["seeds"])
    sidx = {s: i for i, s in enumerate(seeds)}
    grid_cells = sorted(c for (s, c) in cells if s == "grid")
    results.sort(key=lambda r: (r[1], METHODS.index(r[2]), r[3]))

    # results.csv (B02 columns/format) + results_extra.csv
    n_fail_attempts = 0
    n_missing = 0
    with open(os.path.join(out, "results.csv"), "w", newline="", encoding="utf-8") as fh, \
            open(os.path.join(out, "results_extra.csv"), "w", newline="", encoding="utf-8") as fx:
        w = csv.writer(fh)
        w.writerow(RES_COLS)
        wx = csv.writer(fx)
        wx.writerow(["set", "cell", "method", "sub", "seed", "status", "v_toolsig_init", "n3_full_count",
                     "n3_core_count", "n3_min_count"])
        for r in results:
            setname, cid, method, seed, res, errs = r
            n_fail_attempts += len(errs)
            if res["status"] != "ok":
                n_missing += 1
            w.writerow(result_row(cells, r))
            meth = "c" if method in ("c1", "c2") else method
            sub = method if method in ("c1", "c2") else "-"
            if res["status"] == "ok":
                full = res["q_total"] + res["v_total"]
                n3m = res["_x_n3min_count"]
                wx.writerow([setname, cid, meth, sub, seed, "ok", res["_x_v_toolsig_init"], full,
                             full - res["v_toolsig"], "" if n3m is None else n3m])
            else:
                wx.writerow([setname, cid, meth, sub, seed, res["status"], "", "", "", ""])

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
             "revoked_calls", "revoked_allowed"]
    summary = {}
    with open(os.path.join(out, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(scols)
        for cid in grid_cells:
            for method in METHODS:
                a = agg[(cid, method)]
                s = a["sums"]
                cp = cells[("grid", cid)]
                calls = s.get("calls", 0)

                def p1(k, s=s, calls=calls):
                    return (1000.0 * s.get(k, 0) / calls) if calls else ""
                ev = sorted(a["n1ev"])
                row = {
                    "set": "grid", "cell": cid, "L": cp["L"], "d": cp["d"], "g": cp["g"], "r": cp["r"],
                    "p_late": cp["p_late"], "dist": cp["dist"],
                    "method": "c" if method in ("c1", "c2") else method,
                    "sub": method if method in ("c1", "c2") else "-",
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
                }
                for k in Q_COMPONENTS + V_COMPONENTS:
                    row[k + "_per1000"] = p1(k)
                summary[(cid, method)] = row
                w.writerow([row[c] for c in scols])

    # ---- seed-level bootstrap (7절): resamples of the seed set, paired across methods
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
        Sm = C @ arr          # exact integer sums per resample
        boot[k] = {"N2": Sm[:, 0] / Sm[:, 1], "N3_full": 1000.0 * Sm[:, 2] / Sm[:, 4],
                   "N3_core": 1000.0 * Sm[:, 3] / Sm[:, 4]}

    def ci(x):
        lo, hi = np.percentile(x, [q_lo, q_hi])
        return float(lo), float(hi)

    with open(os.path.join(out, "ci.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "method", "metric", "point", "ci_lo", "ci_hi"])
        for cid in grid_cells:
            for m in METHODS:
                for met in ("N2", "N3_full", "N3_core"):
                    if (cid, m) in boot:
                        lo, hi = ci(boot[(cid, m)][met])
                        w.writerow([cid, m, met, summary[(cid, m)][met], lo, hi])
                    else:
                        w.writerow([cid, m, met, summary[(cid, m)][met], "", ""])

    V = cfg["verdict"]
    Delta, e2, e3 = V["Delta"], V["eps2"], V["eps3"]
    comp = {}
    with open(os.path.join(out, "compare.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "baseline", "versus", "N2_diff_point", "N2_diff_lo", "N2_diff_hi", "claim_N2_better",
                    "N3full_rel_point", "N3full_rel_lo", "N3full_rel_hi", "claim_N3full_better",
                    "N3core_rel_point", "N3core_rel_lo", "N3core_rel_hi", "claim_N3core_better"])
        for cid in grid_cells:
            for vs in ("P", "P_sig"):
                for B in BASE:
                    if (cid, B) not in boot or (cid, vs) not in boot:
                        w.writerow([cid, B, vs] + [""] * 12)
                        continue
                    bp, bb = boot[(cid, vs)], boot[(cid, B)]
                    sp, sb = summary[(cid, vs)], summary[(cid, B)]
                    d2lo, d2hi = ci(bb["N2"] - bp["N2"])
                    rflo, rfhi = ci(bb["N3_full"] / bp["N3_full"] - 1.0)
                    rclo, rchi = ci(bb["N3_core"] / bp["N3_core"] - 1.0)
                    row = [cid, B, vs, sb["N2"] - sp["N2"], d2lo, d2hi, int(d2lo > e2),
                           sb["N3_full"] / sp["N3_full"] - 1.0, rflo, rfhi, int(rflo > e3),
                           sb["N3_core"] / sp["N3_core"] - 1.0, rclo, rchi, int(rclo > e3)]
                    comp[(cid, B, vs)] = row
                    w.writerow(row)

    # ---- S_B (B02 사전 등록 6절 definition) under both accountings, versus P
    vrows = []
    S = {}
    worse = {}
    for cid in grid_cells:
        Pr = summary[(cid, "P")]
        for B in BASE:
            Br = summary[(cid, B)]
            for acc in ("full", "core"):
                col = "N3_" + acc
                f1 = Br["N1"] > Delta
                f2 = Br["N2"] > Pr["N2"] + e2
                f3 = Br[col] > (1 + e3) * Pr[col]
                s_ok = (not f1) and (not f2) and (not f3)
                S[(cid, B, acc)] = s_ok
                worse[(cid, B, acc)] = (f1, f2, f3)
                vrows.append([cid, B, acc, Br["N1"], Br["N2"], Br[col], Pr["N1"], Pr["N2"], Pr[col],
                              int(f1), int(f2), int(f3), int(s_ok)])
        for acc in ("full", "core"):
            S[(cid, "c", acc)] = S[(cid, "c1", acc)] or S[(cid, "c2", acc)]
    with open(os.path.join(out, "verdict.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "baseline", "accounting", "N1_B", "N2_B", "N3_B", "N1_P", "N2_P", "N3_P",
                    "worse_N1", "worse_N2", "worse_N3", "S_B"])
        for r in vrows:
            w.writerow(r)
        for cid in grid_cells:
            for acc in ("full", "core"):
                w.writerow([cid, "c(=c1 or c2)", acc] + [""] * 9 + [int(S[(cid, "c", acc)])])

    PLAN_B = ["a", "a_cache", "b", "b_plus", "c", "d"]
    missing_grid = any(agg[(c, m)]["missing"] for c in grid_cells for m in METHODS)
    success = all(not S[(c, B, "core")] for c in grid_cells for B in ["a", "a_cache", "b", "b_plus"])
    weak = {B: [c for c in grid_cells if S[(c, B, "core")]] for B in PLAN_B}
    weak_full = {B: [c for c in grid_cells if S[(c, B, "full")]] for B in PLAN_B}
    stop_B = [B for B in PLAN_B if all(S[(c, B, "full")] and S[(c, B, "core")] for c in grid_cells)]
    P_fail = [c for c in grid_cells if summary[(c, "P")]["N1"] > Delta]
    allB = PLAN_B + ["c1", "c2"]
    notS_count = {acc: {B: sum(1 for c in grid_cells if not S[(c, B, acc)]) for B in allB}
                  for acc in ("full", "core")}
    notS_both = {B: sum(1 for c in grid_cells if (not S[(c, B, "full")]) and (not S[(c, B, "core")]))
                 for B in allB}

    # invariants (7절)
    inv = []
    for c in grid_cells:
        cp = cells[("grid", c)]
        if cp["p_late"] == 0:
            for m in ("P", "P_sig"):
                n1 = summary[(c, m)]["N1"]
                inv.append(("%s N1 < L+d (sync cell)" % m, c, n1, cp["L"] + cp["d"], n1 < cp["L"] + cp["d"]))
            an1 = summary[(c, "a")]["N1"]
            inv.append(("(a) N1 <= d", c, an1, cp["d"], an1 <= cp["d"]))
        for m in METHODS:
            if m not in ("c1", "d"):
                wr = summary[(c, m)]["wrongful_rev_blocks"]
                inv.append(("wrongful revocation blocks = 0", "%s/%s" % (c, m), wr, 0, wr == 0))
    inv.append(("regression seeds 1-30 byte-identical to B02", "grid", "PASS", "PASS", True))
    with open(os.path.join(out, "invariants.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "where", "value", "bound", "pass"])
        for r in inv:
            w.writerow(list(r[:4]) + [int(r[4])])
    inv_fail = [r for r in inv if not r[4]]
    log("invariants: %d checks, %d fail" % (len(inv), len(inv_fail)))
    for r in inv_fail:
        log("INVARIANT FAIL %s" % (r,))

    if inv_fail:
        plan = "무효(불변식 위반)"
    elif missing_grid:
        plan = "판정 보류(격자 결측)"
    elif stop_B:
        plan = "Stop 신호"
    elif success and not any(weak[B] for B in PLAN_B):
        plan = "성공"
    elif success:
        plan = "성공(a·a_cache·b·b_plus) + 약화 신호(c·d 칸 — 아래 목록)"
    else:
        plan = "약화 신호"

    h1 = []
    for c in grid_cells:
        cp = cells[("grid", c)]
        for m in ("P", "P_sig"):
            n1 = summary[(c, m)]["N1"]
            if (cp["p_late"] == 0 and n1 >= cp["L"] + cp["d"]) or n1 > Delta:
                h1.append((c, m, n1))
    h2_wr = sum(summary[(c, "P")]["wrongful_rev_blocks"] for c in grid_cells if cells[("grid", c)]["p_late"] == 0)
    n2_claim = {B: [c for c in grid_cells if (c, B, "P") in comp and comp[(c, B, "P")][6]] for B in BASE}
    h3_narrow = {acc: {B: [c for c in grid_cells
                           if summary[(c, "P")]["N3_" + acc] > summary[(c, B)]["N3_" + acc] / (1 + e3)]
                       for B in BASE} for acc in ("full", "core")}
    n3_claim_ci = {acc: {B: [c for c in grid_cells if (c, B, "P") in comp and
                             comp[(c, B, "P")][10 if acc == "full" else 14]] for B in BASE}
                   for acc in ("full", "core")}
    both_cells = {B: [c for c in grid_cells if c in n3_claim_ci["full"][B] and c in n3_claim_ci["core"][B]]
                  for B in BASE}

    vj = {
        "plan_row_verdict": plan,
        "success_N3core_a_acache_b_bplus_all_cells_notS": success,
        "weakening_cells_S_under_N3core": weak,
        "cells_S_under_N3full": weak_full,
        "stop_baselines_S_all_cells_both_accountings": stop_B,
        "notS_cells_full": notS_count["full"], "notS_cells_core": notS_count["core"],
        "notS_cells_both": notS_both,
        "proposal_N1_over_Delta_cells": P_fail,
        "H1_violations": h1,
        "H2_P_wrongful_blocks_sync_cells": h2_wr,
        "H2_N2_claim_cells_CI_lo_gt_eps2": n2_claim,
        "H3_point_narrowing_cells": h3_narrow,
        "H3_N3_claim_cells_CI": n3_claim_ci,
        "H3_N3_claim_cells_both_accountings_CI": both_cells,
        "regression": "PASS",
        "invariant_failures": len(inv_fail),
        "attempt_failures": n_fail_attempts, "missing_runs": n_missing,
        "bootstrap": BS,
    }
    with open(os.path.join(out, "verdict.json"), "w", encoding="utf-8") as fh:
        json.dump(vj, fh, ensure_ascii=False, indent=1)

    with open(os.path.join(out, "fig_n3_ratio.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "baseline", "ratio_full", "ratio_core", "ratio_min"])
        for c in grid_cells:
            for B in BASE:
                sp, sb = summary[(c, "P")], summary[(c, B)]
                w.writerow([c, B, sb["N3_full"] / sp["N3_full"], sb["N3_core"] / sp["N3_core"],
                            (sb["N3_min"] / sp["N3_min"]) if sb["N3_min"] != "" else ""])

    log("plan-row verdict (8절 P7-E003): %s" % plan)
    log("success (N3-core: a, a_cache, b, b_plus notS in all 16 cells): %s" % success)
    log("weakening (S under N3-core): %s" % weak)
    log("S under N3-full: %s" % weak_full)
    log("stop baselines (S in all cells under both accountings): %s" % stop_B)
    log("notS cells full %s | core %s | both %s" % (notS_count["full"], notS_count["core"], notS_both))
    log("H1 violations %s | P N1>Delta cells %s | H2 P wrongful (sync) %d" % (h1, P_fail, h2_wr))
    log("H2 N2 claim cells (CI lo > eps2) %s" % n2_claim)
    log("H3 N3 claim cells, both accountings (CI) %s" % both_cells)
    log("attempt failures %d, missing runs %d" % (n_fail_attempts, n_missing))
    write_report(cfg, cells, grid_cells, summary, comp, worse, vj, out)


def write_report(cfg, cells, grid_cells, summary, comp, worse, vj, out):
    """verdict.md generated from the computed values (no hand-written numbers)."""
    L = []
    L.append("# P7-E003 판정 보고 (run.py가 생성 — 손으로 적은 수치 없음)\n")
    L.append("설계서 `02_설계.md` v1 8절 P7-E003 행 · 7절 · 2절 H1–H3. 출처 파일: `summary.csv` · `compare.csv` · "
             "`verdict.csv` · `verdict.json`. 시드 1–200 합산. S_B 정의는 B02 사전 등록 6절(대 P).\n")
    L.append("## ① 계획표 기준 판정\n")
    L.append("- 판정: **%s**" % vj["plan_row_verdict"])
    L.append("- 성공 조건(N3-core에서 (a)(a′)(b)(b⁺) 각각 16칸 모두 ¬S): %s"
             % vj["success_N3core_a_acache_b_bplus_all_cells_notS"])
    L.append("- 약화 신호(N3-core 기준 S인 칸): %s" % json.dumps(vj["weakening_cells_S_under_N3core"], ensure_ascii=False))
    L.append("- 참고 N3-full 기준 S인 칸: %s" % json.dumps(vj["cells_S_under_N3full"], ensure_ascii=False))
    L.append("- Stop 신호(두 셈법 모두 16칸 S인 기준선): %s" % vj["stop_baselines_S_all_cells_both_accountings"])
    L.append("- 회귀 점검: %s · 불변식 위반 %d · 시도 실패 %d · 결측 %d\n"
             % (vj["regression"], vj["invariant_failures"], vj["attempt_failures"], vj["missing_runs"]))
    L.append("## ② 기준선별 ¬S 칸 수(제안 P보다 나쁜 칸, 16칸 중)\n")
    L.append("| 기준선 | N3-full | N3-core | 둘 다 |")
    L.append("|---|---|---|---|")
    for B in ["a", "a_cache", "b", "b_plus", "c", "c1", "c2", "d"]:
        L.append("| %s | %d | %d | %d |" % (B, vj["notS_cells_full"][B], vj["notS_cells_core"][B],
                                           vj["notS_cells_both"][B]))
    L.append("\n### 차이 출처(¬S의 근거 지표별 칸 수)\n")
    L.append("| 기준선 | 셈법 | N1 나쁨 | N2 나쁨 | N3 나쁨 | N3만 |")
    L.append("|---|---|---|---|---|---|")
    for B in BASE:
        for acc in ("full", "core"):
            ws = [worse[(c, B, acc)] for c in grid_cells]
            L.append("| %s | %s | %d | %d | %d | %d |" % (B, acc, sum(x[0] for x in ws), sum(x[1] for x in ws),
                                                        sum(x[2] for x in ws),
                                                        sum(1 for x in ws if x[2] and not x[0] and not x[1])))
    L.append("\n## ③ 칸 × 방식 (N1 최댓값 · 사건 p95 · N2 · N3-full · N3-core · N3-min, 1000호출당)\n")
    L.append("| 칸 | d,g,r,p_late | 방식 | N1 | N1 p95 | N2 | N3-full | N3-core | N3-min |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for c in grid_cells:
        cp = cells[("grid", c)]
        for m in METHODS:
            s = summary[(c, m)]
            L.append("| %s | %s,%s,%s,%s | %s | %d | %s | %.6f | %.3f | %.3f | %s |"
                     % (c, cp["d"], cp["g"], cp["r"], cp["p_late"], m, s["N1"], s["N1_event_p95"], s["N2"],
                        s["N3_full"], s["N3_core"],
                        ("%.3f" % s["N3_min"]) if s["N3_min"] != "" else "해당 없음"))
    L.append("\n## ④ N2 차이(B − P) 시드 부트스트랩 95%% CI · 주장 문턱: 하한 > ε2 = %s (✓ = 주장 가능)\n"
             % cfg["verdict"]["eps2"])
    L.append("| 칸 | " + " | ".join(BASE) + " |")
    L.append("|---|" + "---|" * len(BASE))
    for c in grid_cells:
        cellv = []
        for B in BASE:
            r = comp.get((c, B, "P"))
            cellv.append("%.4f [%.4f, %.4f]%s" % (r[3], r[4], r[5], " ✓" if r[6] else "") if r else "—")
        L.append("| %s | %s |" % (c, " | ".join(cellv)))
    L.append("\n주장 가능 칸: %s\n" % json.dumps(vj["H2_N2_claim_cells_CI_lo_gt_eps2"], ensure_ascii=False))
    L.append("## ⑤ N3 상대 차이(B/P − 1) 95%% CI · 주장 문턱: 하한 > ε3 = %s\n" % cfg["verdict"]["eps3"])
    L.append("| 칸 | 기준선 | full 점 [CI] | core 점 [CI] | 두 셈법 모두 주장 |")
    L.append("|---|---|---|---|---|")
    for c in grid_cells:
        for B in BASE:
            r = comp.get((c, B, "P"))
            if not r:
                continue
            L.append("| %s | %s | %.3f [%.3f, %.3f] | %.3f [%.3f, %.3f] | %s |"
                     % (c, B, r[7], r[8], r[9], r[11], r[12], r[13], "예" if (r[10] and r[14]) else "아니오"))
    L.append("\nH3 점 규칙 축소 칸(N3_P > N3_B/(1+ε3)): %s\n"
             % json.dumps(vj["H3_point_narrowing_cells"], ensure_ascii=False))
    L.append("CI 규칙으로 두 셈법 모두 주장 가능한 칸: %s\n"
             % json.dumps(vj["H3_N3_claim_cells_both_accountings_CI"], ensure_ascii=False))
    L.append("## ⑥ P_sig 대비 N3-full (기능 동등 변형 — 참고, 판정 미사용)\n")
    L.append("| 칸 | 기준선 | B/P_sig − 1 [CI] | 하한 > ε3 |")
    L.append("|---|---|---|---|")
    for c in grid_cells:
        for B in BASE:
            r = comp.get((c, B, "P_sig"))
            if r:
                L.append("| %s | %s | %.3f [%.3f, %.3f] | %s |" % (c, B, r[7], r[8], r[9], "예" if r[10] else "아니오"))
    L.append("\n## ⑦ H1 · H2 점검\n")
    L.append("- H1 위반(P·P_sig, 동기 칸 N1 ≥ L + d 또는 N1 > Δ): %s" % vj["H1_violations"])
    L.append("- H2 P 철회 기인 오차단(p_late = 0 칸 합): %d" % vj["H2_P_wrongful_blocks_sync_cells"])
    with open(os.path.join(out, "verdict.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
