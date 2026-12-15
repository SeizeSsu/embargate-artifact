"""E35 one block (registration 01_B09 4-3): a new client process starts the server side (D: one synthetic
server; PT / PG: the proxy, which starts 5 synthetic servers and the registry), runs initialize and one
tools/list, then warm-up calls (discarded) and measured calls, sequential, no wait between calls.
One call = time.perf_counter_ns() right before and right after `await session.call_tool(...)`.

python -B block.py --cond D|PT|PG --config ../config.yaml --warm N --meas N --out block.json --errlog file
Writes one JSON file. Process start time is not measured.
"""
import argparse
import json
import os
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

VER_RE = re.compile(r"\[freshgate script revision v(\d+)\]")   # as E19 drive_one.py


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


async def run_block(a, cfg):
    gs = cfg["gate_state"]
    tg = cfg["target"]
    code_dir = HERE
    env = dict(os.environ)
    if a.cond == "D":
        args = ["-B", "-m", "freshgate.synth_proc", "--server", str(tg["server"])]
    else:
        args = ["-B", "-m", "e035proxy", "--servers", str(cfg["n_servers"]),
                "--relay-only", "1" if a.cond == "PT" else "0"]
    prm = StdioServerParameters(command=sys.executable, args=args, env=env, cwd=code_dir)
    out = {"cond": a.cond, "warm": a.warm, "meas": a.meas, "server_args": args}
    lat = []
    errs = []
    with open(a.errlog, "w", encoding="utf-8") as errf:
        async with stdio_client(prm, errlog=errf) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                if a.cond == "D":
                    await ctl(s, ResetRequest, {"seed": gs["seed"], "W": cfg["workload"], "g": gs["cell"]["g"]})
                else:
                    await ctl(s, ResetRequest, {"method": gs["method"], "cell": gs["cell"], "consts": gs["consts"],
                                                "seed": gs["seed"], "host": gs["host"], "W": cfg["workload"]})
                    adv = await ctl(s, AdvanceRequest, dict((k, gs["advance_to"][k]) for k in ("t", "cls", "n_calls")))
                    out["advance_now"] = adv.get("now")
                lt = await s.list_tools(params=types.PaginatedRequestParams(_meta={NOW_META: tg["list_time"]}))
                tool = lt.tools[tg["tool_index"]]
                name = tool.name
                m = VER_RE.search(tool.description or "")
                ver = m.group(1) if m else "init"
                call_args = {"x": "k1-v%s" % ver}
                out.update({"tool_name": name, "tool_version": ver, "arguments": call_args,
                            "argument_bytes": _jbytes(call_args), "n_tools_listed": len(lt.tools)})
                if a.cond != "D":
                    pre = await ctl(s, LogRequest, {})
                    out["counts_pre"] = pre["counts"]
                    out["registry_requests_pre"] = pre["registry_requests"]
                exp_text, exp_err = tg["expected_text"], tg["expected_is_error"]
                n = a.warm + a.meas
                first_body = None
                out["wall_start"] = time.strftime("%Y-%m-%d %H:%M:%S")
                for i in range(n):
                    try:
                        t0 = time.perf_counter_ns()
                        res = await s.call_tool(name, call_args)
                        t1 = time.perf_counter_ns()
                    except Exception as exc:  # noqa: BLE001 -- counted as err, the block goes on
                        t1 = time.perf_counter_ns()
                        if i >= a.warm:
                            lat.append(t1 - t0)
                            errs.append([i - a.warm, "exception %s: %s" % (type(exc).__name__, str(exc)[:200])])
                        continue
                    if i >= a.warm:
                        lat.append(t1 - t0)
                        e = _check(res, exp_text, exp_err)
                        if e is not None:
                            errs.append([i - a.warm, e])
                    if first_body is None:
                        first_body = res.model_dump(mode="json", by_alias=True, exclude_none=True)
                out["wall_end"] = time.strftime("%Y-%m-%d %H:%M:%S")
                out["result_body"] = first_body
                out["result_bytes"] = _jbytes(first_body) if first_body is not None else None
                if a.cond != "D":
                    post = await ctl(s, LogRequest, {})
                    out["counts_post"] = post["counts"]
                    out["registry_requests_post"] = post["registry_requests"]
                    rows = post["rows"]
                    mix = {}
                    mix_warm = {}
                    calls_meas = 0
                    for row in rows:
                        if row.get("ev") == "verdict":
                            d = mix if row["idx"] >= a.warm else mix_warm
                            d[row["verdict"]] = d.get(row["verdict"], 0) + 1
                        elif row.get("ev") == "call" and row["idx"] >= a.warm:
                            calls_meas += 1
                    # query rows written after the first measured call row = registry sends during measurement
                    q_meas = 0
                    seen = False
                    for row in rows:
                        if row.get("ev") == "call" and row["idx"] == a.warm:
                            seen = True
                        elif seen and row.get("ev") == "query":
                            q_meas += 1
                    out["verdict_mix_meas"] = mix
                    out["verdict_mix_warm"] = mix_warm
                    out["call_rows_meas"] = calls_meas
                    out["query_rows_meas"] = q_meas
                    out["reg_req_meas"] = post["counts"]["registry_requests"] - pre["counts"]["registry_requests"]
                    out["log_rows"] = len(rows)
    out["lat_ns"] = lat
    out["errors"] = errs
    out["err"] = len(errs)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", required=True, choices=["D", "PT", "PG"])
    ap.add_argument("--config", required=True)
    ap.add_argument("--warm", type=int, required=True)
    ap.add_argument("--meas", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--errlog", required=True)
    a = ap.parse_args()
    with open(a.config, encoding="utf-8") as fh:
        cfg = json.loads("\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith("#")))
    try:
        out = anyio.run(run_block, a, cfg)
        out["ok"] = True
    except BaseException as exc:  # noqa: BLE001 -- recorded, the orchestrator decides
        out = {"ok": False, "cond": a.cond, "error": "%s: %s" % (type(exc).__name__, str(exc)[:500]),
               "traceback": traceback.format_exc()}
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False)
    sys.exit(0 if out.get("ok") else 1)


if __name__ == "__main__":
    main()
