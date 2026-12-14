#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E07: bounded exhaustive check of the call gate (P, P_od, P_q).

Design: 02_설계.md v1, 8절 E07 row, 4-2 protocol,
4-3 Alg.2 (HostSync) / Alg.3 (CallGate), 5절 assumptions, 2절 H1 / H5.
Time model, d, N1 and fail-closed follow 01_B02_사전등록.md 2절 / 5절.

Explicit-state breadth-first enumeration over logical integer ticks.
Nondeterminism enumerated exhaustively:
  * revocation time tau in [0, E*L - 1]               (one revoked definition h0)
  * per host, per tick t < E*L: no call | call(h0) | call(h2) (h2 only t >= tau+1)
  * per registry fetch: round-trip delay delta in [0, d] (synchronous assumption)
Properties checked on every ALLOW transition:
  N1_sync       : h0 allowed at a >= tau  ->  a - tau <  L + d   (H1, all methods)
  N1_failclosed : h0 allowed at a >= tau  ->  a - tau <= Delta   (H1, all methods)
  H5_h2_window  : P_q only, h2 allowed at a -> a - tau < L + d   (H5)
No random numbers, no wall-clock metric (start/end timestamps in log.txt are
bookkeeping only). Standard library only.
Usage: python run.py --config config.yaml
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import traceback
from datetime import datetime
from itertools import product

H0, H2 = "h0", "h2"           # h0 = revoked definition, h2 = evasion variant (never approved)
PROPS = ["N1_sync", "N1_failclosed", "H5_h2_window"]


def load_config(path):
    """config.yaml is the JSON subset of YAML; '#' lines are comments (same as E02)."""
    with open(path, encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.lstrip().startswith("#")]
    return json.loads("".join(lines))


class Model:
    """One configuration (method, L, d, hosts, E, tau). Host state is an
    immutable tuple (k, infl, held, rc):
      k    : index of the newest epoch certificate the host holds (-1 = none)
      infl : None or (k_returned, arrival_tick)  -- at most one fetch in flight (Alg.2, I-07)
      held : frozenset of (t0, ver)              -- deferred calls with hold start t0
      rc   : None or tick of the scheduled quarantine recheck (P_q, Alg.3 'after rho')
    Registry knowledge is a function of (tau, k): cert_k contains the revocation
    (and, for P_q, the quarantine of the tool) iff tau <= k*L (revocation is
    logged before the epoch signature in the same tick, as in E02 I-03)."""

    def __init__(self, method, L, d, n_hosts, E, tau, Delta, rho, trace=False):
        self.m = method
        self.L, self.d, self.n, self.E, self.tau = L, d, n_hosts, E, tau
        self.T = E * L
        self.Delta, self.rho = Delta, rho
        self.trace = trace
        self.periodic = method in ("P", "P_q")
        self.quarantine = method == "P_q"
        self.cache = {}
        self.diag = {}

    # ---- gate (Alg.3) ---------------------------------------------------
    def kstar(self, t):
        # 4-2 / 4-3: k*(t) = floor((t - d) / L). For t < d this is -1 (no requirement)
        if self.m == "P_od_nomat":
            return -10 ** 9          # self-test mutant: maturity condition removed
        ks = (t - self.d) // self.L
        if self.m == "P_od_lag1":
            ks -= 1                  # self-test mutant: one epoch too lenient
        return ks

    def gate(self, k, t, t0, ver):
        if t - t0 > self.Delta:
            return "REJECT_TIMEOUT"                      # fail-closed
        if k < self.kstar(t):
            return "DEFER_MAT"                           # maturity condition -> Fetch(latest)
        known = self.tau <= k * self.L                   # cert_k carries the log entries
        if ver == H0 and known:
            return "REJECT_DENY"                         # h in Deny
        if self.quarantine and known:
            return "DEFER_Q"                             # (origin, name) in Quarantine, h not Approved
        return "ALLOW"

    def note(self, key):
        self.diag[key] = self.diag.get(key, 0) + 1

    def check_allow(self, t, ver):
        """Return tuple of (prop, window, ver) violations for an ALLOW at tick t."""
        out = []
        if t < self.tau:
            return ()
        w = t - self.tau
        if ver == H0:
            self.note("allow_h0_after_tau")
            if w >= self.L + self.d:
                out.append(("N1_sync", w, ver))
            if w > self.Delta:
                out.append(("N1_failclosed", w, ver))
        elif ver == H2 and self.quarantine:
            self.note("allow_h2")
            if w >= self.L + self.d:
                out.append(("H5_h2_window", w, ver))
        return tuple(out)

    # ---- host transitions ------------------------------------------------
    def settle(self, st, t, viol, tr):
        """Re-run Alg.3 on every held call (after a certificate arrival or a recheck)."""
        k, infl, held, rc = st
        keep = []
        need_fetch = need_rc = False
        for (t0, ver) in sorted(held):
            g = self.gate(k, t, t0, ver)
            self.note(g)
            if g == "ALLOW":
                viol = viol + self.check_allow(t, ver)
                if self.trace:
                    tr = tr + ("held call(%s, t0=%d) ALLOW" % (ver, t0),)
            elif g == "DEFER_MAT":
                keep.append((t0, ver)); need_fetch = True
            elif g == "DEFER_Q":
                keep.append((t0, ver)); need_rc = True
            elif self.trace:
                tr = tr + ("held call(%s, t0=%d) %s" % (ver, t0, g),)
        if need_rc and rc is None:
            rc = t + self.rho
        st2 = (k, infl, frozenset(keep), rc)
        if need_fetch:
            return self.fetch(st2, t, viol, tr)
        return [(st2, viol, tr)]

    def fetch(self, st, t, viol, tr):
        """Alg.2 Fetch(latest): one in-flight query per host; delta in [0, d] enumerated.
        The registry answers with the newest certificate at the send tick (t // L)."""
        k, infl, held, rc = st
        if infl is not None:
            return [(st, viol, tr)]
        kret = t // self.L
        out = []
        for delta in range(self.d + 1):
            tr2 = tr + ("fetch -> cert_%d, delta=%d" % (kret, delta),) if self.trace else tr
            if delta == 0:
                out.extend(self.settle((max(k, kret), None, held, rc), t, viol, tr2))
            else:
                out.append(((k, (kret, t + delta), held, rc), viol, tr2))
        return out

    def host_tick(self, st, t, opt):
        key = (st, t, opt)
        if key in self.cache:
            return self.cache[key]
        k, infl, held, rc = st
        tr = ()
        # 0. fail-closed timeouts (Alg.3 line 1 evaluated at the first tick with t - t0 > Delta)
        live = frozenset(x for x in held if t - x[0] <= self.Delta)
        if self.trace and live != held:
            tr = tr + ("timeout REJECT %s" % sorted(held - live),)
        branches = [((k, infl, live, rc), (), tr)]
        # 1. certificate arrival -> re-evaluate held calls
        if infl is not None and infl[1] == t:
            nb = []
            for (s, v, tr) in branches:
                kk, _i, hh, rr = s
                tr2 = tr + ("arrive cert_%d" % infl[0],) if self.trace else tr
                nb.extend(self.settle((max(kk, infl[0]), None, hh, rr), t, v, tr2))
            branches = nb
        # 2. periodic sync at t = kL (P, P_q); only while the workload runs (t < E*L)
        if self.periodic and t % self.L == 0 and t < self.T:
            nb = []
            for (s, v, tr) in branches:
                tr2 = tr + ("periodic",) if self.trace else tr
                nb.extend(self.fetch(s, t, v, tr2))
            branches = nb
        # 3. quarantine recheck after rho (P_q): Fetch(latest), then re-evaluate
        nb = []
        for (s, v, tr) in branches:
            if s[3] is not None and s[3] == t:
                s0 = (s[0], s[1], s[2], None)
                tr2 = tr + ("recheck",) if self.trace else tr
                for (s1, v1, tr3) in self.fetch(s0, t, v, tr2):
                    nb.extend(self.settle(s1, t, v1, tr3))
            else:
                nb.append((s, v, tr))
        branches = nb
        # 4. new call (Alg.3 with t0 = t)
        if opt is not None:
            nb = []
            for (s, v, tr) in branches:
                kk, ii, hh, rr = s
                g = self.gate(kk, t, t, opt)
                self.note(g)
                tr2 = tr + ("call(%s) %s" % (opt, g),) if self.trace else tr
                if g == "ALLOW":
                    nb.append((s, v + self.check_allow(t, opt), tr2))
                elif g == "DEFER_MAT":
                    nb.extend(self.fetch((kk, ii, hh | {(t, opt)}, rr), t, v, tr2))
                elif g == "DEFER_Q":
                    nb.append(((kk, ii, hh | {(t, opt)}, rr if rr is not None else t + self.rho), v, tr2))
                else:
                    nb.append((s, v, tr2))
            branches = nb
        self.cache[key] = branches
        return branches

    @staticmethod
    def quiet(st):
        return st[1] is None and not st[2] and st[3] is None

    # ---- breadth-first enumeration ----------------------------------------
    # Semantics shared by both modes: layer_t = set of distinct states at tick t.
    # A host that is quiet at t >= T stays in its state (no event can occur).
    # The run ends at t_end = first tick t >= T whose whole layer is quiet; that
    # last layer is counted in 'states' but not expanded ('terminal_states').
    def opts_at(self, t):
        opts = [None]
        if t < self.T:
            opts.append(H0)
            if t >= self.tau + 1:
                opts.append(H2)
        return opts

    def explore(self):
        """Explicit enumeration of the n-host product state space."""
        init = tuple((-1, None, frozenset(), None) for _ in range(self.n))
        layer = {init: None}
        stats = {"states": 0, "transitions": 0, "terminal": 0,
                 "cex": {p: 0 for p in PROPS}, "first": {}}
        t = 0
        while True:
            stats["states"] += len(layer)
            if t >= self.T and all(self.quiet(s) for gs in layer for s in gs):
                stats["terminal"] = len(layer)
                break
            nxt = {}
            for gs in layer:
                per_host = []
                for s in gs:
                    hb = []
                    for o in self.opts_at(t):
                        for (s2, v, tr) in self.host_tick(s, t, o):
                            hb.append((s2, v))
                    per_host.append(hb)
                for combo in product(*per_host):
                    stats["transitions"] += 1
                    for c in combo:
                        for (p, w, ver) in c[1]:
                            stats["cex"][p] += 1
                            if p not in stats["first"]:
                                stats["first"][p] = t
                    nxt[tuple(c[0] for c in combo)] = None
            layer = nxt
            t += 1
        return stats

    def explore_product(self, n):
        """Exact counts for n independent identical hosts from the one-host layers.
        Hosts share no mutable state (registry state is a function of tau and t),
        so layer_t(n hosts) = A_t x ... x A_t (n times), where A_t is the one-host layer.
        states = sum_t |A_t|^n ; transitions = sum_t (sum_s b(s))^n ;
        violation instances of p = sum_t n * V_p(t) * (sum_s b(s))^(n-1)."""
        layer = {(-1, None, frozenset(), None): None}
        stats = {"states": 0, "transitions": 0, "terminal": 0,
                 "cex": {p: 0 for p in PROPS}, "first": {}}
        t = 0
        while True:
            a = len(layer)
            stats["states"] += a ** n
            if t >= self.T and all(self.quiet(s) for s in layer):
                stats["terminal"] = a ** n
                break
            nxt = {}
            B = 0
            V = {p: 0 for p in PROPS}
            for s in layer:
                for o in self.opts_at(t):
                    for (s2, v, tr) in self.host_tick(s, t, o):
                        B += 1
                        for (p, w, ver) in v:
                            V[p] += 1
                        nxt[s2] = None
            stats["transitions"] += B ** n
            for p in PROPS:
                if V[p]:
                    stats["cex"][p] += n * V[p] * B ** (n - 1)
                    if p not in stats["first"]:
                        stats["first"][p] = t
            layer = nxt
            t += 1
        return stats


def _instrumented(method, L, d, n, E, tau, Delta, rho):
    m = Model(method, L, d, n, E, tau, Delta, rho)
    wmax = {"h0": -1, "h2": -1}
    orig = m.check_allow

    def wrapped(t, ver):
        if t >= m.tau:
            key = "h0" if ver == H0 else "h2"
            if wmax[key] < t - m.tau:
                wmax[key] = t - m.tau
        return orig(t, ver)
    m.check_allow = wrapped
    return m, wmax


def explore_config(method, L, d, n, E, tau, Delta, rho, budget):
    """n = 1: explicit one-host enumeration. n >= 2: exact product counts always;
    explicit n-host enumeration as well when the product predicts <= budget states,
    and then every count must be equal (else AssertionError -> run fails)."""
    m, wmax = _instrumented(method, L, d, 1, E, tau, Delta, rho)
    st = m.explore_product(n)
    st["mode"] = "explicit" if n == 1 else "product"
    if n >= 2 and st["states"] <= budget:
        m2, wmax2 = _instrumented(method, L, d, n, E, tau, Delta, rho)
        ex = m2.explore()
        for k in ("states", "transitions", "terminal", "cex", "first"):
            if ex[k] != st[k]:
                raise AssertionError("product/explicit mismatch %s %s: %r vs %r"
                                     % ((method, L, d, n, E, tau), k, st[k], ex[k]))
        if wmax2 != wmax:
            raise AssertionError("window mismatch %s: %r vs %r" % ((method, L, d, n, E, tau), wmax, wmax2))
        st["mode"] = "explicit=product"
    st["wmax"] = wmax
    st["diag"] = m.diag
    return st


def minimal_trace(method, L, d, n, E, tau, Delta, rho, prop):
    """Re-run the configuration with parent pointers and return the earliest-tick
    path that reaches a violation of prop (breadth-first -> fewest ticks)."""
    m = Model(method, L, d, n, E, tau, Delta, rho, trace=True)
    init = tuple((-1, None, frozenset(), None) for _ in range(n))
    layer = {init: None}
    hist = []
    t = 0
    while layer:
        par = {}
        for gs in layer:
            if t >= m.T and all(m.quiet(s) for s in gs):
                continue
            per_host = []
            for s in gs:
                opts = [None]
                if t < m.T:
                    opts.append(H0)
                    if t >= m.tau + 1:
                        opts.append(H2)
                hb = []
                for o in opts:
                    for (s2, v, tr) in m.host_tick(s, t, o):
                        hb.append((s2, v, o, tr))
                per_host.append(hb)
            for combo in product(*per_host):
                viol = ()
                for c in combo:
                    viol += c[1]
                hit = [x for x in viol if x[0] == prop]
                if hit:
                    steps = [(t, tuple((c[2], c[3]) for c in combo))]
                    cur = gs
                    for tt in range(t - 1, -1, -1):
                        prev, ch = hist[tt][cur]
                        steps.append((tt, ch))
                        cur = prev
                    steps.reverse()
                    return hit[0][1], steps
                ns = tuple(c[0] for c in combo)
                if ns not in par:
                    par[ns] = (gs, tuple((c[2], c[3]) for c in combo))
        hist.append(par)
        layer = {k: None for k in par}
        t += 1
    return None, None


def fmt_steps(steps):
    out = []
    for (t, ch) in steps:
        parts = []
        for hi, (o, tr) in enumerate(ch):
            if o is None and not tr:
                continue
            parts.append("H%d[%s]" % (hi, "; ".join(tr)))
        if parts:
            out.append("t=%d %s" % (t, " ".join(parts)))
    return " | ".join(out)


def task_worker(task):
    method, L, d, n, E, tau, Delta, rho, collect, budget = task
    st = explore_config(method, L, d, n, E, tau, Delta, rho, budget)
    rows = []
    for p in PROPS:
        if st["cex"][p] and collect:
            # shortest script needs only the violating host (hosts are independent): 1 host
            w, steps = minimal_trace(method, L, d, 1, E, tau, Delta, rho, p)
            rows.append({
                "method": method, "property": p, "L": L, "d": d,
                "hosts": n, "epochs": E, "tau": tau, "Delta": Delta,
                "rho": rho, "violating_transitions": st["cex"][p],
                "first_violation_tick": st["first"][p],
                "window": w, "bound": (L + d) if p != "N1_failclosed" else Delta,
                "trace": fmt_steps(steps) if steps else "",
            })
    return {"key": (method, L, d, n, E, tau), "states": st["states"],
            "transitions": st["transitions"], "terminal": st["terminal"],
            "cex": st["cex"], "wmax": st["wmax"], "diag": st["diag"], "cex_rows": rows,
            "mode": st["mode"]}


def sha12(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Windows console is cp949
    here = os.path.dirname(os.path.abspath(__file__))
    cfg = load_config(os.path.join(here, args.config) if not os.path.isabs(args.config) else args.config)
    logf = open(os.path.join(here, "log.txt"), "w", encoding="utf-8", newline="\n")

    def log(msg):
        print(msg)
        logf.write(msg + "\n")
        logf.flush()

    log("P7-E007 start (bookkeeping only, not a metric): %s" % datetime.now().isoformat(timespec="seconds"))
    log("python %s | run.py sha256[:12] %s" % (sys.version.split()[0], sha12(os.path.abspath(__file__))))
    log("config: %s" % json.dumps(cfg, ensure_ascii=False))
    rho = cfg["rho"]
    dmax = max(cfg["d"])
    rows = []
    cex_rows = []
    diag_total = {}

    def run_method(method, collect_cex, selftest=False):
        tot_states = 0
        tasks = []
        for L in cfg["L"]:
            Delta = L + dmax
            for d in cfg["d"]:
                for n in cfg["hosts"]:
                    for E in cfg["epochs"]:
                        for tau in range(E * L):
                            tasks.append((method, L, d, n, E, tau, Delta, rho, collect_cex, cfg["explicit_budget_states"]))
        # one task per tau, run sequentially in a single process (attempt 2 failed:
        # multiprocessing child spawn PermissionError WinError 5 DuplicateHandle).
        # Fixed task order -> deterministic aggregation.
        res = [task_worker(tk) for tk in tasks]
        i = 0
        for L in cfg["L"]:
            Delta = L + dmax
            for d in cfg["d"]:
                for n in cfg["hosts"]:
                    for E in cfg["epochs"]:
                        T = E * L
                        agg = {"states": 0, "transitions": 0, "terminal": 0,
                               "cex": {p: 0 for p in PROPS}, "h0max": -1, "h2max": -1,
                               "cfg_cex": 0, "modes": {}}
                        for tau in range(T):
                            st = res[i]; i += 1
                            assert st["key"] == (method, L, d, n, E, tau)
                            agg["states"] += st["states"]
                            agg["transitions"] += st["transitions"]
                            agg["terminal"] += st["terminal"]
                            agg["h0max"] = max(agg["h0max"], st["wmax"]["h0"])
                            agg["h2max"] = max(agg["h2max"], st["wmax"]["h2"])
                            for kk, vv in st["diag"].items():
                                diag_total[(method, kk)] = diag_total.get((method, kk), 0) + vv
                            any_c = False
                            for p in PROPS:
                                agg["cex"][p] += st["cex"][p]
                                if st["cex"][p]:
                                    any_c = True
                            (selftest_cex if selftest else cex_rows).extend(st["cex_rows"])
                            agg["modes"][st["mode"]] = agg["modes"].get(st["mode"], 0) + 1
                            agg["cfg_cex"] += any_c
                        tot_states += agg["states"]
                        row = {
                            "method": method, "L": L, "d": d, "hosts": n, "epochs": E,
                            "Delta": Delta, "rho": rho, "tau_values": T,
                            "states": agg["states"], "transitions": agg["transitions"],
                            "terminal_states": agg["terminal"],
                            "N1_max": agg["h0max"] if agg["h0max"] >= 0 else 0,
                            "L_plus_d": L + d,
                            "h2_window_max": (agg["h2max"] if agg["h2max"] >= 0 else 0) if method == "P_q" else "NA",
                            "cex_N1_sync": agg["cex"]["N1_sync"],
                            "cex_N1_failclosed": agg["cex"]["N1_failclosed"],
                            "cex_H5_h2_window": agg["cex"]["H5_h2_window"] if method == "P_q" else "NA",
                            "configs_with_cex": agg["cfg_cex"],
                            "tau_explicit": agg["modes"].get("explicit", 0) + agg["modes"].get("explicit=product", 0),
                            "tau_product_only": agg["modes"].get("product", 0),
                        }
                        log(("[selftest] " if selftest else "") + json.dumps(row))
                        (selftest_rows if selftest else rows).append(row)
        return tot_states

    selftest_rows = []
    selftest_cex = []
    try:
        for method in cfg["methods"]:
            n_states = run_method(method, True)
            log("method %s done: states=%d" % (method, n_states))
        log("diagnostic gate-branch coverage (counts of gate evaluations, not a metric): %s"
            % json.dumps({"%s|%s" % k: v for k, v in sorted(diag_total.items())}))
        # checker self-test (mutants must yield counterexamples; not a design metric)
        for mut in cfg["selftest_mutants"]:
            run_method(mut, True, selftest=True)
    except Exception:
        log("FAILED:\n" + traceback.format_exc())
        raise
    finally:
        cols = ["method", "L", "d", "hosts", "epochs", "Delta", "rho", "tau_values", "states",
                "transitions", "terminal_states", "N1_max", "L_plus_d", "h2_window_max",
                "cex_N1_sync", "cex_N1_failclosed", "cex_H5_h2_window", "configs_with_cex",
                "tau_explicit", "tau_product_only"]
        with open(os.path.join(here, "results.csv"), "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            for r in rows:
                w.writerow(r)
        with open(os.path.join(here, "selftest.csv"), "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            for r in selftest_rows:
                w.writerow(r)
        ccols = ["method", "property", "L", "d", "hosts", "epochs", "tau", "Delta", "rho",
                 "violating_transitions", "first_violation_tick", "window", "bound", "trace"]
        with open(os.path.join(here, "counterexamples.csv"), "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=ccols)
            w.writeheader()
            for r in cex_rows:
                w.writerow(r)
        with open(os.path.join(here, "selftest_counterexamples.csv"), "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=ccols)
            w.writeheader()
            for r in selftest_cex:
                w.writerow(r)
        # summary: method total + method x L x d
        srows = []
        for method in cfg["methods"]:
            mr = [r for r in rows if r["method"] == method]
            if not mr:
                continue
            groups = [("ALL", "ALL")] + [(L, d) for L in cfg["L"] for d in cfg["d"]]
            for (L, d) in groups:
                g = [r for r in mr if L == "ALL" or (r["L"] == L and r["d"] == d)]
                if not g:
                    continue
                srows.append({
                    "method": method, "L": L, "d": d, "configs": len(g),
                    "states": sum(r["states"] for r in g),
                    "transitions": sum(r["transitions"] for r in g),
                    "N1_max": max(r["N1_max"] for r in g),
                    "N1_max_minus_bound": "NA" if L == "ALL" else max(r["N1_max"] for r in g) - (L + d),
                    "h2_window_max": max(r["h2_window_max"] for r in g) if method == "P_q" else "NA",
                    "cex_N1_sync": sum(r["cex_N1_sync"] for r in g),
                    "cex_N1_failclosed": sum(r["cex_N1_failclosed"] for r in g),
                    "cex_H5_h2_window": sum(r["cex_H5_h2_window"] for r in g) if method == "P_q" else "NA",
                })
        scols = ["method", "L", "d", "configs", "states", "transitions", "N1_max",
                 "N1_max_minus_bound", "h2_window_max", "cex_N1_sync", "cex_N1_failclosed",
                 "cex_H5_h2_window"]
        with open(os.path.join(here, "summary.csv"), "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=scols)
            w.writeheader()
            for r in srows:
                w.writerow(r)
        tot = sum(r["states"] for r in rows)
        log("TOTAL explored states (P, P_od, P_q): %d | counterexamples: %s" % (
            tot, json.dumps({m: sum(r["cex_N1_sync"] + r["cex_N1_failclosed"] +
                                    (r["cex_H5_h2_window"] if m == "P_q" else 0)
                                    for r in rows if r["method"] == m) for m in cfg["methods"]})))
        log("selftest mutants (expected > 0 counterexamples): %s" % json.dumps(
            {m: sum(r["cex_N1_sync"] for r in selftest_rows if r["method"] == m)
             for m in cfg["selftest_mutants"]}))
        log("P7-E007 end (bookkeeping only): %s" % datetime.now().isoformat(timespec="seconds"))
        logf.close()


if __name__ == "__main__":
    main()
