#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E20 (01_B06_사전등록.md v1.2 4절): build the three simulators of this run from byte copies of their sources.

  sims/orig_E013_run.py  (= E13/run.py, sha256 1e617a22...)  -> sims/sim_e020a.py  (A부, cumulative)
  sims/sim_e018.py       (= E18/sims/sim_e018.py, ed655ae0...) -> sims/sim_e020b.py  (B부, chained mirror)
  sims/orig_E005_run.py  (= E05/run.py, sha256 436997a1...)  -> sims/sim_e020c.py  (C부, scale / rate sweep)

Every patch is (description, anchor, replacement); the anchor must occur exactly once in the current text or the
script stops. Every inserted / changed line carries a tag (E20, or the original E11 / E08e tag for the
R-TUF and timestamp-expiry text that is ported letter for letter, B06 4-A (3)). Output files that already exist must
be byte-identical to the rebuilt text (otherwise stop). The load-variant generator block (W0-W3) is the same text in
A and B; the script checks that the whole gen_workload function text is identical in sim_e020a and sim_e020b.
Usage: python -B make_sims.py
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.join(HERE, "sims")

SRC = {
    "A": ("orig_E013_run.py", "822cb367c98040645204f5b931b630f6ed80188e34c8dce7d957879331cc0b3f", "sim_e020a.py"),
    "B": ("sim_e018.py", "87755abba4fc7f27c26c12aedaaec12fd111f16f8926554db2eaa594c62cd195", "sim_e020b.py"),
    "C": ("orig_E005_run.py", "d6ee1cf5a14e0405a2381cb2dfff0666295cb55508555118696614d61890f27b", "sim_e020c.py"),
}

HEADER = {
    "A": "# E20 (B06 4-A): copy of E13/run.py (sha256 822cb367c98040645204f5b931b630f6ed80188e34c8dce7d957879331cc0b3f)\n"
         "# + load variants W0-W3 in gen_workload + (b+) R-TUF port (E11 PATCH, 5 entries) + timestamp expiry\n"
         "# (E08e, 5 places, as listed in E11b README E11b-03). Built by make_sims.py; lines tagged.\n",
    "B": "# E20 (B06 4-B): copy of E18/sims/sim_e018.py (sha256 87755abba4fc7f27c26c12aedaaec12fd111f16f8926554db2eaa594c62cd195)\n"
         "# + the same load-variant generator block as sim_e020a (W0-W3). Built by make_sims.py; lines tagged \"E20\".\n",
    "C": "# E20 (B06 4-C): copy of E05/run.py (sha256 d6ee1cf5a14e0405a2381cb2dfff0666295cb55508555118696614d61890f27b)\n"
         "# + method P_fix (same lines as E17 run_py_vs_E004b.diff) + per-cell normal-update count n_updates.\n"
         "# Built by make_sims.py; lines tagged \"E20\".\n",
}

# ---------------------------------------------------------------- load-variant generator (A and B, same text)
GEN = [
    ("gen_workload signature: + load variant, epoch length",
     "def gen_workload(seed, W, g):\n",
     "def gen_workload(seed, W, g, wv=\"W0\", L=None):                          # E20 (B06 4-A): + load variant wv, L for W2\n"),
    ("variant name check",
     "    rng = random.Random(seed)\n",
     "    rng = random.Random(seed)\n"
     "    if wv not in (\"W0\", \"W1\", \"W2\", \"W3\"):                               # E20\n"
     "        raise ValueError(\"unknown load variant %r\" % (wv,))              # E20\n"),
    ("W3 simultaneous revocations (draw order kept)",
     "    rev_times = [rng.randint(W[\"rev_lo\"], W[\"rev_hi\"]) for _ in range(W[\"n_revocations\"])]\n",
     "    rev_times = [rng.randint(W[\"rev_lo\"], W[\"rev_hi\"]) for _ in range(W[\"n_revocations\"])]\n"
     "    if wv == \"W3\":                                                       # E20 (B06 4-A W3): all four = the first draw\n"
     "        rev_times = [rev_times[0]] * len(rev_times)                      # E20 (no extra random draw)\n"),
    ("call loop: W1 Pareto, W2 on-off (W0 / W3 unchanged)",
     "    calls = []\n"
     "    for _h in range(N_HOSTS):\n"
     "        t = 0\n"
     "        lst = []\n"
     "        while True:\n"
     "            t += max(1, math.ceil(rng.expovariate(1.0 / g)))\n"
     "            if t >= T:\n"
     "                break\n"
     "            lst.append((t, rng.randrange(N_TOOLS)))\n"
     "        calls.append(lst)\n",
     "    calls = []\n"
     "    for _h in range(N_HOSTS):\n"
     "        t = 0\n"
     "        lst = []\n"
     "        if wv == \"W2\":                                                   # E20 (B06 4-A W2): on-off, pseudo-code as registered\n"
     "            on = (rng.random() < 0.5)                                    # E20\n"
     "            end = t + max(1, math.ceil(rng.expovariate(1 / L)))          # E20: end of the first interval\n"
     "            while True:                                                  # E20\n"
     "                if on:                                                   # E20\n"
     "                    gap = max(1, math.ceil(rng.expovariate(2 / g)))      # E20: gap inside an on interval, mean g/2\n"
     "                    if t + gap < end:                                    # E20\n"
     "                        t = t + gap                                      # E20\n"
     "                        if t >= T:                                       # E20\n"
     "                            break                                        # E20\n"
     "                        lst.append((t, rng.randrange(N_TOOLS)))          # E20\n"
     "                        continue                                         # E20\n"
     "                    t = end                                              # E20: a gap crossing the interval end is dropped\n"
     "                else:                                                    # E20\n"
     "                    t = end                                              # E20\n"
     "                if t >= T:                                               # E20\n"
     "                    break                                                # E20\n"
     "                on = not on                                              # E20\n"
     "                end = t + max(1, math.ceil(rng.expovariate(1 / L)))      # E20\n"
     "            calls.append(lst)                                            # E20\n"
     "            continue                                                     # E20\n"
     "        while True:\n"
     "            if wv == \"W1\":                                               # E20 (B06 4-A W1): Pareto alpha 1.5, x_m = g/3\n"
     "                t += max(1, math.ceil((g / 3) * rng.paretovariate(1.5)))  # E20\n"
     "            else:                                                        # E20: W0 / W3 = the original exponential gap\n"
     "                t += max(1, math.ceil(rng.expovariate(1.0 / g)))\n"
     "            if t >= T:\n"
     "                break\n"
     "            lst.append((t, rng.randrange(N_TOOLS)))\n"
     "        calls.append(lst)\n"),
]

# ---------------------------------------------------------------- A only: R-TUF port (E11 PATCH, letter for letter)
RTUF = [
    ("[E011 PATCH 1] module switch",
     "N_HOSTS = 10\n",
     "N_HOSTS = 10\n"
     "RTUF = False    # E11: R-TUF switch for (b+) (README E11-01). False = the source code path, unchanged.\n"
     "RTUF_CLAUSE2 = True    # E11: clause 2 on/off (off only in the E08 diagnostic variant asis_c1, E11-03)\n"),
    ("[E011 PATCH 2] per-run counters (class defaults; instance attributes are created on first use)",
     "class Sim:\n",
     "class Sim:\n"
     "    _rtuf_ts = 0; _rtuf_ts_all = 0; _rtuf_snap = 0; _rtuf_snap_all = 0    # E11 R-TUF counters\n"),
    ("[E011 PATCH 3] R-TUF clause 1 in arr_ts, (b+) branch",
     "            if ts_ver > host.ts_ver:\n"
     "                self.q(\"q_snap\", now)\n",
     "            if ts_ver > host.ts_ver:\n"
     "                if RTUF and tg_ver == host.targets_ver:\n"
     "                    # E11 R-TUF clause 1 (README E11-01/E11-02): the snapshot named by the new timestamp\n"
     "                    # equals the local (committed) copy -> neither snapshot nor targets is downloaded.\n"
     "                    self._rtuf_commit(now, h, od, content, \"ts\")\n"
     "                    return\n"
     "                self.q(\"q_snap\", now)\n"),
    ("[E011 PATCH 4] R-TUF clause 2 in arr_snap + commit helper",
     "    def arr_snap(self, now, h, od, content):\n"
     "        self.ver(\"v_snap\", now)\n"
     "        self.q(\"q_targets\", now)\n",
     "    def _rtuf_commit(self, now, h, od, content, stage):\n"
     "        \"\"\"P7-E011 R-TUF: finish the update cycle with the local (committed) metadata instead of downloading\n"
     "        it; commit rule = the (b+) branch of arr_targets (README E11-05). No query / verification is\n"
     "        counted for metadata that is not received (E11-04).\"\"\"\n"
     "        host = self.H[h]\n"
     "        _tv, _ts, tg_ver, tg = content\n"
     "        k = \"_rtuf_\" + stage\n"
     "        setattr(self, k + \"_all\", getattr(self, k + \"_all\") + 1)\n"
     "        if now >= self.warm:\n"
     "            setattr(self, k, getattr(self, k) + 1)\n"
     "        if _tv > host.ts_ver:\n"
     "            host.ts_ver = _tv; host.ts_sign = _ts\n"
     "            host.targets_ver = tg_ver; host.targets = tg\n"
     "        if od:\n"
     "            host.chan[\"tuf\"][0] = False\n"
     "        self.process_holds(h, now, \"tuf\" if od else None)\n"
     "\n"
     "    def arr_snap(self, now, h, od, content):\n"
     "        self.ver(\"v_snap\", now)\n"
     "        if RTUF and RTUF_CLAUSE2 and self.m == \"b_plus\" and content[2] == self.H[h].targets_ver:\n"
     "            # E11 R-TUF clause 2 (README E11-03): the targets named by the snapshot equal the local copy.\n"
     "            self._rtuf_commit(now, h, od, content, \"snap\")\n"
     "            return\n"
     "        self.q(\"q_targets\", now)\n"),
    ("[E011 PATCH 5] R-TUF counters in the run() output (anchor: E013 has the E012 extras after _x_n1_list)",
     "        out[\"_x_n1_list\"] = list(self.n1)\n",
     "        out[\"_x_n1_list\"] = list(self.n1)\n"
     "        if RTUF and self.m == \"b_plus\":    # E11\n"
     "            out[\"_x_rtuf_reuse_ts\"] = self._rtuf_ts; out[\"_x_rtuf_reuse_ts_all\"] = self._rtuf_ts_all\n"
     "            out[\"_x_rtuf_reuse_snap\"] = self._rtuf_snap; out[\"_x_rtuf_reuse_snap_all\"] = self._rtuf_snap_all\n"),
    # ---- E08e timestamp expiry, 5 places (E11b-03 list), same text as E11b/sims/sim_e004b.py
    ("[E008e 1] module switch TS_EXPIRY",
     "RTUF_CLAUSE2 = True    # E11: clause 2 on/off (off only in the E08 diagnostic variant asis_c1, E11-03)\n",
     "RTUF_CLAUSE2 = True    # E11: clause 2 on/off (off only in the E08 diagnostic variant asis_c1, E11-03)\n"
     "TS_EXPIRY = True    # E08e (E8e-01): (b+) rejects an expired new timestamp on arrival, as python-tuf 7.0.1 does\n"),
    ("[E008e 2] class counter _ts_expired_all",
     "    _rtuf_ts = 0; _rtuf_ts_all = 0; _rtuf_snap = 0; _rtuf_snap_all = 0    # E11 R-TUF counters\n",
     "    _rtuf_ts = 0; _rtuf_ts_all = 0; _rtuf_snap = 0; _rtuf_snap_all = 0    # E11 R-TUF counters\n"
     "    _ts_expired_all = 0    # E08e (E8e-02): expired new timestamps rejected on arrival, all ticks\n"),
    ("[E008e 3] send(): arr_ts event + send tick",
     "            self.push(now + self.delay(h), PRI_ARRIVE, \"arr_ts\", h, od, content)\n",
     "            self.push(now + self.delay(h), PRI_ARRIVE, \"arr_ts\", h, od, content, now)    # E08e: + send tick\n"),
    ("[E008e 4] arr_ts signature",
     "    def arr_ts(self, now, h, od, content):\n",
     "    def arr_ts(self, now, h, od, content, t_send=None):\n"),
    ("[E008e 5] (b+) expiry check before R-TUF clause 1",
     "            if ts_ver > host.ts_ver:\n"
     "                if RTUF and tg_ver == host.targets_ver:\n",
     "            if ts_ver > host.ts_ver:\n"
     "                if TS_EXPIRY and t_send >= ts_sign + self.L + self.d:\n"
     "                    # E08e (E8e-01): python-tuf TrustedMetadataSet.update_timestamp checks the new timestamp's\n"
     "                    # expiry (sign tick + L + d) against the fixed update start time (= send tick), boundary\n"
     "                    # inclusive, after the version checks; expired -> the update cycle ends (baselines.py 240-244).\n"
     "                    self._ts_expired_all += 1\n"
     "                    if od:\n"
     "                        host.chan[\"tuf\"][0] = False\n"
     "                    self.process_holds(h, now, \"tuf\" if od else None)\n"
     "                    return\n"
     "                if RTUF and tg_ver == host.targets_ver:\n"),
]

# ---------------------------------------------------------------- C only: P_fix (E17 lines) + n_updates per cell
CPATCH = [
    ("METHODS + P_fix",
     "METHODS = [\"P\", \"a_cache\", \"b_plus\", \"c1\", \"c2\", \"d\"]\n",
     "METHODS = [\"P\", \"a_cache\", \"b_plus\", \"c1\", \"c2\", \"d\", \"P_fix\"]   # E20: + P_fix (last: E05 order kept)\n"),
    ("n_updates per cell (B06 4-C normal-update axis)",
     "               for _ in range(W[\"n_updates\"])]\n",
     "               for _ in range(cp[\"n_updates\"])]                               # E20 (B06 4-C): per-cell normal updates (was W[\"n_updates\"])\n"),
    ("chan_of + P_fix (E017)",
     "                        \"P_od\": {\"fresh\": \"cert\"}}[method]\n",
     "                        \"P_od\": {\"fresh\": \"cert\"},\n"
     "                        \"P_fix\": {\"fresh\": \"cert\"}}[method]                       # E20 (= E17)\n"),
    ("setup signing set + P_fix (E017)",
     "        if m in (\"P\", \"b\", \"P_sig\", \"b_plus\", \"P_od\"):\n",
     "        if m in (\"P\", \"b\", \"P_sig\", \"b_plus\", \"P_od\", \"P_fix\"):              # E20 (= E17): + P_fix\n"),
    ("setup periodic fetch set + P_fix (E017; E005 schedule kL - theta_h, theta = 0 here)",
     "        if m in (\"P\", \"P_sig\"):\n"
     "            # E05 C-E06: host h fetches",
     "        if m in (\"P\", \"P_sig\", \"P_fix\"):                                     # E20 (= E17): + P_fix (kL, phase 0)\n"
     "            # E05 C-E06: host h fetches"),
    ("ev_sign + P_fix (E017)",
     "        if self.m in (\"P\", \"P_sig\", \"P_od\"):\n"
     "            cur = frozenset(self.R_revoked.keys())\n",
     "        if self.m in (\"P\", \"P_sig\", \"P_od\", \"P_fix\"):                        # E20 (= E17): + P_fix\n"
     "            cur = frozenset(self.R_revoked.keys())\n"),
    ("evaluate: P_fix judges maturity at the evaluation time (E13-01, E017 line; E005 theta term kept)",
     "        if m in (\"P\", \"P_sig\", \"P_od\"):\n"
     "            t = c[\"t\"] + self.theta[h]       # E05 C-E06: host clock reading of the call time\n",
     "        if m in (\"P\", \"P_sig\", \"P_od\", \"P_fix\"):                               # E20 (= E17): + P_fix\n"
     "            t = (now if m == \"P_fix\" else c[\"t\"]) + self.theta[h]   # E20 (E13-01 = E17 line; E05 C-E06 theta kept)\n"),
    ("ev_periodic channel + P_fix (E017)",
     "                \"P_sig\": \"cert\", \"b_plus\": \"tuf\"}[self.m]\n",
     "                \"P_sig\": \"cert\", \"b_plus\": \"tuf\",\n"
     "                \"P_fix\": \"cert\"}[self.m]                                          # E20 (= E17)\n"),
    ("n3min_count + P_fix (E017)",
     "        if m in (\"P\", \"P_sig\"):\n"
     "            n = 0\n",
     "        if m in (\"P\", \"P_sig\", \"P_fix\"):                                     # E20 (= E17): + P_fix\n"
     "            n = 0\n"),
]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def apply(text, patches, log):
    for desc, old, new in patches:
        n = text.count(old)
        if n != 1:
            log("STOP: anchor for '%s' occurs %d times (must be 1)" % (desc, n))
            sys.exit(2)
        text = text.replace(old, new)
        log("  applied: %s" % desc)
    return text


def gen_text(src_text):
    a = src_text.index("def gen_workload(")
    b = src_text.index("\ndef add_evasion(")
    return src_text[a:b]


def main():
    lines = []

    def log(m):
        print(m)
        lines.append(m)
    built = {}
    for part in ("A", "B", "C"):
        src, want, dst = SRC[part]
        with open(os.path.join(S, src), "rb") as fh:
            b = fh.read()
        got = sha(b)
        log("%s source sims/%s sha256 %s (expected %s)" % (part, src, got, want))
        if got != want:
            log("STOP: source sha256 differs")
            sys.exit(3)
        text = b.decode("utf-8")
        if part in ("A", "B"):
            text = apply(text, GEN, log)
        if part == "A":
            text = apply(text, RTUF, log)
        if part == "C":
            text = apply(text, CPATCH, log)
        text = HEADER[part] + text
        out = text.encode("utf-8")
        p = os.path.join(S, dst)
        if os.path.exists(p):
            with open(p, "rb") as fh:
                old = fh.read()
            if old != out:
                log("STOP: sims/%s exists and differs from the rebuilt text" % dst)
                sys.exit(4)
            log("%s sims/%s exists, byte-identical to the rebuilt text" % (part, dst))
        else:
            with open(p, "wb") as fh:
                fh.write(out)
            log("%s wrote sims/%s" % (part, dst))
        built[part] = text
        log("%s sims/%s sha256 %s" % (part, dst, sha(out)))
    ga, gb = gen_text(built["A"]), gen_text(built["B"])
    same = ga == gb
    log("gen_workload function text identical in sim_e020a and sim_e020b: %s (sha256 %s / %s)"
        % (same, sha(ga.encode("utf-8")), sha(gb.encode("utf-8"))))
    if not same:
        log("STOP: generator text differs between A and B")
        sys.exit(5)
    with open(os.path.join(HERE, "make_sims_log.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
