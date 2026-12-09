"""P7-E015 reference simulator for P_fix / e / e_rx0 (and the diagnostic P comparison): the E014 simulator.

sims/sim_e014.py is a byte copy of P7-E014/run.py (sha256 4c687601aa8f21a1ee08d248e86888e746abeadca4c530454c590d198a55ff22,
checked before loading). Only its simulator part is used: gen_workload(seed, W, g) and Sim(method, cp, wl, seed).run();
the E014 driver (main) never runs. Input = the replay script of one (cell, seed): run.py checks per run that the
simulator workload equals the implementation script (column script_equal), i.e. both sides replay the same script.
Per-call verdicts are read from Sim.calls after run() (entered_hold, dec, reason, at, t) -- the same reading as
code/simref.py. The E014 simulator has no catch-up (cumulative cert lists, E003 lineage), so its catch-up counters
are 0 by construction (README E15-06).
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
    return mod


class SimRef14:
    def __init__(self, path, sha):
        self.mod = load(path, "p7_e015_sim_e014", sha)

    def run(self, method, cell, consts, seed, W, sim_cls=None):
        mod = self.mod
        cp = {"L": cell["L"], "d": cell["d"], "r": cell["r"], "p_late": cell["p_late"], "dist": cell["dist"],
              "Delta": consts["Delta"], "rho": consts["rho"], "T": consts["T"], "warm": consts["warm"],
              "g": cell["g"], "late_max_mult": cell["late_max_mult"],
              "t_o": None, "W": 0}                       # no outage (E012 part A cells)
        wl = mod.gen_workload(seed, W, cell["g"])
        sim = (sim_cls or mod.Sim)(method, cp, wl, seed)
        out = sim.run()
        out["catchup_queries"] = 0                       # E014 simulator: no catch-up (README E15-06)
        out["catchup_certs"] = 0
        per_call = {}
        for h in range(len(sim.calls)):
            for idx, c in enumerate(sim.calls[h]):
                verdict, reason = DEC_MAP[c["dec"]]
                per_call[(h, idx)] = {"first": "DEFER" if c.get("entered_hold") else verdict,
                                      "final": verdict, "reason": reason, "at": c["at"], "call_t": c["t"]}
        return wl, out, per_call, sim
