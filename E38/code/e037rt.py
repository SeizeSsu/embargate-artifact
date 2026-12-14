"""E37 wall-clock time source, scheduler and link (registration 01_B11 0절 E37-1).

RealClock      now = floor((perf_counter_ns() - t0_ns) / kappa_ns). One (tick, ns) snapshot is taken at the
               first read and kept until the event loop runs the callback queued at that read, so every read in
               one synchronous step returns the same value (the gate decides and logs with one clock value).
RealScheduler  same interface as freshgate.sched.Scheduler (at(t, cls, fn, *args), now, clock, _q, _n).
               An event for tick t runs at wall time t0 + t * kappa or later, never earlier (wait_until, v1.1
               V1-2: coarse sleep, then a yielding spin for the last 3 ms; lateness L_ev recorded). Due events are
               taken in (tick, class, registration) order. An input (call or response) that arrives runs after
               every event that is due at its arrival tick (wall-clock order); class-order inversions inside one
               tick are recorded, not prevented.
RealLink       freshgate.link.HostLink with the same delay stream (draw_delay unchanged). The request goes to the
               delay relay with delta; the callback runs when the relayed response actually arrives.
Every gate input is written to a trace (tick, ns, kind, ...) so that the decisions can be replayed with the
unchanged gate code on a logical scheduler (I-37-2a).
"""
import asyncio
import base64
import heapq
import json
import sys
import time

from freshgate.evlog import EventLog
from freshgate.link import HostLink

perf_ns = time.perf_counter_ns


class Ctx:
    """Values for the next reset (set by the proxy state right before ProxyState.reset runs)."""
    t0_ns = None
    kappa_ns = None
    state = None


class RealClock:
    __slots__ = ("t0", "k", "_snap", "reads")

    def __init__(self, t0_ns, kappa_ns):
        self.t0 = int(t0_ns)
        self.k = int(kappa_ns)
        self._snap = None
        self.reads = 0

    def read(self):
        s = self._snap
        if s is not None:
            return s
        ns = perf_ns()
        s = ((ns - self.t0) // self.k, ns)
        self.reads += 1
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return s
        self._snap = s
        loop.call_soon(self._clear)
        return s

    def _clear(self):
        self._snap = None

    @property
    def now(self):
        return self.read()[0]

    @now.setter
    def now(self, value):
        raise RuntimeError("RealClock is read-only (attempt to set %r)" % (value,))

    def due_ns(self, t):
        return self.t0 + t * self.k


SPIN_NS = 3_000_000   # registration v1.1 V1-2: last 3 ms of every wait = yielding spin (fixed before any run)


async def wait_until(deadline_ns, wake=None):
    """Absolute-deadline wait on perf_counter_ns (registration v1.1 V1-2), the only wait used for scheduled
    actions. While more than SPIN_NS remain: coarse asyncio sleep of (remaining - SPIN_NS); an early wake only
    loops again. Within the last SPIN_NS: asyncio.sleep(0) (yield and spin). Returns the lateness
    perf_counter_ns() - deadline_ns (>= 0) taken right after the wait, before the caller acts.
    wake (optional asyncio.Event, scheduler only): a set event ends the coarse sleep early and the function
    returns None without reaching the deadline (the caller re-reads its queue); it never ends the wait late or early
    relative to the deadline in any other way."""
    while True:
        r = deadline_ns - perf_ns()
        if r <= 0:
            break
        if r > SPIN_NS:
            if wake is None:
                await asyncio.sleep((r - SPIN_NS) / 1e9)
            else:
                if wake.is_set():
                    return None
                try:
                    await asyncio.wait_for(wake.wait(), (r - SPIN_NS) / 1e9)
                except asyncio.TimeoutError:
                    pass
                if wake.is_set():
                    return None
        else:
            await asyncio.sleep(0)
    return perf_ns() - deadline_ns


async def sleep_until(target_ns):
    """Kept name for older call sites: the V1-2 wait without a lateness record."""
    await wait_until(target_ns)


class RealScheduler:
    def __init__(self, clock, trace, stats):
        self.clock = clock
        self._q = []
        self._n = 0
        self.after_event = None
        self.trace = trace
        self.stats = stats
        self._wake = None
        self._task = None
        self.closed = False

    @property
    def now(self):
        return self.clock.now

    def at(self, t, cls, fn, *args):
        now = self.clock.now
        if t < now:
            self.stats["past_schedule"] += 1
            raise RuntimeError("scheduling into the past: %r < %r" % (t, now))
        heapq.heappush(self._q, (t, cls, self._n, fn, args))
        self._n += 1
        if self._wake is not None:
            self._wake.set()

    def run_due(self):
        """Run every queued event whose tick is <= the current tick (one synchronous step)."""
        tick, ns = self.clock.read()
        q = self._q
        while q and q[0][0] <= tick:
            t, c, n, fn, args = heapq.heappop(q)
            self.trace.append(["ev", tick, ns, n, t, c])
            r = fn(*args)
            if r is not None and hasattr(r, "__await__"):
                raise RuntimeError("asynchronous event handler in wall-clock mode")

    def start(self):
        loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        self._task = loop.create_task(self._loop())

    def stop(self):
        self.closed = True
        if self._task is not None:
            self._task.cancel()

    async def _loop(self):
        """Head event of tick t is due at D = t0 + t * kappa; wait_until(D) (V1-2). A newly scheduled event ends
        the coarse part of the wait (wake) and the head is read again. The lateness returned by wait_until is
        recorded as L_ev = [scheduled tick, lateness ns, class] (one record per wait that reached its deadline)."""
        try:
            while not self.closed:
                q = self._q
                if not q:
                    self._wake.clear()
                    await self._wake.wait()
                    continue
                t, c = q[0][0], q[0][1]
                self._wake.clear()
                late = await wait_until(self.clock.due_ns(t), self._wake)
                if late is None:
                    continue
                self.stats["L_ev"].append([t, late, c])
                self.run_due()
                await asyncio.sleep(0)
        except asyncio.CancelledError:
            raise
        except BaseException as exc:  # noqa: BLE001 -- recorded; the run is then incomplete
            self.stats["errors"].append("scheduler loop: %s: %s" % (type(exc).__name__, str(exc)[:300]))


class RelayConn:
    """One TCP connection from a proxy to the delay relay; JSON lines, answers matched by id."""

    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.reader = None
        self.writer = None
        self.futs = {}
        self.next_id = 0
        self._rtask = None

    async def open(self):
        if self.writer is not None:
            return
        self.reader, self.writer = await asyncio.open_connection(self.host, self.port)
        self._rtask = asyncio.get_running_loop().create_task(self._read())

    async def _read(self):
        try:
            while True:
                line = await self.reader.readline()
                if not line:
                    break
                d = json.loads(line)
                f = self.futs.pop(d["id"], None)
                if f is not None and not f.done():
                    f.set_result(d)
        finally:
            for f in self.futs.values():
                if not f.done():
                    f.set_exception(RuntimeError("relay connection closed"))

    def request(self, obj):
        """Write one request now (synchronously) and return a future for its answer."""
        i = self.next_id
        self.next_id += 1
        obj = dict(obj)
        obj["id"] = i
        f = asyncio.get_running_loop().create_future()
        self.futs[i] = f
        self.writer.write(json.dumps(obj, separators=(",", ":")).encode("utf-8") + b"\n")
        return f

    async def call(self, obj):
        return await self.request(obj)


class RealLink(HostLink):
    """HostLink with the same delay stream; the response is carried by the relay with delta * kappa."""

    def send(self, path, params, cb):
        st = Ctx.state
        delta = self.draw_delay()
        tick, ns = self.sched.clock.read()
        no = st.n_sent
        st.n_sent += 1
        st.trace.append(["send", tick, ns, no, path, params, delta])
        fut = st.conn.request({"op": "get", "host": self.host, "no": no, "delta": delta, "path": path,
                               "params": params, "send_tick": tick})
        asyncio.get_running_loop().create_task(st.on_response(no, fut, cb))
        return delta


class RTState:
    """Per-reset record of one proxy in wall-clock mode (returned to the driver inside counts['rt'])."""

    def __init__(self, conn, host, t0_ns, kappa_ns):
        self.conn = conn
        self.host = host
        self.t0 = t0_ns
        self.kappa = kappa_ns
        self.trace = []
        self.n_sent = 0
        self.stats = {"past_schedule": 0, "errors": [], "arrivals": 0, "L_ev": [],
                      "pinrun": getattr(sys, "_pinrun_info", None)}
        self.sched = None
        self.gate = None
        self.submit_ns = {}
        self.final = {}            # idx -> [verdict, reason, tick, snapshot ns, live ns, k_H, k*]
        self.reset_ns = None

    async def on_response(self, no, fut, cb):
        try:
            d = await fut
            body = base64.b64decode(d["body"])
            self.sched.run_due()
            tick, ns = self.sched.clock.read()
            self.trace.append(["arr", tick, ns, no, d["body"], d.get("reg_t"), d.get("relay")])
            self.stats["arrivals"] += 1
            cb(body)
        except asyncio.CancelledError:
            raise
        except BaseException as exc:  # noqa: BLE001
            self.stats["errors"].append("response %d: %s: %s" % (no, type(exc).__name__, str(exc)[:300]))

    def instrument(self, gate):
        """Observation only: drain due events before a submitted call, trace it, record k_H at final verdicts."""
        self.gate = gate
        orig_submit = gate.submit
        orig_final = gate._final
        sched = self.sched

        def submit(call):
            self.submit_ns[str(call.idx)] = perf_ns()
            sched.run_due()
            tick, ns = sched.clock.read()
            self.trace.append(["call", tick, ns, call.idx, call.t, call.origin, call.name, call.h])
            return orig_submit(call)

        def _final(call, verdict, reason):
            tick, ns = sched.clock.read()
            kstar = (tick - gate.d) // gate.L if tick >= gate.d else 0
            self.final[str(call.idx)] = [verdict, reason, tick, ns, perf_ns(), gate.k, kstar]
            return orig_final(call, verdict, reason)

        gate.submit = submit
        gate._final = _final

    def record(self, log):
        """Live references (filled in place while the run goes on); sent to the driver with freshgate/log."""
        return {"host": self.host, "t0_ns": self.t0, "kappa_ns": self.kappa, "trace": self.trace,
                "stats": self.stats, "submit_ns": self.submit_ns, "final": self.final, "row_ns": log.row_ns,
                "reset_ns": self.reset_ns}


class RTEventLog(EventLog):
    """freshgate EventLog plus the snapshot ns of each row in a parallel list (rows themselves unchanged)."""

    def __init__(self, clock):
        EventLog.__init__(self, clock)
        self.row_ns = []

    def ev(self, _ev, **kw):
        EventLog.ev(self, _ev, **kw)
        self.row_ns.append(self.clock.read()[1])
