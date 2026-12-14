"""E37 driver of one run (registration 01_B11 0절 E37-4, 3-1절).

python -B e037drive.py --spec spec.json --out run.json.gz --errlog stderr.txt
    wall-clock run: one shared registry process and one delay relay process (e037net.py), N proxy processes
    (e037proxy, each with 5 synthetic servers), one mcp ClientSession (stdio) per host. Host h issues its
    workload calls (freshgate.script.Script, host h) at wall time t0 + t * kappa: tools/list, then tools/call
    in its own task, so a held call does not hold back the next call of that host on the client side.
    Start: every process ready -> t0 = perf_counter_ns() + margin -> registry reset (t0) -> proxy resets (t0).
    End: after the last call of every host, wait until every call has an answer or t0 + (T + Delta) * kappa +
    grace has passed; then read the proxy logs, the registry log and the relay log; close everything.
python -B e037drive.py --spec spec.json --out reg.json --logical
    logical-mode regression (I-37-5): unchanged freshgate.harness.run_proxy through e037proxy with FG_RT=0.
Registration v1.1: every child process starts through pinrun.py with the core mask of its role (spec "masks":
net = registry and relay, proxy, server via FG_PIN_SERVER_MASK; V4); the driver itself is started through pinrun.py
by run.py. Each call time is waited for with wait_until(t0 + t * kappa) (V1-2); its lateness is L_drv
(calls[].late_drv_ns); prev_list_busy = 1 when the tools/list of the previous call ended after this deadline
(descriptive flag, the value is kept in L_drv). Timer resolution (NtQueryTimerResolution) at start and at log time.
"""
import argparse
import gzip
import json
import os
import sys
import time
import traceback

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from freshgate.catalog import Catalog, synthetic_profile  # noqa: E402
from freshgate.ctl import LogRequest, ResetRequest, ctl  # noqa: E402
from freshgate.script import Script  # noqa: E402
from e037rt import RelayConn, perf_ns, wait_until  # noqa: E402
import pinrun  # noqa: E402


def _env(extra):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra)
    return env


def _mask(spec, role):
    m = spec.get("masks") or {}
    return m.get(role)


async def _start_net(py, role, args, env, errf, mask=None):
    cmd = pinrun.command(py, mask, ["--role", role] + args, role, target=os.path.join(HERE, "e037net.py"))
    p = await anyio.open_process(cmd, cwd=HERE, env=env, stderr=errf)
    buf = b""
    with anyio.fail_after(60):
        while b"\n" not in buf:
            chunk = await p.stdout.receive()
            if not chunk:
                raise RuntimeError("%s process ended before READY" % role)
            buf += chunk
    line = buf.split(b"\n", 1)[0].decode("ascii").strip()
    if not line.startswith("READY "):
        raise RuntimeError("%s process said %r" % (role, line))
    return p, int(line.split()[1])


async def _stop_proc(p):
    try:
        with anyio.fail_after(10):
            await p.wait()
    except TimeoutError:
        p.kill()
        await p.wait()


async def run_rt(spec, errf):
    py = spec["python"]
    k = int(spec["kappa_ns"])
    cell, consts, W = spec["cell"], spec["consts"], spec["W"]
    n = int(spec["n_hosts"])
    T, Delta = consts["T"], consts["Delta"]
    sc = Script(spec["seed"], W, cell["g"])
    cat = Catalog([synthetic_profile(i) for i in range(sc.n_servers)], sc)
    out = {"spec": spec, "hosts": {}, "errors": [], "marks": {"start": perf_ns()},
           "pinrun_self": getattr(sys, "_pinrun_info", None), "timer_res": {"start": pinrun.timer_resolution()}}
    env = _env({})
    regp, reg_port = await _start_net(py, "registry", [], env, errf, _mask(spec, "net"))
    relp, rel_port = await _start_net(py, "relay", ["--registry-port", str(reg_port), "--kappa-ns", str(k)], env, errf,
                                      _mask(spec, "net"))
    out["marks"]["net_ready"] = perf_ns()
    regc = RelayConn("127.0.0.1", reg_port)
    await regc.open()
    relc = RelayConn("127.0.0.1", rel_port)
    await relc.open()
    env_rt = _env({"FG_RT": "1", "FG_RT_RELAY": "127.0.0.1:%d" % rel_port})
    if _mask(spec, "server"):
        env_rt["FG_PIN_SERVER_MASK"] = _mask(spec, "server")
    pcmd = pinrun.command(py, _mask(spec, "proxy"), ["--servers", str(sc.n_servers)], "proxy", module="e037proxy")
    ready = {}
    all_ready = anyio.Event()
    go = anyio.Event()
    close = anyio.Event()
    box = {}
    done_hosts = {}

    async def host_task(h):
        rec = {"calls": [], "ready_ns": None, "reset_ns": None, "issued_all_ns": None, "answered_all_ns": None,
               "undecided": 0, "log": None, "error": None}
        out["hosts"][str(h)] = rec
        try:
            prm = StdioServerParameters(command=pcmd[0], args=pcmd[1:], env=env_rt, cwd=HERE)
            async with stdio_client(prm, errlog=errf) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    rec["ready_ns"] = perf_ns()
                    ready[h] = True
                    if len(ready) == n:
                        all_ready.set()
                    await go.wait()
                    t0 = box["t0"]
                    await ctl(s, ResetRequest, {"method": spec["method"], "cell": cell, "consts": consts,
                                                "seed": spec["seed"], "host": h, "W": W, "t0_ns": t0, "kappa_ns": k})
                    rec["reset_ns"] = perf_ns()
                    calls = sc.calls[h]
                    deadline_ns = t0 + (T + Delta) * k + int(spec["end_grace_s"] * 1e9)

                    async def call_task(idx, name, args, iss, lst, late, busy):
                        c = {"idx": idx, "t": calls[idx][0], "x": calls[idx][1], "issue_ns": iss, "list_ns": lst,
                             "end_ns": None, "is_error": None, "text": None, "exc": None, "late_drv_ns": late,
                             "prev_list_busy": busy}
                        rec["calls"].append(c)
                        try:
                            res = await s.call_tool(name, args)
                            c["end_ns"] = perf_ns()
                            c["is_error"] = bool(res.is_error)
                            ct = res.content or []
                            c["text"] = getattr(ct[0], "text", None)[:200] if ct else None
                        except Exception as exc:  # noqa: BLE001 -- recorded per call
                            c["end_ns"] = perf_ns()
                            c["exc"] = "%s: %s" % (type(exc).__name__, str(exc)[:200])

                    with anyio.move_on_after(max(0.0, (deadline_ns - perf_ns()) / 1e9)) as scope:
                        async with anyio.create_task_group() as tg:
                            prev_lst = None
                            for idx, (t, x) in enumerate(calls):
                                dl = t0 + t * k
                                busy = int(prev_lst is not None and prev_lst > dl)
                                late = await wait_until(dl)
                                iss = perf_ns()
                                await s.list_tools()
                                lst = perf_ns()
                                prev_lst = lst
                                o, name = cat.tool_identity(x)
                                tg.start_soon(call_task, idx, o + "__" + name, cat.args(x), iss, lst, late, busy)
                            rec["issued_all_ns"] = perf_ns()
                    rec["answered_all_ns"] = perf_ns()
                    rec["undecided"] = sum(1 for c in rec["calls"] if c["end_ns"] is None) + \
                        (len(calls) - len(rec["calls"]))
                    rec["deadline_hit"] = bool(scope.cancel_called)
                    lg = await ctl(s, LogRequest, {})
                    rec["log"] = lg
                    done_hosts[h] = True
                    await close.wait()
        except BaseException as exc:  # noqa: BLE001
            rec["error"] = "%s: %s" % (type(exc).__name__, str(exc)[:500])
            rec["traceback"] = traceback.format_exc()
            done_hosts[h] = False
            ready.setdefault(h, False)
            if len(ready) == n:
                all_ready.set()
            raise

    async def control():
        with anyio.fail_after(spec["ready_timeout_s"]):
            await all_ready.wait()
        if not all(ready.values()):
            raise RuntimeError("a proxy failed to start")
        out["marks"]["ready"] = perf_ns()
        t0 = perf_ns() + int(spec["t0_margin_ms"] * 1e6)
        box["t0"] = t0
        out["t0_ns"] = t0
        d = await regc.call({"op": "reset", "method": spec["method"], "cell": cell, "seed": spec["seed"], "W": W,
                             "g": cell["g"], "t0_ns": t0, "kappa_ns": k})
        if not d.get("ok"):
            raise RuntimeError("registry reset: %r" % (d,))
        out["pk"] = d["pk"]
        out["marks"]["registry_reset"] = perf_ns()
        go.set()
        with anyio.fail_after((T + Delta) * k / 1e9 + spec["t0_margin_ms"] / 1e3 + spec["end_grace_s"] + 60):
            while len(done_hosts) < n:
                await anyio.sleep(0.05)
        out["marks"]["logs"] = perf_ns()
        out["timer_res"]["end"] = pinrun.timer_resolution()
        out["registry"] = await regc.call({"op": "log"})
        out["relay"] = await relc.call({"op": "log"})
        close.set()

    try:
        async with anyio.create_task_group() as tg:
            for h in range(n):
                tg.start_soon(host_task, h)
            tg.start_soon(control)
    except BaseException as exc:  # noqa: BLE001 -- partial record kept; the orchestrator decides
        out["fatal"] = "%s: %s" % (type(exc).__name__, str(exc)[:1000])
        out["fatal_traceback"] = traceback.format_exc()
    finally:
        out["marks"]["closed"] = perf_ns()
        for c in (relc, regc):
            try:
                with anyio.move_on_after(5):
                    await c.call({"op": "quit"})
            except Exception:  # noqa: BLE001
                pass
        for p in (regp, relp):
            await _stop_proc(p)
    return out


async def run_logical(spec, errf):
    from freshgate.harness import host_projection, run_proxy
    sc = Script(spec["seed"], spec["W"], spec["cell"]["g"])
    cat = Catalog([synthetic_profile(i) for i in range(sc.n_servers)], sc)
    env_l = _env({"FG_RT": "0"})
    if _mask(spec, "server"):
        env_l["FG_PIN_SERVER_MASK"] = _mask(spec, "server")
    pcmd = pinrun.command(spec["python"], _mask(spec, "proxy"), ["--servers", str(sc.n_servers)], "proxy",
                          module="e037proxy")
    prm = StdioServerParameters(command=pcmd[0], args=pcmd[1:], env=env_l, cwd=HERE)
    async with stdio_client(prm, errlog=errf) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            run = await run_proxy(spec["method"], spec["cell"], spec["consts"], spec["seed"], sc, cat, s, spec["W"])
    return {"spec": spec, "projection_host": spec["host"],
            "projection": [list(x) for x in host_projection(run.log.rows, spec["host"])],
            "mcp_stats": run.mcp_stats}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--errlog", required=True)
    ap.add_argument("--logical", action="store_true")
    a = ap.parse_args()
    with open(a.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    t_wall = time.time()
    with open(a.errlog, "w", encoding="utf-8") as errf:
        try:
            out = anyio.run(run_logical if a.logical else run_rt, spec, errf)
            out["ok"] = "fatal" not in out
        except BaseException as exc:  # noqa: BLE001 -- recorded; the orchestrator decides
            out = {"ok": False, "spec": spec, "error": "%s: %s" % (type(exc).__name__, str(exc)[:1000]),
                   "traceback": traceback.format_exc()}
    out["wall_seconds"] = round(time.time() - t_wall, 3)
    data = json.dumps(out, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if a.out.endswith(".gz"):
        with open(a.out, "wb") as fh:
            with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
                gz.write(data)
    else:
        with open(a.out, "wb") as fh:
            fh.write(data)
    sys.exit(0 if out.get("ok") else 1)


if __name__ == "__main__":
    main()
