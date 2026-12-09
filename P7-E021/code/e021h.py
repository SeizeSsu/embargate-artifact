"""P7-E021 harness additions (01_B06_사전등록.md v1.2 5절 'allowed changes' 1-4). Every line here is P7-E021.

The copied freshgate package (code/freshgate = byte copy of P7-E015/code/freshgate) is NOT edited. The allowed
changes are written as thin subclasses / wrappers that the E021 driver puts around the unchanged classes:

  change 1  E021Link(HostLink)   replay injection on host 0 (R1, R2, R4: certificate / CRL query responses;
                                  R3: range response) and the R5 delivery hold. The delay draw, the registry
                                  call and the scheduling call happen in the same order as HostLink.send.
  change 2  GenSched / GenLinkView  generation wrapper: every event a gate schedules (and every response
                                  callback it registers through the link) runs only while the gate's generation
                                  is current; restart() follows the fixed procedure of 5절 change 2.
  change 3  R3 only: the wrapper catches RuntimeError from a gate callback -> (tick, type, message) recorded,
                                  host gate 'exception-stopped', later calls rejected with reason gate_exception.
  change 4  Obs gate subclasses   record every certificate / CRL / range response that reaches a gate
                                  (tick, host, generation, number k, k_H before arrival, processing). No
                                  behaviour change: each override calls the parent method unchanged.
"""
import json

from freshgate import crypto
from freshgate import sched as S
from freshgate.core import REJECT
from freshgate.e015 import EcrlGate, EpochFixGate
from freshgate.link import HostLink

LATEST = ("/epoch/latest", "/ecrl/latest")
RANGE = "/epoch/range"


class Ctl:
    """Per-run control state shared by the wrappers (one object per run)."""

    def __init__(self, n_hosts, r3_mode):
        self.gen = [0] * n_hosts
        self.halted = [False] * n_hosts
        self.gates = None                 # list, set by the driver (routing table gates[h])
        self.r3_mode = r3_mode
        self.old_gen_events = 0           # events / callbacks dropped because their generation is old
        self.halted_dropped = 0           # events of an exception-stopped gate that were dropped (observation)
        self.start_dropped = 0            # periodic sends t < t_rs dropped by the restart start() (observation)
        self.restart_rejects = 0
        self.gate_exc_rejects = 0
        self.exceptions = []              # (tick, host, type, message)
        self.obs = []                     # observation rows (change 4)
        self.dec_apply = [0] * n_hosts    # applications with a number lower than k_H before (same gate)
        self.sched = None
        self.log = None

    def on_gate_exception(self, h, exc):
        self.exceptions.append((self.sched.now, h, type(exc).__name__, str(exc)))
        self.halted[h] = True
        g = self.gates[h]
        for key in list(g.held.keys()):
            call = g.held.pop(key)
            g._final(call, REJECT, "gate_exception")
            self.gate_exc_rejects += 1


class GenSched:
    """Thin scheduler wrapper given to one gate generation (change 2)."""

    def __init__(self, real, ctl, host, gen):
        self.real = real
        self.ctl = ctl
        self.host = host
        self.gen = gen
        self.starting = False
        self.dropped = None               # latest dropped start() send: (t, cls, fn, args)

    @property
    def now(self):
        return self.real.now

    @property
    def clock(self):
        return self.real.clock

    def wrap(self, fn):
        ctl, h, g = self.ctl, self.host, self.gen

        def w(*args):
            if ctl.gen[h] != g:
                ctl.old_gen_events += 1
                return None
            if ctl.halted[h]:
                ctl.halted_dropped += 1
                return None
            if ctl.r3_mode:
                try:
                    return fn(*args)
                except RuntimeError as exc:
                    ctl.on_gate_exception(h, exc)
                    return None
            return fn(*args)
        return w

    def at(self, t, cls, fn, *args):
        if self.starting and t < self.real.now:
            self.ctl.start_dropped += 1
            if self.dropped is None or t >= self.dropped[0]:
                self.dropped = (t, cls, fn, args)
            return
        self.real.at(t, cls, self.wrap(fn), *args)


class GenLinkView:
    """The link as one gate generation sees it: response callbacks go through the same wrapper (change 2)."""

    def __init__(self, base, gs):
        self.base = base
        self.gs = gs

    @property
    def rng(self):
        return self.base.rng

    @property
    def cur(self):
        return self.base.cur

    def send(self, path, params, cb):
        return self.base.send(path, params, self.gs.wrap(cb))


class E021Link(HostLink):
    """HostLink with replay injection / R5 hold on the driven host (change 1). spec None = no injection."""

    def __init__(self, host, seed, cell, scheduler, registry, log, spec, ctl):
        super().__init__(host, seed, cell, scheduler, registry, log)
        self.spec = spec
        self.ctl = ctl
        self.cur = None                   # tag of the response being delivered ('replay' / None)
        self.replaced = 0                 # responses whose body was replaced
        self.sig_ok = True                # every replay body passed signature verification (harness check)
        self.r1_done = False
        self.r4_armed = False
        self.r4_done = False
        self.r3_chosen = False
        self.r3_no_prior = False
        self.last_range_body = None
        self.r5_chosen = False
        self.r5_inflight = False
        self.r5_buffered = False
        self.r5_held = None
        self.r5_mode = ""                 # natural | delayed | end (never released before the queue emptied)

    # --- replay bodies (real old signed objects from the registry)
    def _replay_body(self):
        sp = self.spec
        reg = self.registry
        k = sp["k_rep"]
        objs = reg.certs if sp["method"] == "P_fix" else reg.ecrls
        signed = objs[k]
        try:
            crypto.verify_obj(reg.pk, signed)
        except ValueError:
            self.sig_ok = False
        return self._cbytes(signed)

    @staticmethod
    def _cbytes(obj):
        from freshgate import canon
        return canon.cbytes(obj)

    def _inject(self, path, body):
        sp = self.spec
        kind = sp["kind"]
        now = self.sched.now
        if path in LATEST:
            if kind == "R1" and not self.r1_done and now >= sp["t_inj"]:
                self.r1_done = True
                self.replaced += 1
                return self._replay_body(), "replay"
            if kind == "R2" and sp["t_inj"] <= now < sp["t_inj"] + sp["Delta"]:
                self.replaced += 1
                return self._replay_body(), "replay"
            if kind == "R4" and self.r4_armed and not self.r4_done:
                self.r4_done = True
                self.replaced += 1
                return self._replay_body(), "replay"
        elif path == RANGE:
            if kind == "R3" and not self.r3_chosen and now >= sp["t_inj"]:
                self.r3_chosen = True
                if self.last_range_body is None:
                    self.r3_no_prior = True
                    return body, None
                self.replaced += 1
                for s in json.loads(self.last_range_body)["certs"]:
                    try:
                        crypto.verify_obj(self.registry.pk, s)
                    except ValueError:
                        self.sig_ok = False
                return self.last_range_body, "replay"
            if kind == "R5" and not self.r5_chosen and now >= sp["t_b"]:
                self.r5_chosen = True
                self.r5_inflight = True
                self.r5_buffered = False
                return body, "r5"
        return body, None

    def send(self, path, params, cb):
        if self.spec is None:
            return super().send(path, params, cb)
        delta = self.draw_delay()                       # same draw as the original request
        t_arr = self.sched.now + delta
        body = self.registry.handle(path, params)
        body, tag = self._inject(path, body)
        self.sched.at(t_arr, S.ARRIVE, self._deliver_fn(path, tag, cb), body)
        return delta

    def _deliver_fn(self, path, tag, cb):
        def deliver(b):
            if tag == "r5" and not self.r5_buffered and self.r5_held is None and self.r5_mode == "":
                self.r5_held = (cb, b)                  # hold until a periodic certificate is buffered
                return
            if tag == "r5" and self.r5_mode == "":
                self.r5_mode = "natural"
            self._call(path, tag, cb, b)
        return deliver

    def _call(self, path, tag, cb, b):
        if path == RANGE:
            self.last_range_body = b
            if tag == "r5":
                self.r5_inflight = False
        self.cur = tag
        try:
            cb(b)
        finally:
            self.cur = None

    def on_buffer_periodic(self):
        """Called by the observation gate when it buffers a periodic certificate during a catch-up."""
        if self.spec is None or self.spec["kind"] != "R5" or not self.r5_inflight:
            return
        self.r5_buffered = True
        if self.r5_held is not None:
            cb, b = self.r5_held
            self.r5_held = None
            self.r5_mode = "delayed"
            self.sched.at(self.sched.now, S.ARRIVE, lambda bb: self._call(RANGE, "r5", cb, bb), b)

    def release_at_end(self):
        """The queue emptied while the R5 response was still held: deliver it now (marked 'end')."""
        if self.r5_held is None:
            return False
        cb, b = self.r5_held
        self.r5_held = None
        self.r5_mode = "end"
        self.sched.at(self.sched.now, S.ARRIVE, lambda bb: self._call(RANGE, "r5", cb, bb), b)
        return True


class _ObsMixin:
    def _obs_init(self, ctl, gen, base_link, k_r, arm_r4):
        self._ctl = ctl
        self._gen = gen
        self._base_link = base_link
        self._k_r = k_r
        self._arm_r4 = arm_r4

    def _obs(self, what, k, pre_k, proc, hold):
        self._ctl.obs.append((self.sched.now, self.host, self._gen, what, k, pre_k, proc,
                              self._base_link.cur or "", int(bool(hold))))

    def _maybe_arm(self, k_now):
        if self._arm_r4 and k_now >= self._k_r and not self._base_link.r4_armed:
            self._base_link.r4_armed = True


class ObsFixGate(_ObsMixin, EpochFixGate):
    """P_fix with observation records (change 4). Behaviour = EpochFixGate."""

    def _on_latest(self, body, hold):
        ck = json.loads(body)["body"]["k"]
        pre_k = self.k
        pre_cu = self.catchup is not None
        super()._on_latest(body, hold)
        if pre_cu:
            proc = "buffer"
        elif ck <= pre_k:
            proc = "ignore"
        elif self.catchup is not None:
            proc = "catchup_start"
        else:
            proc = "apply"
        self._obs("latest", ck, pre_k, proc, hold)
        if pre_cu and not hold:
            self._base_link.on_buffer_periodic()

    def _apply(self, signed):
        pre = self.k
        super()._apply(signed)
        if self.k < pre:
            self._ctl.dec_apply[self.host] += 1
        self._maybe_arm(self.k)

    def _on_range(self, body):
        pre_k = self.k
        tk = self.catchup["body"]["k"] if self.catchup is not None else None
        try:
            super()._on_range(body)
        except RuntimeError:
            self._obs("range", tk, pre_k, "range_exception", 0)
            raise
        self._obs("range", tk, pre_k, "range_apply", 0)


class ObsEcrlGate(_ObsMixin, EcrlGate):
    """(e) with observation records (change 4). Behaviour = EcrlGate."""

    def _on_ecrl(self, body, hold):
        ck = json.loads(body)["body"]["k"]
        pre = self.ek
        super()._on_ecrl(body, hold)
        proc = "apply" if self.ek != pre else "ignore"
        if self.ek < pre:
            self._ctl.dec_apply[self.host] += 1
        self._obs("latest", ck, pre, proc, hold)
        self._maybe_arm(self.ek)


def make_obs_gate(method, host, cell, consts, gs, view, log, pk, ctl, gen, base_link, k_r, arm_r4):
    if method == "P_fix":
        g = ObsFixGate(host, cell, consts, gs, view, log, pk, "periodic")
    elif method == "e":
        g = ObsEcrlGate(host, cell, consts, gs, view, log, pk, "e")
    else:
        raise ValueError(method)
    g._obs_init(ctl, gen, base_link, k_r, arm_r4)
    return g
