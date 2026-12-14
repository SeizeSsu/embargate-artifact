# -*- coding: utf-8 -*-
"""E36 harness additions (01_B10_사전등록.md v1, 4-2 E36-2, 4-3 E36-3 / E36-4). New file; nothing copied is edited.

  make_pre_registry(rev0)   E36-2: subclass of registry.Registry whose log starts with |Rev_0| pre-loaded REVOKE_DEF
                            entries (seq 1..|Rev_0|, t_judged 0); (e) CRL set starts with the same hashes. Gate, link
                            and decision code are not touched. rev0 = 0 -> the parent class unchanged.
  E036Link(E034Link)        E36-3: partition outage. At the ARRIVE event (E34-01 position) a registry response whose
                            arrival tick is in [t_o, t_e) is dropped on every host. Delay draw, registry call and event
                            scheduling happen in the same order as E034Link.send / HostLink.send; with no outage the
                            response callback runs at the same event as in E034Link (R-36-O1). Observation only:
                            per response (generation at send, path, object number(s), send tick, arrival tick, bytes,
                            delivered flag).
  RecGate36(RecoveringGate) RC300 / RC300w with observation of the last applied signed certificate (state_bytes) and of
                            every checkpoint write (k, deny size) for the 4-4 re-encoding. Behaviour = RecoveringGate.
  EcrlGate36(EcrlGate)      E36-4: (e) gate from e015.py with the E34 observations (k_H trace = CRL number ek,
                            allow_stale, dec_apply) and the byte length of the last applied CRL body. Behaviour = EcrlGate.
"""
import json

from freshgate import canon
from freshgate import sched as S
from freshgate.core import ALLOW
from freshgate.e015 import EcrlGate
import e034h
from prereg36 import make_pre_registry  # noqa: F401  (E36-2, shared with part V-S)

PRE_KIND = "REVOKE_DEF"


class E036Link(e034h.E034Link):
    def __init__(self, host, seed, cell, scheduler, registry, log, st, ctl, outage):
        super().__init__(host, seed, cell, scheduler, registry, log, None, st)
        self.ctl = ctl
        self.outage = outage            # None or (t_o, t_e)
        self.rec = []                   # [gen, path code, obj, t_send, t_arr, bytes, delivered]
        self.dropped = 0

    def send(self, path, params, cb):
        delta = self.draw_delay()                       # same draw as HostLink.send / E034Link.send
        t_arr = self.sched.now + delta
        body = self.registry.handle(path, params)
        t_send = self.sched.now
        if path == e034h.LATEST:
            self.st.add(self.host, "latest_sent")
            obj = len(self.registry.certs) - 1
            code = "C"
        elif path == e034h.RANGE:
            self.st.add(self.host, "range_sent")
            self.st.add(self.host, "range_bytes", len(body))
            obj = "%s-%s" % (params["from"], params["to"])
            code = "R"
        elif path == "/ecrl/latest":
            obj = len(self.registry.ecrls) - 1
            code = "E"
        else:
            obj = ""
            code = "X"
        rec = [self.ctl.gen[self.host], code, obj, t_send, t_arr, len(body), 1]
        self.rec.append(rec)
        drop = self.outage is not None and self.outage[0] <= t_arr < self.outage[1]
        if drop:
            rec[6] = 0
            self.sched.at(t_arr, S.ARRIVE, self._drop_fn(), body)
        else:
            self.sched.at(t_arr, S.ARRIVE, cb, body)
        if path == e034h.RANGE and self.on_range_sent is not None:
            self.on_range_sent(self.host, t_send)
        return delta

    def _drop_fn(self):
        def drop(_b):
            self.dropped += 1
        return drop


class RecGate36(e034h.RecoveringGate):
    def obs36_init(self):
        self.last_signed = None
        self.ckpt_hist = []                              # (k, deny size) per checkpoint write

    def _apply(self, signed):
        super()._apply(signed)
        self.last_signed = signed
        if self.ckpt_path is not None:
            self.ckpt_hist.append((self.k, len(self.deny)))

    def state_obj(self):
        """E34-12 checkpoint form of the current state (None before the first certificate)."""
        if self.last_signed is None:
            return None
        return {"k": self.k, "last_hash": self.last_hash, "cert": self.last_signed,
                "deny": sorted(self.deny), "rev_servers": sorted(self.rev_servers),
                "quarantine": sorted([list(x) for x in self.quarantine]), "approved": sorted(self.approved)}


class EcrlGate36(EcrlGate):
    def obs_init(self, st, gen):
        self._st = st
        self._gen = gen
        self.last_len = None            # canonical bytes of the last applied signed CRL (response body)

    @property
    def k(self):                        # k_H for the stale-tick definition = number of the held CRL
        return self.ek

    def _on_ecrl(self, body, hold):
        pre = self.ek
        super()._on_ecrl(body, hold)
        if self.ek != pre:
            if self.ek < pre:
                self._st.add(self.host, "dec_apply")
            self.last_len = len(body)
            self._st.ktrace[self.host].append((self.sched.now, self.ek))

    def _final(self, call, verdict, reason):
        if verdict == ALLOW and self.ek < e034h.kstar(self.sched.now, self.d, self.L):
            self._st.add(self.host, "allow_stale")
        super()._final(call, verdict, reason)


def make_gate36(method, host, cell, consts, gs, view, log, pk, st, gen, omega, ckpt_path):
    if method == "e":
        g = EcrlGate36(host, cell, consts, gs, view, log, pk, "e")
        g.obs_init(st, gen)
        return g
    g = RecGate36(host, cell, consts, gs, view, log, pk, "periodic")
    g.obs_init(st, gen)
    g.rc_init(omega, ckpt_path if method == "chainw" else None)
    g.obs36_init()
    return g


def state_bytes(g):
    """state_bytes (4-5): chain = E34-12 checkpoint JSON (sort_keys, compact); (e) = held signed CRL body bytes."""
    if isinstance(g, EcrlGate36):
        return g.last_len if g.last_len is not None else 0
    st = g.state_obj()
    if st is None:
        return 0
    return len(json.dumps(st, sort_keys=True, separators=(",", ":")).encode("utf-8"))


_unused = canon
