"""P7-E015 gates added to the implementation (design 02_설계.md 8절 P7-E015 row, decision P7-35; README E15-01..).

Three methods, each written as the implementation counterpart of a branch of the E014 simulator
(P7-E015/sims/sim_e014.py = byte copy of P7-E014/run.py, sha256 4c687601...). Line references "sim NNN" point
to that file. The predicate lines are mapped one by one in README "판정 술어 대응표".

  P_fix  (E013 E13-01): method P (core.EpochGate, periodic, Alg.2 HostSync incl. catch-up -- unchanged) except
         that the maturity epoch is taken at the evaluation time: k*(now) = (now - d) // L.
  e      (E012 E12-01): definition-hash CRL_k signed by R at kL (cumulative revoked hashes, issued kL,
         expires kL + L + d), host fetches the latest CRL at kL; a CRL replaces the held one only if its number
         is larger; gate: no CRL or now >= expires -> DEFER and fetch; h in CRL -> REJECT rev; else ALLOW.
  e_rx0  (E014 E14-01, E14-06): as e, but the freshness test is age = now - basis > L, basis = receive time of
         the held CRL, set only when a larger number arrives (same-number re-receipt leaves it unchanged); after
         ANY CRL response (periodic or hold fetch) a still-stale hold schedules one re-query at now + rho.
No existing method (P, P_od, P_q, (a), (b+), (c2), (d)) uses this module.
"""
import json

from . import sched as S
from .baselines import _ChannelGate
from .core import ALLOW, DEFER, REJECT, EpochGate

E015_METHODS = ("P_fix", "e", "e_rx0")


class EpochFixGate(EpochGate):
    """P_fix = P with k* measured at the evaluation time (sim 612-630; E13-01)."""

    def evaluate(self, call):
        t = self.sched.now                                   # sim 615: t = now if m == "P_fix" else c["t"]
        kstar = (t - self.d) // self.L if t >= self.d else 0  # sim 616
        if self.k < kstar:                                   # sim 617
            return DEFER, "fresh"                            # sim 618
        if call.origin in self.rev_servers or call.h in self.deny:   # sim 628 (deny = REVOKE_DEF hashes)
            return REJECT, "rev"                             # sim 629
        if (call.origin, call.name) in self.quarantine and call.h not in self.approved:
            return DEFER, "q"                                # never true: registry feature 'quarantine' is off for P_fix
        return ALLOW, None                                   # sim 630


class EcrlGate(_ChannelGate):
    """(e) / e_rx0: definition-hash CRL gate (sim 402-425 send, 452-487 arr_ecrl, 631-651 evaluate, 684-711 trigger)."""

    CHANNELS = ("ecrl",)

    def __init__(self, host, cell, consts, scheduler, link, log, registry_pk, kind):
        super().__init__(host, cell, consts, scheduler, link, log, registry_pk)
        assert kind in ("e", "e_rx0")
        self.kind = kind
        self._init_channels()
        self.ek = -1                 # sim Host.ek
        self.deny = frozenset()      # sim Host.eclist (hashes instead of version ids)
        self.expires = None          # (e): signed expires = kL + L + d of the held CRL
        self.base = None             # e_rx0: sim Host.ebase (receive time)

    def start(self):
        # sim 325-330: periodic fetch at every kL (phase 0), class SEND
        k = 0
        while k * self.L < self.T:
            self.sched.at(k * self.L, S.SEND, self._send_ecrl, False)
            k += 1

    def evaluate(self, call):
        now = self.sched.now
        if self.ek < 0:                                      # sim 633 / 645
            return DEFER, "fresh"                            # sim 634 / 646
        if self.kind == "e_rx0":
            if now - self.base > self.L:                     # sim 647
                return DEFER, "fresh"                        # sim 648
        elif now >= self.expires:                            # sim 638: now >= ek*L + L + d
            return DEFER, "fresh"                            # sim 639
        if call.h in self.deny:                              # sim 640 / 649
            return REJECT, "rev"                             # sim 641 / 650
        return ALLOW, None                                   # sim 642 / 651

    def request(self, needs, answered):
        # sim trigger 684-711, channel 'ecrl', need 'fresh' only
        if self.busy["ecrl"]:                                # sim 694
            return
        if self.kind == "e_rx0" and answered == "ecrl":      # sim 697 (NEW_E and chan == answered)
            if not self.requery["ecrl"]:                     # sim 699
                self.requery["ecrl"] = True                  # sim 700
                self.sched.at(self.sched.now + self.rho, S.SEND, self._requery_fire, "ecrl")   # sim 701
            return                                           # sim 702
        self._send_ecrl(True)                                # sim 703

    def _send_ecrl(self, hold):
        # sim send() 404-425: od -> in flight; one query q_crl; response = latest CRL at the send time
        if hold:
            self.busy["ecrl"] = True
        self.q("q_crl")
        self.link.send("/ecrl/latest", None, lambda b, hold=hold: self._on_ecrl(b, hold))

    def _on_ecrl(self, body, hold):
        c = self.verify_signed(json.loads(body), "v_crl")    # sim 458
        if c["k"] > self.ek:                                 # sim 461 / 483
            self.ek = c["k"]
            self.deny = frozenset(c["revoked"])
            self.expires = c["expires"]
            if self.kind == "e_rx0":
                self.base = self.sched.now                   # sim 463-464 (R1 receive time, no same-number refresh)
        if hold:
            self.busy["ecrl"] = False                        # sim 474-475 / 485-486
        if self.kind == "e_rx0":
            self._recheck_holds("ecrl")                      # sim 476 (always 'ecrl' for the E014 readings)
        else:
            self._recheck_holds("ecrl" if hold else None)    # sim 487


def make_gate_e015(method, host, cell, consts, sched, link, log, registry_pk):
    if method == "P_fix":
        return EpochFixGate(host, cell, consts, sched, link, log, registry_pk, "periodic")
    if method in ("e", "e_rx0"):
        return EcrlGate(host, cell, consts, sched, link, log, registry_pk, method)
    raise ValueError(method)
