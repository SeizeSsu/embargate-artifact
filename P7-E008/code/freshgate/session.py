"""K2 SDK middleware: GatedClientSession wraps the official mcp 2.3.0 ClientSession (README E8-10).

list_tools(): forwards tools/list, then records for every returned Tool the definition hash
  h = H(canon(Tool restricted to the 6 hash fields)) of exactly the object the host received
  (Alg.4 exposed[session][name]) and the passport the server presented in `_meta`.
call_tool(name, args): builds the call context from the last exposed definition of `name`,
  submits it to the K1/K5 gate and waits for the final verdict; ALLOW -> forwards tools/call
  through the wrapped session; REJECT -> returns an error CallToolResult without contacting
  the server. With anyio's task_status the gate decision for the call's own tick is taken
  before call_tool yields (deterministic order).
"""
import anyio
import mcp_types as types

from . import canon
from .core import ALLOW, CallCtx
from .servers import PASSPORT_META


class GatedClientSession:
    def __init__(self, session, origin, host, gate, clock):
        self.session = session
        self.origin = origin
        self.host = host
        self.gate = gate
        self.clock = clock
        self.exposed = {}
        self.n_list = 0
        self.n_forward = 0

    async def initialize(self):
        return await self.session.initialize()

    async def list_tools(self):
        res = await self.session.list_tools()
        self.n_list += 1
        exp = {}
        for tool in res.tools:
            d = tool.model_dump(mode="json", by_alias=True, exclude_none=True)
            meta = d.get("_meta") or {}
            exp[tool.name] = (canon.def_hash(d), meta.get(PASSPORT_META))
        self.exposed = exp
        return res

    async def call_tool(self, name, arguments=None, *, call_idx, on_decided=None, on_done=None,
                        task_status=anyio.TASK_STATUS_IGNORED):
        h, passport = self.exposed[name]
        decided = anyio.Event()
        box = {}

        def on_final(verdict, reason):
            box["v"] = (verdict, reason)
            decided.set()
            if on_decided is not None:
                on_decided(self.host, call_idx)

        self.gate.submit(CallCtx(self.host, call_idx, self.clock.now, self.origin, name, h, passport, on_final))
        task_status.started(h)
        await decided.wait()
        verdict, reason = box["v"]
        if verdict == ALLOW:
            self.n_forward += 1
            try:
                res = await self.session.call_tool(name, arguments)
                out = (True, bool(getattr(res, "is_error", False)), None)
            except Exception as exc:          # recorded, never hidden (forward_err)
                res = None
                out = (False, None, "%s: %s" % (type(exc).__name__, str(exc)[:200]))
        else:
            res = types.CallToolResult(content=[types.TextContent(type="text", text="freshgate: %s (%s)" % (verdict, reason))],
                                       is_error=True)
            out = None
        if on_done is not None:
            on_done(self.host, call_idx, out)
        return res
