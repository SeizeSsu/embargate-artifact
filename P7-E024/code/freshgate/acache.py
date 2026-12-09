"""P7-E024 (B06 v1.3 8절 허용 변경 5, D-P7M-10 = A): (a') gate ACacheGate = (a) + response cache (max age L, from receipt).

Rule copied from P7-E011b/sims/sim_e004b.py (sha256 53ee4ab9d9b2...) method a_cache; line references "sim NNN" point
to that file:
  host state   sim 180-181  acache: definition -> (receive tick, revoked flag); apend: definition -> query in flight
  call         sim 738-753  cache entry and now - receive tick <= L -> decide now (flag -> REJECT rev, else ALLOW);
                            else hold (timeout at now + Delta); if no query in flight for this definition, mark it
                            and send one status query (queries coalesced per (host, definition))
  response     sim 558-571  verify once, cache (receive tick, flag), clear in-flight mark, decide every held call of
                            this host for this definition by the flag (verification and caching also with no held call)
  timeout      sim 769-773  still held -> REJECT timeout (core.GateBase._defer / _timeout, unchanged)
  no periodic  sim 287-316  a_cache has no signing schedule and no periodic send (start() does nothing)
  counting     sim 278-284  queries / verifications logged as 'query' / 'verify' events; evlog counts t >= warm
Registry path: the existing (a) status path, unchanged -- link.send("/status", {"h": h}) as baselines.StatusGate
(baselines.py 38-39), answered by registry.handle at the send time (link.py 69; registry.py 214-217: flag
h in revoked_h, filled at the judgment, registry.py 125-126). The registry is built with the features of method
"a" ({status}); run.py selects this (registry.py FEATURES has no 'a_cache' key and is not changed).
The definition is identified by its hash h (one hash per version in the catalogue, catalog.py 49-52).
No existing gate or decision code uses this module.
"""
import json

from .core import ALLOW, DEFER, REJECT, GateBase


class ACacheGate(GateBase):

    def __init__(self, host, cell, consts, scheduler, link, log, registry_pk):
        super().__init__(host, cell, consts, scheduler, link, log, registry_pk)
        self.acache = {}             # sim 180: h -> (receive tick, revoked flag)
        self.apend = set()           # sim 181: h with a status query in flight

    def evaluate(self, call):        # not used (submit decides; no request() needs)
        return DEFER, "status"

    def request(self, needs, answered):
        pass

    def submit(self, call):
        now = self.sched.now
        ent = self.acache.get(call.h)
        if ent is not None and now - ent[0] <= self.L:       # sim 739: cache age from receipt
            if ent[1]:
                self._final(call, REJECT, "rev")             # sim 741
            else:
                self._final(call, ALLOW, None)               # sim 743
            return
        self._defer(call, "status")                          # sim 745-747: hold, timeout at now + Delta
        if call.h not in self.apend:                         # sim 748
            self.apend.add(call.h)                           # sim 749
            self.q("q_status")                               # sim 750
            self.link.send("/status", {"h": call.h}, lambda b, h=call.h: self._on_status(b, h))   # sim 751

    def _on_status(self, body, h):
        st = self.verify_signed(json.loads(body), "v_status")   # sim 562
        if st["h"] != h:
            raise RuntimeError("status for another hash")
        self.acache[h] = (self.sched.now, st["revoked"])     # sim 563
        self.apend.discard(h)                                # sim 564
        for key in list(self.held.keys()):                   # sim 565-571, deferral order
            call = self.held[key]
            if call.h == h:
                del self.held[key]
                if st["revoked"]:
                    self._final(call, REJECT, "rev")
                else:
                    self._final(call, ALLOW, None)
