#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E019 (B06 3절): final CallGate (P_fix) proxy in front of three unmodified frameworks (4 settings),
cells G15 · G16 (= E014 G16m1) · D06m2 · D16m2, seeds 1-30 + seeds 1-5 a second time (560 framework runs).

Registration: 연구/P7_MCP도구신선도/01_B06_사전등록.md v1.4 (commit aedaedde) 0절 + 3절.
Harness: P7-E009b relay (code/e009: shim.py, connector.py unchanged; drive_one.py allowed changes 1-4) and
code/freshgate = P7-E015 copy with P7-E009b assign_call_idx merged into proxy.py (P0 ③).
Reference: sims/sim_e019.py = P7-E018 sim_e018 + option h_override (allowed change 7).

Steps (one invocation):
  pre    code sha256 checks, cell check against P7-E014 config, script equality, drive host per (cell, seed)
         (10-host sim, most range requests, ties -> smaller host), 10-host reference rows, V2 (drive-host sub-run =
         10-host column), V4 (h_override with the call-time definition = option off), expected path events
  main   framework runs (rep-major order), each followed by the main-criterion sub-run (h_override = h the proxy saw)
         and the call-time sub-run (auxiliary column); first-attempt failure -> one retry with the same input
  post   framework code check (pre/post), V3 (openai_agents_default G15 seeds 1-30 = P7-E015 proxy G15 P_fix
         host projection), aggregation, verdict.md
Logical integer ticks only. Wall-clock time is used only for the resource stop and log stamps.

Usage (P7-E008 venv python, PYTHONUTF8=1):
  python -B run.py --config config.yaml                     everything
  python -B run.py --config config.yaml --resume            keep finished runs in results.csv
  python -B run.py --config config.yaml --aggregate-only
  python -B run.py --config config.yaml --out <dir> --only-seeds 1 --only-cells D16m2 --only-reps 1   (smoke, scratchpad)
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import ast  # noqa: E402
import base64  # noqa: E402
import csv  # noqa: E402
import gzip  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
os.environ["PYTHONUTF8"] = "1"

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = HERE
CODE = os.path.join(HERE, "code")
sys.path.insert(0, CODE)

from freshgate import evlog  # noqa: E402
from freshgate.catalog import Catalog, synthetic_profile  # noqa: E402
from freshgate.harness import host_projection  # noqa: E402
from freshgate.link import HostLink  # noqa: E402
from freshgate.script import Script  # noqa: E402

LOGF = None
SIM = None
DEC_MAP = {"allow": ("ALLOW", None), "block": ("REJECT", "rev"), "reject": ("REJECT", "timeout")}
N_HOSTS = 10


def log(msg):
    line = "[%s] %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    if LOGF is not None:
        LOGF.write(line + "\n")
        LOGF.flush()


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def P(rel):
    return os.path.normpath(os.path.join(HERE, rel))


def write_csv(path, cols, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


# ------------------------------------------------------------------ simulator (sims/sim_e019.py)
def load_sim(cfg):
    S = cfg["simulator"]
    path = P(S["file"])
    got = sha_file(path)
    if got != S["sha256"]:
        raise SystemExit("sim_e019.py sha256 %s != config %s" % (got, S["sha256"]))
    spec = importlib.util.spec_from_file_location("p7e019_sim", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class RecSim(mod.ObsSim):
        """Observer only (no behaviour change): records every drawn delay per host in draw order."""

        def __init__(self, *a, **k):
            mod.ObsSim.__init__(self, *a, **k)
            self.x_delay = [[] for _ in range(mod.N_HOSTS)]

        def delay(self, h, lab=None):
            v = mod.Sim.delay(self, h, lab)
            self.x_delay[h].append(v)
            return v
    mod.RecSim = RecSim
    return mod


def sim_cp(cell, consts, h_override=None):
    cp = {"L": cell["L"], "d": cell["d"], "r": cell["r"], "p_late": cell["p_late"], "dist": cell["dist"],
          "Delta": consts["Delta"], "rho": consts["rho"], "T": consts["T"], "warm": consts["warm"], "g": cell["g"],
          "late_max_mult": cell["late_max_mult"], "crn": False}
    if h_override is not None:
        cp["h_override"] = h_override
    return cp


def run_sim(cfg, cell, seed, only_host=None, h_override=None):
    """sim_e019 P_fix, sequential delays (CRN off). only_host: drive-host sub-run (allowed change 6: the 10-host
    workload is generated unchanged; only that host's calls are scheduled)."""
    wl = SIM.gen_workload(seed, cfg["workload"], cell["g"])
    wl_run = wl
    if only_host is not None:
        wl_run = dict(wl)
        wl_run["calls"] = [wl["calls"][h] if h == only_host else [] for h in range(N_HOSTS)]
    sim = SIM.RecSim("P_fix", sim_cp(cell, cfg["consts"], h_override), wl_run, seed)
    out = sim.run()
    return wl, sim, out


def host_view(sim, h, d):
    """Per-call (verdict, reason, tick) and counts of host h from a finished simulator."""
    calls = []
    for ci, c in enumerate(sim.calls[h]):
        v, r = DEC_MAP[c["dec"]]
        calls.append({"ci": ci, "t": c["t"], "x": c["x"], "v": c["v"], "verdict": v, "reason": r, "at": c["at"],
                      "held": bool(c.get("entered_hold"))})
    n1 = 0
    for c in calls:
        if c["verdict"] == "ALLOW" and c["v"] in sim.R_revoked and sim.R_revoked[c["v"]][0] <= c["at"]:
            n1 = max(n1, c["at"] - sim.R_revoked[c["v"]][0])
    return {"calls": calls, "N1_run": n1, "held": sum(1 for c in calls if c["held"]),
            "range": len(sim.x_range[h]), "timeout": sum(1 for c in calls if c["reason"] == "timeout"),
            "late": sum(1 for x in sim.x_delay[h] if x > d), "requests": len(sim.x_delay[h])}


# ------------------------------------------------------------------ framework code check (as P7-E009b)
def tree_hash(root):
    out = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d != "__pycache__")
        for fn in sorted(fns):
            if fn.endswith(".pyc"):
                continue
            p = os.path.join(dp, fn)
            out[os.path.relpath(p, root).replace("\\", "/")] = sha_file(p)
    return out


def record_check(sp, dist_names):
    res = {}
    norm = lambda s: s.lower().replace("-", "_")  # noqa: E731
    infos = {}
    for d in os.listdir(sp):
        if d.endswith(".dist-info"):
            infos[norm(d[:-len(".dist-info")].rsplit("-", 1)[0])] = d
    for name in dist_names:
        di = infos.get(norm(name))
        if di is None:
            res[name] = {"dist_info": None, "files": 0, "mismatch": None, "missing": None}
            continue
        n = mism = missing = 0
        with open(os.path.join(sp, di, "RECORD"), encoding="utf-8", newline="") as fh:
            for row in csv.reader(fh):
                if len(row) < 2 or not row[1].startswith("sha256="):
                    continue
                p = os.path.normpath(os.path.join(sp, row[0]))
                n += 1
                if not os.path.exists(p):
                    missing += 1
                    continue
                with open(p, "rb") as f2:
                    dig = base64.urlsafe_b64encode(hashlib.sha256(f2.read()).digest()).rstrip(b"=").decode()
                if "sha256=" + dig != row[1]:
                    mism += 1
        res[name] = {"dist_info": di, "files": n, "mismatch": mism, "missing": missing}
    return res


def norm_freeze(txt):
    return sorted(ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.startswith("#"))


def framework_check(cfg, stage):
    env_dir = P(cfg["env_dir"])
    out = {"stage": stage}
    for venv in ("venv", "venv_lc"):
        sp = os.path.join(env_dir, venv, "Lib", "site-packages")
        th = tree_hash(sp)
        fr = subprocess.run([os.path.join(env_dir, venv, "Scripts", "python.exe"), "-m", "pip", "freeze"],
                            capture_output=True, text=True, encoding="utf-8").stdout
        out[venv] = {"files": len(th), "tree_sha256": sha_bytes(json.dumps(th, sort_keys=True).encode()),
                     "record": record_check(sp, cfg["framework_distributions"][venv]), "freeze": fr, "_tree": th}
    return out


def compare_checks(cfg, pre, post):
    out = {"freeze_equal": {}, "tree_equal": {}, "record_mismatch": {}, "code_change_lines": {}, "tree_diff_files": {}}
    for venv in ("venv", "venv_lc"):
        with open(P(cfg["env_record"][venv + "_freeze"]), encoding="utf-8") as fh:
            rec = norm_freeze(fh.read())
        fe = norm_freeze(pre[venv]["freeze"]) == rec and norm_freeze(post[venv]["freeze"]) == rec
        te = pre[venv]["tree_sha256"] == post[venv]["tree_sha256"]
        diff = sorted(k for k in set(pre[venv]["_tree"]) | set(post[venv]["_tree"])
                      if pre[venv]["_tree"].get(k) != post[venv]["_tree"].get(k))
        rec_ok = all(r["mismatch"] == 0 and r.get("missing") == 0 for x in (pre, post) for r in x[venv]["record"].values())
        out["freeze_equal"][venv] = fe
        out["tree_equal"][venv] = te
        out["tree_diff_files"][venv] = diff
        out["record_mismatch"][venv] = {st: {n: (r["mismatch"], r.get("missing")) for n, r in x[venv]["record"].items()}
                                        for st, x in (("pre", pre), ("post", post))}
        out["code_change_lines"][venv] = 0 if (te and rec_ok and fe) else "unknown(%d files differ)" % len(diff)
    return out


# ------------------------------------------------------------------ pre-run
def check_code(cfg):
    impl = cfg["implementation"]
    src = P(impl["freshgate_source"])
    fg = os.path.join(CODE, "freshgate")
    names = sorted(fn for fn in os.listdir(fg) if fn.endswith(".py"))
    if names != sorted(fn for fn in os.listdir(src) if fn.endswith(".py")):
        raise SystemExit("freshgate file list differs from P7-E015")
    for fn in names:
        got = sha_file(os.path.join(fg, fn))
        if fn in impl["freshgate_changed"]:
            if got != impl["freshgate_changed"][fn]["sha256"]:
                raise SystemExit("changed file differs from its fixed sha256: freshgate/%s" % fn)
            if sha_file(os.path.join(src, fn)) != impl["freshgate_changed"][fn]["e015_sha256"]:
                raise SystemExit("P7-E015 source changed: %s" % fn)
        elif got != sha_file(os.path.join(src, fn)):
            raise SystemExit("freshgate copy differs from P7-E015: %s" % fn)
    for fn, h in sorted(impl["e009_sha256"].items()):
        if sha_file(os.path.join(CODE, "e009", fn)) != h:
            raise SystemExit("e009/%s differs from its fixed sha256" % fn)
    if sha_file(os.path.join(P(impl["e009_source"]), "drive_one.py")) != impl["drive_one_e009b_sha256"]:
        raise SystemExit("P7-E009b drive_one.py changed")
    assert sha_file(os.path.join(fg, "core.py")) == impl["core_sha256"]
    assert sha_file(os.path.join(fg, "link.py")) == impl["link_sha256"]
    assert cfg["relay"]["shim_inject_seq"] == 0
    for k in ("e015_g15_pfix_log", "e014_config"):
        if sha_file(P(cfg["inputs"][k])) != cfg["inputs"][k + "_sha256"]:
            raise SystemExit("input sha256 differs: %s" % k)
    log("code check: freshgate/*.py = P7-E015 except proxy.py (fixed sha256 %s); e009 fixed sha256 equal; "
        "sim_e019 %s; inputs E015 G15 P_fix log %s, E014 config %s"
        % (impl["freshgate_changed"]["proxy.py"]["sha256"][:12], cfg["simulator"]["sha256"][:12],
           cfg["inputs"]["e015_g15_pfix_log_sha256"][:12], cfg["inputs"]["e014_config_sha256"][:12]))


def check_cells(cfg):
    e14 = load_config(P(cfg["inputs"]["e014_config"]))
    exp = {"G15": (e14["sync_cells"]["G15"], 1), "G16": (e14["late_cells"]["G16"], 1),
           "D06m2": (e14["late_cells"]["D06"], 2), "D16m2": (e14["late_cells"]["D16"], 2)}
    for cid, ((d, g, r, p), mult) in exp.items():
        c = cfg["cells"][cid]
        if (c["d"], c["g"], c["r"], c["p_late"], c["late_max_mult"], c["L"]) != (d, g, r, p, mult, e14["L"]):
            raise SystemExit("cell %s differs from P7-E014 config" % cid)
    log("cell check: G15, G16 (= E014 G16m1), D06m2, D16m2 equal to P7-E014 config (d, g, r, p_late, mult, L)")


def pre_run(cfg, seeds, cells):
    """Drive hosts, 10-host reference, V2, V4, expected path events. Returns (drive, pre)."""
    drive = {}
    hosts10, v2rows, v4rows, exp_rows = [], [], [], []
    for cid in cells:
        cell = cfg["cells"][cid]
        for seed in seeds:
            wl, sim10, _out = run_sim(cfg, cell, seed)
            sc = Script(seed, cfg["workload"], cell["g"])
            if not sc.same_as_sim(wl):
                raise SystemExit("script != sim workload: %s seed %d" % (cid, seed))
            ranges = [len(sim10.x_range[h]) for h in range(N_HOSTS)]
            dh = max(range(N_HOSTS), key=lambda h: (ranges[h], -h))
            drive[(cid, seed)] = dh
            views = {h: host_view(sim10, h, cell["d"]) for h in range(N_HOSTS)}
            for h in range(N_HOSTS):
                vw = views[h]
                hosts10.append({"cell": cid, "seed": seed, "host": h, "drive_host": int(h == dh),
                                "calls": len(vw["calls"]), "N1_run": vw["N1_run"], "held": vw["held"],
                                "range_requests": vw["range"], "late_responses": vw["late"],
                                "timeout_rejects": vw["timeout"], "registry_requests": vw["requests"]})
            # V2: drive-host sub-run = 10-host column of that host
            _wl, sub, _o = run_sim(cfg, cell, seed, only_host=dh)
            vs = host_view(sub, dh, cell["d"])
            v10 = views[dh]
            key = lambda c: (c["verdict"], c["reason"], c["at"], c["held"])  # noqa: E731
            eq = ([key(c) for c in vs["calls"]] == [key(c) for c in v10["calls"]]
                  and all(vs[k] == v10[k] for k in ("N1_run", "held", "range", "timeout", "late", "requests")))
            v2rows.append({"cell": cid, "seed": seed, "drive_host": dh, "calls": len(vs["calls"]), "equal": int(eq)})
            # V4: h_override with the call-time definition hash = option off
            cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
            vv = [cat.by_hash[cat.defs[sc.version_at(x, t)]["h"]] for (t, x) in sc.calls[dh]]
            _wl, sub4, _o = run_sim(cfg, cell, seed, only_host=dh, h_override={"host": dh, "v": vv})
            v4 = host_view(sub4, dh, cell["d"])
            eq4 = ([key(c) for c in v4["calls"]] == [key(c) for c in vs["calls"]]
                   and all(v4[k] == vs[k] for k in ("N1_run", "held", "range", "timeout", "late", "requests")))
            v4rows.append({"cell": cid, "seed": seed, "drive_host": dh, "calls": len(v4["calls"]), "equal": int(eq4)})
            exp_rows.append({"cell": cid, "seed": seed, "drive_host": dh, "calls": len(vs["calls"]), "held": vs["held"],
                             "range_requests": vs["range"], "late_responses": vs["late"], "timeout_rejects": vs["timeout"],
                             "N1_run": vs["N1_run"]})
    return drive, hosts10, v2rows, v4rows, exp_rows


def expected_summary(cfg, exp_rows):
    out = []
    tb = cfg["event_bound"]
    for cid in cfg["cell_order"]:
        rs = [r for r in exp_rows if r["cell"] == cid]
        if not rs:
            continue
        row = {"cell": cid, "seeds": len(rs), "calls": sum(r["calls"] for r in rs)}
        for ev in ("held", "range_requests", "late_responses", "timeout_rejects"):
            n = sum(r[ev] for r in rs)
            row[ev] = n
            row[ev + "_label"] = bound_label(n, tb)
        row["drive_hosts"] = ";".join(str(r["drive_host"]) for r in rs)
        out.append(row)
    return out


def bound_label(n, tb):
    if n >= tb["tested"]:
        return "tested"
    if n >= tb["weakly_tested_min"]:
        return "weakly_tested"
    return "untested"


# ------------------------------------------------------------------ one framework run
def build_spec(cfg, cid, seed, cname, dh, partdir):
    cc = cfg["configs"][cname]
    cell = cfg["cells"][cid]
    sc = Script(seed, cfg["workload"], cell["g"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    calls = []
    for (t, x) in sc.calls[dh]:
        o, n = cat.tool_identity(x)
        calls.append([t, o + "__" + n])                      # allowed change 1: '<origin>__<name>' (E009 rule)
    env_dir = P(cfg["env_dir"])
    spec = {"target": cc["target"], "cache_tools_list": cc["cache_tools_list"], "mode": "proxy",
            "calls": calls,
            "reset": {"method": cfg["method"], "cell": cell, "consts": cfg["consts"], "seed": seed, "host": dh,
                      "W": cfg["workload"]},
            "server_python": os.path.join(env_dir, "venv", "Scripts", "python.exe"),
            "shim": os.path.join(CODE, "e009", "shim.py"), "connector": os.path.join(CODE, "e009", "connector.py"),
            "code": CODE, "traffic": os.path.join(partdir, "traffic.jsonl"),
            "child_stderr": os.path.join(partdir, "server_stderr.txt"), "hub_stderr": os.path.join(partdir, "hub_stderr.txt"),
            "ready_file": os.path.join(partdir, "ready.txt"),
            "expect_descendants": cfg["relay"]["expect_descendants_proxy"],
            "ready_margin_s": cfg["relay"]["ready_margin_s"], "ready_limit_s": cfg["relay"]["ready_limit_s"],
            "liveness_timeout_s": cfg["resource"]["liveness_timeout_s"],
            "shim_inject_seq": cfg["relay"]["shim_inject_seq"], "shim_stats": os.path.join(partdir, "shim_stats.json")}
    return spec, sc, cat


def run_framework(cfg, spec, cname, partdir):
    cc = cfg["configs"][cname]
    py_fw = os.path.join(P(cfg["env_dir"]), cc["venv"], "Scripts", "python.exe")
    with open(os.path.join(partdir, "spec.json"), "w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=1)
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env.pop("PYTHONPATH", None)
    try:
        r = subprocess.run([py_fw, "-B", os.path.join(CODE, "e009", "drive_one.py"), "--spec",
                            os.path.join(partdir, "spec.json")], capture_output=True, env=env,
                           timeout=cfg["resource"]["per_run_subprocess_timeout_s"], cwd=partdir)
        stdout, stderr, rc = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as exc:
        stdout, stderr, rc = exc.stdout or b"", exc.stderr or b"", "timeout"
    with open(os.path.join(partdir, "driver_stdout.txt.gz"), "wb") as fh:      # storage only (gzip, mtime 0)
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(stdout)
    with open(os.path.join(partdir, "driver_stderr.txt"), "wb") as fh:
        fh.write(stderr)
    tr = os.path.join(partdir, "traffic.jsonl")                 # storage only: gzip the relay traffic record
    if os.path.exists(tr):
        raw = open(tr, "rb").read()
        with open(tr + ".gz", "wb") as fh:
            with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
                gz.write(raw)
        with open(os.path.join(partdir, "traffic_sha256.txt"), "w", encoding="utf-8") as fh:
            fh.write(sha_bytes(raw) + "  traffic.jsonl\n")
        os.remove(tr)
    txt = stdout.decode("utf-8", "replace")
    if "RESULT_JSON " not in txt:
        return None, "driver rc=%s, no result (stderr tail: %s)" % (rc, stderr.decode("utf-8", "replace")[-300:])
    res = json.loads(txt.split("RESULT_JSON ", 1)[1].splitlines()[0])
    if not res.get("ok"):
        return None, res.get("error")
    with open(os.path.join(partdir, "result.json.gz"), "wb") as fh:            # storage only (gzip, mtime 0)
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(json.dumps(res, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    return res, None


# ------------------------------------------------------------------ evaluation of one run
def classify(target, verdict, reason, result):
    """3절 반환 형태 대응표. Returns (category, note)."""
    if verdict is None:
        return "C", "no gate final verdict"
    if result is None:
        return "D", ""
    rej = "freshgate: REJECT (%s)" % reason if verdict == "REJECT" else None
    if target == "openai_agents":
        if "exception" in result:
            return "C", "exception"
        if verdict == "ALLOW" and result.get("is_error") is False:
            return "A", "content unverified"
        if verdict == "REJECT" and result.get("is_error") is True and result.get("text", "").startswith(rej):
            return "B", ""
        return "C", "form/reason mismatch"
    if target == "pydantic_ai":
        if "exception" in result:
            if verdict == "REJECT" and result["exception"].startswith("ToolError:") and rej in result["exception"]:
                return "B", ""
            return "C", "exception"
        if verdict == "ALLOW" and result.get("is_error") is False:
            return "A", "content unverified"
        return "C", "form/reason mismatch"
    if target == "langchain":
        if "exception" in result:
            return "C", "exception"
        try:
            out = ast.literal_eval(result.get("repr", ""))
        except Exception:  # noqa: BLE001
            return "C", "repr not parseable"
        if isinstance(out, str):
            text = out
        elif isinstance(out, list) and all(isinstance(b, dict) for b in out):
            text = "".join(b.get("text", "") for b in out if b.get("type") == "text")
        else:
            return "C", "content form"
        if verdict == "ALLOW" and not text.startswith("freshgate:"):
            return "A", "content unverified"
        if verdict == "REJECT" and text.startswith(rej):
            return "B", ""
        return "C", "form/reason mismatch"
    raise ValueError(target)


def gate_view(cfg, cid, seed, dh, res, sc, cat):
    """Gate side of one run, from the proxy's K8 rows only (+ registry judge rows)."""
    cell = cfg["cells"][cid]
    lg = res["log"]
    rows = lg["rows"]
    n = len(sc.calls[dh])
    call_rows = {}
    finals, firsts = {}, {}
    queries = []
    catch_q = []
    for r in rows:
        if r.get("host") != dh and r["ev"] in ("call", "verdict", "query", "verify", "catchup"):
            raise RuntimeError("row of another host in the proxy log: %r" % (r,))
        if r["ev"] == "call":
            call_rows.setdefault(r["idx"], []).append(r)
        elif r["ev"] == "verdict":
            firsts.setdefault(r["idx"], r)
            if r["verdict"] != "DEFER":
                finals[r["idx"]] = r              # last non-DEFER verdict row of the idx
        elif r["ev"] == "query":
            queries.append(r["t"])
        elif r["ev"] == "catchup" and r["what"] == "query":
            catch_q.append((r["t"], len(queries) - 1))   # the range request is the query row just before
    # delays of the proxy host's requests in send order (link.py draw_delay, one draw per request)
    link = HostLink(dh, seed, cell, None, None, None)
    delays = [link.draw_delay() for _ in queries]
    late = sum(1 for x in delays if x > cell["d"])
    ranges = [(t, t + delays[qi]) for (t, qi) in catch_q]
    # concurrency of range requests
    evs = sorted([(s, 1) for s, _a in ranges] + [(a, -1) for _s, a in ranges], key=lambda e: (e[0], e[1]))
    cur = mx = 0
    for _t, dlt in evs:
        cur += dlt
        mx = max(mx, cur)
    per = []
    for ci in range(n):
        t, x = sc.calls[dh][ci]
        cr = call_rows.get(ci, [])
        h = cr[0]["h"] if len(cr) == 1 else None
        f = finals.get(ci)
        fr = firsts.get(ci)
        per.append({"ci": ci, "t": t, "x": x, "n_call_rows": len(cr), "h": h,
                    "v_sent": cat.by_hash.get(h) if h is not None else None,
                    "v_calltime": sc.version_at(x, t), "h_calltime": cat.defs[sc.version_at(x, t)]["h"],
                    "verdict": f["verdict"] if f else None, "reason": f["reason"] if f else None,
                    "at": f["t"] if f else None, "held": bool(fr and fr["verdict"] == "DEFER")})
    held_in_cu = 0
    for p in per:
        if p["held"] and p["at"] is not None and any(p["t"] <= a and s <= p["at"] for s, a in ranges):
            held_in_cu += 1
    judge = [dict(r) for r in lg["registry_rows"] if r["ev"] == "judge"]
    tau = {r["v"]: r["t"] for r in judge if r["kind"] == "REVOKE_DEF"}

    def n1_with(vkey):
        m = 0
        for p in per:
            v = p[vkey]
            if p["verdict"] == "ALLOW" and v is not None and v in tau and tau[v] <= p["at"]:
                m = max(m, p["at"] - tau[v])
        return m
    return {"per": per, "N1_sent": n1_with("v_sent"), "N1_calltime": n1_with("v_calltime"),
            "held": sum(1 for p in per if p["held"]), "range": len(ranges),
            "timeout": sum(1 for p in per if p["reason"] == "timeout"), "late": late, "requests": len(queries),
            "held_in_cu": held_in_cu, "range_max_concurrent": mx, "counts": lg["counts"],
            "registry_requests": lg.get("registry_requests"), "judge_rows": judge}


def compare_ref(gv, ref, n):
    """Per-call (verdict, reason, tick) agreement and count differences gate - reference."""
    match = 0
    first_mm = None
    reasons = {"h missing": 0, "h duplicate": 0, "h unknown": 0}
    for p, c in zip(gv["per"], ref["calls"]):
        if p["n_call_rows"] == 0:
            reasons["h missing"] += 1
            first_mm = p["ci"] if first_mm is None else first_mm
            continue
        if p["n_call_rows"] > 1:
            reasons["h duplicate"] += 1
            first_mm = p["ci"] if first_mm is None else first_mm
            continue
        if p["v_sent"] is None:
            reasons["h unknown"] += 1
            first_mm = p["ci"] if first_mm is None else first_mm
            continue
        if (p["verdict"], p["reason"], p["at"]) == (c["verdict"], c["reason"], c["at"]):
            match += 1
        elif first_mm is None:
            first_mm = p["ci"]
    return {"n": n, "match": match, "mismatch": n - match, "first_mismatch_ci": "" if first_mm is None else first_mm,
            "reasons": reasons}


def evaluate(cfg, cid, seed, cname, dh, res, sc, cat):
    cell = cfg["cells"][cid]
    target = cfg["configs"][cname]["target"]
    n = len(sc.calls[dh])
    gv = gate_view(cfg, cid, seed, dh, res, sc, cat)
    # main criterion: h_override = Catalog.by_hash[h_ci] of the proxy's call row (allowed change 7)
    vv = [p["v_sent"] if (p["n_call_rows"] == 1 and p["v_sent"] is not None) else p["v_calltime"] for p in gv["per"]]
    for p, v in zip(gv["per"], vv):
        if sc.versions[v]["tool"] != p["x"]:
            raise RuntimeError("h_override version %d is not a version of tool %d" % (v, p["x"]))
    _wl, simm, _o = run_sim(cfg, cell, seed, only_host=dh, h_override={"host": dh, "v": vv})
    ref_main = host_view(simm, dh, cell["d"])
    _wl, sima, _o = run_sim(cfg, cell, seed, only_host=dh)
    ref_aux = host_view(sima, dh, cell["d"])
    cm = compare_ref(gv, ref_main, n)
    ca = compare_ref(gv, ref_aux, n)
    # categories
    cats = {"A": 0, "B": 0, "C": 0, "D": 0}
    cat_rows = []
    fwd_err = 0
    for p, row in zip(gv["per"], res["rows"]):
        if row["k"] != p["ci"] + 1 or row["t"] != p["t"]:
            raise RuntimeError("driver row order differs from the script")
        c, note = classify(target, p["verdict"], p["reason"], row.get("result"))
        cats[c] += 1
        if p["verdict"] == "ALLOW" and c != "A":
            fwd_err += 1
        if c in ("C", "D"):
            cat_rows.append({"ci": p["ci"], "category": c, "note": note, "verdict": p["verdict"], "reason": p["reason"],
                             "result": json.dumps(row.get("result"))[:300]})
    # cache observation M, S, F
    M = sum(1 for p in gv["per"] if p["n_call_rows"] == 1)
    S_ = [i for i, p in enumerate(gv["per"]) if p["n_call_rows"] == 1 and p["h"] != p["h_calltime"]]
    F = {"REJECT(rev)->ALLOW": 0, "ALLOW->REJECT(rev)": 0, "other": 0}
    for i in S_:
        a = (ref_aux["calls"][i]["verdict"], ref_aux["calls"][i]["reason"])
        m = (ref_main["calls"][i]["verdict"], ref_main["calls"][i]["reason"])
        if a != m:
            if a == ("REJECT", "rev") and m == ("ALLOW", None):
                F["REJECT(rev)->ALLOW"] += 1
            elif a == ("ALLOW", None) and m == ("REJECT", "rev"):
                F["ALLOW->REJECT(rev)"] += 1
            else:
                F["other"] += 1
    proj = host_projection(res["log"]["rows"], dh)
    proj_bytes = json.dumps(proj, separators=(",", ":")).encode("utf-8")
    out = {
        "drive_host": dh, "n_calls": n,
        "match_main": cm["match"], "mismatch_main": cm["mismatch"], "first_mismatch_main": cm["first_mismatch_ci"],
        "h_missing": cm["reasons"]["h missing"], "h_duplicate": cm["reasons"]["h duplicate"],
        "h_unknown": cm["reasons"]["h unknown"],
        "gate_N1_run": gv["N1_sent"], "ref_N1_run": ref_main["N1_run"],
        "gate_held": gv["held"], "ref_held": ref_main["held"],
        "gate_range": gv["range"], "ref_range": ref_main["range"],
        "gate_timeout": gv["timeout"], "ref_timeout": ref_main["timeout"],
        "d_N1_run": gv["N1_sent"] - ref_main["N1_run"], "d_held": gv["held"] - ref_main["held"],
        "d_range": gv["range"] - ref_main["range"], "d_timeout": gv["timeout"] - ref_main["timeout"],
        "aux_match": ca["match"], "aux_mismatch": ca["mismatch"], "aux_first_mismatch": ca["first_mismatch_ci"],
        "aux_gate_N1_run": gv["N1_calltime"], "aux_ref_N1_run": ref_aux["N1_run"],
        "aux_d_N1_run": gv["N1_calltime"] - ref_aux["N1_run"], "aux_d_held": gv["held"] - ref_aux["held"],
        "aux_d_range": gv["range"] - ref_aux["range"], "aux_d_timeout": gv["timeout"] - ref_aux["timeout"],
        "cat_A": cats["A"], "cat_B": cats["B"], "cat_C": cats["C"], "cat_D": cats["D"],
        "held_in_range_wait": gv["held_in_cu"], "range_max_concurrent": gv["range_max_concurrent"],
        "late_responses": gv["late"], "registry_requests_host": gv["requests"],
        "registry_requests_proc": gv["registry_requests"], "forward_err": fwd_err,
        "server_lists": gv["counts"].get("lists"), "server_calls": gv["counts"].get("calls"),
        "server_forwarded": gv["counts"].get("forwarded"),
        "seq_key_present": gv["counts"].get("seq_key_present"), "seq_key_mismatch": gv["counts"].get("seq_key_mismatch"),
        "liveness_guard": int(bool(res["log"].get("liveness_guard"))),
        "cache_M": M, "cache_S": len(S_), "cache_F_rev_to_allow": F["REJECT(rev)->ALLOW"],
        "cache_F_allow_to_rev": F["ALLOW->REJECT(rev)"], "cache_F_other": F["other"],
        "proj_sha256": sha_bytes(proj_bytes),
        "categories_seq": "".join(classify(target, p["verdict"], p["reason"], row.get("result"))[0]
                                  for p, row in zip(gv["per"], res["rows"])),
    }
    detail = {"per": gv["per"], "ref_main": ref_main["calls"], "ref_aux": ref_aux["calls"], "cat_rows": cat_rows}
    return out, detail, proj


# ------------------------------------------------------------------ main loop
RES_COLS = ["run_id", "rep", "seed", "cell", "config", "target", "attempt", "status", "error", "drive_host", "n_calls",
            "match_main", "mismatch_main", "first_mismatch_main", "h_missing", "h_duplicate", "h_unknown",
            "gate_N1_run", "ref_N1_run", "gate_held", "ref_held", "gate_range", "ref_range", "gate_timeout", "ref_timeout",
            "d_N1_run", "d_held", "d_range", "d_timeout",
            "aux_match", "aux_mismatch", "aux_first_mismatch", "aux_gate_N1_run", "aux_ref_N1_run", "aux_d_N1_run",
            "aux_d_held", "aux_d_range", "aux_d_timeout",
            "cat_A", "cat_B", "cat_C", "cat_D", "held_in_range_wait", "range_max_concurrent", "late_responses",
            "registry_requests_host", "registry_requests_proc", "forward_err", "server_lists", "server_calls",
            "server_forwarded", "seq_key_present", "seq_key_mismatch", "shim_seq_injected", "liveness_guard",
            "cache_M", "cache_S", "cache_F_rev_to_allow", "cache_F_allow_to_rev", "cache_F_other",
            "proj_sha256", "categories_seq"]


def plan_list(cfg, seeds, cells, configs, reps):
    plan = []
    for rep in (1, 2):
        if rep not in reps:
            continue
        ss = cfg["seeds"] if rep == 1 else cfg["repeat2_seeds"]
        for seed in ss:
            if seed not in seeds:
                continue
            for cid in cfg["cell_order"]:
                if cid not in cells:
                    continue
                for cname in cfg["config_order"]:
                    if cname in configs:
                        plan.append((rep, seed, cid, cname))
    return plan


def shim_injected(partdir):
    p = os.path.join(partdir, "traffic.jsonl.gz")
    if not os.path.exists(p):
        return ""
    n = 0
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        for ln in fh:
            if json.loads(ln)["dir"] == "host>child(meta)":
                n += 1
    return n


def run_all(cfg, drive, plan, resume):
    res_path = os.path.join(OUT, "results.csv")
    done = set()
    if resume and os.path.exists(res_path):
        with open(res_path, encoding="utf-8", newline="") as fh:
            done = {(r["run_id"], r["attempt"]) for r in csv.DictReader(fh)}
    new = not (resume and os.path.exists(res_path))
    fh = open(res_path, "w" if new else "a", encoding="utf-8", newline="")
    w = csv.DictWriter(fh, fieldnames=RES_COLS, extrasaction="ignore", lineterminator="\n")
    if new:
        w.writeheader()
    t0 = time.monotonic()
    limit = cfg["resource"]["stop_after_minutes"] * 60
    stopped = False
    not_run = []
    log("plan: %d framework runs in this invocation (already done %d)" % (len(plan), len({d[0] for d in done})))
    for (rep, seed, cid, cname) in plan:
        rid = "r%d_s%02d_%s_%s" % (rep, seed, cid, cname)
        if (rid, "1") in done:
            continue
        if stopped or time.monotonic() - t0 > limit:
            if not stopped:
                log("RESOURCE STOP: %d min reached before %s (resource.stop_after_minutes)" % (cfg["resource"]["stop_after_minutes"], rid))
            stopped = True
            not_run.append(rid)
            continue
        dh = drive[(cid, seed)]
        for attempt in range(1, cfg["resource"]["retry_on_error"] + 2):
            partdir = os.path.join(OUT, "parts", rid if attempt == 1 else "%s_attempt%d" % (rid, attempt))
            if os.path.exists(partdir):
                shutil.rmtree(partdir)
            os.makedirs(partdir)
            row = {"run_id": rid, "rep": rep, "seed": seed, "cell": cid, "config": cname,
                   "target": cfg["configs"][cname]["target"], "attempt": attempt, "drive_host": dh}
            try:
                spec, sc, cat = build_spec(cfg, cid, seed, cname, dh, partdir)
                res, err = run_framework(cfg, spec, cname, partdir)
                if res is None:
                    raise RuntimeError(err)
                out, detail, proj = evaluate(cfg, cid, seed, cname, dh, res, sc, cat)
                out["shim_seq_injected"] = shim_injected(partdir)
                with open(os.path.join(partdir, "detail.json"), "w", encoding="utf-8") as f2:
                    json.dump(detail, f2, sort_keys=True)
                with open(os.path.join(partdir, "projection.json"), "w", encoding="utf-8") as f2:
                    json.dump(proj, f2, separators=(",", ":"))
                row.update(out)
                row["status"] = "ok"
                row["error"] = ""
            except Exception as exc:  # noqa: BLE001
                row["status"] = "failed"
                row["error"] = ("%s: %s" % (type(exc).__name__, str(exc)))[:400].replace("\n", " ")
                with open(os.path.join(partdir, "orchestrator_traceback.txt"), "w", encoding="utf-8") as tf:
                    tf.write(traceback.format_exc())
            w.writerow(row)
            fh.flush()
            log("run %s attempt %d %s host %s calls %s match %s/%s cats A%s B%s C%s D%s held %s range %s late %s to %s S %s%s"
                % (rid, attempt, row["status"], dh, row.get("n_calls"), row.get("match_main"), row.get("n_calls"),
                   row.get("cat_A"), row.get("cat_B"), row.get("cat_C"), row.get("cat_D"), row.get("gate_held"),
                   row.get("gate_range"), row.get("late_responses"), row.get("gate_timeout"), row.get("cache_S"),
                   "" if row["status"] == "ok" else " ERROR " + row["error"]))
            if row["status"] == "ok":
                break
    fh.close()
    log("main loop end: elapsed %.1f min (record only), not run %d, stopped %s" % ((time.monotonic() - t0) / 60, len(not_run), stopped))
    return not_run, stopped


# ------------------------------------------------------------------ V3 and aggregation
def read_e015_bundle(path):
    data = gzip.decompress(open(path, "rb").read()).decode("utf-8")
    runs, cur = {}, None
    for line in data.splitlines():
        d = json.loads(line)
        if d.get("ev") == "run":
            cur = int(d["seed"])
            runs[cur] = []
        else:
            runs[cur].append(d)
    return runs


def v3_check(cfg, results, drive):
    e15 = read_e015_bundle(P(cfg["inputs"]["e015_g15_pfix_log"]))
    rows = []
    for seed in cfg["seeds"]:
        rid = "r1_s%02d_%s_%s" % (seed, cfg["v3_cell"], cfg["v3_config"])
        r = [x for x in results if x["run_id"] == rid and x["attempt"] == "1"]
        dh = drive[(cfg["v3_cell"], seed)]
        ref = host_projection(e15[seed], dh)
        if not r or r[0]["status"] != "ok":
            rows.append({"seed": seed, "drive_host": dh, "status": "no first-attempt result", "equal": 0, "verdicts_equal": 0})
            continue
        with open(os.path.join(OUT, "parts", rid, "projection.json"), encoding="utf-8") as fh:
            mine = [tuple(x) for x in json.load(fh)]
        ref_t = [tuple(x) for x in ref]
        vm = [x for x in mine if x[0] == "verdict"]
        vr = [x for x in ref_t if x[0] == "verdict"]
        rows.append({"seed": seed, "drive_host": dh, "status": "ok", "equal": int(mine == ref_t), "verdicts_equal": int(vm == vr),
                     "rows_e019": len(mine), "rows_e015": len(ref_t)})
    return rows


def i0(v):
    return int(v) if v not in ("", None) else 0


def aggregate(cfg, results, checks, not_run, exp_rows, hosts10):
    main = [r for r in results if r["attempt"] == "1"]
    retry = [r for r in results if r["attempt"] != "1"]
    tb = cfg["event_bound"]
    summ, bounds, cache, aux = [], [], [], []
    code = checks.get("code_change_lines", {}) if checks else {}
    for cname in cfg["config_order"]:
        venv = cfg["configs"][cname]["venv"]
        for cid in cfg["cell_order"]:
            planned = len(cfg["seeds"]) + len(cfg["repeat2_seeds"])
            rs = [r for r in main if r["config"] == cname and r["cell"] == cid]
            ok = [r for r in rs if r["status"] == "ok"]
            fail = [r for r in rs if r["status"] != "ok"]
            nr = [x for x in not_run if x.split("_", 2)[2] == "%s_%s" % (cid, cname)]
            guard = sum(i0(r["liveness_guard"]) for r in ok)
            n = sum(i0(r["n_calls"]) for r in ok)
            match = sum(i0(r["match_main"]) for r in ok)
            dsum = {k: sum(abs(i0(r[k])) for r in ok) for k in ("d_N1_run", "d_held", "d_range", "d_timeout")}
            cc = {k: sum(i0(r[k]) for r in ok) for k in ("cat_A", "cat_B", "cat_C", "cat_D")}
            cchg = code.get(venv, "unknown")
            s = {"config": cname, "cell": cid, "runs_planned": planned, "runs_first_ok": len(ok),
                 "runs_first_failed": len(fail), "runs_not_run": len(nr) + (planned - len(rs) - len(nr)),
                 "runs_liveness_guard": sum(1 for r in ok if i0(r["liveness_guard"])),
                 "retry_ok": sum(1 for r in retry if r["config"] == cname and r["cell"] == cid and r["status"] == "ok"),
                 "calls": n, "match_main": match, "match_rate_main": ("%.6f" % (match / n)) if n else "",
                 "abs_d_N1_run": dsum["d_N1_run"], "abs_d_held": dsum["d_held"], "abs_d_range": dsum["d_range"],
                 "abs_d_timeout": dsum["d_timeout"],
                 "h_missing": sum(i0(r["h_missing"]) for r in ok), "h_duplicate": sum(i0(r["h_duplicate"]) for r in ok),
                 "h_unknown": sum(i0(r["h_unknown"]) for r in ok),
                 "cat_A": cc["cat_A"], "cat_B": cc["cat_B"], "cat_C": cc["cat_C"], "cat_D": cc["cat_D"],
                 "framework_code_changed_lines": cchg,
                 "N1_run_max_gate": max([i0(r["gate_N1_run"]) for r in ok] or [""]),
                 "N1_run_max_ref": max([i0(r["ref_N1_run"]) for r in ok] or [""]),
                 "held": sum(i0(r["gate_held"]) for r in ok), "held_in_range_wait": sum(i0(r["held_in_range_wait"]) for r in ok),
                 "range_requests": sum(i0(r["gate_range"]) for r in ok),
                 "range_max_concurrent": max([i0(r["range_max_concurrent"]) for r in ok] or [""]),
                 "late_responses": sum(i0(r["late_responses"]) for r in ok),
                 "timeout_rejects": sum(i0(r["gate_timeout"]) for r in ok),
                 "forward_err": sum(i0(r["forward_err"]) for r in ok),
                 "shim_seq_injected": sum(i0(r["shim_seq_injected"]) for r in ok),
                 "seq_key_mismatch": sum(i0(r["seq_key_mismatch"]) for r in ok)}
            fails = []
            if s["runs_first_failed"]:
                fails.append("first_attempt_failed=%d" % s["runs_first_failed"])
            if s["runs_liveness_guard"]:
                fails.append("liveness_guard=%d" % s["runs_liveness_guard"])
            if s["runs_not_run"]:
                fails.append("not_run=%d" % s["runs_not_run"])
            if n and match != n:
                fails.append("verdict_mismatch_calls=%d" % (n - match))
            for k, v in dsum.items():
                if v:
                    fails.append("%s_abs=%d" % (k, v))
            if cc["cat_C"]:
                fails.append("C=%d" % cc["cat_C"])
            if cc["cat_D"]:
                fails.append("D=%d" % cc["cat_D"])
            if cchg != 0:
                fails.append("code_change=%s" % cchg)
            if not ok:
                fails.append("no completed run")
            first_mm = [(int(r["seed"]), int(r["rep"]), r["first_mismatch_main"]) for r in ok if r["first_mismatch_main"] != ""]
            s["first_mismatch"] = "" if not first_mm else "rep %d seed %d ci %s" % (sorted(first_mm)[0][1], sorted(first_mm)[0][0], sorted(first_mm)[0][2])
            s["verdict_line"] = "MET" if not fails else "NOT MET"
            s["not_met_items"] = ";".join(fails)
            # event lower bound, rep 1 (seeds 1-30) first attempts
            r1 = [r for r in ok if r["rep"] == "1"]
            for ev, col in (("held", "gate_held"), ("range_request", "gate_range"), ("late_response", "late_responses"),
                            ("timeout", "gate_timeout")):
                k = sum(i0(r[col]) for r in r1)
                lab = bound_label(k, tb)
                if lab == "untested" and cid == "G15" and ev in ("late_response", "range_request", "timeout"):
                    lab = "untested_by_design"
                bounds.append({"config": cname, "cell": cid, "event": ev, "seeds": len(r1), "count": k, "label": lab})
            s["events_tested"] = ";".join(b["event"] for b in bounds if b["config"] == cname and b["cell"] == cid and b["label"] == "tested")
            summ.append(s)
            # cache observation (rep 1) and rep 2 separately
            for rep in ("1", "2"):
                rr = [r for r in ok if r["rep"] == rep]
                if not rr:
                    continue
                M = sum(i0(r["cache_M"]) for r in rr)
                S_ = sum(i0(r["cache_S"]) for r in rr)
                cache.append({"config": cname, "cell": cid, "rep": rep, "runs": len(rr), "M": M, "S": S_,
                              "S_over_M": ("%.6f" % (S_ / M)) if M else "", "seeds_S_ge_1": sum(1 for r in rr if i0(r["cache_S"]) >= 1),
                              "F_rev_to_allow": sum(i0(r["cache_F_rev_to_allow"]) for r in rr),
                              "F_allow_to_rev": sum(i0(r["cache_F_allow_to_rev"]) for r in rr),
                              "F_other": sum(i0(r["cache_F_other"]) for r in rr)})
            am = sum(i0(r["aux_match"]) for r in ok)
            aux.append({"config": cname, "cell": cid, "runs": len(ok), "calls": n, "aux_match": am,
                        "aux_match_rate": ("%.6f" % (am / n)) if n else "",
                        "aux_abs_d_N1_run": sum(abs(i0(r["aux_d_N1_run"])) for r in ok),
                        "aux_abs_d_held": sum(abs(i0(r["aux_d_held"])) for r in ok),
                        "aux_abs_d_range": sum(abs(i0(r["aux_d_range"])) for r in ok),
                        "aux_abs_d_timeout": sum(abs(i0(r["aux_d_timeout"])) for r in ok)})
    # repeat agreement: rep 2 vs rep 1, same (seed, cell, config)
    rep_rows = []
    for r2 in [r for r in main if r["rep"] == "2"]:
        r1 = [r for r in main if r["rep"] == "1" and r["seed"] == r2["seed"] and r["cell"] == r2["cell"] and r["config"] == r2["config"]]
        if not r1 or r1[0]["status"] != "ok" or r2["status"] != "ok":
            rep_rows.append({"seed": r2["seed"], "cell": r2["cell"], "config": r2["config"], "both_ok": 0})
            continue
        a, b = r1[0], r2
        rep_rows.append({"seed": a["seed"], "cell": a["cell"], "config": a["config"], "both_ok": 1,
                         "projection_equal": int(a["proj_sha256"] == b["proj_sha256"]),
                         "categories_equal": int(a["categories_seq"] == b["categories_seq"])})
    # 10-host reference distribution summary
    h10 = []
    for cid in cfg["cell_order"]:
        rs = [r for r in hosts10 if r["cell"] == cid]
        if not rs:
            continue
        for m in ("N1_run", "held", "range_requests", "late_responses", "timeout_rejects"):
            vals = sorted(r[m] for r in rs)
            dv = [r[m] for r in rs if r["drive_host"]]
            q = lambda p: vals[max(0, math.ceil(p * len(vals)) - 1)]  # noqa: E731  B06 0절 nearest rank
            h10.append({"cell": cid, "metric": m, "host_runs": len(vals), "min": vals[0], "p50": q(0.5), "p95": q(0.95),
                        "max": vals[-1], "sum_all_hosts": sum(vals), "sum_drive_hosts": sum(dv),
                        "drive_host_max": max(dv)})
    return summ, bounds, cache, aux, rep_rows, h10


def write_verdict(cfg, summ, bounds, cache, aux, rep_rows, h10, checks, v2, v4, v3, not_run, stopped):
    L = []
    L.append("# P7-E019 verdict (generated by run.py from results.csv, summary.csv and the check files; no hand-written numbers)")
    L.append("")
    v2ok = all(r["equal"] == 1 for r in v2) and len(v2) > 0
    v4ok = all(r["equal"] == 1 for r in v4) and len(v4) > 0
    v3ok = all(r["equal"] == 1 for r in v3) and len(v3) == len(cfg["seeds"])
    L.append("Harness checks (failure = run invalid):")
    L.append("- V2 drive-host sub-run = 10-host simulator column: %s (%d/%d (cell, seed) equal)" % (v2ok, sum(r["equal"] for r in v2), len(v2)))
    L.append("- V3 openai_agents_default G15 seeds 1-30 gate host projection = P7-E015 proxy G15 P_fix: %s (%d/%d equal; verdict rows equal %d/%d)"
             % (v3ok, sum(r["equal"] for r in v3), len(v3), sum(r.get("verdicts_equal", 0) for r in v3), len(v3)))
    L.append("- V4 h_override with call-time hash = option off: %s (%d/%d (cell, seed) equal)" % (v4ok, sum(r["equal"] for r in v4), len(v4)))
    valid = v2ok and v3ok and v4ok
    L.append("- Overall harness: %s" % ("VALID" if valid else "INVALID (numbers below are not usable)"))
    L.append("")
    L.append("V1 framework code change (result): %s" % (json.dumps(checks.get("code_change_lines")) if checks else "not checked"))
    L.append("")
    L.append("Report lines per (setting, cell) [main criterion = h the proxy saw, same P_fix rule; B06 v1.4]:")
    for s in summ:
        L.append("- %s / %s: %s%s | runs first ok %d / planned %d, calls %d, match %d (%s), |count diff| N1 %d held %d range %d timeout %d, "
                 "A %d B %d C %d D %d, events tested: %s"
                 % (s["config"], s["cell"], s["verdict_line"], "" if not s["not_met_items"] else " (" + s["not_met_items"] + "; first mismatch " + (s["first_mismatch"] or "-") + ")",
                    s["runs_first_ok"], s["runs_planned"], s["calls"], s["match_main"], s["match_rate_main"],
                    s["abs_d_N1_run"], s["abs_d_held"], s["abs_d_range"], s["abs_d_timeout"],
                    s["cat_A"], s["cat_B"], s["cat_C"], s["cat_D"], s["events_tested"] or "none"))
    allmet = all(s["verdict_line"] == "MET" for s in summ) and len(summ) == 16
    L.append("")
    L.append("All 16 (setting, cell) MET: %s" % allmet)
    L.append("Plan: not run %d, resource stop %s" % (len(not_run), stopped))
    L.append("")
    L.append("Repeat agreement (rep 2 vs rep 1): projection equal %d / %d, categories equal %d / %d (both ok %d)"
             % (sum(r.get("projection_equal", 0) for r in rep_rows), len(rep_rows), sum(r.get("categories_equal", 0) for r in rep_rows),
                len(rep_rows), sum(r["both_ok"] for r in rep_rows)))
    L.append("")
    L.append("Cache observation (not a gate failure; not in MET / NOT MET): see cache_obs.csv")
    for c in cache:
        L.append("- %s / %s rep %s: M %d, S %d (S/M %s, seeds with S>=1 %d), F REJECT(rev)->ALLOW %d, ALLOW->REJECT(rev) %d, other %d"
                 % (c["config"], c["cell"], c["rep"], c["M"], c["S"], c["S_over_M"], c["seeds_S_ge_1"], c["F_rev_to_allow"],
                    c["F_allow_to_rev"], c["F_other"]))
    L.append("")
    L.append("Auxiliary column (call-time criterion; reported only, not in the verdict lines): see aux_calltime.csv")
    for a in aux:
        L.append("- %s / %s: match %d / %d (%s), |count diff| N1 %d held %d range %d timeout %d"
                 % (a["config"], a["cell"], a["aux_match"], a["calls"], a["aux_match_rate"], a["aux_abs_d_N1_run"],
                    a["aux_abs_d_held"], a["aux_abs_d_range"], a["aux_abs_d_timeout"]))
    with open(os.path.join(OUT, "verdict.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")


def main():
    global LOGF, SIM, OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--aggregate-only", action="store_true")
    ap.add_argument("--pre-only", action="store_true", help="pre-run checks and expected events only")
    ap.add_argument("--out", default=None, help="output root (smoke only)")
    ap.add_argument("--only-seeds", default=None)
    ap.add_argument("--only-cells", default=None)
    ap.add_argument("--only-configs", default=None)
    ap.add_argument("--only-reps", default=None)
    a = ap.parse_args()
    if a.out:
        OUT = os.path.abspath(a.out)
        os.makedirs(OUT, exist_ok=True)
    cfg = load_config(os.path.join(HERE, a.config))
    LOGF = open(os.path.join(OUT, "log.txt"), "a", encoding="utf-8")
    log("P7-E019 start (python %s) out=%s args=%s" % (sys.version.split()[0], OUT, vars(a)))
    log("run.py sha256 %s, config.yaml sha256 %s" % (sha_file(os.path.abspath(__file__)), sha_file(os.path.join(HERE, a.config))))
    check_code(cfg)
    check_cells(cfg)
    SIM = load_sim(cfg)
    seeds = cfg["seeds"] if a.only_seeds is None else [int(x) for x in a.only_seeds.split(",")]
    cells = cfg["cell_order"] if a.only_cells is None else a.only_cells.split(",")
    configs = cfg["config_order"] if a.only_configs is None else a.only_configs.split(",")
    reps = [1, 2] if a.only_reps is None else [int(x) for x in a.only_reps.split(",")]
    log("pre-run: drive hosts, 10-host reference, V2, V4, expected events over %d cells x %d seeds" % (len(cells), len(seeds)))
    drive, hosts10, v2, v4, exp_rows = pre_run(cfg, seeds, cells)
    write_csv(os.path.join(OUT, "drive_hosts.csv"), ["cell", "seed", "drive_host", "calls", "held", "range_requests",
                                                     "late_responses", "timeout_rejects", "N1_run"], exp_rows)
    write_csv(os.path.join(OUT, "hosts10.csv"), ["cell", "seed", "host", "drive_host", "calls", "N1_run", "held",
                                                 "range_requests", "late_responses", "timeout_rejects", "registry_requests"], hosts10)
    write_csv(os.path.join(OUT, "v2_check.csv"), ["cell", "seed", "drive_host", "calls", "equal"], v2)
    write_csv(os.path.join(OUT, "v4_check.csv"), ["cell", "seed", "drive_host", "calls", "equal"], v4)
    es = expected_summary(cfg, exp_rows)
    write_csv(os.path.join(OUT, "expected_events.csv"), ["cell", "seeds", "calls", "held", "held_label", "range_requests",
                                                         "range_requests_label", "late_responses", "late_responses_label",
                                                         "timeout_rejects", "timeout_rejects_label", "drive_hosts"], es)
    log("V2 %d/%d equal, V4 %d/%d equal" % (sum(r["equal"] for r in v2), len(v2), sum(r["equal"] for r in v4), len(v4)))
    for r in es:
        log("expected (sim_e019, drive host, %d seeds) %s: calls %d held %d range %d late %d timeout %d"
            % (r["seeds"], r["cell"], r["calls"], r["held"], r["range_requests"], r["late_responses"], r["timeout_rejects"]))
    if a.pre_only:
        return
    chk_path = os.path.join(OUT, "checks.json")
    plan = plan_list(cfg, seeds, cells, configs, reps)
    if a.aggregate_only:
        with open(chk_path, encoding="utf-8") as fh:
            checks = json.load(fh)
        not_run, stopped = checks.get("not_run", []), checks.get("stopped", False)
    else:
        pre_path = os.path.join(OUT, "framework_pre.json")
        if a.resume and os.path.exists(pre_path):
            with open(pre_path, encoding="utf-8") as fh:
                pre = json.load(fh)
        else:
            log("framework check (pre) ...")
            pre = framework_check(cfg, "pre")
            with open(pre_path, "w", encoding="utf-8") as fh:
                json.dump(pre, fh, sort_keys=True)
        not_run, stopped = run_all(cfg, drive, plan, a.resume)
        log("framework check (post) ...")
        post = framework_check(cfg, "post")
        with open(os.path.join(OUT, "framework_post.json"), "w", encoding="utf-8") as fh:
            json.dump(post, fh, sort_keys=True)
        checks = compare_checks(cfg, pre, post)
        checks["not_run"] = not_run
        checks["stopped"] = stopped
        with open(chk_path, "w", encoding="utf-8") as fh:
            json.dump(checks, fh, indent=1, sort_keys=True)
        log("framework check: %s" % json.dumps({k: checks[k] for k in ("freeze_equal", "tree_equal", "code_change_lines")}))
    with open(os.path.join(OUT, "results.csv"), encoding="utf-8", newline="") as fh:
        results = list(csv.DictReader(fh))
    v3 = v3_check(cfg, results, drive) if (cfg["v3_cell"] in cells and cfg["v3_config"] in configs) else []
    write_csv(os.path.join(OUT, "v3_check.csv"), ["seed", "drive_host", "status", "equal", "verdicts_equal", "rows_e019", "rows_e015"], v3)
    summ, bounds, cache, aux, rep_rows, h10 = aggregate(cfg, results, checks, not_run, exp_rows, hosts10)
    write_csv(os.path.join(OUT, "summary.csv"), list(summ[0].keys()), summ)
    write_csv(os.path.join(OUT, "event_bounds.csv"), ["config", "cell", "event", "seeds", "count", "label"], bounds)
    write_csv(os.path.join(OUT, "cache_obs.csv"), ["config", "cell", "rep", "runs", "M", "S", "S_over_M", "seeds_S_ge_1",
                                                    "F_rev_to_allow", "F_allow_to_rev", "F_other"], cache)
    write_csv(os.path.join(OUT, "aux_calltime.csv"), list(aux[0].keys()), aux)
    write_csv(os.path.join(OUT, "repeat_check.csv"), ["seed", "cell", "config", "both_ok", "projection_equal", "categories_equal"], rep_rows)
    write_csv(os.path.join(OUT, "hosts10_summary.csv"), ["cell", "metric", "host_runs", "min", "p50", "p95", "max",
                                                         "sum_all_hosts", "sum_drive_hosts", "drive_host_max"], h10)
    write_verdict(cfg, summ, bounds, cache, aux, rep_rows, h10, checks, v2, v4, v3, not_run, stopped)
    lines = []
    for dp, _dn, fns in os.walk(os.path.join(OUT, "parts")):
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            lines.append("%s  %s" % (sha_file(p), os.path.relpath(p, OUT).replace("\\", "/")))
    with open(os.path.join(OUT, "logs_sha256.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(sorted(lines, key=lambda s: s[66:])) + "\n")
    log("aggregate done: results %d rows, summary %d rows; verdict.md written" % (len(results), len(summ)))


if __name__ == "__main__":
    main()
