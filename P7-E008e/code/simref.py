"""Reference simulators for P7-E008d (copy of P7-E008c code/simref.py; only change: cp key late_max_mult, README E8d-01;
simulators are the patched copies in P7-E008d/sims, not P7-E011/sims).
Original docstring of the P7-E008c file:
Reference simulators for P7-E008c (copy of P7-E008b code/simref.py; only change: per-call field call_t, README E8c-04).
Original docstring of the P7-E008b file:
Reference simulators for P7-E008b (read-only import, never modified; README E8b-04).

P, P_od, (a), (b+), (c2), (d): P7-E011/sims/sim_e004b.py (= P7-E004b/run.py + R-TUF patch, E011 README E11-01..E11-06).
P_q:                           P7-E011/sims/sim_e006.py  (= P7-E006/run.py  + R-TUF patch).
Both modules are loaded with importlib from their own folder after a sha256 check against config.yaml, with
bytecode writing disabled (no __pycache__ in the P7-E011 folder). R-TUF is switched ON in both modules for the
whole process (module flags RTUF = True, RTUF_CLAUSE2 = True). In the patched copies those flags only change the
(b+) code path (E011 재현.md: every added branch is under RTUF or self.m == "b_plus").
Per-call verdicts are read from Sim.calls after Sim.run() (fields entered_hold, dec, reason, at), counts from
the run() output dict -- the same reading as P7-E008 code/simref.py.
"""
import hashlib
import importlib.util
import sys

DEC_MAP = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"), "reject": ("REJECT", "timeout")}


def load(path, name, sha256):
    with open(path, "rb") as fh:
        got = hashlib.sha256(fh.read()).hexdigest()
    if got != sha256:
        raise RuntimeError("simulator %s sha256 %s != expected %s" % (path, got, sha256))
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    mod.RTUF = True
    mod.RTUF_CLAUSE2 = True
    return mod


class SimRef:
    def __init__(self, e004b_path, e004b_sha, e006_path, e006_sha):
        self.e004b = load(e004b_path, "p7_e011_sim_e004b", e004b_sha)
        self.e006 = load(e006_path, "p7_e011_sim_e006", e006_sha)

    def module_for(self, method):
        return self.e006 if method == "P_q" else self.e004b

    def run(self, method, cell, consts, seed, W):
        mod = self.module_for(method)
        assert mod.RTUF is True and mod.RTUF_CLAUSE2 is True
        cp = {"L": cell["L"], "d": cell["d"], "r": cell["r"], "p_late": cell["p_late"], "dist": cell["dist"],
              "Delta": consts["Delta"], "rho": consts["rho"], "T": consts["T"], "warm": consts["warm"],
              "g": cell["g"],
              "late_max_mult": cell["late_max_mult"]}           # P7-E008d (E8d-01): passed to the patched sims copy
        wl = mod.gen_workload(seed, W, cell["g"])
        sim = mod.Sim(method, cp, wl, seed)
        out = sim.run()
        per_call = {}
        for h in range(len(sim.calls)):
            for idx, c in enumerate(sim.calls[h]):
                verdict, reason = DEC_MAP[c["dec"]]
                per_call[(h, idx)] = {"first": "DEFER" if c.get("entered_hold") else verdict,
                                      "final": verdict, "reason": reason, "at": c["at"],
                                  "call_t": c["t"]}          # P7-E008c: hold length on the simulator side (E8c-04)
        return wl, out, per_call
