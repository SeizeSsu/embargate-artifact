"""K7 replay harness: drives the script on a logical clock through the gate (README E8-06..E8-10).

Modes
  direct  gate + registry + catalogue in one process, no MCP messages (K1/K4/K5 only)
  sdk     every call goes through real MCP messages: the host is a mcp 2.3.0 ClientSession wrapped
          by GatedClientSession (K2); it lists the server's tools (tools/list) before each call,
          hashes the definitions it received and asks the gate; ALLOWed calls are forwarded as
          tools/call. Servers: in-process MCP servers (K6) over the SDK memory transport; the
          reference-server shim forwards tools/call to the official servers over stdio.
          Registry requests go through the K4 starlette app over httpx.ASGITransport.
  proxy   (P family) the host talks to the K3 stdio proxy process, see proxy.py
"""
from . import sched as S
from .baselines import CrlGate, StatusGate, TufGate
from .core import CallCtx, EpochGate
from .e015 import E015_METHODS, make_gate_e015          # P7-E015 (README E15-02)
from .evlog import EventLog
from .link import HostLink
from .registry import Registry

METHODS = ["P", "P_od", "P_q", "a", "b_plus", "c2", "d"]


def make_gate(method, host, cell, consts, sched, link, log, registry, tuf_reuse_local=True):
    pk = registry.pk
    if method in E015_METHODS:                           # P7-E015: P_fix / e / e_rx0 (new module e015.py)
        return make_gate_e015(method, host, cell, consts, sched, link, log, pk)
    if method in ("P", "P_q"):
        return EpochGate(host, cell, consts, sched, link, log, pk, "periodic")
    if method == "P_od":
        return EpochGate(host, cell, consts, sched, link, log, pk, "on_demand")
    if method == "a":
        return StatusGate(host, cell, consts, sched, link, log, pk)
    if method == "b_plus":
        return TufGate(host, cell, consts, sched, link, log, pk, registry.tuf.root_bytes,
                       reuse_local=tuf_reuse_local)
    if method in ("c2", "d"):
        return CrlGate(host, cell, consts, sched, link, log, pk, method)
    raise ValueError(method)


def call_labels(registry, script, x, v):
    """Ground-truth labels for the K8 log (never given to the gate)."""
    normal = not registry.is_revoked_version(v)
    upd = script.versions[v]["kind"] in ("update", "fix")
    j = script.server_of(x)
    sib = any(script.revocations[i]["tool"] != x and script.server_of(script.revocations[i]["tool"]) == j
              for (_tau, i) in registry.revoked_v.values())
    return normal, upd, sib


class Run:
    """Shared set-up of one (method, cell, seed) replay."""

    def __init__(self, method, cell, consts, seed, script, catalog, tuf_reuse_local=True):
        self.method = method
        self.cell = cell
        self.consts = consts
        self.seed = seed
        self.script = script
        self.cat = catalog
        self.sched = S.Scheduler()
        self.log = EventLog(self.sched.clock)
        self.registry = Registry(method, cell, script, catalog, seed, self.sched, self.log)
        self.registry.schedule()
        self.links = [HostLink(h, seed, cell, self.sched, self.registry, self.log) for h in range(script.n_hosts)]
        self.gates = [make_gate(method, h, cell, consts, self.sched, self.links[h], self.log, self.registry,
                                tuf_reuse_local) for h in range(script.n_hosts)]
        for g in self.gates:
            g.start()

    def schedule_calls(self, handler):
        for h in range(self.script.n_hosts):
            for idx, (t, _x) in enumerate(self.script.calls[h]):
                self.sched.at(t, S.CALL, handler, h, idx)

    def log_call(self, h, idx, x, v, dv):
        normal, upd, sib = call_labels(self.registry, self.script, x, v)
        self.log.ev("call", host=h, idx=idx, x=x, v=v, h=dv["h"], origin=dv["origin"], name=dv["name"],
                    normal=normal, upd=upd, sib=sib, call_t=self.sched.now)


def run_direct(method, cell, consts, seed, script, catalog, tuf_reuse_local=True):
    run = Run(method, cell, consts, seed, script, catalog, tuf_reuse_local)

    def on_call(h, idx):
        t, x = script.calls[h][idx]
        v = script.version_at(x, t)
        dv = catalog.defs[v]
        run.log_call(h, idx, x, v, dv)
        call = CallCtx(h, idx, t, dv["origin"], dv["name"], dv["h"], run.registry.presented_passport(v))
        run.gates[h].submit(call)

    run.schedule_calls(on_call)
    run.sched.run()
    return run


async def run_sdk(method, cell, consts, seed, script, catalog, upstream):
    """sdk mode. upstream: dict origin -> ClientSession to the real server (reference servers) ."""
    import functools
    from contextlib import AsyncExitStack

    import anyio
    import httpx
    from mcp import ClientSession
    from mcp.client._memory import InMemoryTransport

    from .link import HttpFlusher
    from .registry import make_app
    from .servers import build_server
    from .session import GatedClientSession

    run = Run(method, cell, consts, seed, script, catalog)
    clock = run.sched.clock
    app = make_app(run.registry)
    stats = {"lists": 0, "forwards": 0, "hash_mismatch": 0, "mcp_sessions": 0}
    forwards = {}
    done = {}
    pending = []
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://registry.local") as client:
        flusher = HttpFlusher(client, run.sched)
        for ln in run.links:
            flusher.attach(ln)
        servers = [build_server(j, catalog, clock, run.registry, upstream.get(catalog.origin(j)))
                   for j in range(script.n_servers)]
        async with AsyncExitStack() as stack:
            tg = await stack.enter_async_context(anyio.create_task_group())
            gs = []
            for h in range(script.n_hosts):
                row = []
                for j in range(script.n_servers):
                    r, w = await stack.enter_async_context(InMemoryTransport(servers[j]))
                    s = await stack.enter_async_context(ClientSession(r, w))
                    g = GatedClientSession(s, catalog.origin(j), h, run.gates[h], clock)
                    await g.initialize()
                    stats["mcp_sessions"] += 1
                    row.append(g)
                gs.append(row)

            def on_decided(h, idx):
                pending.append(done[(h, idx)])

            def on_done(h, idx, out):
                forwards[(h, idx)] = out
                done[(h, idx)].set()

            async def on_call(h, idx):
                t, x = script.calls[h][idx]
                v = script.version_at(x, t)
                dv = catalog.defs[v]
                run.log_call(h, idx, x, v, dv)
                g = gs[h][script.server_of(x)]
                await g.list_tools()
                stats["lists"] += 1
                done[(h, idx)] = anyio.Event()
                h_host = await tg.start(functools.partial(g.call_tool, dv["name"], catalog.args(x), call_idx=idx,
                                                          on_decided=on_decided, on_done=on_done))
                if h_host != dv["h"]:
                    stats["hash_mismatch"] += 1
                    run.log.ev("misc", what="hash_mismatch", host=h, idx=idx)

            async def after():
                await flusher.flush()
                while pending:
                    await pending.pop(0).wait()

            run.sched.after_event = after
            run.schedule_calls(on_call)
            await run.sched.arun()
            await after()
    # forward results in deterministic order (README E8-10)
    for (h, idx) in sorted(forwards):
        out = forwards[(h, idx)]
        if out is None:
            continue
        ok, is_err, err = out
        run.log.ev("forward", host=h, idx=idx, ok=ok, is_error=is_err, err=err)
    stats["registry_http"] = flusher.requests
    stats["server_list"] = sum(s.freshgate_stats["list"] for s in servers)
    stats["server_call"] = sum(s.freshgate_stats["call"] for s in servers)
    stats["server_forwarded"] = sum(s.freshgate_stats["forwarded"] for s in servers)
    run.mcp_stats = stats
    return run


def labels_from_script(script, x, v, t):
    """Same ground-truth labels as call_labels(), computed from the script (proxy mode: the registry
    is another process). Revocation at tau precedes a call at tau (class order, E8-06)."""
    revoked_now = [rv for rv in script.revocations if rv["tau"] <= t]
    normal = not any(rv["v"] == v for rv in revoked_now)
    upd = script.versions[v]["kind"] in ("update", "fix")
    j = script.server_of(x)
    sib = any(rv["tool"] != x and script.server_of(rv["tool"]) == j for rv in revoked_now)
    return normal, upd, sib


PROJ = ("ev", "t", "host", "idx", "verdict", "reason", "comp", "what", "h")
HOST_EVENTS = ("call", "verdict", "query", "verify", "catchup")


def host_projection(rows, host):
    return [tuple(r.get(k) for k in PROJ) for r in rows if r["ev"] in HOST_EVENTS and r.get("host") == host]


async def run_proxy(method, cell, consts, seed, script, catalog, ps, W):
    """proxy mode: ps = ClientSession (unmodified host side) to the freshgate.proxy process."""
    import anyio

    from .ctl import CALL_META, AdvanceRequest, LogRequest, ResetRequest, ctl
    from .evlog import EventLog
    from .sched import Clock

    assert method in ("P", "P_od", "P_q", "P_fix", "e", "e_rx0")    # P7-E015: + P_fix, e, e_rx0
    host_rows = {}
    registry_rows = None
    stats = {"lists": 0, "calls": 0, "proxy_forwarded": 0, "registry_requests": 0, "registry_rows_equal": True}
    fwd = {}
    for h in range(script.n_hosts):
        await ctl(ps, ResetRequest, {"method": method, "cell": cell, "consts": consts, "seed": seed, "host": h, "W": W})
        n = 0

        async def call_task(idx, name, args):
            try:
                res = await ps.call_tool(name, args, meta={CALL_META: idx})
                fwd[(h, idx)] = (True, bool(res.is_error), None)
            except Exception as exc:
                fwd[(h, idx)] = (False, None, "%s: %s" % (type(exc).__name__, str(exc)[:200]))

        async with anyio.create_task_group() as tg:
            for idx, (t, x) in enumerate(script.calls[h]):
                await ctl(ps, AdvanceRequest, {"t": t, "cls": S.CALL, "n_calls": n})
                await ps.list_tools()
                stats["lists"] += 1
                o, name = catalog.tool_identity(x)
                tg.start_soon(call_task, idx, o + "__" + name, catalog.args(x))
                n += 1
                stats["calls"] += 1
            await ctl(ps, AdvanceRequest, {"t": 10 ** 12, "cls": 99, "n_calls": n})
        lg = await ctl(ps, LogRequest, {})
        rows = lg["rows"]
        for r in rows:
            if r["ev"] == "call":
                t, x = script.calls[h][r["idx"]]
                v = script.version_at(x, t)
                normal, upd, sib = labels_from_script(script, x, v, t)
                r.update({"x": x, "v": v, "normal": normal, "upd": upd, "sib": sib})
        host_rows[h] = rows
        stats["proxy_forwarded"] += lg["counts"]["forwarded"]
        stats["registry_requests"] += lg["registry_requests"]
        if registry_rows is None:
            registry_rows = lg["registry_rows"]
        elif registry_rows != lg["registry_rows"]:
            stats["registry_rows_equal"] = False
    log = EventLog(Clock())
    log.rows = list(registry_rows)
    for h in range(script.n_hosts):
        log.rows.extend(host_rows[h])
    finals = {}
    for r in log.rows:
        if r["ev"] == "verdict" and r["verdict"] != "DEFER":
            finals[(r["host"], r["idx"])] = r["verdict"]
    for key in sorted(fwd):
        if finals.get(key) == "ALLOW":
            ok, is_err, err = fwd[key]
            log.rows.append({"t": None, "ev": "forward", "host": key[0], "idx": key[1], "ok": ok,
                             "is_error": is_err, "err": err})

    class R:
        pass
    run = R()
    run.log = log
    run.mcp_stats = stats
    return run
