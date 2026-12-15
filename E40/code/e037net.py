"""E37 shared registry server and delay relay over 127.0.0.1 TCP (registration 01_B11 0절 E37-2).
Standard library asyncio only. JSON lines; every answer echoes the request id.

python -B e037net.py --role registry
    {"op":"reset", method, cell, seed, W, g, t0_ns, kappa_ns} -> rebuild script / catalogue / registry (as
        freshgate.registry_proc); answer {"pk"}
    {"op":"pk"}                      -> {"pk"}
    {"op":"get", path, params}       -> t = registry tick at the moment the request is read; run the registry's
        own events up to tick t, then answer with the state at t (same order as registry_proc.py 36-47)
    {"op":"log"}                     -> run the remaining registry events; answer the registry rows, the request
        record and the event record
python -B e037net.py --role relay --registry-port P --kappa-ns K
    gate {"op":"get", host, no, delta, path, params} -> forwarded to the registry at once; the answer is held
        for delta * K ns counted from the moment the relay received it (link.py 3-7: the registry answers with
        its state at the send time; the response reaches the host delta later), then passed to the gate
    gate {"op":"pk"}                 -> forwarded, no hold
    {"op":"log"}                     -> per request: host, no, delta, path, arrival ns, registry answer ns,
        sent ns, requested hold ns, registry tick, registry ns, send tick, L_net (lateness of the hold, ns)
Both print "READY <port>" on stdout when listening. Binding: 127.0.0.1 only.
Registration v1.1: the hold is wait_until(registry answer ns + delta * K) (V1-2); both processes are started through
pinrun.py (core mask, 1 ms timer period, power throttling off; V1-1, V4).
"""
import argparse
import asyncio
import base64
import heapq
import json
import sys
import time

perf_ns = time.perf_counter_ns


def _line(obj):
    return json.dumps(obj, separators=(",", ":")).encode("utf-8") + b"\n"


from e037rt import wait_until  # noqa: E402 -- the one wait of registration v1.1 V1-2


# ------------------------------------------------------------------ registry
class RegistryServer:
    def __init__(self):
        self.st = None
        self.done = asyncio.Event()

    def reset(self, req):
        from freshgate.catalog import Catalog, synthetic_profile
        from freshgate.evlog import EventLog
        from freshgate.registry import Registry
        from freshgate.sched import Scheduler
        from freshgate.script import Script
        sc = Script(req["seed"], req["W"], req["g"])
        cat = Catalog([synthetic_profile(i) for i in range(sc.n_servers)], sc)
        sched = Scheduler()
        log = EventLog(sched.clock)
        reg = Registry(req["method"], req["cell"], sc, cat, req["seed"], sched, log)
        reg.schedule()
        self.st = {"sched": sched, "reg": reg, "log": log, "t0": int(req["t0_ns"]), "k": int(req["kappa_ns"]),
                   "requests": [], "events": [], "last_t": None}
        return {"ok": True, "pk": base64.b64encode(reg.pk).decode("ascii")}

    def _run_to(self, t):
        st = self.st
        sched = st["sched"]
        q = sched._q
        while q and q[0][0] <= t:
            tt, c, n, fn, args = heapq.heappop(q)
            sched.clock.now = tt
            fn(*args)
            st["events"].append([tt, c, n, perf_ns()])

    def handle(self, req):
        op = req.get("op")
        st = self.st
        if op == "reset":
            return self.reset(req)
        if op == "pk":
            return {"ok": True, "pk": base64.b64encode(st["reg"].pk).decode("ascii")}
        if op == "get":
            ns = perf_ns()
            t = (ns - st["t0"]) // st["k"]
            if t < 0:
                return {"ok": False, "error": "request before t0 (tick %d)" % t}
            if st["last_t"] is not None and t < st["last_t"]:
                return {"ok": False, "error": "registry tick went back %d < %d" % (t, st["last_t"])}
            st["last_t"] = t
            self._run_to(t)
            st["sched"].clock.now = t
            body = st["reg"].handle(req["path"], req.get("params"))
            st["requests"].append([t, ns, req["path"], req.get("params"), req.get("host"), req.get("no")])
            return {"ok": True, "body": base64.b64encode(body).decode("ascii"), "reg_t": t, "reg_ns": ns}
        if op == "log":
            self._run_to(float("inf"))
            return {"ok": True, "rows": st["log"].rows, "requests": st["requests"], "events": st["events"],
                    "pinrun": getattr(sys, "_pinrun_info", None)}
        if op == "quit":
            self.done.set()
            return {"ok": True}
        return {"ok": False, "error": "unknown op %r" % (op,)}

    async def conn(self, reader, writer):
        try:
            while True:
                raw = await reader.readline()
                if not raw:
                    break
                req = json.loads(raw)
                try:
                    resp = self.handle(req)
                except Exception as exc:  # noqa: BLE001 -- answered as an error, the caller records it
                    resp = {"ok": False, "error": "%s: %s" % (type(exc).__name__, str(exc)[:300])}
                resp["id"] = req.get("id")
                writer.write(_line(resp))
                await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()


# ------------------------------------------------------------------ relay
class Relay:
    def __init__(self, kappa_ns):
        self.k = int(kappa_ns)
        self.reg_r = None
        self.reg_w = None
        self.futs = {}
        self.next_id = 0
        self.rows = []
        self.errors = []
        self.done = asyncio.Event()

    async def open_registry(self, port):
        self.reg_r, self.reg_w = await asyncio.open_connection("127.0.0.1", port)
        asyncio.get_running_loop().create_task(self._read_registry())

    async def _read_registry(self):
        while True:
            line = await self.reg_r.readline()
            if not line:
                break
            d = json.loads(line)
            f = self.futs.pop(d["id"], None)
            if f is not None and not f.done():
                f.set_result((d, perf_ns()))
        for f in self.futs.values():
            if not f.done():
                f.set_exception(RuntimeError("registry connection closed"))

    def _ask(self, obj):
        i = self.next_id
        self.next_id += 1
        obj = dict(obj)
        obj["id"] = i
        f = asyncio.get_running_loop().create_future()
        self.futs[i] = f
        self.reg_w.write(_line(obj))
        return f

    async def one(self, req, writer):
        rid = req.get("id")
        try:
            if req["op"] == "pk":
                d, _ = await self._ask({"op": "pk"})
                d["id"] = rid
                writer.write(_line(d))
                return
            arr = perf_ns()
            delta = int(req["delta"])
            d, reg_ns = await self._ask({"op": "get", "path": req["path"], "params": req.get("params"),
                                         "host": req.get("host"), "no": req.get("no")})
            hold = delta * self.k
            late = await wait_until(reg_ns + hold)
            out = perf_ns()
            if not d.get("ok"):
                self.errors.append([req.get("host"), req.get("no"), d.get("error")])
            writer.write(_line({"id": rid, "ok": d.get("ok"), "body": d.get("body"), "error": d.get("error"),
                                "reg_t": d.get("reg_t"),
                                "relay": [arr, reg_ns, out, hold, late]}))
            # row: host, no, delta, path, arrival ns, registry answer ns, sent ns, hold ns, registry tick,
            #      registry ns, send tick, L_net (wait_until lateness ns, v1.1 V1-2)
            self.rows.append([req.get("host"), req.get("no"), delta, req.get("path"), arr, reg_ns, out, hold,
                              d.get("reg_t"), d.get("reg_ns"), req.get("send_tick"), late])
        except Exception as exc:  # noqa: BLE001
            self.errors.append([req.get("host"), req.get("no"), "%s: %s" % (type(exc).__name__, str(exc)[:300])])

    async def conn(self, reader, writer):
        loop = asyncio.get_running_loop()
        try:
            while True:
                raw = await reader.readline()
                if not raw:
                    break
                req = json.loads(raw)
                op = req.get("op")
                if op in ("get", "pk"):
                    loop.create_task(self.one(req, writer))
                elif op == "log":
                    writer.write(_line({"id": req.get("id"), "ok": True, "rows": self.rows, "errors": self.errors,
                                        "kappa_ns": self.k, "pinrun": getattr(sys, "_pinrun_info", None)}))
                    await writer.drain()
                elif op == "quit":
                    writer.write(_line({"id": req.get("id"), "ok": True}))
                    await writer.drain()
                    self.done.set()
                else:
                    writer.write(_line({"id": req.get("id"), "ok": False, "error": "unknown op"}))
        except (ConnectionError, asyncio.IncompleteReadError):
            pass


async def amain(a):
    if a.role == "registry":
        obj = RegistryServer()
    else:
        obj = Relay(a.kappa_ns)
        await obj.open_registry(a.registry_port)
    server = await asyncio.start_server(obj.conn, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    sys.stdout.write("READY %d\n" % port)
    sys.stdout.flush()
    async with server:
        await obj.done.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", choices=["registry", "relay"], required=True)
    ap.add_argument("--registry-port", type=int, default=0)
    ap.add_argument("--kappa-ns", type=int, default=0)
    a = ap.parse_args()
    asyncio.run(amain(a))


if __name__ == "__main__":
    main()
