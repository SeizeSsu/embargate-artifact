"""E38 one block (registration 01_B11 0절 E38-1, E38-2; 3-2절; v1.1 V1, V2, V3, V4, V6): E35 block.py
(9460b55cf4be...) plus a closed loop of C concurrent calls in one client session, condition PGR, and (v1.1) an
open-loop mode.

python -B pinrun.py --mask <client> --tag client --target e038block.py -- \
    --cond D|PT|PG|PGR --mode closed|open [--conc C | --lam L --sched-seed S] --config ../config.yaml \
    --warm N --meas N --masks '<json>' [--kappa-ns K] --out block.json --errlog f

Server side
  D    one synthetic server (freshgate.synth_proc --server 0), no proxy                       (as E35)
  PT   e035proxy --relay-only 1 (gate skipped, ALLOW)                                          (as E35)
  PG   e035proxy --relay-only 0 (P_fix gate, logical clock advanced to 61 and then still)     (as E35)
  PGR  e037proxy in wall-clock mode (kappa from --kappa-ns, else the config), with its own shared registry process
       and delay relay (e037net.py); reset with t0 = perf_counter_ns() + margin; tools/list and the calls start at
       tick 61 (wait_until, v1.1 V1-2 (e)), so the gate's epochs pass during the block
Cores (v1.1 V4, masks from the run's plan): client = this process (pinrun), proxy / D server through pinrun.py; the
  synthetic servers of PGR through pinrun.py (e037proxy, FG_PIN_SERVER_MASK, path (a)); the synthetic servers of
  PT / PG are started by proxy.py (byte copy) under e035proxy (byte copy), so they are moved after initialize with
  SetProcessAffinityMask on every descendant of the proxy process (path (b); read back and recorded; no timer period
  can be set for them); registry + relay of PGR through pinrun.py.
Closed loop (unchanged from v1): C tasks; each takes the next call number (0, 1, 2, ...) and calls, records, and takes
  the next one, until warm + meas numbers are taken. Calls numbered < warm are warm-up (discarded). C = 1 is the
  E35 sequential loop. One call = time.perf_counter_ns() right before and right after `await session.call_tool`.
Open loop (v1.1 V2-2): intended send offsets = Poisson arrivals of rate L (random.Random(S).expovariate(L), from 0 s
  while < warm_s + meas_s); block start B0 = perf_counter_ns() + 20 ms after tools/list (PGR: after tick 61); each
  call is sent in its own task at wait_until(B0 + offset) (lateness L_open); offsets in [0, warm_s) = warm-up,
  [warm_s, warm_s + meas_s) = measured; after the last send at most drain_s seconds for the answers, then the
  remaining calls are cancelled (unanswered). lat_open = answer ns - intended ns; lat_open_u = answer ns - actual send
  ns. Saturated = more than 1,000 calls outstanding at any time, or any measured call unanswered after the drain.
"""
import argparse
import json
import os
import random
import re
import sys
import time
import traceback

import anyio
import mcp_types as types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from freshgate.ctl import NOW_META, AdvanceRequest, LogRequest, ResetRequest, ctl  # noqa: E402
import pinrun  # noqa: E402
from e037rt import wait_until  # noqa: E402

VER_RE = re.compile(r"\[freshgate script revision v(\d+)\]")   # as E19 drive_one.py
perf_ns = time.perf_counter_ns
OPEN_START_MARGIN_NS = 20_000_000
SATURATION_OUTSTANDING = 1000


def _jbytes(obj):
    return len(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def _check(res, expected_text, expected_is_error):
    is_err = bool(getattr(res, "is_error", getattr(res, "isError", False)))
    content = res.content or []
    if is_err != expected_is_error:
        return "is_error=%s" % is_err
    if len(content) != 1 or getattr(content[0], "type", None) != "text" or content[0].text != expected_text:
        return "body=%r" % ([getattr(c, "text", repr(c)) for c in content][:2],)
    return None


async def _start_net(py, role, args, env, errf, mask):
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


async def closed_loop(s, name, call_args, n, warm, conc, exp_text, exp_err):
    """C tasks, shared call counter; returns per-call records ordered by call number."""
    recs = [None] * n
    nxt = [0]

    async def worker():
        while True:
            i = nxt[0]
            if i >= n:
                return
            nxt[0] = i + 1
            try:
                t0 = perf_ns()
                res = await s.call_tool(name, call_args)
                t1 = perf_ns()
                e = _check(res, exp_text, exp_err)
            except Exception as exc:  # noqa: BLE001 -- counted as err, the block goes on
                t1 = perf_ns()
                e = "exception %s: %s" % (type(exc).__name__, str(exc)[:200])
                res = None
            recs[i] = (t0, t1, e, res)

    async with anyio.create_task_group() as tg:
        for _ in range(conc):
            tg.start_soon(worker)
    return recs


def poisson_offsets(lam, seed, horizon_s):
    rng = random.Random(seed)
    out = []
    t = 0.0
    while True:
        t += rng.expovariate(lam)
        if t >= horizon_s:
            return out
        out.append(t)


async def open_loop(s, name, call_args, offsets, warm_s, drain_s, exp_text, exp_err):
    """One task per call at its intended time; returns (records, block start ns, info)."""
    n = len(offsets)
    recs = [None] * n            # [intended ns, sent ns, answer ns or None, error or None, L_open ns]
    state = {"out": 0, "max_out": 0, "first_sat_i": None, "last_send_ns": None}

    async def one(rec):
        rec[1] = perf_ns()
        try:
            res = await s.call_tool(name, call_args)
            rec[2] = perf_ns()
            rec[3] = _check(res, exp_text, exp_err)
        except Exception as exc:  # noqa: BLE001 -- counted as err
            rec[2] = perf_ns()
            rec[3] = "exception %s: %s" % (type(exc).__name__, str(exc)[:200])
        finally:
            state["out"] -= 1

    b0 = perf_ns() + OPEN_START_MARGIN_NS
    async with anyio.create_task_group() as tg:
        for i, off in enumerate(offsets):
            d = b0 + int(round(off * 1e9))
            late = await wait_until(d)
            # outstanding = handed to a task and not yet answered (counted here, before the task starts, so that
            # the drain below cannot miss a call whose task has not run yet)
            state["out"] += 1
            if state["out"] > state["max_out"]:
                state["max_out"] = state["out"]
                if state["out"] > SATURATION_OUTSTANDING and state["first_sat_i"] is None:
                    state["first_sat_i"] = i
            recs[i] = [d, None, None, None, late]
            tg.start_soon(one, recs[i])
        state["last_send_ns"] = perf_ns()
        with anyio.move_on_after(drain_s):
            while state["out"] > 0:
                await anyio.sleep(0.01)
        state["drain_end_ns"] = perf_ns()
        state["outstanding_after_drain"] = state["out"]
        tg.cancel_scope.cancel()
    return recs, b0, state


def repin_descendants(mask_hex, min_level):
    """Path (b) of v1.1 V4: every descendant of this process at level >= min_level gets mask_hex (read back)."""
    out = []
    for lev, pid, ppid, exe in pinrun.children(os.getpid()):
        if lev >= min_level and exe.lower().startswith("python"):
            r = pinrun.pin_pid(pid, int(mask_hex, 16))
            r.update({"level": lev, "ppid": ppid, "exe": exe})
            out.append(r)
    return out


async def run_block(a, cfg, masks):
    gs = cfg["gate_state"]
    tg_ = cfg["target"]
    py = sys.executable
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    out = {"cond": a.cond, "mode": a.mode, "conc": a.conc, "lam": a.lam, "sched_seed": a.sched_seed,
           "warm": a.warm, "meas": a.meas, "masks": masks, "pinrun_self": getattr(sys, "_pinrun_info", None),
           "timer_res": {"start": pinrun.timer_resolution()}}
    kappa_ns = int(a.kappa_ns or cfg["pgr"]["kappa_ns"])
    lat, errs = [], []
    procs = []
    regc = relc = None
    with open(a.errlog, "w", encoding="utf-8") as errf:
        if a.cond == "D":
            cmd = pinrun.command(py, masks.get("server"), ["--server", str(tg_["server"])], "server0",
                                 module="freshgate.synth_proc")
        elif a.cond in ("PT", "PG"):
            cmd = pinrun.command(py, masks.get("proxy"), ["--servers", str(cfg["n_servers"]),
                                                          "--relay-only", "1" if a.cond == "PT" else "0"],
                                 "proxy", module="e035proxy")
        else:
            from e037rt import RelayConn
            regp, reg_port = await _start_net(py, "registry", [], env, errf, masks.get("net"))
            relp, rel_port = await _start_net(py, "relay", ["--registry-port", str(reg_port), "--kappa-ns",
                                                            str(kappa_ns)], env, errf, masks.get("net"))
            procs = [regp, relp]
            regc = RelayConn("127.0.0.1", reg_port)
            await regc.open()
            relc = RelayConn("127.0.0.1", rel_port)
            await relc.open()
            env["FG_RT"] = "1"
            env["FG_RT_RELAY"] = "127.0.0.1:%d" % rel_port
            if masks.get("server"):
                env["FG_PIN_SERVER_MASK"] = masks["server"]
            cmd = pinrun.command(py, masks.get("proxy"), ["--servers", str(cfg["n_servers"])], "proxy",
                                 module="e037proxy")
        out["server_args"] = cmd[1:]
        prm = StdioServerParameters(command=cmd[0], args=cmd[1:], env=env, cwd=HERE)
        try:
            async with stdio_client(prm, errlog=errf) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    if a.cond in ("PT", "PG") and masks.get("server"):
                        # client -> (venv launcher) -> proxy -> (launcher) -> servers: level >= 3 = server side
                        out["repin"] = repin_descendants(masks["server"], 3)
                    out["descendants"] = [list(x) for x in pinrun.children(os.getpid())]
                    if a.cond == "D":
                        await ctl(s, ResetRequest, {"seed": gs["seed"], "W": cfg["workload"], "g": gs["cell"]["g"]})
                    elif a.cond in ("PT", "PG"):
                        await ctl(s, ResetRequest, {"method": gs["method"], "cell": gs["cell"], "consts": gs["consts"],
                                                    "seed": gs["seed"], "host": gs["host"], "W": cfg["workload"]})
                        adv = await ctl(s, AdvanceRequest, dict((k, gs["advance_to"][k]) for k in ("t", "cls", "n_calls")))
                        out["advance_now"] = adv.get("now")
                    else:
                        k = kappa_ns
                        t0 = perf_ns() + int(cfg["pgr"]["t0_margin_ms"] * 1e6)
                        d = await regc.call({"op": "reset", "method": gs["method"], "cell": gs["cell"],
                                             "seed": gs["seed"], "W": cfg["workload"], "g": gs["cell"]["g"],
                                             "t0_ns": t0, "kappa_ns": k})
                        if not d.get("ok"):
                            raise RuntimeError("registry reset %r" % (d,))
                        await ctl(s, ResetRequest, {"method": gs["method"], "cell": gs["cell"], "consts": gs["consts"],
                                                    "seed": gs["seed"], "host": gs["host"], "W": cfg["workload"],
                                                    "t0_ns": t0, "kappa_ns": k})
                        out["pgr_t0_ns"] = t0
                        out["pgr_kappa_ns"] = k
                        out["pgr_reset_margin_ms"] = (t0 - perf_ns()) / 1e6
                        out["pgr_start_late_ns"] = await wait_until(t0 + cfg["pgr"]["start_tick"] * k)
                        out["pgr_start_tick"] = cfg["pgr"]["start_tick"]
                    lt = await s.list_tools(params=types.PaginatedRequestParams(_meta={NOW_META: tg_["list_time"]}))
                    tool = lt.tools[tg_["tool_index"]]
                    name = tool.name
                    m = VER_RE.search(tool.description or "")
                    ver = m.group(1) if m else "init"
                    call_args = {"x": "k1-v%s" % ver}
                    out.update({"tool_name": name, "tool_version": ver, "arguments": call_args,
                                "argument_bytes": _jbytes(call_args), "n_tools_listed": len(lt.tools)})
                    if a.cond != "D":
                        pre = await ctl(s, LogRequest, {})
                        out["counts_pre"] = {k2: v for k2, v in pre["counts"].items() if k2 != "rt"}
                        out["registry_requests_pre"] = pre["registry_requests"]
                        rt_pre = pre["counts"].get("rt")
                        out["rt_sends_pre"] = sum(1 for e in rt_pre["trace"] if e[0] == "send") if rt_pre else None
                    out["wall_start"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    first_body = None
                    if a.mode == "closed":
                        n = a.warm + a.meas
                        recs = await closed_loop(s, name, call_args, n, a.warm, a.conc, tg_["expected_text"],
                                                 tg_["expected_is_error"])
                        out["wall_end"] = time.strftime("%Y-%m-%d %H:%M:%S")
                        starts, ends = [], []
                        for i, (t0c, t1c, e, res) in enumerate(recs):
                            if first_body is None and res is not None:
                                first_body = res.model_dump(mode="json", by_alias=True, exclude_none=True)
                            if i < a.warm:
                                continue
                            lat.append(t1c - t0c)
                            starts.append(t0c)
                            ends.append(t1c)
                            if e is not None:
                                errs.append([i - a.warm, e])
                        out["start_ns"] = starts
                        out["meas_span_ns"] = (max(ends) - min(starts)) if starts else None
                        out["thr_per_s"] = (a.meas / (out["meas_span_ns"] / 1e9)) if out["meas_span_ns"] else None
                        out["meas_first_start_ns"] = min(starts) if starts else None
                        out["meas_last_end_ns"] = max(ends) if ends else None
                        warm_idx = a.warm
                    else:
                        horizon = a.open_warm_s + a.open_meas_s
                        offsets = poisson_offsets(a.lam, a.sched_seed, horizon)
                        recs, b0, st = await open_loop(s, name, call_args, offsets, a.open_warm_s, a.open_drain_s,
                                                       tg_["expected_text"], tg_["expected_is_error"])
                        out["wall_end"] = time.strftime("%Y-%m-%d %H:%M:%S")
                        meas_i = [i for i, off in enumerate(offsets) if off >= a.open_warm_s]
                        warm_idx = meas_i[0] if meas_i else len(offsets)
                        out["open"] = {"b0_ns": b0, "n_sched": len(offsets), "n_warm": warm_idx,
                                       "n_meas": len(meas_i), "max_outstanding": st["max_out"],
                                       "first_saturation_index": st["first_sat_i"],
                                       "outstanding_after_drain": st["outstanding_after_drain"],
                                       "last_send_ns": st["last_send_ns"], "drain_end_ns": st["drain_end_ns"],
                                       "warm_s": a.open_warm_s, "meas_s": a.open_meas_s, "drain_s": a.open_drain_s}
                        lat_open, lat_open_u, late_open, sent = [], [], [], []
                        unanswered = 0
                        for i in meas_i:
                            d, sn, an, e, late = recs[i]
                            sent.append(sn)
                            if sn is None:
                                an = None
                            late_open.append(late)
                            if an is None:
                                unanswered += 1
                                lat_open.append(None)
                                lat_open_u.append(None)
                            else:
                                lat_open.append(an - d)
                                lat_open_u.append(an - sn)
                                if e is not None:
                                    errs.append([i - warm_idx, e])
                        out["open"].update({
                            "lat_open_ns": lat_open, "lat_open_u_ns": lat_open_u, "L_open_ns": late_open,
                            "sent_ns": sent, "intended_off_s": [offsets[i] for i in meas_i],
                            "unanswered": unanswered,
                            "saturated": int(st["max_out"] > SATURATION_OUTSTANDING or unanswered > 0),
                            "real_rate_per_s": sum(1 for i in meas_i if recs[i][1] is not None
                                                   and a.open_warm_s * 1e9 <= recs[i][1] - b0
                                                   < (a.open_warm_s + a.open_meas_s) * 1e9) / a.open_meas_s,
                            "warm_L_open_ns": [recs[i][4] for i in range(warm_idx)]})
                        lat = [x for x in lat_open if x is not None]
                        starts = [recs[i][1] for i in meas_i if recs[i][1] is not None]
                        ends = [recs[i][2] for i in meas_i if recs[i][2] is not None]
                        out["meas_first_start_ns"] = min(starts) if starts else None
                        out["meas_last_end_ns"] = max(ends) if ends else None
                        out["thr_per_s"] = None
                    out["result_body"] = first_body
                    out["result_bytes"] = _jbytes(first_body) if first_body is not None else None
                    if a.cond != "D":
                        post = await ctl(s, LogRequest, {})
                        out["counts_post"] = {k2: v for k2, v in post["counts"].items() if k2 != "rt"}
                        out["registry_requests_post"] = post["registry_requests"]
                        rows = post["rows"]
                        mix, mix_warm, defer_meas = {}, {}, 0
                        calls_meas = 0
                        final_meas = {}
                        for row in rows:
                            if row.get("ev") == "verdict":
                                dd = mix if row["idx"] >= warm_idx else mix_warm
                                dd[row["verdict"]] = dd.get(row["verdict"], 0) + 1
                                if row["idx"] >= warm_idx:
                                    if row["verdict"] == "DEFER":
                                        defer_meas += 1
                                    else:
                                        final_meas[row["idx"]] = row["verdict"]
                            elif row.get("ev") == "call" and row["idx"] >= warm_idx:
                                calls_meas += 1
                        q_meas = 0
                        seen = False
                        for row in rows:
                            if row.get("ev") == "call" and row["idx"] == warm_idx:
                                seen = True
                            elif seen and row.get("ev") == "query":
                                q_meas += 1
                        out["verdict_mix_meas"] = mix
                        out["verdict_mix_warm"] = mix_warm
                        out["final_mix_meas"] = {v: sum(1 for x in final_meas.values() if x == v)
                                                 for v in set(final_meas.values())}
                        out["defer_meas"] = defer_meas
                        out["call_rows_meas"] = calls_meas
                        out["query_rows_meas"] = q_meas
                        out["log_rows"] = len(rows)
                        if a.cond == "PGR":
                            rt = post["counts"]["rt"]
                            sends = [e for e in rt["trace"] if e[0] == "send"]
                            out["reg_req_meas"] = len(sends) - (out["rt_sends_pre"] or 0)
                            lo, hi = out["meas_first_start_ns"], out["meas_last_end_ns"]
                            out["reg_req_in_meas_interval"] = sum(1 for e in sends if lo <= e[2] <= hi) if lo else None
                            out["rt_errors"] = rt["stats"]["errors"]
                            out["rt_past_schedule"] = rt["stats"]["past_schedule"]
                            out["rt_pinrun"] = rt["stats"].get("pinrun")
                            k = out["pgr_kappa_ns"]
                            t0p = out["pgr_t0_ns"]
                            # L_ev: [scheduled tick, lateness ns, class, due ns] (window = measured interval)
                            out["L_ev"] = [[e[0], e[1], e[2], t0p + e[0] * k] for e in rt["stats"].get("L_ev", [])]
                            fin = rt["final"]
                            sub = rt["submit_ns"]
                            deferred = set(str(r["idx"]) for r in rows
                                           if r.get("ev") == "verdict" and r["verdict"] == "DEFER")
                            dl = [(fin[i][4] - sub[i]) / 1e6 for i in fin
                                  if int(i) >= warm_idx and i in sub and i in deferred]
                            out["defer_wait_ms"] = dl
                            out["allow_stale_meas"] = sum(1 for i in fin if int(i) >= warm_idx and fin[i][0] == "ALLOW"
                                                          and fin[i][5] < fin[i][6])
                            out["pgr_end_tick"] = (perf_ns() - out["pgr_t0_ns"]) // k
                            reg_log = await regc.call({"op": "log"})
                            out["registry_requests_total"] = len(reg_log.get("requests", []))
                            out["registry_pinrun"] = reg_log.get("pinrun")
                            rel_log = await relc.call({"op": "log"})
                            # L_net rows: [registry answer ns, hold ns, sent ns, lateness ns]
                            out["L_net"] = [[r[5], r[7], r[6], r[11] if len(r) > 11 else r[6] - r[5] - r[7]]
                                            for r in rel_log.get("rows", [])]
                            out["relay_early"] = sum(1 for r in rel_log.get("rows", []) if r[6] - r[5] < r[7])
                            out["relay_errors"] = rel_log.get("errors")
                            out["relay_pinrun"] = rel_log.get("pinrun")
                        else:
                            out["reg_req_meas"] = post["counts"]["registry_requests"] - pre["counts"]["registry_requests"]
                    out["timer_res"]["end"] = pinrun.timer_resolution()
        finally:
            for c in (relc, regc):
                if c is None:
                    continue
                try:
                    with anyio.move_on_after(5):
                        await c.call({"op": "quit"})
                except Exception:  # noqa: BLE001
                    pass
            for p in procs:
                try:
                    if p.returncode is None:
                        p.terminate()
                    with anyio.move_on_after(10):
                        await p.wait()
                except Exception:  # noqa: BLE001
                    pass
    out["lat_ns"] = lat
    out["errors"] = errs
    out["err"] = len(errs)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", required=True, choices=["D", "PT", "PG", "PGR"])
    ap.add_argument("--mode", default="closed", choices=["closed", "open"])
    ap.add_argument("--conc", type=int, default=1)
    ap.add_argument("--lam", type=float, default=None)
    ap.add_argument("--sched-seed", type=int, default=None)
    ap.add_argument("--open-warm-s", type=float, default=5.0)
    ap.add_argument("--open-meas-s", type=float, default=20.0)
    ap.add_argument("--open-drain-s", type=float, default=10.0)
    ap.add_argument("--config", required=True)
    ap.add_argument("--warm", type=int, default=0)
    ap.add_argument("--meas", type=int, default=0)
    ap.add_argument("--masks", default="{}")
    ap.add_argument("--kappa-ns", type=int, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--errlog", required=True)
    a = ap.parse_args()
    with open(a.config, encoding="utf-8") as fh:
        cfg = json.loads("\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith("#")))
    masks = json.loads(a.masks)
    if a.mode == "open" and (a.lam is None or a.sched_seed is None):
        raise SystemExit("open mode needs --lam and --sched-seed")
    try:
        out = anyio.run(run_block, a, cfg, masks)
        out["ok"] = True
    except BaseException as exc:  # noqa: BLE001 -- recorded, the orchestrator decides
        out = {"ok": False, "cond": a.cond, "mode": a.mode, "conc": a.conc, "lam": a.lam,
               "error": "%s: %s" % (type(exc).__name__, str(exc)[:500]), "traceback": traceback.format_exc()}
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False)
    sys.exit(0 if out.get("ok") else 1)


if __name__ == "__main__":
    main()
