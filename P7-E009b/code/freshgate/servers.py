"""K6 test servers (README E8-05, E8-17).

1. Synthetic mutating server (P7-E001 probe_server.py style, extended to 4 tools and a scripted
   version timeline): tools/list returns, for each of its tools, the definition of the version
   the script says is current at the logical time; tools/call returns a fixed text.
2. Definition shim in front of an official reference server (filesystem, memory, everything,
   git; started as their own stdio processes): tools/list returns the reference server's real
   Tool objects (fetched once over stdio at start-up) with the script's description revisions;
   tools/call is forwarded unchanged (fixed safe arguments chosen by the harness) to the real
   server over stdio and its result is returned unchanged.
Both are mcp 2.3.0 lowlevel `Server`s. Passports (c2, d) that the server presents are attached
to each Tool as `_meta["io.freshgate/passport"]` (outside the hash, E8-04).
The logical time comes from the injected Clock (the server never reads the wall clock).
"""
import os
from contextlib import AsyncExitStack

import mcp_types as types
from mcp.server.lowlevel.server import Server

PASSPORT_META = "io.freshgate/passport"

REFERENCE = {
    # origin: (launcher, tool slots [(name, args)])
    "filesystem": ("node", [("list_allowed_directories", {}), ("list_directory", {"path": "{fsroot}"}),
                            ("read_text_file", {"path": "{fsroot}/a.txt"}), ("get_file_info", {"path": "{fsroot}/a.txt"})]),
    "memory": ("node", [("read_graph", {}), ("search_nodes", {"query": "p7e008"}), ("open_nodes", {"names": ["p7e008"]}),
                        ("create_entities", {"entities": [{"name": "p7e008", "entityType": "probe",
                                                           "observations": ["replay"]}]})]),
    "everything": ("node", [("echo", {"message": "p7e008"}), ("get-sum", {"a": 1, "b": 2}),
                            ("get-annotated-message", {"messageType": "success"}), ("get-tiny-image", {})]),
    "git": ("python", [("git_status", {"repo_path": "{repo}"}), ("git_log", {"repo_path": "{repo}", "max_count": 1}),
                       ("git_branch", {"repo_path": "{repo}", "branch_type": "local"}),
                       ("git_show", {"repo_path": "{repo}", "revision": "HEAD"})]),
}
REFERENCE_ORDER = ["filesystem", "memory", "everything", "git"]   # servers 0..3; server 4 = synthetic


def _fill(obj, paths):
    if isinstance(obj, str):
        return obj.format(**paths)
    if isinstance(obj, list):
        return [_fill(x, paths) for x in obj]
    if isinstance(obj, dict):
        return {k: _fill(v, paths) for k, v in obj.items()}
    return obj


def server_params(origin, env_dir, sandbox):
    from mcp import StdioServerParameters
    py = os.path.join(env_dir, "venv", "Scripts", "python.exe")
    nm = os.path.join(env_dir, "node", "node_modules", "@modelcontextprotocol")
    env = dict(os.environ)
    env["MEMORY_FILE_PATH"] = os.path.join(sandbox, "memory.jsonl")
    if origin == "filesystem":
        return StdioServerParameters(command="node", args=[os.path.join(nm, "server-filesystem", "dist", "index.js"),
                                                           os.path.join(sandbox, "fsroot")], env=env)
    if origin == "memory":
        return StdioServerParameters(command="node", args=[os.path.join(nm, "server-memory", "dist", "index.js")], env=env)
    if origin == "everything":
        return StdioServerParameters(command="node", args=[os.path.join(nm, "server-everything", "dist", "index.js"),
                                                           "stdio"], env=env)
    if origin == "git":
        return StdioServerParameters(command=py, args=["-m", "mcp_server_git", "--repository",
                                                       os.path.join(sandbox, "repo")], env=env)
    raise KeyError(origin)


class ReferenceServers:
    """Persistent stdio sessions to the official reference servers (one process each)."""

    def __init__(self, env_dir, sandbox, errlog, origins=None):
        self.origins = [o for o in REFERENCE_ORDER if origins is None or o in origins]
        self.env_dir = env_dir
        self.sandbox = sandbox
        self.errlog = errlog
        self.sessions = {}
        self.info = {}
        self.stack = AsyncExitStack()

    async def __aenter__(self):
        from mcp import ClientSession
        from mcp.client.stdio import stdio_client
        for origin in self.origins:
            r, w = await self.stack.enter_async_context(
                stdio_client(server_params(origin, self.env_dir, self.sandbox), errlog=self.errlog))
            s = await self.stack.enter_async_context(ClientSession(r, w))
            ir = await s.initialize()
            self.sessions[origin] = s
            self.info[origin] = {"name": ir.server_info.name, "version": ir.server_info.version,
                                 "protocol": ir.protocol_version}
        return self

    async def __aexit__(self, *exc):
        await self.stack.aclose()

    async def profile(self, origin):
        """Server profile for catalog.Catalog: the real Tool objects of the 4 chosen tools."""
        _launcher, slots = REFERENCE[origin]
        res = await self.sessions[origin].list_tools()
        by_name = {t.name: t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in res.tools}
        paths = {"fsroot": os.path.join(self.sandbox, "fsroot").replace("\\", "/"),
                 "repo": os.path.join(self.sandbox, "repo")}
        out = []
        for name, args in slots:
            tool = dict(by_name[name])
            tool.pop("_meta", None)
            out.append({"tool": tool, "args": _fill(args, paths)})
        return {"origin": origin, "kind": "reference", "slots": out}


def build_server(j, catalog, clock, registry, upstream=None):
    """In-process MCP server for script server j. upstream: a ClientSession to the real server, or None."""
    origin = catalog.origin(j)
    stats = {"list": 0, "call": 0, "forwarded": 0}

    async def on_list_tools(ctx, params):
        stats["list"] += 1
        tools = []
        for v, tool in catalog.served_tools(j, clock.now):
            d = dict(tool)
            pp = registry.presented_passport(v)
            if pp is not None:
                d["_meta"] = {PASSPORT_META: pp}
            tools.append(types.Tool.model_validate(d))
        return types.ListToolsResult(tools=tools)

    async def on_call_tool(ctx, params):
        stats["call"] += 1
        if upstream is None:
            return types.CallToolResult(content=[types.TextContent(type="text", text="ok %s" % params.name)])
        stats["forwarded"] += 1
        return await upstream.call_tool(params.name, params.arguments)

    srv = Server("freshgate-%s" % origin, version="0.1.0", on_list_tools=on_list_tools, on_call_tool=on_call_tool)
    srv.freshgate_stats = stats
    return srv


def make_sandbox(path):
    """Deterministic sandbox for the reference servers: fsroot/a.txt, a one-commit git repo,
    and the memory server's file (README E8-17). Created fresh by run.py in a temp folder."""
    import subprocess
    os.makedirs(os.path.join(path, "fsroot"), exist_ok=True)
    with open(os.path.join(path, "fsroot", "a.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("P7-E008 sandbox file\n")
    repo = os.path.join(path, "repo")
    os.makedirs(repo, exist_ok=True)
    with open(os.path.join(repo, "README.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("P7-E008 sandbox repository\n")
    env = dict(os.environ)
    env.update({"GIT_AUTHOR_NAME": "p7e008", "GIT_AUTHOR_EMAIL": "p7e008@invalid", "GIT_COMMITTER_NAME": "p7e008",
                "GIT_COMMITTER_EMAIL": "p7e008@invalid", "GIT_AUTHOR_DATE": "2030-01-01T00:00:00Z",
                "GIT_COMMITTER_DATE": "2030-01-01T00:00:00Z"})
    for cmd in (["git", "init", "-q", "-b", "main"], ["git", "add", "README.txt"],
                ["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "sandbox"]):
        subprocess.run(cmd, cwd=repo, env=env, check=True, capture_output=True)
    open(os.path.join(path, "memory.jsonl"), "w").close()
    return path
