#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E008d step 1 (design 8절 P7-E008d row, fixed procedure 1-2; README E8d-03): simulator-only pre-check.
Copy of P7-E008c precheck.py; changes: run-ID strings, simulators = the patched copies in P7-E008d/sims (config).
Original P7-E008c text:
P7-E008c step 1 (design 8절 P7-E008c row, fixed procedure 1-2; README E8c-02): simulator-only pre-check.

Runs the reference simulator (P7-E011 sims, R-TUF on, sha256 checked; read-only import) for method P on the
delay-violation cells and seeds of config.yaml, and counts per run:
  sim_catchup_queries  catch-up range requests sent at t >= warm (the simulator's only catch-up counter)
  sim_reject_timeout   calls whose final verdict is REJECT with reason timeout (all ticks)
Writes precheck.csv (one row per (cell, seed)) and log_precheck.txt. Exit code 0 when both sums are >= 1
(implementation run may proceed), 3 otherwise (test not established; jobs.py then stops).

Usage: python precheck.py [--config config.yaml]
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
from datetime import datetime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
from simref import SimRef  # noqa: E402

COLS = ["cell", "L", "d", "g", "r", "p_late", "method", "seed", "sim_catchup_queries", "sim_catchup_certs",
        "sim_reject_timeout", "sim_N1_run", "sim_calls", "sim_held"]


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))


def sha_file(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    a = ap.parse_args()
    cfg_path = a.config if os.path.isabs(a.config) else os.path.join(HERE, a.config)
    cfg = load_config(cfg_path)
    logf = open(os.path.join(HERE, "log_precheck.txt"), "w", encoding="utf-8", newline="\n")

    def log(msg):
        print(msg, flush=True)
        logf.write(msg + "\n"); logf.flush()

    log("P7-E008d precheck start %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    log("precheck.py sha256 %s" % sha_file(os.path.abspath(__file__)))
    log("config.yaml sha256 %s" % sha_file(cfg_path))
    log("code/simref.py sha256 %s" % sha_file(os.path.join(HERE, "code", "simref.py")))
    log("python %s (%s)" % (sys.version.replace("\n", " "), sys.executable))
    S = cfg["simulators"]
    ref = SimRef(os.path.normpath(os.path.join(HERE, S["e004b"])), S["e004b_sha256"],
                 os.path.normpath(os.path.join(HERE, S["e006"])), S["e006_sha256"])
    log("simulators loaded (P7-E008d patched copies, late delay d + U[1, late_max_mult * L]; R-TUF on): sim_e004b sha256 %s, sim_e006 sha256 %s (checked); RTUF %s, RTUF_CLAUSE2 %s"
        % (S["e004b_sha256"], S["e006_sha256"], ref.e004b.RTUF, ref.e004b.RTUF_CLAUSE2))
    m = cfg["precheck"]["method"]
    log("rule: %s" % cfg["precheck"]["rule"])
    rows = []
    for cid in cfg["delay_violation_cells"]:
        c = cfg["cells"][cid]
        for seed in cfg["seeds"]:
            _wl, out, calls = ref.run(m, c, cfg["consts"], seed, cfg["workload"])
            to = sum(1 for s in calls.values() if s["final"] == "REJECT" and s["reason"] == "timeout")
            rows.append({"cell": cid, "L": c["L"], "d": c["d"], "g": c["g"], "r": c["r"], "p_late": c["p_late"],
                         "method": m, "seed": seed, "sim_catchup_queries": out["catchup_queries"],
                         "sim_catchup_certs": out["catchup_certs"], "sim_reject_timeout": to,
                         "sim_N1_run": out["N1_run"], "sim_calls": out["calls"], "sim_held": out["held"]})
        sub = [r for r in rows if r["cell"] == cid]
        log("%s %s: seeds %d, catch-up queries (t>=warm) %d, REJECT_TIMEOUT %d, N1max %d" % (
            cid, m, len(sub), sum(r["sim_catchup_queries"] for r in sub), sum(r["sim_reject_timeout"] for r in sub),
            max(r["sim_N1_run"] for r in sub)))
    with open(os.path.join(HERE, "precheck.csv"), "w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(COLS)
        for r in rows:
            w.writerow([r[k] for k in COLS])
    cu = sum(r["sim_catchup_queries"] for r in rows)
    to = sum(r["sim_reject_timeout"] for r in rows)
    ok = cu >= 1 and to >= 1
    log("precheck total (method %s): catch-up queries %d, REJECT_TIMEOUT %d -> %s" % (
        m, cu, to, "ESTABLISHED (implementation run may proceed)" if ok else "NOT ESTABLISHED (no implementation run)"))
    log("P7-E008d precheck end %s" % datetime.now().isoformat(timespec="seconds"))
    logf.close()
    sys.exit(0 if ok else 3)


if __name__ == "__main__":
    main()
