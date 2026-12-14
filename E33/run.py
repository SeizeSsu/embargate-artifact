#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E33 (B09 2절): cache-host mitigation 1 -- the CallGate (P_fix) proxy re-fetches upstream tools/list every
pi ticks and decides each call on the most recent definition it knows (decision hash, E33-2).

Registration: 01_B09_사전등록.md v1, 0절 + 2절 + 5-8절; decisions  ,
 . Harness: E19 copy (code/e009 unchanged, code/freshgate = E15 copy with the E19
proxy.py plus allowed changes E33-1 / E33-2, sims/sim_e019.py unchanged).

Parts (config.yaml "parts"):
  main     pi 300, 150, 60 x cache settings (openai-agents cache_on, langchain, pydantic-ai) x 4 cells x seeds 1-30
  period   pi 600, same settings (reported only, not in the H12 line)
  control  pi 300 x openai-agents default x 4 cells x seeds 1-30
  regress  pi off x 4 settings x 4 cells x seeds 1-5 (R-33: equal to E19 results_recount.csv)
Per run: the main-criterion sub-run of the simulator with h_override = decision hash of the call's final evaluation
(I-33-1) and the call-time sub-run (auxiliary).
Logical integer ticks only. Wall-clock time is used only for the resource stop and log stamps.

Usage (E08 venv python, PYTHONUTF8=1):
  python -B run.py --config config.yaml                 everything
  python -B run.py --config config.yaml --resume        keep finished runs in results.csv
  python -B run.py --config config.yaml --aggregate-only
  python -B run.py --config config.yaml --out <dir> --only-parts main --only-pis 300 --only-seeds 1 --only-cells D16m2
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


def i0(v):
    return int(v) if v not in ("", None) else 0


# ------------------------------------------------------------------ simulator (sims/sim_e019.py, unchanged)
def load_sim(cfg):
    S = cfg["simulator"]
    path = P(S["file"])
    got = sha_file(path)
    if got != S["sha256"]:
        raise SystemExit("sim_e019.py sha256 %s != config %s" % (got, S["sha256"]))
    spec = importlib.util.spec_from_file_location("p7e033_sim", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class RecSim(mod.ObsSim):
        """Observer only (no behaviour change): records every drawn delay per host in draw order (as E19)."""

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
    wl = SIM.gen_workload(seed, cfg["workload"], cell["g"])
    wl_run = wl
    if only_host is not None:
        wl_run = dict(wl)
        wl_run["calls"] = [wl["calls"][h] if h == only_host else [] for h in range(N_HOSTS)]
    sim = SIM.RecSim("P_fix", sim_cp(cell, cfg["consts"], h_override), wl_run, seed)
    out = sim.run()
    return wl, sim, out


def host_view(sim, h, d):
    """Per-call (verdict, reason, tick) and counts of host h from a finished simulator (E19 run.py)."""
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


# ------------------------------------------------------------------ framework code check (as E19)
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
        if fn == "proxy.py":
            if got != impl["proxy_py"]["sha256"]:
                raise SystemExit("proxy.py differs from its fixed sha256 (%s)" % got)
            if sha_file(P(impl["proxy_py"]["e019_path"])) != impl["proxy_py"]["e019_sha256"]:
                raise SystemExit("P7-E019 proxy.py source changed")
        elif got != sha_file(os.path.join(src, fn)):
            raise SystemExit("freshgate copy differs from P7-E015: %s" % fn)
    for fn, h in sorted(impl["e009_sha256"].items()):
        if sha_file(os.path.join(CODE, "e009", fn)) != h:
            raise SystemExit("e009/%s differs from its fixed sha256" % fn)
    for fn, key in (("core.py", "core_sha256"), ("e015.py", "e015_sha256"), ("link.py", "link_sha256")):
        if sha_file(os.path.join(fg, fn)) != impl[key]:
            raise SystemExit("freshgate/%s differs from its fixed sha256" % fn)
    assert cfg["relay"]["shim_inject_seq"] == 0
    for k in ("e014_config", "e019_results", "e019_drive_hosts"):
        if sha_file(P(cfg["inputs"][k])) != cfg["inputs"][k + "_sha256"]:
            raise SystemExit("input sha256 differs: %s" % k)
    log("code check: freshgate/*.py = P7-E015 except proxy.py (fixed sha256 %s, from P7-E019 %s); core %s e015 %s "
        "link %s equal; e009 fixed sha256 equal; sim_e019 %s; inputs E014 config %s, E019 results_recount %s, "
        "E019 drive_hosts %s"
        % (impl["proxy_py"]["sha256"][:12], impl["proxy_py"]["e019_sha256"][:12], impl["core_sha256"][:12],
           impl["e015_sha256"][:12], impl["link_sha256"][:12], cfg["simulator"]["sha256"][:12],
           cfg["inputs"]["e014_config_sha256"][:12], cfg["inputs"]["e019_results_sha256"][:12],
           cfg["inputs"]["e019_drive_hosts_sha256"][:12]))


def check_cells(cfg):
    e14 = load_config(P(cfg["inputs"]["e014_config"]))
    exp = {"G15": (e14["sync_cells"]["G15"], 1), "G16": (e14["late_cells"]["G16"], 1),
           "D06m2": (e14["late_cells"]["D06"], 2), "D16m2": (e14["late_cells"]["D16"], 2)}
    for cid, ((d, g, r, p), mult) in exp.items():
        c = cfg["cells"][cid]
        if (c["d"], c["g"], c["r"], c["p_late"], c["late_max_mult"], c["L"]) != (d, g, r, p, mult, e14["L"]):
            raise SystemExit("cell %s differs from P7-E014 config" % cid)
    log("cell check: G15, G16, D06m2, D16m2 equal to P7-E014 config (d, g, r, p_late, mult, L)")


def drive_hosts(cfg, seeds, cells):
    """Drive host per (cell, seed) by the E19 rule (10-host sim, most range requests, ties -> smaller host);
    must equal E19 drive_hosts.csv."""
    with open(P(cfg["inputs"]["e019_drive_hosts"]), encoding="utf-8", newline="") as fh:
        ref = {(r["cell"], int(r["seed"])): int(r["drive_host"]) for r in csv.DictReader(fh)}
    drive = {}
    for cid in cells:
        cell = cfg["cells"][cid]
        for seed in seeds:
            wl, sim10, _out = run_sim(cfg, cell, seed)
            sc = Script(seed, cfg["workload"], cell["g"])
            if not sc.same_as_sim(wl):
                raise SystemExit("script != sim workload: %s seed %d" % (cid, seed))
            ranges = [len(sim10.x_range[h]) for h in range(N_HOSTS)]
            dh = max(range(N_HOSTS), key=lambda h: (ranges[h], -h))
            if ref.get((cid, seed)) != dh:
                raise SystemExit("drive host differs from P7-E019 drive_hosts.csv: %s seed %d" % (cid, seed))
            drive[(cid, seed)] = dh
    log("drive hosts: %d (cell, seed) recomputed, all equal to P7-E019 drive_hosts.csv; script = sim workload" % len(drive))
    return drive


# ------------------------------------------------------------------ one framework run
def build_spec(cfg, cid, seed, cname, dh, pi, partdir):
    cc = cfg["configs"][cname]
    cell = cfg["cells"][cid]
    sc = Script(seed, cfg["workload"], cell["g"])
    cat = Catalog([synthetic_profile(j) for j in range(sc.n_servers)], sc)
    calls = []
    for (t, x) in sc.calls[dh]:
        o, n = cat.tool_identity(x)
        calls.append([t, o + "__" + n])
    env_dir = P(cfg["env_dir"])
    reset = {"method": cfg["method"], "cell": cell, "consts": cfg["consts"], "seed": seed, "host": dh,
             "W": cfg["workload"]}
    if pi != "off":
        reset["refetch_period"] = pi                         # E33-1; absent = E19 path (R-33)
    spec = {"target": cc["target"], "cache_tools_list": cc["cache_tools_list"], "mode": "proxy",
            "calls": calls, "reset": reset,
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
    with open(os.path.join(partdir, "driver_stdout.txt.gz"), "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(stdout)
    with open(os.path.join(partdir, "driver_stderr.txt"), "wb") as fh:
        fh.write(stderr)
    tr = os.path.join(partdir, "traffic.jsonl")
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
    with open(os.path.join(partdir, "result.json.gz"), "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(json.dumps(res, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    return res, None


# ------------------------------------------------------------------ evaluation of one run
def classify(target, verdict, reason, result):
    """E19 return-form table. Returns (category, note)."""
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


def gate_view(cfg, cid, seed, dh, res, sc, cat, pi):
    """Gate side of one run, from the proxy's K8 rows, the decision-hash list (pi on) and registry judge rows."""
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
                finals[r["idx"]] = r
        elif r["ev"] == "query":
            queries.append(r["t"])
        elif r["ev"] == "catchup" and r["what"] == "query":
            catch_q.append((r["t"], len(queries) - 1))
    # decision hash per call = h of the call's last evaluation (E33-2); off -> the call row h (E19)
    on = pi != "off"
    if on and lg.get("refetch_period") != pi:
        raise RuntimeError("proxy refetch_period %r != %r" % (lg.get("refetch_period"), pi))
    if not on and ("dech" in lg or "refetch" in lg):
        raise RuntimeError("off run carries re-fetch records")
    last_dech = {}
    if on:
        for idx, t, h, src in lg["dech"]:
            last_dech[idx] = (t, h, src)
    link = HostLink(dh, seed, cell, None, None, None)
    delays = [link.draw_delay() for _ in queries]
    late = sum(1 for x in delays if x > cell["d"])
    ranges = [(t, t + delays[qi]) for (t, qi) in catch_q]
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
        if on:
            dd = last_dech.get(ci)
            h_dec = dd[1] if dd else None
            src = dd[2] if dd else "missing"
        else:
            h_dec = h
            src = "exposed"
        at = f["t"] if f else None
        per.append({"ci": ci, "t": t, "x": x, "n_call_rows": len(cr), "h": h,
                    "v_sent": cat.by_hash.get(h) if h is not None else None,
                    "h_dec": h_dec, "dec_src": src,
                    "v_dec": cat.by_hash.get(h_dec) if h_dec is not None else None,
                    "v_calltime": sc.version_at(x, t), "h_calltime": cat.defs[sc.version_at(x, t)]["h"],
                    "v_dectick": sc.version_at(x, at) if at is not None else None,
                    "verdict": f["verdict"] if f else None, "reason": f["reason"] if f else None,
                    "at": at, "held": bool(fr and fr["verdict"] == "DEFER")})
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
    # N2 on the gate side (B02 5절 definition; definition = decision hash version; calls at t >= warm)
    warm, Dl = cfg["consts"]["warm"], cfg["consts"]["Delta"]
    n2_num = n2_den = 0
    for p in per:
        if p["t"] < warm or p["v_dec"] is None:
            continue
        v = p["v_dec"]
        if v in tau and tau[v] <= p["t"]:
            continue
        n2_den += 1
        if p["verdict"] != "ALLOW" or p["at"] is None or p["at"] - p["t"] > Dl:
            n2_num += 1
    rf = lg.get("refetch", []) if on else []
    return {"per": per, "N1_dec": n1_with("v_dec"), "N1_calltime": n1_with("v_calltime"),
            "N1_dectick": n1_with("v_dectick"),
            "held": sum(1 for p in per if p["held"]), "range": len(ranges),
            "timeout": sum(1 for p in per if p["reason"] == "timeout"), "late": late, "requests": len(queries),
            "held_in_cu": held_in_cu, "range_max_concurrent": mx, "counts": lg["counts"],
            "registry_requests": lg.get("registry_requests"), "judge_rows": judge,
            "n2_num": n2_num, "n2_den": n2_den,
            "refetch_ticks": len(rf), "refetch_req": sum(e["requests"] for e in rf),
            "refetch_req_counts": lg["counts"].get("refetch_requests", 0) if on else 0,
            "refetch_bytes": sum(e["bytes"] for e in rf), "refetch_changed": sum(len(e["changed"]) for e in rf),
            "dech_rows": len(lg.get("dech", [])) if on else 0}


def compare_ref(gv, ref, n, hkey):
    """Per-call (verdict, reason, tick) agreement gate vs reference."""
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
        if p[hkey] is None:
            reasons["h unknown"] += 1
            first_mm = p["ci"] if first_mm is None else first_mm
            continue
        if (p["verdict"], p["reason"], p["at"]) == (c["verdict"], c["reason"], c["at"]):
            match += 1
        elif first_mm is None:
            first_mm = p["ci"]
    return {"n": n, "match": match, "mismatch": n - match, "first_mismatch_ci": "" if first_mm is None else first_mm,
            "reasons": reasons}


def aux_dec_pred(cfg, cell, pi):
    """B09 2-2 [해석] prediction (not a verdict): aux_dec <= max{L + d - theta - 2, pi - 1}."""
    if pi == "off":
        return ""
    return max(cell["L"] + cell["d"] - cfg["theta"] - 2, pi - 1)


def evaluate(cfg, cid, seed, cname, dh, pi, res, sc, cat):
    cell = cfg["cells"][cid]
    target = cfg["configs"][cname]["target"]
    n = len(sc.calls[dh])
    gv = gate_view(cfg, cid, seed, dh, res, sc, cat, pi)
    # main criterion: h_override = Catalog.by_hash[decision hash of the final evaluation] (B09 2-3, I-33-1)
    vv = [p["v_dec"] if (p["n_call_rows"] == 1 and p["v_dec"] is not None) else p["v_calltime"] for p in gv["per"]]
    for p, v in zip(gv["per"], vv):
        if sc.versions[v]["tool"] != p["x"]:
            raise RuntimeError("h_override version %d is not a version of tool %d" % (v, p["x"]))
    _wl, simm, outm = run_sim(cfg, cell, seed, only_host=dh, h_override={"host": dh, "v": vv})
    ref_main = host_view(simm, dh, cell["d"])
    _wl, sima, _o = run_sim(cfg, cell, seed, only_host=dh)
    ref_aux = host_view(sima, dh, cell["d"])
    cm = compare_ref(gv, ref_main, n, "v_dec")
    ca = compare_ref(gv, ref_aux, n, "v_dec")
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
    # agree_call and F (call-time verdict -> decision-hash verdict), calls whose decision hash differs from call time
    M = sum(1 for p in gv["per"] if p["n_call_rows"] == 1)
    agree = sum(1 for p in gv["per"] if p["n_call_rows"] == 1 and p["h_dec"] == p["h_calltime"])
    S_ = [i for i, p in enumerate(gv["per"]) if p["n_call_rows"] == 1 and p["h_dec"] != p["h_calltime"]]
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
    pred = aux_dec_pred(cfg, cell, pi)
    out = {
        "drive_host": dh, "n_calls": n,
        "match_main": cm["match"], "mismatch_main": cm["mismatch"], "first_mismatch_main": cm["first_mismatch_ci"],
        "h_missing": cm["reasons"]["h missing"], "h_duplicate": cm["reasons"]["h duplicate"],
        "h_unknown": cm["reasons"]["h unknown"],
        "dech_missing": sum(1 for p in gv["per"] if p["dec_src"] == "missing"),
        "dec_src_latest": sum(1 for p in gv["per"] if p["dec_src"] == "latest"),
        "dech_rows": gv["dech_rows"],
        "gate_N1_run": gv["N1_dec"], "ref_N1_run": ref_main["N1_run"],
        "gate_held": gv["held"], "ref_held": ref_main["held"],
        "gate_range": gv["range"], "ref_range": ref_main["range"],
        "gate_timeout": gv["timeout"], "ref_timeout": ref_main["timeout"],
        "d_N1_run": gv["N1_dec"] - ref_main["N1_run"], "d_held": gv["held"] - ref_main["held"],
        "d_range": gv["range"] - ref_main["range"], "d_timeout": gv["timeout"] - ref_main["timeout"],
        "aux_gate_N1_run": gv["N1_calltime"], "aux_dec": gv["N1_dectick"], "aux_dec_pred": pred,
        "aux_dec_over_pred": "" if pred == "" else int(gv["N1_dectick"] > pred),
        "aux_exceed": int(gv["N1_calltime"] > cfg["D_max"]),
        "aux_match": ca["match"], "aux_ref_N1_run": ref_aux["N1_run"],
        "N2_num": gv["n2_num"], "N2_den": gv["n2_den"],
        "ref_N2_num": outm.get("normal_err"), "ref_N2_den": outm.get("normal"),
        "cat_A": cats["A"], "cat_B": cats["B"], "cat_C": cats["C"], "cat_D": cats["D"],
        "held_in_range_wait": gv["held_in_cu"], "range_max_concurrent": gv["range_max_concurrent"],
        "late_responses": gv["late"], "registry_requests_host": gv["requests"],
        "registry_requests_proc": gv["registry_requests"], "forward_err": fwd_err,
        "server_lists": gv["counts"].get("lists"), "server_calls": gv["counts"].get("calls"),
        "server_forwarded": gv["counts"].get("forwarded"),
        "seq_key_present": gv["counts"].get("seq_key_present"), "seq_key_mismatch": gv["counts"].get("seq_key_mismatch"),
        "liveness_guard": int(bool(res["log"].get("liveness_guard"))),
        "cache_M": M, "agree_call": agree, "cache_S": len(S_), "cache_F_rev_to_allow": F["REJECT(rev)->ALLOW"],
        "cache_F_allow_to_rev": F["ALLOW->REJECT(rev)"], "cache_F_other": F["other"],
        "refetch_ticks": gv["refetch_ticks"], "refetch_req": gv["refetch_req"],
        "refetch_req_counts": gv["refetch_req_counts"], "refetch_bytes": gv["refetch_bytes"],
        "refetch_changed": gv["refetch_changed"],
        "proj_sha256": sha_bytes(proj_bytes),
        "categories_seq": "".join(classify(target, p["verdict"], p["reason"], row.get("result"))[0]
                                  for p, row in zip(gv["per"], res["rows"])),
    }
    detail = {"per": gv["per"], "ref_main": ref_main["calls"], "ref_aux": ref_aux["calls"], "cat_rows": cat_rows,
              "refetch": res["log"].get("refetch", [])}
    return out, detail, proj


# ------------------------------------------------------------------ plan and main loop
RES_COLS = ["run_id", "part", "pi", "seed", "cell", "config", "target", "attempt", "status", "error", "drive_host",
            "n_calls", "match_main", "mismatch_main", "first_mismatch_main", "h_missing", "h_duplicate", "h_unknown",
            "dech_missing", "dec_src_latest", "dech_rows",
            "gate_N1_run", "ref_N1_run", "gate_held", "ref_held", "gate_range", "ref_range", "gate_timeout", "ref_timeout",
            "d_N1_run", "d_held", "d_range", "d_timeout",
            "aux_gate_N1_run", "aux_exceed", "aux_dec", "aux_dec_pred", "aux_dec_over_pred", "aux_match", "aux_ref_N1_run",
            "N2_num", "N2_den", "ref_N2_num", "ref_N2_den",
            "cat_A", "cat_B", "cat_C", "cat_D", "held_in_range_wait", "range_max_concurrent", "late_responses",
            "registry_requests_host", "registry_requests_proc", "forward_err", "server_lists", "server_calls",
            "server_forwarded", "seq_key_present", "seq_key_mismatch", "shim_seq_injected", "liveness_guard",
            "cache_M", "agree_call", "cache_S", "cache_F_rev_to_allow", "cache_F_allow_to_rev", "cache_F_other",
            "refetch_ticks", "refetch_req", "refetch_req_counts", "refetch_bytes", "refetch_changed",
            "proj_sha256", "categories_seq"]


def plan_list(cfg, f):
    """B09 2-4 order: pi 300 -> 150 -> 60 -> 600 (main, period), then control, then regress; seed -> cell -> config."""
    plan = []
    pi_order = []
    for part in cfg["parts"]:
        if part["part"] in ("main", "period"):
            pi_order += [(part, pi) for pi in part["pis"]]
    tail = [(part, pi) for part in cfg["parts"] if part["part"] in ("control", "regress") for pi in part["pis"]]
    for part, pi in pi_order + tail:
        if f["parts"] is not None and part["part"] not in f["parts"]:
            continue
        if f["pis"] is not None and str(pi) not in f["pis"]:
            continue
        for seed in cfg[part["seeds"]]:
            if f["seeds"] is not None and seed not in f["seeds"]:
                continue
            for cid in cfg["cell_order"]:
                if f["cells"] is not None and cid not in f["cells"]:
                    continue
                for cname in part["configs"]:
                    if f["configs"] is not None and cname not in f["configs"]:
                        continue
                    plan.append((part["part"], pi, seed, cid, cname))
    return plan


def rid_of(pi, seed, cid, cname):
    return "p%s_s%02d_%s_%s" % (pi, seed, cid, cname)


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
    for (part, pi, seed, cid, cname) in plan:
        rid = rid_of(pi, seed, cid, cname)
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
            row = {"run_id": rid, "part": part, "pi": pi, "seed": seed, "cell": cid, "config": cname,
                   "target": cfg["configs"][cname]["target"], "attempt": attempt, "drive_host": dh}
            try:
                spec, sc, cat = build_spec(cfg, cid, seed, cname, dh, pi, partdir)
                res, err = run_framework(cfg, spec, cname, partdir)
                if res is None:
                    raise RuntimeError(err)
                out, detail, proj = evaluate(cfg, cid, seed, cname, dh, pi, res, sc, cat)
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
            log("run %s attempt %d %s host %s calls %s match %s/%s aux_call %s aux_dec %s gateN1 %s refetch %s/%s changed %s "
                "held %s range %s to %s cats A%s B%s C%s D%s%s"
                % (rid, attempt, row["status"], dh, row.get("n_calls"), row.get("match_main"), row.get("n_calls"),
                   row.get("aux_gate_N1_run"), row.get("aux_dec"), row.get("gate_N1_run"), row.get("refetch_req"),
                   row.get("refetch_bytes"), row.get("refetch_changed"), row.get("gate_held"), row.get("gate_range"),
                   row.get("gate_timeout"), row.get("cat_A"), row.get("cat_B"), row.get("cat_C"), row.get("cat_D"),
                   "" if row["status"] == "ok" else " ERROR " + row["error"]))
            if row["status"] == "ok":
                break
    fh.close()
    log("main loop end: elapsed %.1f min (record only), not run %d, stopped %s" % ((time.monotonic() - t0) / 60, len(not_run), stopped))
    return not_run, stopped


# ------------------------------------------------------------------ checks and aggregation
def expected_refetch(cfg, pi):
    """E33-1: ticks j * pi with j >= 1 and j * pi < T -> floor((T - 1) / pi) ticks, n_servers requests each."""
    T = cfg["consts"]["T"]
    return cfg["n_servers"] * ((T - 1) // pi)


def load_e019(cfg):
    with open(P(cfg["inputs"]["e019_results"]), encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    return {(int(r["seed"]), r["cell"], r["config"]): r for r in rows if r["rep"] == "1" and r["attempt"] == "1"}


def r33_check(cfg, main, e019):
    out = []
    for r in [x for x in main if x["part"] == "regress"]:
        ref = e019.get((int(r["seed"]), r["cell"], r["config"]))
        row = {"run_id": r["run_id"], "seed": r["seed"], "cell": r["cell"], "config": r["config"], "status": r["status"],
               "e019_status": ref["status"] if ref else "missing"}
        eq_all = r["status"] == "ok" and ref is not None and ref["status"] == "ok"
        for c in cfg["r33_columns"]:
            a, b = r.get(c, ""), (ref or {}).get(c, "")
            row[c + "_e033"] = a
            row[c + "_e019"] = b
            row[c + "_equal"] = int(a == b)
            eq_all = eq_all and a == b
        row["equal"] = int(eq_all)
        out.append(row)
    return out


def invariants(cfg, main):
    """I-33-1 (verdict = simulator with decision hash) and I-33-2 (re-fetch count) per completed first attempt."""
    out = []
    for r in main:
        if r["status"] != "ok":
            continue
        n = i0(r["n_calls"])
        i1 = (i0(r["match_main"]) == n and i0(r["mismatch_main"]) == 0 and i0(r["dech_missing"]) == 0
              and i0(r["h_missing"]) == 0 and i0(r["h_duplicate"]) == 0 and i0(r["h_unknown"]) == 0)
        if r["pi"] == "off":
            exp = 0
        else:
            exp = expected_refetch(cfg, int(r["pi"]))
        i2 = i0(r["refetch_req"]) == exp and i0(r["refetch_req_counts"]) == exp
        out.append({"run_id": r["run_id"], "part": r["part"], "pi": r["pi"], "I_33_1": int(i1), "mismatch_main": r["mismatch_main"],
                    "dech_missing": r["dech_missing"], "I_33_2": int(i2), "refetch_req": r["refetch_req"],
                    "refetch_req_counts": r["refetch_req_counts"], "refetch_expected": exp})
    return out


def i333_check(main, e019):
    out = []
    keys = sorted({(r["part"], r["pi"], r["config"]) for r in main if r["part"] != "regress"})
    for part, pi, cname in keys:
        rs = [r for r in main if (r["part"], r["pi"], r["config"]) == (part, pi, cname) and r["status"] == "ok"]
        comp = eq = 0
        diffs = []
        for r in rs:
            ref = e019.get((int(r["seed"]), r["cell"], r["config"]))
            if ref is None or ref["status"] != "ok":
                continue
            comp += 1
            if r["registry_requests_host"] == ref["registry_requests_host"]:
                eq += 1
            else:
                diffs.append("%s:%s->%s" % (r["run_id"], ref["registry_requests_host"], r["registry_requests_host"]))
        out.append({"part": part, "pi": pi, "config": cname, "runs_compared": comp, "registry_req_equal_off": eq,
                    "rate": ("%.6f" % (eq / comp)) if comp else "", "differences": ";".join(diffs)})
    return out


def aggregate(cfg, results, not_run):
    main = [r for r in results if r["attempt"] == "1"]
    retry = [r for r in results if r["attempt"] != "1"]
    summ = []
    keys = []
    for part in cfg["parts"]:
        for pi in part["pis"]:
            for cname in part["configs"]:
                for cid in cfg["cell_order"]:
                    keys.append((part["part"], str(pi), cname, cid, len(cfg[part["seeds"]])))
    for part, pi, cname, cid, planned in keys:
        rs = [r for r in main if (r["part"], r["pi"], r["config"], r["cell"]) == (part, pi, cname, cid)]
        ok = [r for r in rs if r["status"] == "ok"]
        fail = [r for r in rs if r["status"] != "ok"]
        nr = [x for x in not_run if x == x and x.startswith("p%s_" % pi) and x.endswith("_%s_%s" % (cid, cname))]
        n = sum(i0(r["n_calls"]) for r in ok)
        M = sum(i0(r["cache_M"]) for r in ok)
        ag = sum(i0(r["agree_call"]) for r in ok)
        rq = sum(i0(r["refetch_req"]) for r in ok)
        rb = sum(i0(r["refetch_bytes"]) for r in ok)
        n2n = sum(i0(r["N2_num"]) for r in ok)
        n2d = sum(i0(r["N2_den"]) for r in ok)
        mx = lambda col: max([i0(r[col]) for r in ok] or [""])  # noqa: E731
        s = {"part": part, "pi": pi, "config": cname, "cell": cid, "runs_planned": planned, "runs_first_ok": len(ok),
             "runs_first_failed": len(fail), "runs_not_run": planned - len(rs),
             "retry_ok": sum(1 for r in retry if (r["part"], r["pi"], r["config"], r["cell"]) == (part, pi, cname, cid) and r["status"] == "ok"),
             "runs_liveness_guard": sum(1 for r in ok if i0(r["liveness_guard"])),
             "calls": n, "match_main": sum(i0(r["match_main"]) for r in ok),
             "gate_N1_max": mx("gate_N1_run"), "aux_call_max": mx("aux_gate_N1_run"),
             "n_exceed": sum(i0(r["aux_exceed"]) for r in ok),
             "aux_dec_max": mx("aux_dec"), "aux_dec_pred": ok[0]["aux_dec_pred"] if ok else "",
             "aux_dec_over_pred_runs": sum(i0(r["aux_dec_over_pred"]) for r in ok),
             "F_rev_to_allow": sum(i0(r["cache_F_rev_to_allow"]) for r in ok),
             "F_allow_to_rev": sum(i0(r["cache_F_allow_to_rev"]) for r in ok),
             "F_other": sum(i0(r["cache_F_other"]) for r in ok),
             "agree_call": ag, "agree_call_den": M, "agree_call_rate": ("%.6f" % (ag / M)) if M else "",
             "decisions_from_latest": sum(i0(r["dec_src_latest"]) for r in ok),
             "refetch_req_per_run": ";".join(sorted({r["refetch_req"] for r in ok})),
             "refetch_req_sum": rq, "refetch_req_per1000": ("%.3f" % (1000.0 * rq / n)) if n else "",
             "refetch_bytes_sum": rb, "refetch_bytes_per_run_mean": ("%.1f" % (rb / len(ok))) if ok else "",
             "refetch_bytes_per1000": ("%.1f" % (1000.0 * rb / n)) if n else "",
             "refetch_changed": sum(i0(r["refetch_changed"]) for r in ok),
             "held": sum(i0(r["gate_held"]) for r in ok), "timeout": sum(i0(r["gate_timeout"]) for r in ok),
             "N2_num": n2n, "N2_den": n2d, "N2": ("%.6f" % (n2n / n2d)) if n2d else "",
             "ref_N2_num": sum(i0(r["ref_N2_num"]) for r in ok), "ref_N2_den": sum(i0(r["ref_N2_den"]) for r in ok),
             "registry_req": sum(i0(r["registry_requests_host"]) for r in ok),
             "range_requests": sum(i0(r["gate_range"]) for r in ok),
             "cat_A": sum(i0(r["cat_A"]) for r in ok), "cat_B": sum(i0(r["cat_B"]) for r in ok),
             "cat_C": sum(i0(r["cat_C"]) for r in ok), "cat_D": sum(i0(r["cat_D"]) for r in ok),
             "forward_err": sum(i0(r["forward_err"]) for r in ok)}
        s["complete"] = int(s["runs_first_failed"] == 0 and s["runs_not_run"] == 0)
        summ.append(s)
    return summ


def verdicts(cfg, summ):
    """B09 2-7: MET(pi), H12, X."""
    met = {}
    for pi in cfg["X_candidates"]:
        rows = [s for s in summ if s["pi"] == str(pi) and s["config"] in cfg["cache_configs"]]
        ok = bool(rows) and all(s["runs_first_failed"] == 0 and s["runs_not_run"] == 0 and s["n_exceed"] == 0
                                and s["runs_first_ok"] > 0 for s in rows)
        met[pi] = {"MET": ok, "cells": len(rows), "n_exceed": sum(s["n_exceed"] for s in rows),
                   "first_failed": sum(s["runs_first_failed"] for s in rows), "not_run": sum(s["runs_not_run"] for s in rows),
                   "runs_ok": sum(s["runs_first_ok"] for s in rows),
                   "aux_call_max": max([s["aux_call_max"] for s in rows if s["aux_call_max"] != ""] or [""]),
                   "incomplete": [("%s/%s" % (s["config"], s["cell"])) for s in rows if not s["complete"]]}
    vp = cfg["verdict_pis"]
    h12 = all(met[pi]["MET"] for pi in vp) and sum(met[pi]["n_exceed"] for pi in vp) == 0
    X = "none"
    for pi in sorted(cfg["X_candidates"]):
        if all(met[q]["MET"] for q in cfg["X_candidates"] if q <= pi):
            X = pi
        else:
            break
    return met, h12, X


def write_verdict(cfg, summ, met, h12, X, r33, inv, i333, checks, not_run, stopped, results):
    L = []
    L.append("# E33 verdict (generated by run.py from results.csv, summary.csv and the check files; no hand-written numbers)")
    L.append("")
    r33ok = bool(r33) and all(r["equal"] == 1 for r in r33) and len(r33) == 80
    i1ok = bool(inv) and all(r["I_33_1"] == 1 for r in inv)
    i2ok = bool(inv) and all(r["I_33_2"] == 1 for r in inv)
    L.append("Harness checks (B09 2-6; failure = run invalid):")
    L.append("- R-33 pi off = P7-E019 results_recount.csv (rep 1, first attempt; %s): %s (%d/%d runs equal)"
             % (", ".join(cfg["r33_columns"]), r33ok, sum(r["equal"] for r in r33), len(r33)))
    L.append("- I-33-1 gate verdict = simulator with h_override = decision hash (all completed first attempts): %s (%d/%d runs)"
             % (i1ok, sum(r["I_33_1"] for r in inv), len(inv)))
    L.append("- I-33-2 re-fetch requests = n_servers x floor((T-1)/pi) (off: 0): %s (%d/%d runs)"
             % (i2ok, sum(r["I_33_2"] for r in inv), len(inv)))
    valid = r33ok and i1ok and i2ok
    L.append("- Overall: %s" % ("VALID" if valid else "INVALID"))
    L.append("- I-33-3 (record only) registry_req(pi) = registry_req(off, P7-E019 same key): " +
             "; ".join("%s pi %s %s %d/%d" % (r["part"], r["pi"], r["config"], r["registry_req_equal_off"], r["runs_compared"]) for r in i333))
    L.append("")
    L.append("Framework code change (pre/post): %s" % (json.dumps(checks.get("code_change_lines")) if checks else "not checked"))
    L.append("")
    L.append("MET(pi) (cache settings x 4 cells; all first-attempt completed runs aux_call <= %d and no first-attempt failure):" % cfg["D_max"])
    for pi in cfg["X_candidates"]:
        m = met[pi]
        L.append("- pi %s: %s | runs first ok %d, first failed %d, not run %d, n_exceed %d, aux_call max %s%s"
                 % (pi, "MET" if m["MET"] else "NOT MET", m["runs_ok"], m["first_failed"], m["not_run"], m["n_exceed"],
                    m["aux_call_max"], "" if not m["incomplete"] else ", incomplete: " + ",".join(m["incomplete"])))
    L.append("")
    if valid:
        L.append("H12 (pi in %s all MET and n_exceed sum = 0): %s" % (cfg["verdict_pis"], "HOLDS" if h12 else "REJECTED"))
    else:
        L.append("H12: INVALID (harness check failed); value computed: %s" % ("HOLDS" if h12 else "REJECTED"))
    L.append("X (largest of %s with it and every smaller value MET): %s" % (cfg["X_candidates"], X))
    L.append("")
    main = [r for r in results if r["attempt"] == "1"]
    L.append("Accounting: planned %d, first attempt ok %d, first attempt failed %d, retries %d (ok %d), not run %d, resource stop %s"
             % (1640, sum(1 for r in main if r["status"] == "ok"), sum(1 for r in main if r["status"] != "ok"),
                sum(1 for r in results if r["attempt"] != "1"),
                sum(1 for r in results if r["attempt"] != "1" and r["status"] == "ok"), 1640 - len(main), stopped))
    L.append("")
    L.append("Table E33 rows: summary.csv (one row per part, pi, setting, cell).")
    for s in summ:
        L.append("- %s pi %s %s / %s: first ok %d/%d, gate_N1 max %s, aux_call max %s, n_exceed %d, aux_dec max %s (pred %s, over %d), "
                 "F rev->allow %d allow->rev %d other %d, agree %s, refetch req/run %s, per1000 %s, bytes/run %s, changed %d, "
                 "held %d, timeout %d, N2 %s (%d/%d), registry_req %d"
                 % (s["part"], s["pi"], s["config"], s["cell"], s["runs_first_ok"], s["runs_planned"], s["gate_N1_max"],
                    s["aux_call_max"], s["n_exceed"], s["aux_dec_max"], s["aux_dec_pred"], s["aux_dec_over_pred_runs"],
                    s["F_rev_to_allow"], s["F_allow_to_rev"], s["F_other"], s["agree_call_rate"], s["refetch_req_per_run"],
                    s["refetch_req_per1000"], s["refetch_bytes_per_run_mean"], s["refetch_changed"], s["held"], s["timeout"],
                    s["N2"], s["N2_num"], s["N2_den"], s["registry_req"]))
    with open(os.path.join(OUT, "verdict.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    return valid


def main():
    global LOGF, SIM, OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--aggregate-only", action="store_true")
    ap.add_argument("--out", default=None, help="output root (smoke only)")
    ap.add_argument("--only-parts", default=None)
    ap.add_argument("--only-pis", default=None)
    ap.add_argument("--only-seeds", default=None)
    ap.add_argument("--only-cells", default=None)
    ap.add_argument("--only-configs", default=None)
    ap.add_argument("--skip-framework-check", action="store_true", help="smoke only")
    a = ap.parse_args()
    if a.out:
        OUT = os.path.abspath(a.out)
        os.makedirs(OUT, exist_ok=True)
    cfg = load_config(os.path.join(HERE, a.config))
    LOGF = open(os.path.join(OUT, "log.txt"), "a", encoding="utf-8")
    log("P7-E033 start (python %s) out=%s args=%s" % (sys.version.split()[0], OUT, vars(a)))
    log("run.py sha256 %s, config.yaml sha256 %s" % (sha_file(os.path.abspath(__file__)), sha_file(os.path.join(HERE, a.config))))
    check_code(cfg)
    check_cells(cfg)
    SIM = load_sim(cfg)
    f = {"parts": None if a.only_parts is None else a.only_parts.split(","),
         "pis": None if a.only_pis is None else a.only_pis.split(","),
         "seeds": None if a.only_seeds is None else [int(x) for x in a.only_seeds.split(",")],
         "cells": None if a.only_cells is None else a.only_cells.split(","),
         "configs": None if a.only_configs is None else a.only_configs.split(",")}
    plan = plan_list(cfg, f)
    seeds = sorted({p[2] for p in plan}) or cfg["seeds"]
    cells = [c for c in cfg["cell_order"] if c in {p[3] for p in plan}] or cfg["cell_order"]
    drive = drive_hosts(cfg, seeds, cells)
    chk_path = os.path.join(OUT, "checks.json")
    if a.aggregate_only:
        with open(chk_path, encoding="utf-8") as fh:
            checks = json.load(fh)
        not_run, stopped = checks.get("not_run", []), checks.get("stopped", False)
    else:
        pre = None
        if not a.skip_framework_check:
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
        checks = {}
        if pre is not None:
            log("framework check (post) ...")
            post = framework_check(cfg, "post")
            with open(os.path.join(OUT, "framework_post.json"), "w", encoding="utf-8") as fh:
                json.dump(post, fh, sort_keys=True)
            checks = compare_checks(cfg, pre, post)
            log("framework check: %s" % json.dumps({k: checks[k] for k in ("freeze_equal", "tree_equal", "code_change_lines")}))
        checks["not_run"] = not_run
        checks["stopped"] = stopped
        with open(chk_path, "w", encoding="utf-8") as fh:
            json.dump(checks, fh, indent=1, sort_keys=True)
    with open(os.path.join(OUT, "results.csv"), encoding="utf-8", newline="") as fh:
        results = list(csv.DictReader(fh))
    main_rows = [r for r in results if r["attempt"] == "1"]
    e019 = load_e019(cfg)
    r33 = r33_check(cfg, main_rows, e019)
    r33cols = ["run_id", "seed", "cell", "config", "status", "e019_status"]
    for c in cfg["r33_columns"]:
        r33cols += [c + "_e033", c + "_e019", c + "_equal"]
    write_csv(os.path.join(OUT, "r33_check.csv"), r33cols + ["equal"], r33)
    inv = invariants(cfg, main_rows)
    write_csv(os.path.join(OUT, "invariants.csv"), ["run_id", "part", "pi", "I_33_1", "mismatch_main", "dech_missing", "I_33_2",
                                                    "refetch_req", "refetch_req_counts", "refetch_expected"], inv)
    i333 = i333_check(main_rows, e019)
    write_csv(os.path.join(OUT, "i333_check.csv"), ["part", "pi", "config", "runs_compared", "registry_req_equal_off", "rate",
                                                    "differences"], i333)
    summ = aggregate(cfg, results, not_run)
    write_csv(os.path.join(OUT, "summary.csv"), list(summ[0].keys()), summ)
    met, h12, X = verdicts(cfg, summ)
    write_csv(os.path.join(OUT, "met.csv"), ["pi", "MET", "runs_ok", "first_failed", "not_run", "n_exceed", "aux_call_max", "incomplete"],
              [dict(pi=pi, **{k: (";".join(v) if isinstance(v, list) else (int(v) if isinstance(v, bool) else v))
                              for k, v in met[pi].items()}) for pi in cfg["X_candidates"]])
    valid = write_verdict(cfg, summ, met, h12, X, r33, inv, i333, checks, not_run, stopped, results)
    write_csv(os.path.join(OUT, "h12.csv"), ["valid", "H12", "X"], [{"valid": int(valid), "H12": "HOLDS" if h12 else "REJECTED", "X": X}])
    lines = []
    pdir = os.path.join(OUT, "parts")
    if os.path.isdir(pdir):
        for dp, _dn, fns in os.walk(pdir):
            for fn in sorted(fns):
                p = os.path.join(dp, fn)
                lines.append("%s  %s" % (sha_file(p), os.path.relpath(p, OUT).replace("\\", "/")))
    with open(os.path.join(OUT, "logs_sha256.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(sorted(lines, key=lambda s: s[66:])) + "\n")
    log("aggregate done: results %d rows, summary %d rows; verdict.md written (valid %s, H12 %s, X %s)"
        % (len(results), len(summ), valid, "HOLDS" if h12 else "REJECTED", X))


if __name__ == "__main__":
    main()
