"""E40 registry server: freshgate registry behind the E37 TCP server, answering at a logical tick.

python -B e040net.py --role registry

e037net.py is not changed. Its RegistryServer reads the registry tick from the wall clock; here the tick of a request is
the proxy's logical tick, carried in params["_t"] (removed before the registry sees the request). Everything else
(TCP, JSON lines, reset, log, the registry object, its signatures) is the e037net / freshgate code.

method "a" (PA): the registry's own events up to tick t run, then Registry.handle answers (signed status, one Ed25519
    signature per request, as freshgate).
method "P_fix" (PH): all epoch certificates are signed at reset, in tick order, by the registry's own events (a
    registry signs certificate k at tick k * L, i.e. d + 1 ticks before the held call asks for it). The answer for
    tick t is the latest certificate at t: certs[t // L]. p0_check.py compares these bytes with those of the
    unchanged registry whose clock is moved to t.
"""
import base64

import e037net as N
from freshgate import canon


_Base = N.RegistryServer


class LogicalRegistryServer(_Base):
    def reset(self, req):
        req = dict(req)
        req.setdefault("t0_ns", 0)
        req.setdefault("kappa_ns", 1)
        resp = _Base.reset(self, req)
        self.st["method"] = req["method"]
        if req["method"] == "P_fix":
            self._run_to(float("inf"))
            resp["n_certs"] = len(self.st["reg"].certs)
        return resp

    def handle(self, req):
        if req.get("op") != "get":
            return _Base.handle(self, req)
        ns = N.perf_ns()
        st = self.st
        reg = st["reg"]
        params = dict(req.get("params") or {})
        t = int(params.pop("_t"))
        if st["last_t"] is not None and t < st["last_t"]:
            return {"ok": False, "error": "registry tick went back %d < %d" % (t, st["last_t"])}
        st["last_t"] = t
        if st["method"] == "P_fix":
            if req["path"] != "/epoch/latest":
                return {"ok": False, "error": "unexpected request %s" % req["path"]}
            body = canon.cbytes(reg.certs[t // reg.L])
        else:
            self._run_to(t)
            st["sched"].clock.now = t
            body = reg.handle(req["path"], params or None)
        st["requests"].append([t, ns, req["path"], None, req.get("host"), req.get("no")])
        return {"ok": True, "body": base64.b64encode(body).decode("ascii"), "reg_t": t, "reg_ns": ns}


if __name__ == "__main__":
    N.RegistryServer = LogicalRegistryServer
    N.main()
