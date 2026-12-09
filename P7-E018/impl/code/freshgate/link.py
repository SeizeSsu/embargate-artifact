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
    """P7-E018 observer only (B06 0절 request kinds): 1 periodic cert, 2 hold (latest) cert, 3 range, 4 periodic CRL,
    5 hold CRL, 0 other. The hold flag is read from the gate's response callback default argument
    (core.py EpochGate._send_latest / e015.py EcrlGate._send_ecrl: lambda b, hold=hold: ...); nothing is changed."""
    d = getattr(cb, "__defaults__", None)
    hold = bool(d[0]) if d else None
    if path == "/epoch/latest":
        return 2 if hold else 1
    if path == "/epoch/range":
        return 3
    if path == "/ecrl/latest":
        return 5 if hold else 4
    return 0


class HostLink:
    def __init__(self, host, seed, cell, scheduler, registry, log):
        self.host = host
        self.rng = random.Random(seed * 1000 + host)
        self.d = cell["d"]; self.L = cell["L"]; self.p_late = cell["p_late"]
        _lh = cell["late_max_mult"] * cell["L"]             # P7-E018 (B06 2절): late_hi = int(late_max_mult * L)
        if _lh != int(_lh):                                  # P7-E018: stop if not an integer
            raise ValueError("late_max_mult * L is not an integer: %r" % (_lh,))   # P7-E018
        self.late_hi = int(_lh)                              # P7-E018 (was late_max_mult * L, P7-E008d E8d-01)
        self.obs = []                                        # P7-E018 observer only: (send tick, kind c, arrival tick, body bytes)
        self.sched = scheduler
        self.registry = registry
        self.log = log
        self.pending = None          # http mode: list of (path, params, t_arrive, cb)

    def draw_delay(self):
        u = self.rng.random()
        if u < self.p_late:
            return self.d + self.rng.randint(1, self.late_hi)    # P7-E008d (E8d-01); was randint(1, self.L)
        return self.rng.randint(0, self.d)

    def send(self, path, params, cb):
        """Send a registry request now; cb(response_bytes) runs at now + delta (class ARRIVE)."""
        delta = self.draw_delay()
        t_arr = self.sched.now + delta
        if self.pending is None:
            body = self.registry.handle(path, params)
            self.obs.append((self.sched.now, _kind(path, cb), t_arr, len(body)))   # P7-E018 observer only
            self.sched.at(t_arr, S.ARRIVE, cb, body)
        else:
            self.pending.append((path, params, t_arr, cb))
        return delta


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
