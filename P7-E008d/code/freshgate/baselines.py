"""K5 baselines as call gates (design 6절; B02 3절; README E8-11..E8-15).

(a)   per-call registry status query, key = definition hash (MCPS 8.7.2-style / OCSP-style).
(b+)  TUF allow-list gate; a new timestamp is trusted only after its snapshot and targets have
      arrived (design 6절 (b+) row). Verification and version/expiry checks are done by
      python-tuf 7.0.1 `tuf.ngclient._internal.trusted_metadata_set.TrustedMetadataSet` (the
      component ngclient's Updater uses); downloads follow tuf_spec 5.4 -> 5.5 -> 5.6 with one
      logical round trip each (E8-14, E8-15).
      P7-E008b: with reuse_local=True (default here) the ngclient Updater local-reuse rule R-TUF is on:
      clause 1 in _on_ts (local snapshot + targets), clause 2 in _on_snap (local targets).
(c2)  MCPS-style per-version passport + CRL cache (max age L, received-time based).
(d)   MCPS-style server passport + CRL cache.
Shared conventions come from the B02 README (I-02 random phase = first draw of the host delay
stream, I-07 one in-flight query per host and channel, 'not yet' answers re-queried after rho,
I-08, I-10, I-11, I-12, I-13). Not imported or copied from the simulator (E8-01).
"""
import json

from tuf.api import exceptions as tuf_exc
from tuf.ngclient._internal.trusted_metadata_set import TrustedMetadataSet
from tuf.ngclient.config import EnvelopeType

from . import crypto
from . import sched as S
from .core import ALLOW, DEFER, REJECT, GateBase
from .tufrepo import tuf_time


class StatusGate(GateBase):
    """(a): every call is deferred until its own signed status response arrives."""

    def evaluate(self, call):          # never re-evaluated (no request() needs)
        return DEFER, "status"

    def submit(self, call):
        key = (call.host, call.idx)
        self._defer(call, "status")
        self.q("q_status")
        self.link.send("/status", {"h": call.h}, lambda b, key=key: self._on_status(b, key))

    def request(self, needs, answered):
        pass

    def _on_status(self, body, key):
        call = self.held.get(key)
        if call is None:
            return                     # timed out: late response discarded unverified (I-08)
        st = self.verify_signed(json.loads(body), "v_status")
        if st["h"] != call.h:
            raise RuntimeError("status for another hash")
        del self.held[key]
        if st["revoked"]:
            self._final(call, REJECT, "rev")
        else:
            self._final(call, ALLOW, None)


class _ChannelGate(GateBase):
    """Helpers for gates with named query channels ('fresh' sends now, 'not yet' waits rho)."""

    CHANNELS = ()

    def _init_channels(self):
        self.busy = {c: False for c in self.CHANNELS}
        self.requery = {c: False for c in self.CHANNELS}

    def _periodic_schedule(self, fn):
        phase = self.link.rng.randrange(self.L)       # I-02: first value of the host delay stream
        self.phase = phase
        t = phase
        while t < self.T:
            self.sched.at(t, S.SEND, fn, False)
            t += self.L

    def _route(self, needs, answered, chan, sender):
        """One channel of request(): needs is the subset of needs that use this channel."""
        if not needs or self.busy[chan]:
            return
        if "fresh" in needs:
            sender(True)
            return
        if self.requery[chan]:
            return
        if answered == chan:
            self.requery[chan] = True
            self.sched.at(self.sched.now + self.rho, S.SEND, self._requery_fire, chan)
        else:
            sender(True)

    def _requery_fire(self, chan):
        self.requery[chan] = False
        self._recheck_holds(None)


class CrlGate(_ChannelGate):
    """(c2) per-version passports, or (d) server passports, with a CRL cache of max age L."""

    def __init__(self, host, cell, consts, scheduler, link, log, registry_pk, kind):
        super().__init__(host, cell, consts, scheduler, link, log, registry_pk)
        assert kind in ("c2", "d")
        self.kind = kind
        self.CHANNELS = ("crl", "pp") if kind == "c2" else ("crl",)
        self._init_channels()
        self.crl = None
        self.crl_this_update = -1
        self.crl_recv = None
        self.known = {}               # c2: h -> signed passport the host holds
        self.checked = set()          # c2: (h, pid) pairs whose tool signature was verified

    def start(self):
        self._periodic_schedule(self._send_crl)

    def submit(self, call):
        if self.kind == "c2" and call.presented is not None:
            self.known.setdefault(call.h, call.presented)    # server presents the issued passport (I-12)
        super().submit(call)

    def evaluate(self, call):
        now = self.sched.now
        needs = None
        if self.crl is None or now - self.crl_recv > self.L:
            needs = {"fresh"}
        if self.kind == "c2" and call.h not in self.known:
            needs = (needs or set()) | {"ny"}
        if needs:
            return DEFER, "|".join(sorted(needs))
        if self.kind == "c2":
            pp = self.known[call.h]
            pid = pp["body"]["pid"]
            if (call.h, pid) not in self.checked:
                self.checked.add((call.h, pid))
                body = self.verify_signed(pp, "v_toolsig")       # tool signature / passport check (I-13)
                if body["h"] != call.h:
                    raise RuntimeError("passport bound to another definition")
        else:
            pid = call.presented["body"]["pid"]
        if pid in self.crl:
            return REJECT, "rev"
        return ALLOW, None

    def request(self, needs, answered):
        flat = set()
        for n in needs:
            flat |= set(n.split("|"))
        self._route({"fresh"} & flat, answered, "crl", self._send_crl)
        if self.kind == "c2":
            self._route({"ny"} & flat, answered, "pp", self._send_pp)

    def _send_crl(self, hold):
        if hold:
            self.busy["crl"] = True
        self.q("q_crl")
        self.link.send("/crl", None, lambda b, hold=hold: self._on_crl(b, hold))

    def _on_crl(self, body, hold):
        crl = self.verify_signed(json.loads(body), "v_crl")
        if crl["this_update"] >= self.crl_this_update:
            self.crl = set(crl["revoked"])
            self.crl_this_update = crl["this_update"]
            self.crl_recv = self.sched.now
        if hold:
            self.busy["crl"] = False
        self._recheck_holds("crl" if hold else None)

    def _send_pp(self, hold):
        self.busy["pp"] = True
        self.q("q_pp")
        hs = sorted({c.h for c in self.held.values() if c.h not in self.known})
        self.link.send("/passports", {"hs": ",".join(hs)}, self._on_pp)

    def _on_pp(self, body):
        resp = self.verify_signed(json.loads(body), "v_pp")
        for pp in resp["passports"]:
            self.known.setdefault(pp["body"]["h"], pp)
        self.busy["pp"] = False
        self._recheck_holds("pp")


class TufGate(_ChannelGate):
    """(b+) with python-tuf TrustedMetadataSet; one update cycle = ts -> snapshot -> targets."""

    CHANNELS = ("tuf",)

    def __init__(self, host, cell, consts, scheduler, link, log, registry_pk, root_bytes, reuse_local=True):
        super().__init__(host, cell, consts, scheduler, link, log, registry_pk)
        self._init_channels()
        self.root_bytes = root_bytes
        # P7-E008b: R-TUF (ngclient Updater local-reuse rule, clauses 1 and 2) is the (b+) main rule
        # (design 6절 (b+) v1.2, P7-20 = A). False = the tuf_spec 5.5/5.6 'download every time' variant.
        self.reuse_local = reuse_local
        self.committed = None              # dict(tms, ts_version, ts_bytes, snap_bytes, targets_bytes, allowed)

    def start(self):
        self._periodic_schedule(self._send_ts)

    def evaluate(self, call):
        c = self.committed
        if c is None or c["tms"].timestamp.is_expired(tuf_time(self.sched.now)):
            return DEFER, "fresh"
        if call.h in c["allowed"]:
            return ALLOW, None
        return DEFER, "ny"

    def request(self, needs, answered):
        self._route(needs, answered, "tuf", self._send_ts)

    def _local(self, what):
        self.log.ev("local", host=self.host, what=what)

    def _send_ts(self, hold):
        if hold:
            self.busy["tuf"] = True
        self.q("q_ts")
        t_start = self.sched.now       # tuf_spec 5.4.4 'fixed update start time'
        self.link.send("/tuf/timestamp.json", None, lambda b, hold=hold, t0=t_start: self._on_ts(b, hold, t0))

    def _end_cycle(self, hold):
        if hold:
            self.busy["tuf"] = False
        self._recheck_holds("tuf" if hold else None)

    def _on_ts(self, body, hold, t_start):
        tms = TrustedMetadataSet(self.root_bytes, EnvelopeType.METADATA)
        self._local("root")
        tms.reference_time = tuf_time(t_start)
        c = self.committed
        if c is not None:
            try:
                tms.update_timestamp(c["ts_bytes"])
            except tuf_exc.ExpiredMetadataError:
                pass                   # loaded as intermediate (rollback protection), as ngclient does
            self._local("timestamp")
        try:
            tms.update_timestamp(body)
            self.v("v_ts")
        except (tuf_exc.EqualVersionNumberError, tuf_exc.BadVersionNumberError):
            self.v("v_ts")             # signature checked before the version comparison
            self._end_cycle(hold)      # 5.4: equal or older -> abort the update cycle
            return
        except tuf_exc.ExpiredMetadataError:
            self.v("v_ts")
            self.log.ev("misc", host=self.host, what="tuf_ts_expired_on_arrival")
            self._end_cycle(hold)
            return
        snap_v = tms.timestamp.snapshot_meta.version
        if self.reuse_local and c is not None and c["tms"].snapshot.version == snap_v:
            # R-TUF clause 1 (P7-E008b main rule; E008 diagnostic E8-16): ngclient Updater._load_snapshot keeps a
            # valid local snapshot (updater.py 449-467), then _load_targets keeps the local targets
            tms.update_snapshot(c["snap_bytes"], trusted=True)
            self._local("snapshot")
            tms.update_targets(c["targets_bytes"])
            self._local("targets")
            self._commit(tms, body, c["snap_bytes"], c["targets_bytes"])
            self._end_cycle(hold)
            return
        self.q("q_snap")
        self.link.send("/tuf/%d.snapshot.json" % snap_v, None,
                       lambda b, hold=hold, tms=tms, tsb=body: self._on_snap(b, hold, tms, tsb))

    def _on_snap(self, body, hold, tms, ts_bytes):
        tms.update_snapshot(body)
        self.v("v_snap")
        tv = tms.snapshot.meta["targets.json"].version
        c = self.committed
        if self.reuse_local and c is not None and c["tms"].targets.version == tv:
            # P7-E008b R-TUF clause 2 (design 6절 (b+) v1.2; README E8b-02): the targets version named by the
            # downloaded snapshot equals the committed local targets -> the local copy is loaded and checked by
            # TrustedMetadataSet.update_targets (ngclient Updater._load_targets, updater.py 476-482) and not
            # downloaded. Event name kept equal to the P7-E011 wrapper so logs are byte-comparable (E8b-03).
            try:
                tms.update_targets(c["targets_bytes"])
            except tuf_exc.RepositoryError:
                self.log.ev("misc", host=self.host, what="rtuf_local_targets_rejected")
            else:
                self._local("targets")
                self.log.ev("misc", host=self.host, what="p7e011_rtuf_targets_reuse")
                self._commit(tms, ts_bytes, body, c["targets_bytes"])
                self._end_cycle(hold)
                return
        self.q("q_targets")
        self.link.send("/tuf/%d.targets.json" % tv, None,
                       lambda b, hold=hold, tms=tms, tsb=ts_bytes, sb=body: self._on_targets(b, hold, tms, tsb, sb))

    def _on_targets(self, body, hold, tms, ts_bytes, snap_bytes):
        tms.update_targets(body)
        self.v("v_targets")
        self._commit(tms, ts_bytes, snap_bytes, body)
        self._end_cycle(hold)

    def _commit(self, tms, ts_bytes, snap_bytes, targets_bytes):
        c = self.committed
        if c is None or tms.timestamp.version > c["ts_version"]:
            allowed = set(p[len("defs/"):] for p in tms.targets.targets)
            self.committed = {"tms": tms, "ts_version": tms.timestamp.version, "ts_bytes": ts_bytes,
                              "snap_bytes": snap_bytes, "targets_bytes": targets_bytes, "allowed": allowed}
