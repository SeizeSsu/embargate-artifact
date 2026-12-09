"""K3 transparent MCP proxy over stdio (P, P_od, P_q; README E8-18).

python -m freshgate.proxy --servers 5
Host side : an unmodified mcp ClientSession talks MCP over this process's stdin/stdout.
Upstream  : N synthetic server processes (freshgate.synth_proc, stdio MCP) and the registry
            process (freshgate.registry_proc, JSON lines). The proxy aggregates the upstream
            tools under '<origin>__<name>' (tool names must be unique towards the host).
tools/list: lists every upstream (forwarding the proxy's logical time in `_meta`), records
            exposed[name] = (origin, upstream name, h) with h = H(canon(upstream Tool restricted to the
            6 hash fields)) -- the definition the proxy last delivered to the host (design 4-2 note).
tools/call: CallGate (K1 core.EpochGate, the same code as the other modes) decides; ALLOW ->
            forwarded upstream unchanged; REJECT -> error result; DEFER -> the response waits.
Control (test driver only): freshgate/reset {method, cell, consts, seed, host},
            freshgate/advance {t, cls, n_calls}: run the proxy's own events strictly before
            (t, cls) and set the clock to t; first waits until n_calls tools/call requests have
            been submitted to the gate (deterministic order, E8-18). freshgate/log: K8 rows.
            Call index (P7-E009b, defect F-1 fix; merged here by P7-E019, B06 3절 P0 ③): the proxy numbers
            tools/call requests itself in arrival order (assign_call_idx). A test-driver key
            _meta["io.freshgate/call"], if present, is only compared (counts seq_key_present / seq_key_mismatch).
"""
import argparse
import base64
import heapq
import json
import os
import sys

import anyio
import mcp_types as types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.lowlevel.server import Server
from mcp.server.stdio import stdio_server

from . import canon
from .core import ALLOW, CallCtx, EpochGate
from .e015 import E015_METHODS, make_gate_e015          # P7-E015 (README E15-02)
from .ctl import CALL_META, NOW_META, CtlParams, CtlResult, ResetRequest, ctl
from .evlog import EventLog
from .link import HostLink
from .sched import Scheduler

SEP = "__"


def assign_call_idx(counts, meta):    # P7-E019: copied unchanged from P7-E009b proxy.py 45-62 (F-1 fix)
    """P7-E009b F-1 fix: the call index is the proxy's own arrival counter (0, 1, 2, ... since the
    last freshgate/reset; the same origin as the P7-E009 relay counter). counts["calls"] is the
    counter. A present _meta[CALL_META] is never used as the index; it is compared only, and
    counts["seq_key_present"] / counts["seq_key_mismatch"] record the comparison."""
    idx = counts["calls"]
    counts["calls"] = idx + 1
    if meta and CALL_META in meta:
        counts["seq_key_present"] = counts.get("seq_key_present", 0) + 1
        try:
            other = int(meta[CALL_META])
        except (TypeError, ValueError):
            other = None
        if other != idx:
            counts["seq_key_mismatch"] = counts.get("seq_key_mismatch", 0) + 1
    return idx


class RegistryPipe:
    def __init__(self, proc):
        self.proc = proc
        self.buf = b""
        self.lock = anyio.Lock()

    async def call(self, req):
        async with self.lock:
            await self.proc.stdin.send(json.dumps(req, separators=(",", ":")).encode("utf-8") + b"\n")
            while b"\n" not in self.buf:
                chunk = await self.proc.stdout.receive()
                if not chunk:
                    raise RuntimeError("registry process closed")
                self.buf += chunk
            line, self.buf = self.buf.split(b"\n", 1)
            return json.loads(line)


class ProxyState:
    def __init__(self, upstreams, origins, registry):
        self.up = upstreams
        self.origins = origins
        self.reg = registry
        self.gate = None
        self.exposed = {}
        self.submitted = 0
        self.submitted_ev = anyio.Event()
        self.queue = []

    def reset(self, p, pk):
        self.sched = Scheduler()
        self.log = EventLog(self.sched.clock)
        self.host = p["host"]
        link = HostLink(p["host"], p["seed"], p["cell"], self.sched, None, self.log)
        link.pending = self.queue
        self.queue.clear()
        if p["method"] in E015_METHODS:                  # P7-E015: P_fix / e / e_rx0
            self.gate = make_gate_e015(p["method"], p["host"], p["cell"], p["consts"], self.sched, link, self.log, pk)
        else:
            mode = "on_demand" if p["method"] == "P_od" else "periodic"
            self.gate = EpochGate(p["host"], p["cell"], p["consts"], self.sched, link, self.log, pk, mode)
        self.gate.start()
        self.exposed = {}
        self.submitted = 0
        self.counts = {"lists": 0, "calls": 0, "forwarded": 0, "registry_requests": 0,
                       "seq_key_present": 0, "seq_key_mismatch": 0}    # P7-E019: as P7-E009b 104-105

    async def flush(self):
        while self.queue:
            path, params, t_arr, cb = self.queue.pop(0)
            r = await self.reg.call({"op": "get", "t": self.sched.now, "path": path, "params": params})
            self.counts["registry_requests"] += 1
            self.sched.at(t_arr, 3, cb, base64.b64decode(r["body"]))

    async def advance(self, t, cls):
        q = self.sched._q
        while q and (q[0][0], q[0][1]) < (t, cls):
            tt, _c, _n, fn, args = heapq.heappop(q)
            self.sched.clock.now = tt
            fn(*args)
            await self.flush()
        if t > self.sched.clock.now:
            self.sched.clock.now = t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--servers", type=int, default=5)
    a = ap.parse_args()
    env = dict(os.environ)

    async def run():
        from contextlib import AsyncExitStack
        async with AsyncExitStack() as stack:
            ups = []
            origins = []
            for j in range(a.servers):
                prm = StdioServerParameters(command=sys.executable, args=["-m", "freshgate.synth_proc", "--server", str(j)],
                                            env=env)
                r, w = await stack.enter_async_context(stdio_client(prm, errlog=sys.stderr))
                s = await stack.enter_async_context(ClientSession(r, w))
                await s.initialize()
                ups.append(s)
                origins.append("synthetic-%d" % j)
            proc = await anyio.open_process([sys.executable, "-m", "freshgate.registry_proc"], env=env,
                                            stderr=sys.stderr)
            stack.push_async_callback(proc.aclose)
            st = ProxyState(ups, origins, RegistryPipe(proc))

            async def on_reset(ctx, params):
                p = params.payload
                r = await st.reg.call({"op": "reset", "method": p["method"], "cell": p["cell"], "seed": p["seed"],
                                       "W": p["W"], "g": p["cell"]["g"]})
                for s in ups:
                    await ctl(s, ResetRequest, {"seed": p["seed"], "W": p["W"], "g": p["cell"]["g"]})
                st.reset(p, base64.b64decode(r["pk"]))
                return CtlResult(payload={"ok": True})

            async def on_advance(ctx, params):
                p = params.payload
                while st.submitted < p["n_calls"]:
                    await st.submitted_ev.wait()
                await st.advance(p["t"], p["cls"])
                return CtlResult(payload={"now": st.sched.clock.now})

            async def on_log(ctx, params):
                reg = await st.reg.call({"op": "log"})
                return CtlResult(payload={"rows": st.log.rows, "registry_rows": reg["rows"],
                                          "registry_requests": reg["requests"], "counts": st.counts})

            async def on_list_tools(ctx, params):
                st.counts["lists"] += 1
                t = st.sched.clock.now
                results = [None] * len(ups)

                async def one(j):
                    results[j] = await ups[j].list_tools(params=types.PaginatedRequestParams(_meta={NOW_META: t}))

                async with anyio.create_task_group() as tg:
                    for j in range(len(ups)):
                        tg.start_soon(one, j)
                tools = []
                exposed = {}
                for j, res in enumerate(results):
                    for tool in res.tools:
                        d = tool.model_dump(mode="json", by_alias=True, exclude_none=True)
                        name = origins[j] + SEP + tool.name
                        exposed[name] = (j, tool.name, canon.def_hash(d))
                        d2 = dict(d)
                        d2["name"] = name
                        tools.append(types.Tool.model_validate(d2))
                st.exposed = exposed
                return types.ListToolsResult(tools=tools)

            async def on_call_tool(ctx, params):
                idx = assign_call_idx(st.counts, params.meta)    # P7-E019: P7-E009b F-1 fix (was counts += 1 and _meta key)
                j, uname, h = st.exposed[params.name]
                decided = anyio.Event()
                box = {}

                def on_final(verdict, reason):
                    box["v"] = (verdict, reason)
                    decided.set()

                st.log.ev("call", host=st.host, idx=idx, h=h, origin=origins[j], name=uname,
                          call_t=st.sched.clock.now)
                st.gate.submit(CallCtx(st.host, idx, st.sched.clock.now, origins[j], uname, h, None, on_final))
                await st.flush()
                st.submitted += 1
                ev, st.submitted_ev = st.submitted_ev, anyio.Event()
                ev.set()
                await decided.wait()
                verdict, reason = box["v"]
                if verdict == ALLOW:
                    st.counts["forwarded"] += 1
                    return await ups[j].call_tool(uname, params.arguments)
                return types.CallToolResult(content=[types.TextContent(type="text", text="freshgate: %s (%s)" % (verdict, reason))],
                                            is_error=True)

            srv = Server("freshgate-proxy", version="0.1.0", on_list_tools=on_list_tools, on_call_tool=on_call_tool)
            srv.add_request_handler("freshgate/reset", CtlParams, on_reset)
            srv.add_request_handler("freshgate/advance", CtlParams, on_advance)
            srv.add_request_handler("freshgate/log", CtlParams, on_log)
            async with stdio_server() as (r, w):
                await srv.run(r, w, srv.create_initialization_options())

    anyio.run(run)


if __name__ == "__main__":
    main()
