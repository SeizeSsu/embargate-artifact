#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E020 (01_B06_사전등록.md v1.2 4절): build the three simulators of this run from byte copies of their sources.

  sims/orig_E013_run.py  (= P7-E013/run.py, sha256 1e617a22...)  -> sims/sim_e020a.py  (A부, cumulative)
  sims/sim_e018.py       (= P7-E018/sims/sim_e018.py, ed655ae0...) -> sims/sim_e020b.py  (B부, chained mirror)
  sims/orig_E005_run.py  (= P7-E005/run.py, sha256 436997a1...)  -> sims/sim_e020c.py  (C부, scale / rate sweep)

Every patch is (description, anchor, replacement); the anchor must occur exactly once in the current text or the
script stops. Every inserted / changed line carries a tag (P7-E020, or the original P7-E011 / P7-E008e tag for the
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
    "A": ("orig_E013_run.py", "1e617a22bbb9956b16a9af91f4df8bd2832ac9b1992e2d0ee0fee81bdcffbf4c", "sim_e020a.py"),
    "B": ("sim_e018.py", "ed655ae050f3acd310adff9ae832c8ff902be003019625a95bae2c8926806660", "sim_e020b.py"),
    "C": ("orig_E005_run.py", "436997a13c8692cd4fbbf1bc6493b70c1385c281fcc55bb67d148665ec66017f", "sim_e020c.py"),
}

HEADER = {
    "A": "# P7-E020 (B06 4-A): copy of P7-E013/run.py (sha256 1e617a22bbb9956b16a9af91f4df8bd2832ac9b1992e2d0ee0fee81bdcffbf4c)\n"
         "# + load variants W0-W3 in gen_workload + (b+) R-TUF port (P7-E011 PATCH, 5 entries) + timestamp expiry\n"
         "# (P7-E008e, 5 places, as listed in P7-E011b README E11b-03). Built by make_sims.py; lines tagged.\n",
    "B": "# P7-E020 (B06 4-B): copy of P7-E018/sims/sim_e018.py (sha256 ed655ae050f3acd310adff9ae832c8ff902be003019625a95bae2c8926806660)\n"
         "# + the same load-variant generator block as sim_e020a (W0-W3). Built by make_sims.py; lines tagged \"P7-E020\".\n",
    "C": "# P7-E020 (B06 4-C): copy of P7-E005/run.py (sha256 436997a13c8692cd4fbbf1bc6493b70c1385c281fcc55bb67d148665ec66017f)\n"
         "# + method P_fix (same lines as P7-E017 run_py_vs_E004b.diff) + per-cell normal-update count n_updates.\n"
         "# Built by make_sims.py; lines tagged \"P7-E020\".\n",
}

# ---------------------------------------------------------------- load-variant generator (A and B, same text)
GEN = [
    ("gen_workload signature: + load variant, epoch length",
     "def gen_workload(seed, W, g):\n",
     "def gen_workload(seed, W, g, wv=\"W0\", L=None):                          # P7-E020 (B06 4-A): + load variant wv, L for W2\n"),
    ("variant name check",
     "    rng = random.Random(seed)\n",
     "    rng = random.Random(seed)\n"
     "    if wv not in (\"W0\", \"W1\", \"W2\", \"W3\"):                               # P7-E020\n"
     "        raise ValueError(\"unknown load variant %r\" % (wv,))              # P7-E020\n"),
    ("W3 simultaneous revocations (draw order kept)",
     "    rev_times = [rng.randint(W[\"rev_lo\"], W[\"rev_hi\"]) for _ in range(W[\"n_revocations\"])]\n",
     "    rev_times = [rng.randint(W[\"rev_lo\"], W[\"rev_hi\"]) for _ in range(W[\"n_revocations\"])]\n"
     "    if wv == \"W3\":                                                       # P7-E020 (B06 4-A W3): all four = the first draw\n"
     "        rev_times = [rev_times[0]] * len(rev_times)                      # P7-E020 (no extra random draw)\n"),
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
     "        if wv == \"W2\":                                                   # P7-E020 (B06 4-A W2): on-off, pseudo-code as registered\n"
     "            on = (rng.random() < 0.5)                                    # P7-E020\n"
     "            end = t + max(1, math.ceil(rng.expovariate(1 / L)))          # P7-E020: end of the first interval\n"
     "            while True:                                                  # P7-E020\n"
     "                if on:                                                   # P7-E020\n"
     "                    gap = max(1, math.ceil(rng.expovariate(2 / g)))      # P7-E020: gap inside an on interval, mean g/2\n"
     "                    if t + gap < end:                                    # P7-E020\n"
     "                        t = t + gap                                      # P7-E020\n"
     "                        if t >= T:                                       # P7-E020\n"
     "                            break                                        # P7-E020\n"
     "                        lst.append((t, rng.randrange(N_TOOLS)))          # P7-E020\n"
     "                        continue                                         # P7-E020\n"
     "                    t = end                                              # P7-E020: a gap crossing the interval end is dropped\n"
     "                else:                                                    # P7-E020\n"
     "                    t = end                                              # P7-E020\n"
     "                if t >= T:                                               # P7-E020\n"
     "                    break                                                # P7-E020\n"
     "                on = not on                                              # P7-E020\n"
     "                end = t + max(1, math.ceil(rng.expovariate(1 / L)))      # P7-E020\n"
     "            calls.append(lst)                                            # P7-E020\n"
     "            continue                                                     # P7-E020\n"
     "        while True:\n"
     "            if wv == \"W1\":                                               # P7-E020 (B06 4-A W1): Pareto alpha 1.5, x_m = g/3\n"
     "                t += max(1, math.ceil((g / 3) * rng.paretovariate(1.5)))  # P7-E020\n"
     "            else:                                                        # P7-E020: W0 / W3 = the original exponential gap\n"
     "                t += max(1, math.ceil(rng.expovariate(1.0 / g)))\n"
     "            if t >= T:\n"
     "                break\n"
     "            lst.append((t, rng.randrange(N_TOOLS)))\n"
     "        calls.append(lst)\n"),
]

# ---------------------------------------------------------------- A only: R-TUF port (P7-E011 PATCH, letter for letter)
RTUF = [
    ("[E011 PATCH 1] module switch",
     "N_HOSTS = 10\n",
     "N_HOSTS = 10\n"
     "RTUF = False    # P7-E011: R-TUF switch for (b+) (README E11-01). False = the source code path, unchanged.\n"
     "RTUF_CLAUSE2 = True    # P7-E011: clause 2 on/off (off only in the E008 diagnostic variant asis_c1, E11-03)\n"),
    ("[E011 PATCH 2] per-run counters (class defaults; instance attributes are created on first use)",
     "class Sim:\n",
     "class Sim:\n"
     "    _rtuf_ts = 0; _rtuf_ts_all = 0; _rtuf_snap = 0; _rtuf_snap_all = 0    # P7-E011 R-TUF counters\n"),
    ("[E011 PATCH 3] R-TUF clause 1 in arr_ts, (b+) branch",
     "            if ts_ver > host.ts_ver:\n"
     "                self.q(\"q_snap\", now)\n",
     "            if ts_ver > host.ts_ver:\n"
     "                if RTUF and tg_ver == host.targets_ver:\n"
     "                    # P7-E011 R-TUF clause 1 (README E11-01/E11-02): the snapshot named by the new timestamp\n"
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
     "            # P7-E011 R-TUF clause 2 (README E11-03): the targets named by the snapshot equal the local copy.\n"
     "            self._rtuf_commit(now, h, od, content, \"snap\")\n"
     "            return\n"
     "        self.q(\"q_targets\", now)\n"),
    ("[E011 PATCH 5] R-TUF counters in the run() output (anchor: E013 has the E012 extras after _x_n1_list)",
     "        out[\"_x_n1_list\"] = list(self.n1)\n",
     "        out[\"_x_n1_list\"] = list(self.n1)\n"
     "        if RTUF and self.m == \"b_plus\":    # P7-E011\n"
     "            out[\"_x_rtuf_reuse_ts\"] = self._rtuf_ts; out[\"_x_rtuf_reuse_ts_all\"] = self._rtuf_ts_all\n"
     "            out[\"_x_rtuf_reuse_snap\"] = self._rtuf_snap; out[\"_x_rtuf_reuse_snap_all\"] = self._rtuf_snap_all\n"),
    # ---- P7-E008e timestamp expiry, 5 places (E11b-03 list), same text as P7-E011b/sims/sim_e004b.py
    ("[E008e 1] module switch TS_EXPIRY",
     "RTUF_CLAUSE2 = True    # P7-E011: clause 2 on/off (off only in the E008 diagnostic variant asis_c1, E11-03)\n",
     "RTUF_CLAUSE2 = True    # P7-E011: clause 2 on/off (off only in the E008 diagnostic variant asis_c1, E11-03)\n"
     "TS_EXPIRY = True    # P7-E008e (E8e-01): (b+) rejects an expired new timestamp on arrival, as python-tuf 7.0.1 does\n"),
    ("[E008e 2] class counter _ts_expired_all",
     "    _rtuf_ts = 0; _rtuf_ts_all = 0; _rtuf_snap = 0; _rtuf_snap_all = 0    # P7-E011 R-TUF counters\n",
     "    _rtuf_ts = 0; _rtuf_ts_all = 0; _rtuf_snap = 0; _rtuf_snap_all = 0    # P7-E011 R-TUF counters\n"
     "    _ts_expired_all = 0    # P7-E008e (E8e-02): expired new timestamps rejected on arrival, all ticks\n"),
    ("[E008e 3] send(): arr_ts event + send tick",
     "            self.push(now + self.delay(h), PRI_ARRIVE, \"arr_ts\", h, od, content)\n",
     "            self.push(now + self.delay(h), PRI_ARRIVE, \"arr_ts\", h, od, content, now)    # P7-E008e: + send tick\n"),
    ("[E008e 4] arr_ts signature",
     "    def arr_ts(self, now, h, od, content):\n",
     "    def arr_ts(self, now, h, od, content, t_send=None):\n"),
    ("[E008e 5] (b+) expiry check before R-TUF clause 1",
     "            if ts_ver > host.ts_ver:\n"
     "                if RTUF and tg_ver == host.targets_ver:\n",
     "            if ts_ver > host.ts_ver:\n"
     "                if TS_EXPIRY and t_send >= ts_sign + self.L + self.d:\n"
     "                    # P7-E008e (E8e-01): python-tuf TrustedMetadataSet.update_timestamp checks the new timestamp's\n"
     "                    # expiry (sign tick + L + d) against the fixed update start time (= send tick), boundary\n"
     "                    # inclusive, after the version checks; expired -> the update cycle ends (baselines.py 240-244).\n"
     "                    self._ts_expired_all += 1\n"
     "                    if od:\n"
     "                        host.chan[\"tuf\"][0] = False\n"
     "                    self.process_holds(h, now, \"tuf\" if od else None)\n"
     "                    return\n"
     "                if RTUF and tg_ver == host.targets_ver:\n"),
]

# ---------------------------------------------------------------- C only: P_fix (E017 lines) + n_updates per cell
CPATCH = [
    ("METHODS + P_fix",
     "METHODS = [\"P\", \"a_cache\", \"b_plus\", \"c1\", \"c2\", \"d\"]\n",
     "METHODS = [\"P\", \"a_cache\", \"b_plus\", \"c1\", \"c2\", \"d\", \"P_fix\"]   # P7-E020: + P_fix (last: E005 order kept)\n"),
    ("n_updates per cell (B06 4-C normal-update axis)",
     "               for _ in range(W[\"n_updates\"])]\n",
     "               for _ in range(cp[\"n_updates\"])]                               # P7-E020 (B06 4-C): per-cell normal updates (was W[\"n_updates\"])\n"),
    ("chan_of + P_fix (E017)",
     "                        \"P_od\": {\"fresh\": \"cert\"}}[method]\n",
     "                        \"P_od\": {\"fresh\": \"cert\"},\n"
     "                        \"P_fix\": {\"fresh\": \"cert\"}}[method]                       # P7-E020 (= P7-E017)\n"),
    ("setup signing set + P_fix (E017)",
     "        if m in (\"P\", \"b\", \"P_sig\", \"b_plus\", \"P_od\"):\n",
     "        if m in (\"P\", \"b\", \"P_sig\", \"b_plus\", \"P_od\", \"P_fix\"):              # P7-E020 (= P7-E017): + P_fix\n"),
    ("setup periodic fetch set + P_fix (E017; E005 schedule kL - theta_h, theta = 0 here)",
     "        if m in (\"P\", \"P_sig\"):\n"
     "            # E005 C-E06: host h fetches",
     "        if m in (\"P\", \"P_sig\", \"P_fix\"):                                     # P7-E020 (= P7-E017): + P_fix (kL, phase 0)\n"
     "            # E005 C-E06: host h fetches"),
    ("ev_sign + P_fix (E017)",
     "        if self.m in (\"P\", \"P_sig\", \"P_od\"):\n"
     "            cur = frozenset(self.R_revoked.keys())\n",
     "        if self.m in (\"P\", \"P_sig\", \"P_od\", \"P_fix\"):                        # P7-E020 (= P7-E017): + P_fix\n"
     "            cur = frozenset(self.R_revoked.keys())\n"),
    ("evaluate: P_fix judges maturity at the evaluation time (E13-01, E017 line; E005 theta term kept)",
     "        if m in (\"P\", \"P_sig\", \"P_od\"):\n"
     "            t = c[\"t\"] + self.theta[h]       # E005 C-E06: host clock reading of the call time\n",
     "        if m in (\"P\", \"P_sig\", \"P_od\", \"P_fix\"):                               # P7-E020 (= P7-E017): + P_fix\n"
     "            t = (now if m == \"P_fix\" else c[\"t\"]) + self.theta[h]   # P7-E020 (E13-01 = P7-E017 line; E005 C-E06 theta kept)\n"),
    ("ev_periodic channel + P_fix (E017)",
     "                \"P_sig\": \"cert\", \"b_plus\": \"tuf\"}[self.m]\n",
     "                \"P_sig\": \"cert\", \"b_plus\": \"tuf\",\n"
     "                \"P_fix\": \"cert\"}[self.m]                                          # P7-E020 (= P7-E017)\n"),
    ("n3min_count + P_fix (E017)",
     "        if m in (\"P\", \"P_sig\"):\n"
     "            n = 0\n",
     "        if m in (\"P\", \"P_sig\", \"P_fix\"):                                     # P7-E020 (= P7-E017): + P_fix\n"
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
