"""E37 proxy launcher (registration 01_B11 0절 E37-3): freshgate.proxy.main() in wall-clock mode.

python -B -m e037proxy --servers 5          (environment FG_RT_RELAY=127.0.0.1:<port>; FG_RT=0 -> logical mode)

proxy.py is not changed. Before main() runs, names in the freshgate.proxy module are replaced:
  ProxyState -> RTProxyState (subclass): registry access goes through the shared registry behind the delay
                relay (st.reg), and reset() builds the gate with the wall-clock objects below, then starts the
                event loop of the scheduler and attaches the trace (e037rt.RTState.instrument).
  Scheduler  -> RealScheduler factory (clock = RealClock(t0_ns, kappa_ns) from the reset payload)
  HostLink   -> RealLink (same delay stream, real hold in the relay)
  EventLog   -> RTEventLog (same rows, plus a parallel list of snapshot ns)
  anyio      -> the same module except open_process, which returns an idle stand-in, so the per-proxy registry
                process of proxy.py is not started (the shared registry replaces it)
The decision path (on_call_tool: gate.submit, verdict handling) is the unchanged code of proxy.py and core/e015.
FG_RT=0: nothing is replaced (logical mode, used for the regression check I-37-5).
Registration v1.1 V4 / P0-11 path (a): with FG_PIN_SERVER_MASK=<hex> (any mode), the name StdioServerParameters in
the freshgate.proxy module is replaced by a function that builds the same parameters with the command wrapped in
pinrun.py (mask, 1 ms timer period, power throttling off) -- the synthetic servers start on their own cores. The
server module, its arguments and the environment are those proxy.py passes; proxy.py itself is not changed.
"""
import os
import sys

import anyio

from freshgate import proxy as P
import e037rt as R
import pinrun


class _IdleProc:
    stdin = None
    stdout = None

    async def aclose(self):
        return None


class _AnyioShim:
    def __getattr__(self, name):
        return getattr(anyio, name)

    async def open_process(self, *a, **k):
        return _IdleProc()


class RTRegistryClient:
    """Stands in for proxy.RegistryPipe: 'reset' -> public key of the shared registry (the driver resets the
    registry itself), 'log' -> no rows here (the driver reads the shared registry log)."""

    def __init__(self, addr):
        host, port = addr.rsplit(":", 1)
        self.conn = R.RelayConn(host, int(port))

    async def call(self, req):
        await self.conn.open()
        if req["op"] == "reset":
            d = await self.conn.call({"op": "pk"})
            return {"ok": True, "pk": d["pk"]}
        if req["op"] == "log":
            return {"ok": True, "rows": [], "requests": 0}
        raise RuntimeError("unsupported registry op %r" % (req["op"],))


def _scheduler_factory(clock=None):
    st = R.Ctx.state
    clk = R.RealClock(R.Ctx.t0_ns, R.Ctx.kappa_ns)
    sched = R.RealScheduler(clk, st.trace, st.stats)
    st.sched = sched
    return sched


_BaseState = P.ProxyState


class RTProxyState(_BaseState):
    def __init__(self, upstreams, origins, registry):
        _BaseState.__init__(self, upstreams, origins, RTRegistryClient(os.environ["FG_RT_RELAY"]))
        self.rt = None

    def reset(self, p, pk):
        if self.rt is not None and self.rt.sched is not None:
            self.rt.sched.stop()
        st = R.RTState(self.reg.conn, p["host"], int(p["t0_ns"]), int(p["kappa_ns"]))
        R.Ctx.t0_ns = st.t0
        R.Ctx.kappa_ns = st.kappa
        R.Ctx.state = st
        self.rt = st
        _BaseState.reset(self, p, pk)
        st.instrument(self.gate)
        st.sched.start()
        st.reset_ns = R.perf_ns()
        self.counts["rt"] = st.record(self.log)


def install():
    P.ProxyState = RTProxyState
    P.Scheduler = _scheduler_factory
    P.HostLink = R.RealLink
    P.EventLog = R.RTEventLog
    P.anyio = _AnyioShim()


_BaseParams = P.StdioServerParameters


def install_server_pin(mask_hex):
    def params(command, args, **kw):
        if command == sys.executable and len(args) >= 2 and args[0] == "-m":
            n = sum(1 for _ in params.started)
            params.started.append(args[1])
            cmd = pinrun.command(command, mask_hex, args[2:], "server%d" % n, module=args[1])
            return _BaseParams(command=cmd[0], args=cmd[1:], **kw)
        return _BaseParams(command=command, args=args, **kw)
    params.started = []
    P.StdioServerParameters = params


def main():
    if os.environ.get("FG_PIN_SERVER_MASK"):
        install_server_pin(os.environ["FG_PIN_SERVER_MASK"])
    if os.environ.get("FG_RT", "1") != "0":
        install()
    P.main()


if __name__ == "__main__":
    main()
