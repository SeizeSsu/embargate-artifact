"""P7-E009 one run: one framework configuration, one mode (proxy | direct), one seed, one repeat.

Runs inside the framework's own venv (openai_agents / pydantic_ai: P7-E008 _env/venv; langchain:
_env/venv_lc). Host-side code is the P7-E001 driver (code/targets.py, same observation points, same
call path, same argument rule); the only differences (README E9-05, E9-06):
  * the stdio command is the E009 relay (shim.py) instead of the E001 probe server = connection address;
  * the tool called is the script tool chosen for the run ('<origin>__<name>') instead of 'probe';
  * the logical clock is advanced by this driver over the relay's loopback control socket between
    calls (freshgate/advance), never through the framework objects.
No framework object is patched, wrapped or subclassed. No LLM is called.

Usage: python -B drive_one.py --spec spec.json   (prints one line 'RESULT_JSON {...}')

P7-E019 (01_B06_사전등록.md v1.4 3절, allowed changes 1-4; changed lines carry "P7-E019"):
  1. spec["calls"] = [[t_k, tool_name_k]]; scenario() walks this list and passes the name to observe / call.
  2. the three frameworks' observe / call take the tool name (langchain: load_mcp_tools once, name -> tool dict).
  3. arguments: every `required` property of the observed schema gets a fixed value by type
     (string "k<k>-v<version>", integer 0, number 0, boolean false, other null).
  4. TimeoutError of the final wait_for is caught: unfinished tasks are cancelled, freshgate/log is read,
     calls without a framework result are returned with result None (category D) and "liveness_guard": true.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import traceback

VER_RE = re.compile(r"\[freshgate script revision v(\d+)\]")


def _version(desc):
    m = VER_RE.search(desc or "")
    return int(m.group(1)) if m else None


def _props(schema):
    if schema is None:
        return []
    if hasattr(schema, "model_json_schema"):
        schema = schema.model_json_schema()
    if isinstance(schema, str):
        schema = json.loads(schema)
    return sorted((schema or {}).get("properties", {}).keys())


def _schema_dict(schema):                                                   # P7-E019 (allowed change 3)
    if schema is None:                                                      # P7-E019
        return {}                                                           # P7-E019
    if hasattr(schema, "model_json_schema"):                                # P7-E019
        schema = schema.model_json_schema()                                 # P7-E019
    if isinstance(schema, str):                                             # P7-E019
        schema = json.loads(schema)                                         # P7-E019
    return schema or {}                                                     # P7-E019


def _args(schema, k, ver):                                                  # P7-E019 (allowed change 3)
    sd = _schema_dict(schema)                                               # P7-E019
    props = sd.get("properties", {}) or {}                                  # P7-E019
    out = {}                                                                # P7-E019
    for name in sd.get("required", []) or []:                               # P7-E019
        typ = (props.get(name) or {}).get("type")                           # P7-E019
        if typ == "string":                                                 # P7-E019
            out[name] = "k%d-v%s" % (k, "init" if ver is None else ver)     # P7-E019
        elif typ in ("integer", "number"):                                  # P7-E019
            out[name] = 0                                                   # P7-E019
        elif typ == "boolean":                                              # P7-E019
            out[name] = False                                               # P7-E019
        else:                                                               # P7-E019
            out[name] = None                                                # P7-E019
    return out                                                              # P7-E019


class Ctl:
    """Loopback JSON-lines control channel to the relay (test driver only)."""

    def __init__(self):
        self.conn = asyncio.get_running_loop().create_future()
        self.server = None

    async def start(self):
        async def on_conn(reader, writer):
            if not self.conn.done():
                self.conn.set_result((reader, writer))
        self.server = await asyncio.start_server(on_conn, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def call(self, method, payload):
        reader, writer = await self.conn
        writer.write((json.dumps({"method": method, "payload": payload}) + "\n").encode("utf-8"))
        await writer.drain()
        line = await reader.readline()
        msg = json.loads(line)
        if "error" in msg:
            raise RuntimeError("ctl %s error: %s" % (method, msg["error"]))
        return msg["result"].get("payload", {})


async def scenario(spec, ctl, observe, call):
    """Logical-clock schedule fixed in config (README E9-03): reset, then for call k advance to t_k,
    observe the definition the framework would hand to the model, call with arguments built from it."""
    await ctl.call("freshgate/reset", spec["reset"])
    rows = []
    tasks = []
    results = {}

    async def call_task(k, name, args):                                     # P7-E019: + name
        try:
            results[k] = await call(name, args)                             # P7-E019: + name
        except Exception as exc:  # error results of some frameworks arrive as exceptions
            results[k] = {"exception": "%s: %s" % (type(exc).__name__, str(exc)[:300])}

    for k, (t, name) in enumerate(spec["calls"], start=1):                  # P7-E019 (change 1): calls list
        await ctl.call("freshgate/advance", {"t": t, "cls": 5, "n_calls": k - 1})
        desc, schema = await observe(name)                                  # P7-E019: + name
        ver = _version(desc)
        props = _props(schema)
        args = _args(schema, k, ver)                                        # P7-E019 (change 3): required-property rule
        rows.append({"k": k, "t": t, "name": name, "obs_version": ver, "obs_desc": desc, "obs_props": props,   # P7-E019: + name
                     "sent_keys": sorted(args)})
        tasks.append(asyncio.create_task(call_task(k, name, args)))         # P7-E019: + name
        await asyncio.sleep(0)
    await ctl.call("freshgate/advance", {"t": 10 ** 12, "cls": 99, "n_calls": len(spec["calls"])})   # P7-E019: calls
    guard = False                                                           # P7-E019 (change 4)
    try:                                                                    # P7-E019 (change 4)
        await asyncio.wait_for(asyncio.gather(*tasks), timeout=spec["liveness_timeout_s"])
    except asyncio.TimeoutError:                                            # P7-E019 (change 4): liveness guard only
        guard = True                                                        # P7-E019
        for tk in tasks:                                                    # P7-E019
            if not tk.done():                                               # P7-E019
                tk.cancel()                                                 # P7-E019
        await asyncio.gather(*tasks, return_exceptions=True)                # P7-E019
    log = await ctl.call("freshgate/log", {})
    log["liveness_guard"] = guard                                           # P7-E019 (change 4)
    for r in rows:
        r["result"] = results.get(r["k"])                                   # P7-E019: None = no framework result (D)
    return rows, log


def _res_openai(res):
    txt = " ".join(getattr(c, "text", "") for c in (res.content or []))
    return {"is_error": bool(getattr(res, "isError", getattr(res, "is_error", False))), "text": txt[:300]}


async def openai_agents(spec, ctl, cmd, cache_tools_list):
    from agents import Agent, RunContextWrapper
    from agents.mcp import MCPServerStdio

    server = MCPServerStdio(params={"command": cmd[0], "args": cmd[1:]}, cache_tools_list=cache_tools_list)
    async with server:
        agent = Agent(name="p7e009", mcp_servers=[server])
        rc = RunContextWrapper(context=None)

        async def observe(name):                                            # P7-E019 (change 2): + name
            # Agent.get_mcp_tools = the step the Runner uses to build the model's tool list each turn
            tools = await agent.get_mcp_tools(rc)
            t = [x for x in tools if x.name == name][0]
            return t.description, t.params_json_schema

        async def call(name, args):                                         # P7-E019 (change 2): + name
            return _res_openai(await server.call_tool(name, args))

        return await scenario(spec, ctl, observe, call)


async def langchain(spec, ctl, cmd):
    from langchain_mcp_adapters.tools import load_mcp_tools
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    async with stdio_client(StdioServerParameters(command=cmd[0], args=cmd[1:])) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            holder = {}

            async def observe(name):                                        # P7-E019 (change 2): + name
                if "t" not in holder:
                    # load_mcp_tools once (P7-E001): tool objects handed to the agent/model
                    tools = await load_mcp_tools(session)
                    holder["t"] = {x.name: x for x in tools}                # P7-E019: name -> tool, loaded once
                t = holder["t"][name]                                       # P7-E019
                return t.description, t.args_schema

            async def call(name, args):                                     # P7-E019 (change 2): + name
                out = await holder["t"][name].ainvoke(args)                 # P7-E019
                return {"repr": repr(out)[:300]}

            return await scenario(spec, ctl, observe, call)


async def pydantic_ai(spec, ctl, cmd):
    from fastmcp.client.transports import StdioTransport
    from pydantic_ai.mcp import MCPToolset

    ts = MCPToolset(StdioTransport(command=cmd[0], args=cmd[1:]))
    async with ts:
        async def observe(name):                                            # P7-E019 (change 2): + name
            # MCPToolset.get_tools() builds the model's ToolDefinitions from list_tools()
            tools = await ts.list_tools()
            t = [x for x in tools if x.name == name][0]
            return t.description, t.input_schema

        async def call(name, args):                                         # P7-E019 (change 2): + name
            res = await ts.client.call_tool(name, args)
            return _res_openai(res)

        return await scenario(spec, ctl, observe, call)


async def amain(spec):
    ctl = Ctl()
    port = await ctl.start()
    hub_cmd = [spec["server_python"], "-B", spec["shim"], "--mode", spec["mode"], "--ctl-port", str(port),
               "--code", spec["code"], "--traffic", spec["traffic"], "--stderr", spec["child_stderr"],
               "--ready-file", spec["ready_file"], "--expect-descendants", str(spec["expect_descendants"]),
               "--ready-margin-s", str(spec["ready_margin_s"]), "--ready-limit-s", str(spec["ready_limit_s"]),
               "--inject-seq", str(spec["shim_inject_seq"]), "--stats", spec["shim_stats"]]
    hub_err = open(spec["hub_stderr"], "w", encoding="utf-8")
    hub = await asyncio.create_subprocess_exec(*hub_cmd, stdin=asyncio.subprocess.DEVNULL,
                                               stdout=asyncio.subprocess.DEVNULL, stderr=hub_err)
    try:
        reader, _w = await asyncio.wait_for(ctl.conn, timeout=spec["ready_limit_s"] + 30)
        ready = json.loads(await asyncio.wait_for(reader.readline(), timeout=spec["ready_limit_s"] + 30))
        # the framework's stdio command = the connector (connection address only)
        cmd = [spec["server_python"], "-B", spec["connector"], "--port", str(ready["data_port"])]
        tgt = spec["target"]
        if tgt == "openai_agents":
            rows, log = await openai_agents(spec, ctl, cmd, bool(spec["cache_tools_list"]))
        elif tgt == "langchain":
            rows, log = await langchain(spec, ctl, cmd)
        elif tgt == "pydantic_ai":
            rows, log = await pydantic_ai(spec, ctl, cmd)
        else:
            raise ValueError(tgt)
        relay_close = False
        try:
            await asyncio.wait_for(asyncio.shield(hub.wait()), timeout=3)
        except asyncio.TimeoutError:
            relay_close = True
            await ctl.call("relay/close", {})
        await asyncio.wait_for(hub.wait(), timeout=60)
        return rows, log, {"ready": ready, "hub_rc": hub.returncode, "relay_close": relay_close}
    finally:
        if hub.returncode is None:
            hub.kill()
        ctl.server.close()
        hub_err.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    a = ap.parse_args()
    with open(a.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    try:
        rows, log, hub = asyncio.run(amain(spec))
        print("RESULT_JSON " + json.dumps({"ok": True, "rows": rows, "log": log, "hub": hub}), flush=True)
    except BaseException as exc:  # noqa: BLE001 -- report everything, the orchestrator records it
        tb = traceback.format_exc()
        print("RESULT_JSON " + json.dumps({"ok": False, "error": "%s: %s" % (type(exc).__name__, str(exc)[:500]),
                                           "traceback": tb}), flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
