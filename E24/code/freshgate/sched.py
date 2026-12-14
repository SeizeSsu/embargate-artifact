"""Logical clock and discrete-event scheduler (K7; README E8-06).

Same-tick order follows B02 README I-03: judgment -> registration/re-issue/approval -> epoch
signing -> response arrival -> query send / re-query -> call -> hold timeout. Events with the same
(tick, class) run in the order they were scheduled (FIFO).
Handlers may be plain functions or coroutine functions (sdk / proxy modes await them).
"""
import heapq
import inspect

JUDGE, REG, SIGN, ARRIVE, SEND, CALL, TIMEOUT = 0, 1, 2, 3, 4, 5, 6


class Clock:
    """Injected logical clock. The only time source of the gate, registry and servers."""
    __slots__ = ("now",)

    def __init__(self):
        self.now = 0


class Scheduler:
    def __init__(self, clock=None):
        self.clock = clock or Clock()
        self._q = []
        self._n = 0
        self.after_event = None   # optional async hook (sdk/proxy: flush registry requests, forwards)

    @property
    def now(self):
        return self.clock.now

    def at(self, t, cls, fn, *args):
        if t < self.clock.now:
            raise RuntimeError("scheduling into the past: %r < %r" % (t, self.clock.now))
        heapq.heappush(self._q, (t, cls, self._n, fn, args))
        self._n += 1

    def run(self):
        q = self._q
        while q:
            t, _c, _n, fn, args = heapq.heappop(q)
            self.clock.now = t
            fn(*args)

    async def arun(self):
        q = self._q
        while q:
            t, _c, _n, fn, args = heapq.heappop(q)
            self.clock.now = t
            r = fn(*args)
            if inspect.isawaitable(r):
                await r
            if self.after_event is not None:
                await self.after_event()
