#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E22 part C: build sims/sim_e022c.py from the byte copy sims/sim_e018.py (copied from E18/sims/).
Inserts only the registered loss branches (01_B06 v1.2 6절): E12-09 outage loss for the cert / ecrl
channels and the chained range-request loss rule (W4). Every inserted line is tagged "E22".
Each anchor must occur exactly once, otherwise the build stops (no silent patch).
Usage: python make_sim_e022c.py   (writes sims/sim_e022c.py and sims/sim_e022c_vs_sim_e018.diff is made by git)"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "sims", "sim_e018.py")
DST = os.path.join(HERE, "sims", "sim_e022c.py")

PATCH = [
    # 1. state: outage interval list (set by the E22 driver), counters (observation)
    ('        self.T = cp["T"]; self.warm = cp["warm"]\n',
     '        self.T = cp["T"]; self.warm = cp["warm"]\n'
     '        self.t_o = cp.get("t_o"); self._iv = cp.get("_iv", [])          # E22 (6절): outage interval list\n'
     '        self.cu_lost = 0; self.lost_in_cu = 0                             # E22: range requests lost / ev_lost during catch-up\n'),
    # 2. lost(): same rule as the cumulative E22 run.py (E12-09 + interval list)
    ('    # ---- schedule\n    def setup(self):\n',
     '    def lost(self, now):                                                 # E22 (E12-09, 6절)\n'
     '        return self.t_o is not None and any(a <= now < b for (a, b) in self._iv)   # E22\n'
     '\n'
     '    # ---- schedule\n    def setup(self):\n'),
    # 3. cert channel: query counted in N3, no response, no delay draw; on-demand -> notice after rho
    ('        if chan == "cert":\n            self.q("q_cert", now)\n',
     '        if chan == "cert":\n            self.q("q_cert", now)\n'
     '            if self.lost(now):                                            # E22 (E12-09)\n'
     '                if od:                                                    # E22\n'
     '                    self.push(now + self.rho, PRI_SEND, "lost", h, chan)  # E22\n'
     '                return                                                    # E22\n'),
    # 4. ecrl channel: same
    ('            self.q("q_crl", now)\n            k = self.ecrl_latest\n',
     '            self.q("q_crl", now)\n'
     '            if self.lost(now):                                            # E22 (E12-09)\n'
     '                if od:                                                    # E22\n'
     '                    self.push(now + self.rho, PRI_SEND, "lost", h, chan)  # E22\n'
     '                return                                                    # E22\n'
     '            k = self.ecrl_latest\n'),
    # 5. range request (accept_cert): lost -> drop the catch-up at send + rho (W4)
    ('        if now >= self.warm:\n            self.cu_q += 1\n',
     '        if now >= self.warm:\n            self.cu_q += 1\n'
     '        if self.lost(now):                                                # E22 (6절 W4): range request lost\n'
     '            self.cu_lost += 1                                             # E22\n'
     '            self.push(now + self.rho, PRI_SEND, "lost_range", h)          # E22\n'
     '            return True                                                   # E22: catch-up stays in flight until send + rho\n'),
    # 6. handlers
    ('    def arr_range(self, now, h, k):\n        """Range response',
     '    def ev_lost(self, now, h, chan):                                     # E22: = E12 ev_lost (E12-09)\n'
     '        if chan == "cert" and self.H[h].cu is not None:                   # E22: observation only\n'
     '            self.lost_in_cu += 1                                          # E22\n'
     '        self.H[h].chan[chan][0] = False                                   # E22\n'
     '        self.process_holds(h, now, None)                                  # E22\n'
     '\n'
     '    def ev_lost_range(self, now, h):                                     # E22 (6절 W4)\n'
     '        host = self.H[h]                                                  # E22\n'
     '        host.cu = None                                                    # E22: drop the catch-up target\n'
     '        host.chan["cert"][0] = False                                      # E22: clear in-flight\n'
     '        self.process_holds(h, now, None)                                  # E22: re-evaluate holds (cbuf kept)\n'
     '\n'
     '    def arr_range(self, now, h, k):\n        """Range response'),
    # 7. dispatch table
    ('            "arr_ecrl": self.arr_ecrl,',
     '            "lost": self.ev_lost, "lost_range": self.ev_lost_range,      # E22\n'
     '            "arr_ecrl": self.arr_ecrl,'),
]


def main():
    with open(SRC, "rb") as fh:
        b = fh.read()
    src = b.decode("utf-8")
    print("source sims/sim_e018.py sha256 %s" % hashlib.sha256(b).hexdigest())
    for (old, new) in PATCH:
        n = src.count(old)
        if n != 1:
            print("STOP: anchor occurs %d times: %r" % (n, old[:80]))
            sys.exit(2)
        src = src.replace(old, new)
    hdr = ("# E22 part C: copy of sims/sim_e018.py (sha256 %s) + E12-09 loss branches and the range-request "
           "loss rule (01_B06 v1.2 6절); lines tagged \"E22\".\n" % hashlib.sha256(b).hexdigest())
    out = (hdr + src).encode("utf-8")
    with open(DST, "wb") as fh:
        fh.write(out)
    print("wrote sims/sim_e022c.py sha256 %s" % hashlib.sha256(out).hexdigest())


if __name__ == "__main__":
    main()
