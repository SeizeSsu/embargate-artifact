"""E40 pre-run checks P0-40-1 ... P0-40-4 without MCP processes (no time value is written).
python -B p0_check.py            -> p0/p0_results.json and p0/p0_log.txt"""
import base64
import hashlib
import heapq
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "code"))
import analyze as A  # noqa: E402
import e040block as B  # noqa: E402
import e040net as NET  # noqa: E402
import e040proxy as X  # noqa: E402
from freshgate import proxy as P  # noqa: E402
from freshgate.catalog import Catalog, synthetic_profile  # noqa: E402
from freshgate.core import CallCtx  # noqa: E402
from freshgate.evlog import EventLog  # noqa: E402
from freshgate.registry import Registry  # noqa: E402
from freshgate.sched import Scheduler  # noqa: E402
from freshgate.script import Script  # noqa: E402

cfg = A.load_cfg()
GS, W = cfg["gate_state"], cfg["workload"]
CELL, N = GS["cell"], cfg["warmup_calls"] + cfg["measured_calls"]
res = {}
lines = []


def ck(name, ok, text):
    res[name] = {"ok": bool(ok), "text": text}
    lines.append("%s %s: %s" % ("PASS" if ok else "FAIL", name, text))
    print(lines[-1])


class Link:
    """Direct stand-in for the relay: answers from the E040 registry server at once; may alter the answer."""

    def __init__(self, srv, sched, alter=None):
        self.srv, self.sched, self.alter, self.n = srv, sched, alter, 0

    def send(self, path, params, cb):
        self.n += 1
        d = self.srv.handle({"op": "get", "path": path, "params": dict(params or {}, _t=self.sched.now)})
        body = base64.b64decode(d["body"])
        cb(self.alter(body) if self.alter else body)


def server(method, T):
    s = NET.LogicalRegistryServer()
    r = s.handle({"op": "reset", "method": method, "cell": CELL, "seed": 1, "W": dict(W, T=T), "g": CELL["g"]})
    return s, base64.b64decode(r["pk"])


def gate(method, srv, pk, alter=None):
    sc = Scheduler()
    log = EventLog(sc.clock)
    ln = Link(srv, sc, alter)
    return X._make_gate(method, 0, CELL, GS["consts"], sc, ln, log, pk), sc, log, ln


script = Script(1, W, CELL["g"])
cat = Catalog([synthetic_profile(i) for i in range(5)], script)
h0 = cat.defs[0]["h"]


def call(g, sc, i, h=h0):
    got = []
    g.submit(CallCtx(0, i, sc.now, "synthetic-0", "probe_0", h, None, lambda v, r: got.append((v, r))))
    return got


def flip(body):
    d = json.loads(body)
    s = bytearray(base64.b64decode(d["sig"]))
    s[0] ^= 1
    d["sig"] = base64.b64encode(bytes(s)).decode()
    return json.dumps(d).encode()


# P0-40-1
srv, pk = server("a", 6000)
g, sc, log, ln = gate("a", srv, pk)
sc.clock.now = 61
v = [call(g, sc, i) for i in range(50)]
ck("P0-40-1a", type(g).__name__ == "StatusGate" and v == [[("ALLOW", None)]] * 50 and ln.n == 50,
   "StatusGate built through the replaced name make_gate_e015; 50 calls -> 50 ALLOW, %d requests" % ln.n)
X.install_net()
with open(P.__file__, "rb") as fh:
    same = cfg["fixed_sha256"]["code/freshgate/proxy.py"] == hashlib.sha256(fh.read()).hexdigest()
ck("P0-40-1b", P.ProxyState is X.NetState and P.HostLink is X.RelayLink and "a" in P.E015_METHODS and same,
   "names replaced at run time, proxy.py bytes unchanged")

# P0-40-2
nv = sum(1 for r in log.rows if r["ev"] == "verify" and r["comp"] == "v_status")
g2, sc2, log2, _ = gate("a", srv, pk, flip)
sc2.clock.now = 61
try:
    call(g2, sc2, 0)
    rej = False
except ValueError as exc:
    rej = str(exc) == "bad signature"
srv3, pk3 = server("a", 6000)
first = min(script.revocations, key=lambda r: r["tau"])
g3, sc3, log3, _ = gate("a", srv3, pk3)
sc3.clock.now = first["tau"]
rv = call(g3, sc3, 0, cat.defs[first["v"]]["h"])
ck("P0-40-2", nv == 50 and rej and rv == [("REJECT", "rev")],
   "50 answers -> %d Ed25519 checks (v_status); answer with one flipped signature bit refused: %s; revoked definition: %s" % (nv, rej, rv))

# P0-40-3 method (i): one epoch per call over the full block length
srv, pk = server("P_fix", CELL["L"] * (N + 2))
g, sc, log, ln = gate("P_fix", srv, pk)
g._send_latest(False)                        # certificate 0 (as the tick-0 periodic request)
sc.clock.now = 61
start_k = g.k
bad = 0
for i in range(N):
    sc.clock.now = CELL["d"] + 1 + CELL["L"] * (i + 1)
    n0, r0 = ln.n, len(log.rows)
    got = call(g, sc, i)
    ev = [(r["ev"], r.get("verdict") or r.get("comp")) for r in log.rows[r0:]]
    bad += got != [("ALLOW", None)] or ln.n != n0 + 1 or g.k != i + 1 or ev != [
        ("verdict", "DEFER"), ("query", "q_cert"), ("verify", "v_cert"), ("verdict", "ALLOW")]
ck("P0-40-3a", start_k == 0 and bad == 0,
   "%d calls: each DEFER -> 1 query -> 1 check -> apply -> ALLOW; deviating calls %d" % (N, bad))

# the answers signed at reset equal those of the unchanged registry at the same tick
T2 = 300 * 60
srv, pk = server("P_fix", T2)
s2 = Scheduler()
long_ = Script(1, dict(W, T=T2), CELL["g"])
reg = Registry("P_fix", CELL, long_, Catalog([synthetic_profile(i) for i in range(5)], long_), 1, s2, EventLog(s2.clock))
reg.schedule()
diff = 0
for t in [61 + 300 * n for n in range(59)]:
    while s2._q and s2._q[0][0] <= t:
        tt, _c, _n, fn, args = heapq.heappop(s2._q)
        s2.clock.now = tt
        fn(*args)
    s2.clock.now = t
    a = reg.handle("/epoch/latest", None)
    b = base64.b64decode(srv.handle({"op": "get", "path": "/epoch/latest", "params": {"_t": t}})["body"])
    diff += a != b
same = script.versions == long_.versions and script.revocations == long_.revocations
ck("P0-40-3b", diff == 0 and same,
   "59 epochs: answer bytes equal to the unchanged registry, different %d; longer horizon leaves versions and revocations unchanged: %s" % (diff, same))
late = [r for r in script.revocations if r["tau"] > 300 * cfg["warmup_calls"]]
ck("P0-40-3c", not late and 0 not in [r["v"] for r in script.revocations],
   "all revocations fall into the warm-up calls; the called definition is never revoked")

# P0-40-4 relay record, real processes over 127.0.0.1
ok4 = []
for r in (0, 10, 50):
    with open(os.devnull, "w") as dn:
        rp, port = B.start_net("e040net.py", ["--role", "registry"], "none", "registry", dict(os.environ), dn)
        lp, lport = B.start_net("e037net.py", ["--role", "relay", "--registry-port", str(port), "--kappa-ns", str(B.RELAY_TICK_NS)],
                                "none", "relay", dict(os.environ), dn)
    c, d = B.Conn(lport), B.Conn(port)
    d.call({"op": "reset", "method": "a", "cell": CELL, "seed": 1, "W": W, "g": 60})
    for i in range(20):
        x = c.call({"op": "get", "host": 0, "no": i, "delta": r, "path": "/status", "params": {"h": h0, "_t": 61}, "send_tick": 61})
        assert x["ok"], x
    rows = c.call({"op": "log"})["rows"]
    c.call({"op": "quit"})
    d.call({"op": "quit"})
    c.close()
    d.close()
    for p in (rp, lp):
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
    ok4.append([x[1] for x in rows] == list(range(20))
               and all(len(x) == 12 and x[7] == r * 10**6 and x[6] - x[5] >= x[7] for x in rows))
ck("P0-40-4", all(ok4), "r = 0, 10, 50: one row per request with answer time, send time and requested hold; early answers 0: %s" % ok4)

os.makedirs(os.path.join(HERE, "p0"), exist_ok=True)
with open(os.path.join(HERE, "p0", "p0_results.json"), "w", encoding="utf-8") as fh:
    json.dump(res, fh, indent=1)
with open(os.path.join(HERE, "p0", "p0_log.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
sys.exit(0 if all(x["ok"] for x in res.values()) else 1)
