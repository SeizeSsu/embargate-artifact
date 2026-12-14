"""K6 synthetic mutating server as its own stdio MCP server process (proxy mode upstream).

python -m freshgate.synth_proc --server j
freshgate/reset {seed, g, W}: rebuild the script (same generator, same seed) for server j.
tools/list: definitions of server j's tools current at the logical time in `_meta[NOW_META]`
(the time the proxy forwards); tools/call: fixed text. stderr only for diagnostics.
"""
import argparse

import anyio
import mcp_types as types
from mcp.server.lowlevel.server import Server
from mcp.server.stdio import stdio_server

from .catalog import Catalog, synthetic_profile
from .ctl import NOW_META, CtlParams, CtlResult
from .script import Script

STATE = {"cat": None, "lists": 0, "calls": 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", type=int, required=True)
    a = ap.parse_args()
    j = a.server

    async def on_list_tools(ctx, params):
        STATE["lists"] += 1
        t = int((params.meta or {})[NOW_META])
        tools = [types.Tool.model_validate(dict(tool)) for _v, tool in STATE["cat"].served_tools(j, t)]
        return types.ListToolsResult(tools=tools)

    async def on_call_tool(ctx, params):
        STATE["calls"] += 1
        return types.CallToolResult(content=[types.TextContent(type="text", text="ok %s" % params.name)])

    async def on_reset(ctx, params):
        p = params.payload
        sc = Script(p["seed"], p["W"], p["g"])
        STATE["cat"] = Catalog([synthetic_profile(i) for i in range(sc.n_servers)], sc)
        out = {"lists": STATE["lists"], "calls": STATE["calls"]}
        STATE["lists"] = STATE["calls"] = 0
        return CtlResult(payload=out)

    srv = Server("freshgate-synthetic-%d" % j, version="0.1.0", on_list_tools=on_list_tools, on_call_tool=on_call_tool)
    srv.add_request_handler("freshgate/reset", CtlParams, on_reset)

    async def run():
        async with stdio_server() as (r, w):
            await srv.run(r, w, srv.create_initialization_options())

    anyio.run(run)


if __name__ == "__main__":
    main()
