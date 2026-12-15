"""E34 harness additions (registration 01_B09_사전등록.md v1, 3-2 and 3-3; allowed changes E34-1 and E34-2).

The copied freshgate package (code/freshgate = byte copy of E15/code/freshgate) is NOT edited. The copied
e021h.py (byte copy of E21/code/e021h.py) is NOT edited; its Ctl, GenSched and GenLinkView are reused.

  ObsNRGate(EpochFixGate)        method NR: behaviour = EpochFixGate. Records (no log rows, no behaviour change):
                                 k_H trace for stale ticks, dec_apply (E21-09), allow_stale (ALLOW while k_H < k*(now)).
  RecoveringGate(ObsNRGate)      methods RC60 / RC300 / RC300w: evaluate() unchanged.
                                 RC-1 range-response deadline omega, RC-2 error discard, RC-3 checkpoint file (warm).
  E034Link(HostLink)             fault injection at response delivery on every host (3-3):
                                 G  drop every /epoch/latest response whose certificate number is k_r;
                                 F1a / F1b drop the first 1 / 3 range responses that arrive after t_f;
                                 F1c drop every range response whose request was sent in [k_r L, k_r L + 600);
                                 F2 replace the first range response that arrives after t_f by the real signed list
                                 from-1 .. to (registry output).
                                 The delay draw, the registry call and the scheduling call happen in the same order
                                 as HostLink.send, so a run without injection gives the same event log.
"""
import json
import os

from freshgate import crypto
from freshgate import sched as S
from freshgate.core import ALLOW
from freshgate.e015 import EpochFixGate
from freshgate.link import HostLink
from freshgate.registry import cert_hash

LATEST = "/epoch/latest"
RANGE = "/epoch/range"


class RunStats:
    """Per-run, per-host counters (one object per run, shared by all gate generations)."""

    KEYS = ("abandon", "retry", "late_ignored", "range_error", "latest_error", "ckpt_write", "ckpt_bytes",
            "ckpt_reject", "ckpt_missing", "ckpt_load", "allow_stale", "dec_apply", "restarts",
            "restart_catchup_pending", "range_sent", "latest_sent", "range_bytes")

    def __init__(self, n_hosts):
        self.n = n_hosts
        self.h = [{k: 0 for k in self.KEYS} for _ in range(n_hosts)]
        self.ktrace = [[] for _ in range(n_hosts)]      # (tick, k_H of the current generation)

    def add(self, host, key, v=1):
        self.h[host][key] += v


def kstar(t, d, L):
    return (t - d) // L if t >= d else 0


class ObsNRGate(EpochFixGate):
    """NR = EpochFixGate (E15 bytes). Observation only."""

    def obs_init(self, st, gen):
        self._st = st
        self._gen = gen

    def _apply(self, signed):
        pre = self.k
        super()._apply(signed)
        if self.k < pre:
            self._st.add(self.host, "dec_apply")
        self._st.ktrace[self.host].append((self.sched.now, self.k))

    def _final(self, call, verdict, reason):
        if verdict == ALLOW and self.k < kstar(self.sched.now, self.d, self.L):
            self._st.add(self.host, "allow_stale")
        super()._final(call, verdict, reason)


class RecoveringGate(ObsNRGate):
    """RC-1 (deadline omega) + RC-2 (error discard) + optional RC-3 (checkpoint file)."""

    def rc_init(self, omega, ckpt_path):
        self.omega = omega
        self.ckpt_path = ckpt_path        # None = no checkpoint (RC60 / RC300)
        self.rid = 0
        self.cur_rid = None
        self.dead = set()

    # ---- RC-3 checkpoint
    def _write_ckpt(self, signed):
        st = {"k": self.k, "last_hash": self.last_hash, "cert": signed,
              "deny": sorted(self.deny), "rev_servers": sorted(self.rev_servers),
              "quarantine": sorted([list(x) for x in self.quarantine]), "approved": sorted(self.approved)}
        data = json.dumps(st, sort_keys=True, separators=(",", ":")).encode("utf-8")
        tmp = self.ckpt_path + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, self.ckpt_path)
        self._st.add(self.host, "ckpt_write")
        self._st.add(self.host, "ckpt_bytes", len(data))

    def load_ckpt(self):
        """Warm start. Returns True if the checkpoint was restored; else the gate stays cold."""
        if not os.path.exists(self.ckpt_path):
            self._st.add(self.host, "ckpt_missing")
            return False
        try:
            with open(self.ckpt_path, "rb") as fh:
                st = json.loads(fh.read().decode("utf-8"))
            body = crypto.verify_obj(self.rpk, st["cert"])
            if cert_hash(st["cert"]) != st["last_hash"] or body["k"] != st["k"]:
                raise ValueError("checkpoint does not match its certificate")
        except (ValueError, KeyError, TypeError):
            self._st.add(self.host, "ckpt_reject")
            return False
        self.k = st["k"]
        self.last_hash = st["last_hash"]
        self.deny = set(st["deny"])
        self.rev_servers = set(st["rev_servers"])
        self.quarantine = set(tuple(x) for x in st["quarantine"])
        self.approved = set(st["approved"])
        self._st.add(self.host, "ckpt_load")
        return True

    def _apply(self, signed):
        super()._apply(signed)
        if self.ckpt_path is not None:
            self._write_ckpt(signed)

    # ---- RC-2 latest certificate with a bad signature: discard
    def _on_latest(self, body, hold):
        try:
            crypto.verify_obj(self.rpk, json.loads(body))
        except (ValueError, KeyError, TypeError):
            self._st.add(self.host, "latest_error")
            return
        super()._on_latest(body, hold)

    # ---- catch-up with request id and deadline (same steps as core._accept otherwise)
    def _accept(self, signed):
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
        self.rid += 1
        rid = self.rid
        self.cur_rid = rid
        self.link.send("/epoch/range", {"from": str(self.k + 1), "to": str(c["k"])},
                       lambda b, rid=rid: self._on_range_rc(b, rid))
        self.sched.at(self.sched.now + self.omega, S.SEND, self._deadline, rid)
        return True

    def _range_ok(self, body):
        target = self.catchup
        if target is None:
            return False
        tk = target["body"]["k"]
        try:
            certs = json.loads(body)["certs"]
            ks = [s["body"]["k"] for s in certs]
            if ks != list(range(self.k + 1, tk + 1)) or certs[-1] != target:
                return False
            prev = self.last_hash
            for s in certs:
                crypto.verify_obj(self.rpk, s)
                if s["body"]["prev"] != prev:
                    return False
                prev = cert_hash(s)
        except (ValueError, KeyError, TypeError, IndexError):
            return False
        return True

    def _on_range_rc(self, body, rid):
        if rid in self.dead or rid != self.cur_rid or self.catchup is None:
            self._st.add(self.host, "late_ignored")
            return
        if not self._range_ok(body):
            self._st.add(self.host, "range_error")
            self._give_up(rid)
            return
        self.cur_rid = None
        self._on_range(body)              # core._on_range: same checks pass, applies, handles buffer, re-checks holds

    def _deadline(self, rid):
        if self.catchup is not None and self.cur_rid == rid:
            self._st.add(self.host, "abandon")
            self._give_up(rid)

    def _give_up(self, rid):
        """RC-1 'abandon' steps (also used by RC-2)."""
        self.dead.add(rid)
        self.cur_rid = None
        target = self.catchup
        self.catchup = None
        self.fetching = False
        buf, self.buffer = [target] + self.buffer, []
        for i, s in enumerate(buf):
            if self._accept(s):
                self._st.add(self.host, "retry")
                self.buffer = buf[i + 1:]
                return
        if self.held:
            self._recheck_holds("cert")


def make_gate(method, host, cell, consts, gs, view, log, pk, st, gen, omega, ckpt_path):
    if method == "NR":
        g = ObsNRGate(host, cell, consts, gs, view, log, pk, "periodic")
        g.obs_init(st, gen)
        return g
    g = RecoveringGate(host, cell, consts, gs, view, log, pk, "periodic")
    g.obs_init(st, gen)
    g.rc_init(omega, ckpt_path)
    return g


class E034Link(HostLink):
    """HostLink with the 3-3 fault schedule on this host. spec None = no injection (K0)."""

    def __init__(self, host, seed, cell, scheduler, registry, log, spec, st):
        super().__init__(host, seed, cell, scheduler, registry, log)
        self.spec = spec
        self.st = st
        self.t_f = None                   # arrival tick of the first dropped k_r latest response (G)
        self.g_dropped = 0
        self.range_after_tf = 0           # range responses that arrived after t_f (F1a / F1b / F2 counter)
        self.f_dropped = 0
        self.f_replaced = 0
        self.f2_from0 = 0                 # F2 response not replaceable (from = 0)
        self.sig_ok = True                # every dropped / replaced certificate passed signature verification
        self.on_range_sent = None         # F3b hook (driver)

    def _check_sig(self, objs):
        for s in objs:
            try:
                crypto.verify_obj(self.registry.pk, s)
            except ValueError:
                self.sig_ok = False

    def send(self, path, params, cb):
        delta = self.draw_delay()                       # same draw as HostLink.send
        t_arr = self.sched.now + delta
        body = self.registry.handle(path, params)
        t_send = self.sched.now
        if path == LATEST:
            self.st.add(self.host, "latest_sent")
        elif path == RANGE:
            self.st.add(self.host, "range_sent")
            self.st.add(self.host, "range_bytes", len(body))
        if self.spec is None:
            self.sched.at(t_arr, S.ARRIVE, cb, body)
        else:
            self.sched.at(t_arr, S.ARRIVE, self._deliver_fn(path, params, t_send, cb), body)
        if path == RANGE and self.on_range_sent is not None:
            self.on_range_sent(self.host, t_send)
        return delta

    def _deliver_fn(self, path, params, t_send, cb):
        def deliver(b):
            sp = self.spec
            now = self.sched.now
            if sp["G"] and path == LATEST:
                signed = json.loads(b)
                if signed["body"]["k"] == sp["k_r"]:
                    self._check_sig([signed])
                    self.g_dropped += 1
                    if self.t_f is None:
                        self.t_f = now
                    return
            if path == RANGE:
                kind = sp["kind"]
                if kind == "F1c":
                    lo = sp["k_r"] * sp["L"]
                    if lo <= t_send < lo + 600:
                        self._check_sig(json.loads(b)["certs"])
                        self.f_dropped += 1
                        return
                elif kind in ("F1a", "F1b", "F2") and self.t_f is not None:
                    self.range_after_tf += 1
                    n = self.range_after_tf
                    if kind == "F1a" and n <= 1 or kind == "F1b" and n <= 3:
                        self._check_sig(json.loads(b)["certs"])
                        self.f_dropped += 1
                        return
                    if kind == "F2" and n == 1:
                        a, z = int(params["from"]), int(params["to"])
                        if a >= 1:
                            nb = self.registry.handle(RANGE, {"from": str(a - 1), "to": str(z)})
                            self._check_sig(json.loads(nb)["certs"])
                            self.f_replaced += 1
                            b = nb
                        else:
                            self.f2_from0 += 1
            cb(b)
        return deliver
