"""K1 decision core: HostSync (design Alg.2) + CallGate (Alg.3) for P, P_od and P_q.

Written from the design text (02_설계.md v1.1 4-2, 4-3) and the documented simulator
interpretations it must share (B02 README I-03, I-06, I-07; E004b README CB-01..CB-06;
E006 README C-01, C-04, C-05). It does not import or copy the simulator (README E8-01).

Injected: clock (scheduler), transport (link.HostLink), event log. The gate never reads the
judgment time tau, the version id or any ground-truth label: it sees only the call
(time, origin, name, definition hash h, presented passport) and the signed certificates.

Gate semantics used here (one host):
  k*(t) = floor((t - d) / L) for t >= d, else 0 (I-06); t = the call's own time, also when a
          deferred call is re-evaluated.
  step 1  k_H < k*(t)                                   -> DEFER, need 'fresh' (fetch latest)
  step 2  origin in RevServers or h in Deny             -> REJECT (reason rev)
  step 3  (origin, name) in Quarantine and h not in Approved -> DEFER, need 'q' (recheck after rho)
  step 4  ALLOW
  fail-closed: a deferred call still deferred at t0 + Delta (end of that tick, class TIMEOUT) -> REJECT (timeout)
HostSync:
  periodic mode (P, P_q): GET /epoch/latest at every kL (not counted as the hold fetch, I-07).
  on-demand mode (P_od): only hold fetches.
  hold fetch: at most one in progress per host (also covers a running catch-up, CB-03).
  on response c: verify signature (1); if a catch-up is running -> buffer c (CB-04);
     if c.k <= k_H -> nothing; if c.prev == H(cert_{k_H}) -> Apply(c.dlog), k_H <- c.k;
     else catch-up: GET /epoch/range?from=k_H+1&to=c.k (1 query); on that response verify every
     missing certificate (1 each, c itself is not verified twice, CB-02), check the hash chain,
     Apply in epoch order, k_H <- c.k, then handle buffered responses in arrival order.
  after a response that did not start a catch-up: re-evaluate every deferred call in deferral order.
  'q' need (P_q, C-04): if no recheck is scheduled, schedule one at now + rho; when the recheck
     fires and the call is still quarantine-deferred, send GET /epoch/latest.
"""
import json

from . import crypto
from . import sched as S
from .registry import GENESIS, cert_hash

ALLOW, DEFER, REJECT = "ALLOW", "DEFER", "REJECT"


class CallCtx:
    __slots__ = ("host", "idx", "t", "origin", "name", "h", "presented", "on_final")

    def __init__(self, host, idx, t, origin, name, h, presented=None, on_final=None):
        self.host = host; self.idx = idx; self.t = t
        self.origin = origin; self.name = name; self.h = h
        self.presented = presented
        self.on_final = on_final


class GateBase:
    """Common deferral / fail-closed / accounting machinery (Alg.3 'fail-closed')."""

    def __init__(self, host, cell, consts, scheduler, link, log, registry_pk):
        self.host = host
        self.L = cell["L"]; self.d = cell["d"]
        self.T = consts["T"]; self.Delta = consts["Delta"]; self.rho = consts["rho"]
        self.sched = scheduler
        self.link = link
        self.log = log
        self.rpk = registry_pk
        self.held = {}           # (host, idx) -> CallCtx, in deferral order

    # accounting
    def q(self, comp):
        self.log.ev("query", host=self.host, comp=comp)

    def v(self, comp):
        self.log.ev("verify", host=self.host, comp=comp)

    def verify_signed(self, signed, comp):
        self.v(comp)
        return crypto.verify_obj(self.rpk, signed)

    # verdicts
    def _final(self, call, verdict, reason):
        self.log.ev("verdict", host=call.host, idx=call.idx, verdict=verdict, reason=reason)
        if call.on_final is not None:
            call.on_final(verdict, reason)

    def _defer(self, call, reason):
        key = (call.host, call.idx)
        self.held[key] = call
        self.log.ev("verdict", host=call.host, idx=call.idx, verdict=DEFER, reason=reason)
        self.sched.at(call.t + self.Delta, S.TIMEOUT, self._timeout, key)

    def _timeout(self, key):
        call = self.held.pop(key, None)
        if call is not None:
            self._final(call, REJECT, "timeout")

    def _recheck_holds(self, answered):
        needs = set()
        for key in list(self.held.keys()):
            call = self.held[key]
            verdict, info = self.evaluate(call)
            if verdict == DEFER:
                needs.add(info)
            else:
                del self.held[key]
                self._final(call, verdict, info)
        if needs:
            self.request(needs, answered)

    def submit(self, call):
        verdict, info = self.evaluate(call)
        if verdict == DEFER:
            self._defer(call, info)
            self.request({info}, None)
        else:
            self._final(call, verdict, info)

    # to override
    def start(self):
        pass

    def evaluate(self, call):
        raise NotImplementedError

    def request(self, needs, answered):
        raise NotImplementedError


class EpochGate(GateBase):
    """P (periodic) / P_od (on-demand); P_q = P with a judge that also logs QUARANTINE/APPROVE."""

    def __init__(self, host, cell, consts, scheduler, link, log, registry_pk, mode):
        super().__init__(host, cell, consts, scheduler, link, log, registry_pk)
        assert mode in ("periodic", "on_demand")
        self.mode = mode
        self.k = -1
        self.last_hash = GENESIS
        self.deny = set()
        self.quarantine = set()
        self.approved = set()
        self.rev_servers = set()
        self.fetching = False        # a hold fetch (or a catch-up) is in progress
        self.catchup = None          # target certificate (signed) while a range request is in flight
        self.buffer = []
        self.recheck_scheduled = False

    def start(self):
        if self.mode == "periodic":
            k = 0
            while k * self.L < self.T:
                self.sched.at(k * self.L, S.SEND, self._send_latest, False)
                k += 1

    # ---- Alg.3
    def evaluate(self, call):
        t = call.t
        kstar = (t - self.d) // self.L if t >= self.d else 0
        if self.k < kstar:
            return DEFER, "fresh"
        if call.origin in self.rev_servers or call.h in self.deny:
            return REJECT, "rev"
        if (call.origin, call.name) in self.quarantine and call.h not in self.approved:
            return DEFER, "q"
        return ALLOW, None

    def request(self, needs, answered):
        if self.fetching:
            return
        if "fresh" in needs:
            self._send_latest(True)
            return
        # only quarantine deferrals remain
        if self.recheck_scheduled:
            return
        if answered == "recheck":
            self._send_latest(True)
        else:
            self.recheck_scheduled = True
            self.sched.at(self.sched.now + self.rho, S.SEND, self._recheck)

    def _recheck(self):
        self.recheck_scheduled = False
        self._recheck_holds("recheck")

    # ---- Alg.2
    def _send_latest(self, hold):
        if hold:
            self.fetching = True
        self.q("q_cert")
        self.link.send("/epoch/latest", None, lambda b, hold=hold: self._on_latest(b, hold))

    def _on_latest(self, body, hold):
        signed = json.loads(body)
        self.verify_signed(signed, "v_cert")
        if self.catchup is not None:
            self.buffer.append(signed)
            return
        if self._accept(signed):
            return
        if hold:
            self.fetching = False
        self._recheck_holds("cert" if hold else None)

    def _accept(self, signed):
        """Returns True iff a catch-up range request was started."""
        c = signed["body"]
        if c["k"] <= self.k:
            return False
        if c["prev"] == self.last_hash:
            self._apply(signed)
            return False
        self.catchup = signed
        self.fetching = True
        self.q("q_cert")
        self.log.ev("catchup", host=self.host, what="query")
        self.link.send("/epoch/range", {"from": str(self.k + 1), "to": str(c["k"])}, self._on_range)
        return True

    def _apply(self, signed):
        c = signed["body"]
        for e in c["dlog"]:
            kind, tgt = e["kind"], e["target"]
            if kind == "REVOKE_DEF":
                self.deny.add(tgt)
            elif kind == "QUARANTINE_TOOL":
                self.quarantine.add((tgt["origin"], tgt["name"]))
            elif kind == "APPROVE_DEF":
                self.approved.add(tgt)
            elif kind == "REVOKE_SERVER":
                self.rev_servers.add(tgt)
            else:
                raise ValueError("unknown log kind %r" % kind)
        self.k = c["k"]
        self.last_hash = cert_hash(signed)

    def _on_range(self, body):
        target = self.catchup
        tk = target["body"]["k"]
        certs = json.loads(body)["certs"]
        ks = [s["body"]["k"] for s in certs]
        if ks != list(range(self.k + 1, tk + 1)) or certs[-1] != target:
            raise RuntimeError("range response does not match the request")
        prev = self.last_hash
        for s in certs[:-1]:
            self.verify_signed(s, "v_cert")
            self.log.ev("catchup", host=self.host, what="cert")
        for s in certs:
            if s["body"]["prev"] != prev:
                raise RuntimeError("hash chain broken in range response")
            prev = cert_hash(s)
        for s in certs:
            self._apply(s)
        self.catchup = None
        self.fetching = False
        buf, self.buffer = self.buffer, []
        for i, s in enumerate(buf):
            if self._accept(s):
                self.buffer = buf[i + 1:]
                return
        self._recheck_holds("cert")
