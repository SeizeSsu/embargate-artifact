"""Transport wrapper R -> H that injects the round-trip delay delta in logical ticks (K7, README E8-07).

Model (design 4-1 'd', B02 2절): the registry answers with its state at the send time; the response
reaches the host delta ticks later. delta is drawn from the host's own stream
random.Random(seed * 1000 + host) (B02 4절): u = random(); u < p_late -> d + randint(1, L)
[P7-E008d: d + randint(1, late_max_mult * L), README E8d-01],
otherwise randint(0, d) (uniform). One draw per request, drawn at send time.

Two registry back ends with byte-identical responses:
  direct  registry.handle(path, params) called at send time
  http    the same request through the K4 starlette app over httpx.ASGITransport (no socket),
          performed by the async harness right after the current event (registry state cannot
          change before the next event, so the content is the send-time state).
"""
import random

from . import sched as S


def _kind(path, cb):
    """P7-E024 observer only (B06 0절 request kinds): 1 periodic cert, 2 hold (latest) cert, 3 range, 4 periodic CRL,
    5 hold CRL, 6 status, 0 other. The hold flag is read from the gate's response callback default argument
    (core.py EpochGate._send_latest / e015.py EcrlGate._send_ecrl: lambda b, hold=hold: ...); nothing is changed."""
    if path == "/status":                                    # P7-E024 observer only
        return 6
    if path == "/epoch/range":
        return 3
    d = getattr(cb, "__defaults__", None)
    hold = bool(d[0]) if d else None
    if path == "/epoch/latest":
        return 2 if hold else 1
    if path == "/ecrl/latest":
        return 5 if hold else 4
    return 0


class HostLink:
    def __init__(self, host, seed, cell, scheduler, registry, log):
        self.host = host
        self.rng = random.Random(seed * 1000 + host)
        self.d = cell["d"]; self.L = cell["L"]; self.p_late = cell["p_late"]
        self.late_hi = cell["late_max_mult"] * cell["L"]    # P7-E008d (E8d-01): late delay d + U[1, late_max_mult * L]
        self.sched = scheduler
        self.registry = registry
        self.log = log
        self.pending = None          # http mode: list of (path, params, t_arrive, cb)
        self.delay_schedule = None   # P7-E024 (B06 8절): (lo, hi, delta_p) -> send tick in [lo, hi] gets delta_p, else 0
        self.drop_tick = None        # P7-E024 (B06 8절 W5, form B): drop the response of the periodic cert request sent then
        self.dropped = 0             # P7-E024 observer only: responses dropped
        self.obs = []                # P7-E024 observer only: (send tick, kind, arrival tick or None if dropped, body bytes)
        self.outstanding = 0         # P7-E024 observer only: requests sent and not yet arrived (dropped ones excluded)
        self.sent = 0                # P7-E024 observer only: requests sent

    def draw_delay(self):
        u = self.rng.random()
        if u < self.p_late:
            return self.d + self.rng.randint(1, self.late_hi)    # P7-E008d (E8d-01); was randint(1, self.L)
        return self.rng.randint(0, self.d)

    def send(self, path, params, cb):
        """Send a registry request now; cb(response_bytes) runs at now + delta (class ARRIVE)."""
        if self.delay_schedule is not None:                  # P7-E024 (B06 8절): delay schedule, no random draw
            lo, hi, dp = self.delay_schedule                 # P7-E024
            delta = dp if lo <= self.sched.now <= hi else 0  # P7-E024
        else:                                                # P7-E024
            delta = self.draw_delay()
        t_arr = self.sched.now + delta
        if self.pending is None:
            body = self.registry.handle(path, params)
            kind = _kind(path, cb)                           # P7-E024 observer only
            self.sent += 1                                   # P7-E024 observer only
            if self.drop_tick is not None and kind == 1 and self.sched.now == self.drop_tick and not self.dropped:
                self.dropped += 1                            # P7-E024 (W5): response lost, no arrival event
                self.obs.append((self.sched.now, kind, None, len(body)))   # P7-E024 observer only
                return delta                                 # P7-E024
            self.obs.append((self.sched.now, kind, t_arr, len(body)))      # P7-E024 observer only
            self.outstanding += 1                            # P7-E024 observer only
            self.sched.at(t_arr, S.ARRIVE, self._arrive, cb, body)         # P7-E024 (was: cb, body)
        else:
            self.pending.append((path, params, t_arr, cb))
        return delta

    def _arrive(self, cb, body):
        """P7-E024 observer only: same ARRIVE event as before (same tick, class, FIFO order); counts, then cb(body)."""
        self.outstanding -= 1
        cb(body)


class HttpFlusher:
    """Async helper for http mode: performs the deferred requests of all links in send order."""

    def __init__(self, client, scheduler):
        self.client = client
        self.sched = scheduler
        self.queue = []
        self.requests = 0

    def attach(self, link):
        link.pending = self.queue

    async def flush(self):
        while self.queue:
            path, params, t_arr, cb = self.queue.pop(0)
            r = await self.client.get(path, params=params)
            if r.status_code != 200:
                raise RuntimeError("registry http %s %s -> %d" % (path, params, r.status_code))
            self.requests += 1
            self.sched.at(t_arr, S.ARRIVE, cb, r.content)
