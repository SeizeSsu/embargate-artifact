"""P7-E009 'no proxy' server side (README E9-07): the same five synthetic servers' tools, without a gate.

One stdio MCP server process (mcp 2.3.0 low-level Server, like freshgate.synth_proc) that serves the
tools of all five synthetic servers under the proxy's names '<origin>__<name>' with the definitions
current at the logical time (freshgate.catalog.Catalog.served_tools, same script, same seed).
It mirrors what the host would reach without the proxy: every tools/call is executed (= allowed) at
the logical time it arrives. Rows use the K8 event names of the proxy log (call / verdict) so that the
same metric code reads both modes; the host-basis hash h is the hash of the definition this process
last delivered to the host for that name (the proxy's 'exposed' rule, design 4-2 note).
Control (test driver only): freshgate/reset {seed, W, g}, freshgate/advance {t, n_calls},
freshgate/log. No wall-clock value is used.
P7-E009b: the call index comes from freshgate.proxy.assign_call_idx (the same F-1 fix as the proxy:
own arrival counter; a present _meta["io.freshgate/call"] is compared only).
"""
import argparse

import anyio
import mcp_types as types
from mcp.server.lowlevel.server import Server
from mcp.server.stdio import stdio_server

from freshgate import canon
from freshgate.catalog import Catalog, synthetic_profile
from freshgate.ctl import CtlParams, CtlResult
from freshgate.proxy import assign_call_idx
from freshgate.script import Script

SEP = "__"


class St:
    cat = None
    now = 0
    rows = []
    exposed = {}
    submitted = 0
    ev = None
    counts = {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ready-file", required=True)
    a = ap.parse_args()
    st = St()
    st.ev = anyio.Event()

    async def on_reset(ctx, params):
        p = params.payload
        sc = Script(p["seed"], p["W"], p["cell"]["g"])
        st.cat = Catalog([synthetic_profile(i) for i in range(sc.n_servers)], sc)
        st.now = 0
        st.rows = []
        st.exposed = {}
        st.submitted = 0
        st.host = p["host"]
        st.counts = {"lists": 0, "calls": 0, "forwarded": 0, "seq_key_present": 0, "seq_key_mismatch": 0}
        return CtlResult(payload={"ok": True})

    async def on_advance(ctx, params):
        p = params.payload
        while st.submitted < p["n_calls"]:
            await st.ev.wait()
        if p["t"] > st.now:
            st.now = p["t"]
        return CtlResult(payload={"now": st.now})

    async def on_log(ctx, params):
        return CtlResult(payload={"rows": st.rows, "registry_rows": [], "registry_requests": 0,
                                  "counts": st.counts})

    async def on_list_tools(ctx, params):
        st.counts["lists"] += 1
        tools = []
        exposed = {}
        for j, prof in enumerate(st.cat.profiles):
            for _v, tool in st.cat.served_tools(j, st.now):
                d = types.Tool.model_validate(dict(tool)).model_dump(mode="json", by_alias=True, exclude_none=True)
                name = prof["origin"] + SEP + d["name"]
                exposed[name] = (prof["origin"], d["name"], canon.def_hash(d))
                d2 = dict(d)
                d2["name"] = name
                tools.append(types.Tool.model_validate(d2))
        st.exposed = exposed
        return types.ListToolsResult(tools=tools)

    async def on_call_tool(ctx, params):
        idx = assign_call_idx(st.counts, params.meta)
        origin, uname, h = st.exposed[params.name]
        st.rows.append({"t": st.now, "ev": "call", "host": st.host, "idx": idx, "h": h, "origin": origin,
                        "name": uname, "call_t": st.now})
        st.rows.append({"t": st.now, "ev": "verdict", "host": st.host, "idx": idx, "verdict": "ALLOW",
                        "reason": None})
        st.counts["forwarded"] += 1
        st.submitted += 1
        ev, st.ev = st.ev, anyio.Event()
        ev.set()
        return types.CallToolResult(content=[types.TextContent(type="text", text="ok %s" % uname)])

    srv = Server("freshgate-direct-e009", version="0.1.0", on_list_tools=on_list_tools, on_call_tool=on_call_tool)
    srv.add_request_handler("freshgate/reset", CtlParams, on_reset)
    srv.add_request_handler("freshgate/advance", CtlParams, on_advance)
    srv.add_request_handler("freshgate/log", CtlParams, on_log)

    async def run():
        async with stdio_server() as (r, w):
            with open(a.ready_file, "w", encoding="utf-8") as fh:   # liveness signal for the relay hub
                fh.write("ready\n")
            await srv.run(r, w, srv.create_initialization_options())

    anyio.run(run)


if __name__ == "__main__":
    main()
