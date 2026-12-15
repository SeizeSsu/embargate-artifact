"""E40 one block: the unchanged E35 block driver (block.run_block: initialize, one tools/list, warm-up calls,
measured calls, sequential, perf_counter_ns right before and right after call_tool) for nine conditions.

python -B pinrun.py --mask <client> --tag client --target e040block.py -- --cond <C> --config ../config.yaml
    --warm N --meas N --masks '<json>' --out block.json --errlog f

Only the server command that block.py starts is replaced (name StdioServerParameters in the module `block`): the same
module runs through pinrun.py, and the proxy is e040proxy. For PA / PH the registry (e040net.py) and the delay relay
(e037net.py, unchanged, 1 tick = 1 ms, hold = r) are started before the driver and their log is read after it.
"""
import argparse
import copy
import json
import os
import socket
import subprocess
import sys
import time
import traceback

import anyio

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import block  # noqa: E402
import pinrun  # noqa: E402

RELAY_TICK_NS = 1_000_000


def parse_cond(c):
    """'PA10' -> ('PA', 10); 'D' -> ('D', None)."""
    if c[:2] in ("PA", "PH"):
        return c[:2], int(c[2:])
    return c, None


class Conn:
    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=120)
        self.f = self.s.makefile("rwb")

    def call(self, obj):
        self.f.write(json.dumps(dict(obj, id=0)).encode("utf-8") + b"\n")
        self.f.flush()
        return json.loads(self.f.readline())

    def close(self):
        self.f.close()
        self.s.close()


def start_net(script, args, mask, tag, env, errf):
    cmd = pinrun.command(sys.executable, mask, args, tag, target=os.path.join(HERE, script))
    p = subprocess.Popen(cmd, cwd=HERE, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errf)
    line = p.stdout.readline().decode("ascii", "replace").strip()
    if not line.startswith("READY "):
        raise RuntimeError("%s did not start: %r" % (tag, line))
    return p, int(line.split()[1])


def run(a, cfg, masks):
    kind, r = parse_cond(a.cond)
    cfg = copy.deepcopy(cfg)
    gs = cfg["gate_state"]
    env_add = {"FG_PIN_SERVER_MASK": masks["server"], "FG_E040_NET_MASK": masks["net"]}
    base = block.StdioServerParameters

    def params(command, args, env, cwd):
        env = dict(env, **env_add)
        if kind == "D":
            cmd = pinrun.command(command, masks["server"], args[3:], "server0", module=args[2])
        else:
            cmd = pinrun.command(command, masks["proxy"], ["--cond", kind] + args[3:], "proxy", module="e040proxy")
        return base(command=cmd[0], args=cmd[1:], env=env, cwd=cwd)

    block.StdioServerParameters = params
    procs = []
    conns = []
    res0 = pinrun.timer_resolution()
    with open(a.errlog + ".net", "w", encoding="utf-8") as errf:
        try:
            if r is not None:
                env = dict(os.environ)
                regp, reg_port = start_net("e040net.py", ["--role", "registry"], masks["net"], "registry", env, errf)
                procs.append(regp)
                relp, rel_port = start_net("e037net.py", ["--role", "relay", "--registry-port", str(reg_port),
                                                          "--kappa-ns", str(RELAY_TICK_NS)], masks["net"], "relay", env, errf)
                procs.append(relp)
                conns = [Conn(rel_port), Conn(reg_port)]
                gs["method"] = "a" if kind == "PA" else "P_fix"
                w = dict(cfg["workload"])
                if kind == "PH":     # one epoch per call: certificates 0 ... warm + meas (+ 1 spare)
                    w["T"] = max(w["T"], gs["cell"]["L"] * (a.warm + a.meas + 2))
                d = conns[1].call({"op": "reset", "method": gs["method"], "cell": gs["cell"], "seed": gs["seed"],
                                   "W": w, "g": gs["cell"]["g"]})
                if not d.get("ok"):
                    raise RuntimeError("registry reset: %r" % (d,))
                env_add.update({"FG_RT_RELAY": "127.0.0.1:%d" % rel_port, "FG_E040_R": str(r),
                                "FG_E040_WARM": str(a.warm)})
            out = anyio.run(block.run_block, a, cfg)
            if r is not None:
                lg = conns[0].call({"op": "log"})
                out["relay_rows"] = lg["rows"]
                out["relay_errors"] = lg["errors"]
                out["r_ms"] = r
                for c in conns:
                    c.call({"op": "quit"})
        finally:
            for c in conns:
                try:
                    c.close()
                except OSError:
                    pass
            for p in procs:
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
    out["cond"] = a.cond
    out["masks"] = masks
    out["pinrun_self"] = getattr(sys, "_pinrun_info", None)
    out["timer_res"] = [res0, pinrun.timer_resolution()]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--warm", type=int, required=True)
    ap.add_argument("--meas", type=int, required=True)
    ap.add_argument("--masks", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--errlog", required=True)
    ap.add_argument("--strip-times", action="store_true")
    a = ap.parse_args()
    with open(a.config, encoding="utf-8") as fh:
        cfg = json.loads("\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith("#")))
    t = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        out = run(a, cfg, json.loads(a.masks))
        out["ok"] = True
    except BaseException as exc:  # noqa: BLE001 -- recorded, the orchestrator decides
        out = {"ok": False, "cond": a.cond, "error": "%s: %s" % (type(exc).__name__, str(exc)[:500]),
               "traceback": traceback.format_exc()}
    out["block_start"] = t
    if a.strip_times and out["ok"]:          # smoke: no time value is kept
        out["lat_n"] = len(out.pop("lat_ns"))
        rows = out.pop("relay_rows", None)
        if rows is not None:
            out["relay_row_len"] = sorted(set(len(x) for x in rows))
            out["relay_n"] = len(rows)
            out["relay_early"] = sum(1 for x in rows if x[6] - x[5] < x[7])
            out["relay_hold_ns_set"] = sorted(set(x[7] for x in rows))
    tmp = a.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False)
    os.replace(tmp, a.out)
    sys.exit(0 if out["ok"] else 1)


if __name__ == "__main__":
    main()
