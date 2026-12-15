"""E40 proxy launcher: freshgate.proxy.main() for the conditions PT, PG, PA and PH (proxy.py is not changed).

python -B -m e040proxy --cond PT|PG|PA|PH --servers 5 --relay-only {0,1}
environment: FG_PIN_SERVER_MASK, FG_E040_NET_MASK (hex), and for PA / PH FG_RT_RELAY=127.0.0.1:<port>,
             FG_E040_R=<r ms>, FG_E040_WARM=<number of warm-up calls>

All conditions: the synthetic servers start through pinrun.py (e037proxy.install_server_pin, unchanged).
PT, PG: as E35 (e035proxy.py imported unchanged for the relay-only flag); the idle per-proxy registry process is also
    started through pinrun.py.
PA, PH: names in the freshgate.proxy module are replaced before main() runs:
    ProxyState       -> NetState: registry access through the shared registry behind the delay relay
    HostLink         -> RelayLink: a request goes to the relay with a fixed hold of r ms; the gate callback runs when the
                        answer arrives (no logical delay, no control message from the harness)
    anyio            -> the same module except open_process (e037proxy._AnyioShim: no per-proxy registry process)
  PA: E015_METHODS / make_gate_e015 also accept method "a" -> baselines.StatusGate (per-call signed status query). The
      logical clock stays where the block driver put it (61), as in PG.
  PH: assign_call_idx (first statement of the tools/call handler) also sets the proxy's logical clock to
      d + 1 + L * (idx + 1). Certificate idx is applied, epoch idx + 1 is required, so the unchanged P_fix gate DEFERs the
      call, fetches the latest certificate, verifies and applies it, re-evaluates and ALLOWs.
"""
import asyncio
import base64
import os
import sys
import traceback

from freshgate import proxy as P
from freshgate.baselines import StatusGate
from freshgate.link import HostLink

import e035proxy as E35
import e037proxy as E37
import pinrun

_BaseState = P.ProxyState
_base_make_gate = P.make_gate_e015
_base_assign = P.assign_call_idx


class Ctx:
    cond = None
    r_ms = 0
    warm = 0
    state = None


def _fatal(what):
    sys.stderr.write("e040proxy fatal: %s\n%s\n" % (what, traceback.format_exc()))
    sys.stderr.flush()
    os._exit(3)


class RelayLink(HostLink):
    def send(self, path, params, cb):
        st = Ctx.state
        no = len(st.req_idx)
        st.req_idx.append(st.cur_idx)
        tick = self.sched.now
        fut = st.reg.conn.request({"op": "get", "host": self.host, "no": no, "delta": Ctx.r_ms, "path": path,
                                   "params": dict(params or {}, _t=tick), "send_tick": tick})
        st.counts_req += 1
        task = asyncio.get_running_loop().create_task(st.on_response(fut, cb))
        st.tasks.add(task)
        task.add_done_callback(st.tasks.discard)
        return Ctx.r_ms


class NetRegistryClient(E37.RTRegistryClient):
    """As e037proxy ('reset' -> public key of the shared registry; 'log' -> no rows); 'log' also writes the per-call
    tallies of the gate log into the proxy counts."""

    async def call(self, req):
        st = Ctx.state
        if req["op"] == "log" and st is not None:
            st.counts["registry_requests"] = st.counts_req
            st.counts["e040"] = st.tally()
        return await E37.RTRegistryClient.call(self, req)


class NetState(_BaseState):
    def __init__(self, upstreams, origins, registry):
        _BaseState.__init__(self, upstreams, origins, NetRegistryClient(os.environ["FG_RT_RELAY"]))

    def reset(self, p, pk):
        Ctx.state = self
        self.cur_idx = -1
        self.req_idx = []          # request number -> call index (-1 = before the first call)
        self.counts_req = 0
        self.tasks = set()
        _BaseState.reset(self, p, pk)

    async def advance(self, t, cls):
        await _BaseState.advance(self, t, cls)
        while self.tasks:          # initial certificate of PH: applied before the block driver goes on
            await asyncio.gather(*list(self.tasks))

    async def on_response(self, fut, cb):
        try:
            d = await fut
            if not d.get("ok"):
                raise RuntimeError("registry answer: %r" % (d.get("error"),))
            cb(base64.b64decode(d["body"]))
        except Exception:  # noqa: BLE001 -- the block fails, the orchestrator records it
            _fatal("response")

    def tally(self):
        """Per measured call (index >= warm): number of queries, signature checks and DEFER verdicts (histograms)."""
        per = {}
        cur = None
        for row in self.log.rows:
            ev = row["ev"]
            if ev == "call":
                cur = row["idx"]
                per[cur] = [0, 0, 0]
            elif cur is not None:
                if ev == "query":
                    per[cur][0] += 1
                elif ev == "verify":
                    per[cur][1] += 1
                elif ev == "verdict" and row["verdict"] == "DEFER":
                    per[cur][2] += 1
        hist = [{}, {}, {}]
        for idx, v in per.items():
            if idx >= Ctx.warm:
                for h, n in zip(hist, v):
                    h[str(n)] = h.get(str(n), 0) + 1
        return {"queries_per_call": hist[0], "verifies_per_call": hist[1], "defers_per_call": hist[2],
                "req_idx": self.req_idx, "gate": type(self.gate).__name__, "clock": self.sched.now}


def _make_gate(method, host, cell, consts, sched, link, log, pk):
    if method == "a":
        return StatusGate(host, cell, consts, sched, link, log, pk)
    return _base_make_gate(method, host, cell, consts, sched, link, log, pk)


def _assign(counts, meta):
    idx = _base_assign(counts, meta)
    st = Ctx.state
    st.cur_idx = idx
    if Ctx.cond == "PH":
        g = st.gate
        st.sched.clock.now = g.d + 1 + g.L * (idx + 1)
    return idx


class _AnyioPinned(E37._AnyioShim):
    """PT / PG: anyio with the idle registry process started through pinrun.py."""

    async def open_process(self, command, **kw):
        import anyio
        cmd = pinrun.command(command[0], os.environ["FG_E040_NET_MASK"], command[3:], "registry_idle", module=command[2])
        return await anyio.open_process(cmd, **kw)


def install_net():
    P.ProxyState = NetState
    P.HostLink = RelayLink
    P.anyio = E37._AnyioShim()
    P.E015_METHODS = tuple(P.E015_METHODS) + ("a",)
    P.make_gate_e015 = _make_gate
    P.assign_call_idx = _assign


def main():
    i = sys.argv.index("--cond")
    Ctx.cond = sys.argv[i + 1]
    del sys.argv[i:i + 2]
    relay_only = E35._parse()
    E37.install_server_pin(os.environ["FG_PIN_SERVER_MASK"])
    if Ctx.cond in ("PA", "PH"):
        Ctx.r_ms = int(os.environ["FG_E040_R"])
        Ctx.warm = int(os.environ["FG_E040_WARM"])
        install_net()
    else:
        P.anyio = _AnyioPinned()
        if relay_only:
            E35._install_relay_only()
    P.main()


if __name__ == "__main__":
    main()
