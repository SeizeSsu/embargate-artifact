"""K4 registry as its own process for proxy mode (JSON lines over stdio; README E8-18).

python -m freshgate.registry_proc
{"op":"reset", method, cell, seed, W, g} -> rebuild script/catalogue/registry; returns the cert public key
{"op":"get", t, path, params}            -> run the registry's own events up to tick t (all of them are
                                            judgment / registration / signing, which precede any send at
                                            tick t), then answer with the state at t (base64 body)
{"op":"log"}                             -> the registry's K8 rows (judge events)
"""
import base64
import json
import sys

from .catalog import Catalog, synthetic_profile
from .evlog import EventLog
from .registry import Registry
from .sched import Scheduler
from .script import Script


def main():
    st = {}
    out = sys.stdout.buffer
    for raw in sys.stdin.buffer:
        req = json.loads(raw)
        op = req["op"]
        if op == "reset":
            sc = Script(req["seed"], req["W"], req["g"])
            cat = Catalog([synthetic_profile(i) for i in range(sc.n_servers)], sc)
            sched = Scheduler()
            log = EventLog(sched.clock)
            reg = Registry(req["method"], req["cell"], sc, cat, req["seed"], sched, log)
            reg.schedule()
            st = {"sched": sched, "reg": reg, "log": log, "requests": 0}
            resp = {"ok": True, "pk": base64.b64encode(reg.pk).decode("ascii")}
        elif op == "get":
            sched = st["sched"]
            q = sched._q
            import heapq
            while q and q[0][0] <= req["t"]:
                t, _c, _n, fn, args = heapq.heappop(q)
                sched.clock.now = t
                fn(*args)
            sched.clock.now = req["t"]
            body = st["reg"].handle(req["path"], req.get("params"))
            st["requests"] += 1
            resp = {"ok": True, "body": base64.b64encode(body).decode("ascii")}
        elif op == "log":
            sched = st["sched"]
            q = sched._q
            import heapq
            while q:
                t, _c, _n, fn, args = heapq.heappop(q)
                sched.clock.now = t
                fn(*args)
            resp = {"ok": True, "rows": st["log"].rows, "requests": st["requests"]}
        else:
            resp = {"ok": False, "error": "unknown op"}
        out.write(json.dumps(resp, separators=(",", ":")).encode("utf-8") + b"\n")
        out.flush()


if __name__ == "__main__":
    main()
