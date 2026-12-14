# -*- coding: utf-8 -*-
"""E39 part W: witness of the attainment of the Proposition 1 bound (01_B12_사전등록.md v1, 3-5, 7-2..7-4; decision
). Twelve deterministic cases (README E39i-W1): the ten (d, theta) cases d in {10, 60} x theta in {0, -10, -60,
+10, +60} on the E26 clock-offset simulator (byte copy, loaded read-only) with the chained gate P_fix, and d = 60,
theta = 0 on the implementation (E36 run_o.py run_one, condition K0, cell G15) with the chained gate (RC300) and
(e). Only the workload script and the delays are set (code/e039witness.py). Expected N1 = L + d - theta - 2.

Usage (E08-freeze venv, PYTHONUTF8=1): python -B run_w39.py --config config.yaml --out out/W
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
import common39 as C  # noqa: E402
import e039witness as WT  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = C.load_config(os.path.join(HERE, args.config))
    out = os.path.join(HERE, args.out)
    os.makedirs(out, exist_ok=True)
    log = C.Logger(os.path.join(out, "log.txt"), "w")
    log("P7-E039 part W start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    rows = []
    try:
        Wc = cfg["W"]
        k = Wc["k_epoch"]
        log("run_w39.py sha256 %s · e039witness.py %s · config %s" % (
            C.sha_file(__file__), C.sha_file(os.path.join(HERE, "code", "e039witness.py")),
            C.sha_file(os.path.join(HERE, args.config))))
        for key in ("run", "config"):
            got = C.sha_file(C.P(cfg["e026"][key]))
            log("E026 %s sha256 %s %s" % (key, got, "ok" if got == cfg["e026"][key + "_sha256"] else "MISMATCH"))
            if got != cfg["e026"][key + "_sha256"]:
                raise RuntimeError("E026 sha256 mismatch")
        # ---------------- simulator cases (E26)
        e26 = load("p7e026_run", C.P(cfg["e026"]["run"]))
        c26 = e26.load_config(C.P(cfg["e026"]["config"]))
        cps = e26.e026_cells(c26)
        Sim = WT.sim_class(e26.Sim, k)
        for d, theta in Wc["cases"]:
            for method in Wc["methods_all"]:
                cp = dict(cps[("G15f", "s0")])
                cp["d"] = d
                L = cp["L"]
                wl0 = e26.gen_workload(1, c26["workload"], cp)
                wl, x0, v0 = WT.sim_workload(wl0, cp["servers"] * cp["tools_per_server"], cp["hosts"], L, d, theta, k)
                tau, t_star, bound = WT.witness_times(L, d, theta, k)
                theta_l = [theta] * cp["hosts"]
                res = {"status": "fail"}
                for attempt in (1, 2):
                    try:
                        sim = Sim(method, cp, wl, 1, theta_l)
                        res = sim.run()
                        res["status"] = "ok" if attempt == 1 else "retry_ok"
                        break
                    except Exception:
                        log("ERROR W sim d %d theta %d attempt %d\n%s" % (d, theta, attempt, traceback.format_exc()))
                n1 = res.get("N1_run", "")
                rows.append({"case": "sim_d%d_t%+d_%s" % (d, theta, method), "model": "simulator E026", "method": method,
                             "L": L, "d": d, "theta": theta, "k": k, "tau": tau, "t_star": t_star, "tool": x0,
                             "version": v0, "N1": n1, "expected": bound, "match": int(n1 == bound),
                             "range_requests": res.get("catchup_queries", ""), "held": res.get("held", ""),
                             "status": res["status"]})
                log("sim d %d theta %+d %s: N1 %s expected %d" % (d, theta, method, n1, bound))
        # ---------------- implementation cases (E36 run_o.run_one, K0)
        ro = load("p7e036_run_o_w", C.P(cfg["e036_dir"], "run_o.py"))
        c36 = C.e036_cfg(cfg)
        d, theta = Wc["both_methods_case"]
        cell_id = "G15"
        cell = ro.R34_cfg(c36)["cells"][cell_id]
        if cell["d"] != d or theta != 0:
            raise RuntimeError("implementation witness needs d = %d, theta = 0 (cell %s d %d)" % (d, cell_id, cell["d"]))
        L = cell["L"]
        orig_script = ro.Script
        info = {}

        def wscript(seed, W, g):
            sc = orig_script(seed, W, g)
            sc, x0, v0 = WT.impl_script(sc, L, d, theta, k)
            info["x0"], info["v0"] = x0, v0
            return sc
        ro.Script = wscript
        ro.e036h.E036Link = WT.link_class(ro.e036h.E036Link, k)
        tau, t_star, bound = WT.witness_times(L, d, theta, k)
        for method in Wc["both_methods"]:
            m = "chain" if method == "P_fix" else "e"
            row = {}
            for attempt in (1, 2):
                try:
                    row, _hr = ro.run_one(c36, "K0", m, cell_id, 1, None, 0)
                    row["status"] = row.get("status", "ok") if attempt == 1 else "retry_" + row.get("status", "ok")
                    break
                except Exception:
                    log("ERROR W impl %s attempt %d\n%s" % (m, attempt, traceback.format_exc()))
            n1 = int(row["N1_run"]) if row.get("N1_run", "") != "" else ""
            rows.append({"case": "impl_d%d_t%+d_%s" % (d, theta, m), "model": "implementation (K0, cell G15)",
                         "method": "RC300" if m == "chain" else "e", "L": L, "d": d, "theta": theta, "k": k, "tau": tau,
                         "t_star": t_star, "tool": info.get("x0", ""), "version": info.get("v0", ""), "N1": n1,
                         "expected": bound, "match": int(n1 == bound), "range_requests": "", "held": row.get("held", ""),
                         "status": row.get("status", "fail")})
            log("impl %s: N1 %s expected %d (log_sha256 %s)" % (m, n1, bound, row.get("log_sha256", "")[:16]))
        cols = ["case", "model", "method", "L", "d", "theta", "k", "tau", "t_star", "tool", "version", "N1", "expected",
                "match", "range_requests", "held", "status"]
        C.write_text(os.path.join(out, "witness.csv"), C.csv_text(cols, rows))
        n_ok = sum(r["match"] for r in rows)
        log("witness: %d/%d cases N1 = expected -> %s" % (n_ok, len(rows), "증인 일치" if n_ok == len(rows) == 12 else "불일치"))
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        if rows:
            C.write_text(os.path.join(out, "witness_partial.csv"), C.csv_text(list(rows[0].keys()), rows))
        log("P7-E039 part W end (failed) %s" % datetime.now().isoformat(timespec="seconds"))
        sys.exit(1)
    log("P7-E039 part W end %s" % datetime.now().isoformat(timespec="seconds"))


if __name__ == "__main__":
    main()
