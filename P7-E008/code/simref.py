"""Reference simulators (read-only import, never modified; README E8-01).

P, P_od, (a), (b+), (c2), (d): P7-E004b/run.py (sha256 f1e8572ea90c...; README CB-01..CB-12).
P_q:                           P7-E006/run.py  (sha256 c446ecb138b0...; README C-01..C-13).
The module files are loaded with importlib from their own folders and their sha256 is checked
against config.yaml before use. Per-call verdicts are read from Sim.calls after Sim.run()
(fields entered_hold, dec, reason, at), counts from the run() output dict.
"""
import hashlib
import importlib.util

DEC_MAP = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"), "reject": ("REJECT", "timeout")}


def load(path, name, sha256):
    with open(path, "rb") as fh:
        got = hashlib.sha256(fh.read()).hexdigest()
    if got != sha256:
        raise RuntimeError("simulator %s sha256 %s != expected %s" % (path, got, sha256))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SimRef:
    def __init__(self, e004b_path, e004b_sha, e006_path, e006_sha):
        self.e004b = load(e004b_path, "p7_e004b_sim", e004b_sha)
        self.e006 = load(e006_path, "p7_e006_sim", e006_sha)

    def module_for(self, method):
        return self.e006 if method == "P_q" else self.e004b

    def workload(self, method, seed, W, g):
        return self.module_for(method).gen_workload(seed, W, g)

    def run(self, method, cell, consts, seed, W):
        mod = self.module_for(method)
        cp = {"L": cell["L"], "d": cell["d"], "r": cell["r"], "p_late": cell["p_late"], "dist": cell["dist"],
              "Delta": consts["Delta"], "rho": consts["rho"], "T": consts["T"], "warm": consts["warm"],
              "g": cell["g"]}
        wl = mod.gen_workload(seed, W, cell["g"])
        sim = mod.Sim(method, cp, wl, seed)
        out = sim.run()
        per_call = {}
        for h in range(len(sim.calls)):
            for idx, c in enumerate(sim.calls[h]):
                verdict, reason = DEC_MAP[c["dec"]]
                per_call[(h, idx)] = {"first": "DEFER" if c.get("entered_hold") else verdict,
                                      "final": verdict, "reason": reason, "at": c["at"]}
        return wl, out, per_call
