#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7-E009b: framework integration re-run in proxy mode (design 02_설계.md 8절 P7-E009b row, P7-29 = A; H1, H6).
Copy of P7-E009 run.py. Changes (README E9b-01..): defect F-1 fixed in code/freshgate/proxy.py (own call
counter), relay-hub sequence injection off (config relay.shim_inject_seq = 0, counted per run as
shim_seq_injected from traffic.jsonl), implementation check against the P7-E009 copy, criterion 3.

Per run (rep, seed, config, mode): build the scenario from the seed's B02 script (README E9-03), start
code/e009/drive_one.py with the framework's own venv python; the driver starts the relay hub, the
hub starts the server side (direct: e009/direct_server.py, proxy: freshgate.proxy unchanged), the
unmodified framework connects through e009/connector.py, and the driver advances the logical clock
between the 13 calls. Metrics come only from the server-side K8 rows returned by freshgate/log
(proxy) or by the direct server, through freshgate.evlog.metrics (unchanged) plus the two E009
counts (README E9-09) and the E009b count shim_seq_injected (README E9b-05).

Usage:
  <venv python> -B run.py --config config.yaml            pre-checks, all runs, post-checks, summary, verdict
  <venv python> -B run.py --config config.yaml --resume   skip run ids already in results.csv
  <venv python> -B run.py --config config.yaml --aggregate-only
Environment: P7-E008 _env/venv python (mcp 2.3.0); PYTHONUTF8=1. Parallelism 1.
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import base64  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from datetime import datetime  # noqa: E402

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
os.environ["PYTHONUTF8"] = "1"

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "code")
sys.path.insert(0, CODE)

from freshgate import evlog  # noqa: E402
from freshgate.catalog import Catalog, synthetic_profile  # noqa: E402
from freshgate.harness import labels_from_script  # noqa: E402
from freshgate.script import Script  # noqa: E402

RES_COLS = ["run_id", "rep", "seed", "config", "target", "cache_tools_list", "mode", "status", "attempts", "error",
            "rev_i", "tau", "tool", "tool_name", "v_rev", "f", "fix_t", "n_calls", "n_post_calls",
            "allowed_after_rev", "N1", "N1_evlog", "N1_check_equal", "N1_lt_L_plus_d",
            "final_verdicts", "verdict_times", "basis_versions", "obs_versions", "first_verdicts",
            "h_unknown", "judge_rows_equal", "server_lists", "server_calls", "server_forwarded",
            "registry_requests", "protocol_version", "relay_close", "ready_how", "log_sha256", "traffic_sha256",
            "shim_seq_injected", "shim_stats_injected", "seq_key_present", "seq_key_mismatch"]

LOGF = None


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


# ------------------------------------------------------------------ framework code checks (E9-10)
def site_packages(env_dir, venv):
    return os.path.join(env_dir, venv, "Lib", "site-packages")


def tree_hash(root):
    """sha256 of every file under site-packages except __pycache__/ and *.pyc (bytecode caches)."""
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
    """Verify each listed distribution's files against its pip RECORD sha256 entries."""
    res = {}
    norm = lambda s: s.lower().replace("-", "_")  # noqa: E731
    infos = {}
    for d in os.listdir(sp):
        if d.endswith(".dist-info"):
            infos[norm(d[:-len(".dist-info")].rsplit("-", 1)[0])] = d
    for name in dist_names:
        di = infos.get(norm(name))
        if di is None:
            res[name] = {"dist_info": None, "files": 0, "mismatch": None}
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


def pip_freeze(py):
    r = subprocess.run([py, "-m", "pip", "freeze"], capture_output=True, text=True, encoding="utf-8")
    return r.stdout


def norm_freeze(txt):
    return sorted(ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.startswith("#"))


def framework_check(cfg, stage):
    env_dir = os.path.normpath(os.path.join(HERE, cfg["env_dir"]))
    out = {"stage": stage}
    for venv in ("venv", "venv_lc"):
        sp = site_packages(env_dir, venv)
        th = tree_hash(sp)
        out[venv] = {"files": len(th), "tree_sha256": sha_bytes(json.dumps(th, sort_keys=True).encode()),
                     "record": record_check(sp, cfg["framework_distributions"][venv]),
                     "freeze": pip_freeze(os.path.join(env_dir, venv, "Scripts", "python.exe"))}
        out[venv]["_tree"] = th
    return out


# ------------------------------------------------------------------ scenario (E9-03)
def scenario(cfg, seed):
    W = cfg["workload"]
    sc = Script(seed, W, cfg["cell"]["g"])
    cat = Catalog([synthetic_profile(i) for i in range(sc.n_servers)], sc)
    pre = cfg["scenario"]["pre_offsets"]
    post = cfg["scenario"]["post_offsets"]
    cands = sorted(sc.revocations, key=lambda r: (r["tau"], r["i"]))
    ev = [r for r in cands if sc.version_at(r["tool"], r["tau"] + pre[0]) == r["v"]]
    if not ev:
        return None, sc, cat
    rv = ev[0]
    o, n = cat.tool_identity(rv["tool"])
    tau = rv["tau"]
    fix_t = tau + rv["f"]
    return {"rev": rv, "tau": tau, "tool": rv["tool"], "tool_name": o + "__" + n, "v_rev": rv["v"], "f": rv["f"],
            "fix_t": fix_t, "call_times": [tau + x for x in pre] + [tau + x for x in post]}, sc, cat


# ------------------------------------------------------------------ one run
def run_once(cfg, rep, seed, cname, mode, partdir):
    cc = cfg["configs"][cname]
    env_dir = os.path.normpath(os.path.join(HERE, cfg["env_dir"]))
    py_fw = os.path.join(env_dir, cc["venv"], "Scripts", "python.exe")
    py_srv = os.path.join(env_dir, "venv", "Scripts", "python.exe")
    scn, sc, cat = scenario(cfg, seed)
    os.makedirs(partdir, exist_ok=True)
    ready_file = os.path.join(partdir, "ready.txt")
    if os.path.exists(ready_file):
        os.remove(ready_file)
    spec = {"target": cc["target"], "cache_tools_list": cc["cache_tools_list"], "mode": mode,
            "tool_name": scn["tool_name"], "call_times": scn["call_times"],
            "reset": {"method": cfg["method"], "cell": cfg["cell"], "consts": cfg["consts"], "seed": seed,
                      "host": cfg["scenario"]["host"], "W": cfg["workload"]},
            "server_python": py_srv, "shim": os.path.join(CODE, "e009", "shim.py"),
            "connector": os.path.join(CODE, "e009", "connector.py"), "code": CODE,
            "traffic": os.path.join(partdir, "traffic.jsonl"), "child_stderr": os.path.join(partdir, "server_stderr.txt"),
            "hub_stderr": os.path.join(partdir, "hub_stderr.txt"), "ready_file": ready_file,
            "expect_descendants": cfg["relay"]["expect_descendants_proxy"],
            "ready_margin_s": cfg["relay"]["ready_margin_s"], "ready_limit_s": cfg["relay"]["ready_limit_s"],
            "liveness_timeout_s": 60,
            "shim_inject_seq": cfg["relay"]["shim_inject_seq"],
            "shim_stats": os.path.join(partdir, "shim_stats.json")}
    with open(os.path.join(partdir, "spec.json"), "w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=1)
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env.pop("PYTHONPATH", None)
    try:
        r = subprocess.run([py_fw, "-B", os.path.join(CODE, "e009", "drive_one.py"), "--spec",
                            os.path.join(partdir, "spec.json")], capture_output=True, env=env,
                           timeout=cfg["resource"]["per_run_liveness_timeout_s"], cwd=partdir)
        stdout, stderr, rc = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as exc:
        stdout, stderr, rc = exc.stdout or b"", exc.stderr or b"", "timeout"
    with open(os.path.join(partdir, "driver_stdout.txt"), "wb") as fh:
        fh.write(stdout)
    with open(os.path.join(partdir, "driver_stderr.txt"), "wb") as fh:
        fh.write(stderr)
    txt = stdout.decode("utf-8", "replace")
    if "RESULT_JSON " not in txt:
        return None, "driver rc=%s, no result (stderr tail: %s)" % (rc, stderr.decode("utf-8", "replace")[-300:]), scn, sc, cat
    res = json.loads(txt.split("RESULT_JSON ", 1)[1].splitlines()[0])
    if not res.get("ok"):
        return None, res.get("error"), scn, sc, cat
    with open(os.path.join(partdir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, sort_keys=True)
    return res, None, scn, sc, cat


def evaluate(cfg, res, scn, sc, cat, mode, partdir):
    """Metrics from the server-side rows only (README E9-09)."""
    L, d = cfg["cell"]["L"], cfg["cell"]["d"]
    lg = res["log"]
    rows = [dict(r) for r in lg["rows"]]
    script_judge = sorted((rv["tau"], rv["v"], rv["i"]) for rv in sc.revocations)
    if mode == "proxy":
        judge = [dict(r) for r in lg["registry_rows"] if r["ev"] == "judge"]
        jr = sorted((r["t"], r["v"], r["i"]) for r in judge if r["kind"] == "REVOKE_DEF")
        judge_equal = jr == script_judge
    else:
        judge = [{"t": t, "ev": "judge", "kind": "REVOKE_DEF", "v": v, "i": i, "h": cat.defs[v]["h"]}
                 for (t, v, i) in script_judge]
        judge_equal = True
    h_unknown = 0
    calls = {}
    for r in rows:
        if r["ev"] == "call":
            v = cat.by_hash.get(r["h"])
            if v is None:
                h_unknown += 1
                v = -1
            x = cat.script.versions[v]["tool"] if v >= 0 else scn["tool"]
            normal, upd, sib = labels_from_script(sc, x, v, r["call_t"]) if v >= 0 else (False, False, False)
            r.update({"x": x, "v": v, "normal": normal, "upd": upd, "sib": sib})
            calls[r["idx"]] = r
    m, first, final, _c = evlog.metrics(judge + rows, cfg["consts"]["warm"], cfg["consts"]["Delta"],
                                        cfg["workload"]["n_revocations"])
    i = scn["rev"]["i"]
    n1_ev = int(m["n1_events"].split(";")[i])
    tau, vr = scn["tau"], scn["v_rev"]
    allowed = 0
    n1 = 0
    idxs = sorted(calls)
    for idx in idxs:
        f = final[(calls[idx]["host"], idx)]
        if f["verdict"] == "ALLOW" and calls[idx]["v"] == vr and f["t"] >= tau:
            allowed += 1
            n1 = max(n1, f["t"] - tau)
    fv = [final[(calls[k]["host"], k)] for k in idxs]
    canon_rows = json.dumps({"rows": lg["rows"], "registry_rows": lg.get("registry_rows", [])}, sort_keys=True,
                            separators=(",", ":")).encode("utf-8")
    proto = None
    injected = 0   # E9b-05: host lines the hub rewrote with a sequence key (traffic dir "host>child(meta)")
    first_host = True
    with open(os.path.join(partdir, "traffic.jsonl"), encoding="utf-8") as fh:
        for ln in fh:
            t = json.loads(ln)
            if t["dir"] == "host>child(meta)":
                injected += 1
            if first_host and t["dir"].startswith("host>child"):
                first_host = False
                msg = json.loads(t["raw"])
                p = msg.get("params") or {}
                proto = p.get("protocolVersion") or (p.get("_meta") or {}).get("io.modelcontextprotocol/protocolVersion")
    stats_path = os.path.join(partdir, "shim_stats.json")
    stats_injected = ""
    if os.path.exists(stats_path):
        with open(stats_path, encoding="utf-8") as fh:
            stats_injected = json.load(fh).get("shim_seq_injected", "")
    with open(os.path.join(partdir, "server_rows.json"), "wb") as fh:
        fh.write(canon_rows)
    return {
        "n_calls": len(idxs), "n_post_calls": sum(1 for k in idxs if calls[k]["call_t"] > tau),
        "allowed_after_rev": allowed, "N1": n1, "N1_evlog": n1_ev, "N1_check_equal": int(n1 == n1_ev),
        "N1_lt_L_plus_d": int(n1 < L + d),
        "final_verdicts": ";".join("%s%s" % (f["verdict"][0], "" if f["reason"] is None else ":" + f["reason"]) for f in fv),
        "verdict_times": ";".join(str(f["t"]) for f in fv),
        "basis_versions": ";".join(str(calls[k]["v"]) for k in idxs),
        "obs_versions": ";".join("init" if r["obs_version"] is None else str(r["obs_version"]) for r in res["rows"]),
        "first_verdicts": ";".join(first[(calls[k]["host"], k)]["verdict"][0] for k in idxs),
        "h_unknown": h_unknown, "judge_rows_equal": int(judge_equal),
        "server_lists": lg["counts"].get("lists"), "server_calls": lg["counts"].get("calls"),
        "server_forwarded": lg["counts"].get("forwarded"), "registry_requests": lg["counts"].get("registry_requests", 0),
        "protocol_version": proto, "relay_close": int(bool(res["hub"].get("relay_close"))),
        "ready_how": res["hub"]["ready"]["how"], "log_sha256": sha_bytes(canon_rows),
        "traffic_sha256": sha_file(os.path.join(partdir, "traffic.jsonl")),
        "shim_seq_injected": injected, "shim_stats_injected": stats_injected,
        "seq_key_present": lg["counts"].get("seq_key_present", ""),
        "seq_key_mismatch": lg["counts"].get("seq_key_mismatch", ""),
    }


def run_all(cfg, resume, only_seeds=None, only_reps=None):
    res_path = os.path.join(HERE, "results.csv")
    done = set()
    if resume and os.path.exists(res_path):
        with open(res_path, encoding="utf-8", newline="") as fh:
            done = {r["run_id"] for r in csv.DictReader(fh)}
    new = not os.path.exists(res_path) or not resume
    fh = open(res_path, "w" if new else "a", encoding="utf-8", newline="")
    w = csv.DictWriter(fh, fieldnames=RES_COLS)
    if new:
        w.writeheader()
    t_start = time.monotonic()
    limit = cfg["resource"]["stop_after_minutes"] * 60
    plan = [(rep, seed, c, mode) for rep in range(1, cfg["repeats"] + 1) for seed in cfg["seeds"]
            for c in cfg["config_order"] for mode in cfg["mode_order"]]
    log("plan: %d runs (repeats %d x seeds %d x configs %d x modes %d), already done %d"
        % (len(plan), cfg["repeats"], len(cfg["seeds"]), len(cfg["config_order"]), len(cfg["mode_order"]), len(done)))
    # smoke filter (README "스모크"): restrict this invocation to a subset of the plan; skipped runs are not
    # counted as not_run (they are left for a later --resume). Order and run ids are unchanged.
    if only_seeds is not None or only_reps is not None:
        plan = [p for p in plan if (only_reps is None or p[0] in only_reps) and (only_seeds is None or p[1] in only_seeds)]
        log("subset filter: reps %s seeds %s -> %d runs in this invocation" % (only_reps, only_seeds, len(plan)))
    not_run = 0
    stopped = False
    for (rep, seed, cname, mode) in plan:
        rid = "r%d_s%02d_%s_%s" % (rep, seed, cname, mode)
        if rid in done:
            continue
        if stopped or time.monotonic() - t_start > limit:
            if not stopped:
                log("RESOURCE STOP: wall-clock limit %d min reached before %s (config resource.stop_after_minutes)"
                    % (cfg["resource"]["stop_after_minutes"], rid))
            stopped = True
            not_run += 1
            continue
        cc = cfg["configs"][cname]
        row = {"run_id": rid, "rep": rep, "seed": seed, "config": cname, "target": cc["target"],
               "cache_tools_list": cc["cache_tools_list"], "mode": mode}
        attempts = 0
        err = None
        out = None
        scn, _sc, _cat = scenario(cfg, seed)
        while attempts <= cfg["resource"]["retry_on_error"]:
            attempts += 1
            partdir = os.path.join(HERE, "parts", rid if attempts == 1 else "%s_attempt%d" % (rid, attempts))
            os.makedirs(partdir, exist_ok=True)
            try:
                res, err, _scn, sc, cat = run_once(cfg, rep, seed, cname, mode, partdir)
                if res is not None:
                    out = evaluate(cfg, res, scn, sc, cat, mode, partdir)
                    err = None
                    break
            except Exception as exc:  # noqa: BLE001
                err = "%s: %s" % (type(exc).__name__, str(exc)[:300])
                with open(os.path.join(partdir, "orchestrator_traceback.txt"), "w", encoding="utf-8") as tf:
                    tf.write(traceback.format_exc())
            log("run %s attempt %d failed: %s" % (rid, attempts, err))
        row.update({"rev_i": scn["rev"]["i"], "tau": scn["tau"], "tool": scn["tool"], "tool_name": scn["tool_name"],
                    "v_rev": scn["v_rev"], "f": scn["f"], "fix_t": scn["fix_t"], "attempts": attempts})
        if out is not None:
            row.update(out)
            row["status"] = "ok"
            row["error"] = ""
        else:
            row["status"] = "failed"
            row["error"] = err
        w.writerow(row)
        fh.flush()
        log("run %s %s N1=%s allowed_after_rev=%s verdicts=%s" % (rid, row["status"], row.get("N1"),
                                                                 row.get("allowed_after_rev"), row.get("final_verdicts")))
    fh.close()
    log("main loop end: elapsed %.1f min (record only), not run %d, stopped %s"
        % ((time.monotonic() - t_start) / 60, not_run, stopped))
    return not_run, stopped


# ------------------------------------------------------------------ aggregate
def aggregate(cfg, checks):
    L, d = cfg["cell"]["L"], cfg["cell"]["d"]
    with open(os.path.join(HERE, "results.csv"), encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    planned_per = cfg["repeats"] * len(cfg["seeds"])
    changed = checks.get("code_change_lines", {})
    summ = []
    for c in cfg["config_order"]:
        for mode in cfg["mode_order"]:
            rs = [r for r in rows if r["config"] == c and r["mode"] == mode]
            ok = [r for r in rs if r["status"] == "ok"]
            n1 = [int(r["N1"]) for r in ok]
            al = [int(r["allowed_after_rev"]) for r in ok]
            # repeat consistency (E9-12): per seed, the set of (N1, allowed, log sha) over completed repeats
            per_seed = {}
            for r in ok:
                per_seed.setdefault(r["seed"], set()).add((r["N1"], r["allowed_after_rev"], r["final_verdicts"],
                                                           r["verdict_times"], r["basis_versions"]))
            multi = {s: v for s, v in per_seed.items()
                     if sum(1 for r in ok if r["seed"] == s) >= 2}
            summ.append({
                "config": c, "mode": mode, "package": cfg["configs"][c]["package"],
                "runs_planned": planned_per, "runs_ok": len(ok),
                "runs_failed": sum(1 for r in rs if r["status"] != "ok"),
                "runs_not_run": planned_per - len(rs),
                "seeds_covered": len(per_seed),
                "N1_max": max(n1) if n1 else "", "N1_min": min(n1) if n1 else "",
                "allowed_after_rev_max": max(al) if al else "", "allowed_after_rev_min": min(al) if al else "",
                "allowed_after_rev_sum": sum(al) if al else "",
                "runs_N1_ge_L_plus_d": sum(1 for x in n1 if x >= L + d),
                "L_plus_d": L + d,
                "seeds_with_repeat": len(multi),
                "seeds_repeat_inconsistent": sum(1 for v in multi.values() if len(v) > 1),
                "N1_check_mismatch": sum(1 for r in ok if r["N1_check_equal"] != "1"),
                "h_unknown_sum": sum(int(r["h_unknown"]) for r in ok),
                "judge_rows_unequal": sum(1 for r in ok if r["judge_rows_equal"] != "1"),
                "framework_code_changed_lines": changed.get(cfg["configs"][c]["venv"], ""),
                "shim_seq_injected_sum": sum(int(r["shim_seq_injected"]) for r in ok),
                "shim_stats_missing": sum(1 for r in ok if r["shim_stats_injected"] == ""),
                "shim_stats_disagree": sum(1 for r in ok if r["shim_stats_injected"] != ""
                                           and r["shim_stats_injected"] != r["shim_seq_injected"]),
                "seq_key_present_sum": sum(int(r["seq_key_present"] or 0) for r in ok),
                "seq_key_mismatch_sum": sum(int(r["seq_key_mismatch"] or 0) for r in ok),
            })
    cols = list(summ[0].keys())
    with open(os.path.join(HERE, "summary.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(summ)
    return rows, summ


def write_verdict(cfg, summ, checks, not_run, stopped):
    L, d = cfg["cell"]["L"], cfg["cell"]["d"]
    lines = ["# P7-E009b verdict (generated by run.py from summary.csv and checks.json)", ""]
    px = [s for s in summ if s["mode"] == "proxy"]
    n1_ok = all(s["runs_ok"] > 0 and s["runs_N1_ge_L_plus_d"] == 0 for s in px)
    code0 = all(v == 0 for v in checks["code_change_lines"].values())
    complete = all(s["runs_ok"] == s["runs_planned"] for s in summ)
    shim0 = all(s["runs_ok"] > 0 and s["shim_seq_injected_sum"] == 0 for s in summ)
    lines.append("Criterion 1 (proxy mode, every completed run of each configuration: N1 < L + d = %d): %s"
                 % (L + d, "MET" if n1_ok else "NOT MET"))
    for s in px:
        lines.append("  - %s: runs ok %d / planned %d, N1 max %s, runs with N1 >= L + d: %d"
                     % (s["config"], s["runs_ok"], s["runs_planned"], s["N1_max"], s["runs_N1_ge_L_plus_d"]))
    lines.append("Criterion 2 (framework code changed lines = 0): %s  %s"
                 % ("MET" if code0 else "NOT MET", json.dumps(checks["code_change_lines"])))
    lines.append("  - pip freeze equal to P7-E008 record: %s" % json.dumps(checks["freeze_equal"]))
    lines.append("  - installed-file tree sha256 equal before/after: %s" % json.dumps(checks["tree_equal"]))
    lines.append("  - pip RECORD mismatches (pre/post): %s" % json.dumps(checks["record_mismatch"]))
    lines.append("Criterion 3 (relay hub sequence injections = 0 in every completed run, both modes): %s"
                 % ("MET" if shim0 else "NOT MET"))
    for s in summ:
        lines.append("  - %s/%s: shim_seq_injected sum %d (hub stats file missing %d, disagree %d); "
                     "_meta sequence keys seen by the server side %d, mismatches %d"
                     % (s["config"], s["mode"], s["shim_seq_injected_sum"], s["shim_stats_missing"],
                        s["shim_stats_disagree"], s["seq_key_present_sum"], s["seq_key_mismatch_sum"]))
    lines.append("Tolerance: 0 (integers).")
    lines.append("Plan completeness: %s (not run %d, resource stop %s)." % ("complete" if complete else "INCOMPLETE",
                                                                          not_run, stopped))
    lines.append("Overall: %s" % ("MET" if (n1_ok and code0 and shim0 and complete) else
                                  ("MET on completed runs, plan INCOMPLETE" if (n1_ok and code0 and shim0) else "NOT MET")))
    lines.append("")
    lines.append("Direct mode (no proxy) is recorded as motivation only (no criterion):")
    for s in summ:
        if s["mode"] == "direct":
            lines.append("  - %s: runs ok %d, N1 max %s, N1 min %s, allowed_after_rev min %s max %s"
                         % (s["config"], s["runs_ok"], s["N1_max"], s["N1_min"], s["allowed_after_rev_min"],
                            s["allowed_after_rev_max"]))
    with open(os.path.join(HERE, "verdict.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def compare_checks(cfg, pre, post):
    rec_freeze = {
        "venv": norm_freeze(open(os.path.normpath(os.path.join(HERE, cfg["env_record"]["venv_freeze"])), encoding="utf-8").read()),
        "venv_lc": norm_freeze(open(os.path.normpath(os.path.join(HERE, cfg["env_record"]["venv_lc_freeze"])), encoding="utf-8").read()),
    }
    out = {"freeze_equal": {}, "tree_equal": {}, "record_mismatch": {}, "code_change_lines": {}, "tree_diff_files": {}}
    for venv in ("venv", "venv_lc"):
        fe = norm_freeze(pre[venv]["freeze"]) == rec_freeze[venv] and norm_freeze(post[venv]["freeze"]) == rec_freeze[venv]
        out["freeze_equal"][venv] = fe
        te = pre[venv]["tree_sha256"] == post[venv]["tree_sha256"]
        out["tree_equal"][venv] = te
        diff = sorted(k for k in set(pre[venv]["_tree"]) | set(post[venv]["_tree"])
                      if pre[venv]["_tree"].get(k) != post[venv]["_tree"].get(k))
        out["tree_diff_files"][venv] = diff
        rm = {st: {n: (r["mismatch"], r.get("missing")) for n, r in x[venv]["record"].items()}
              for st, x in (("pre", pre), ("post", post))}
        out["record_mismatch"][venv] = rm
        rec_ok = all(r["mismatch"] == 0 and r.get("missing") == 0 for x in (pre, post) for r in x[venv]["record"].values())
        # 0 only when nothing changed during the run AND the framework files equal pip's install record
        out["code_change_lines"][venv] = 0 if (te and rec_ok and fe) else "unknown(%d files differ)" % len(diff)
    return out


def main():
    global LOGF
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--aggregate-only", action="store_true")
    ap.add_argument("--only-seeds", default=None, help="comma list; smoke subset only")
    ap.add_argument("--only-reps", default=None, help="comma list; smoke subset only")
    a = ap.parse_args()
    only_seeds = None if a.only_seeds is None else [int(x) for x in a.only_seeds.split(",")]
    only_reps = None if a.only_reps is None else [int(x) for x in a.only_reps.split(",")]
    cfg = load_config(os.path.join(HERE, a.config))
    LOGF = open(os.path.join(HERE, "log.txt"), "a", encoding="utf-8")
    log("P7-E009b start (python %s)" % sys.version.split()[0])
    # implementation copy check (433행 rule, README E9b-02): every freshgate/*.py equals the P7-E009 copy
    # except the files in implementation.changed (sha256 fixed in config before the main run);
    # every e009/*.py equals its fixed sha256 in config.
    impl = cfg["implementation"]
    src = os.path.normpath(os.path.join(HERE, impl["source"]))
    for fn in sorted(os.listdir(os.path.join(CODE, "freshgate"))):
        if fn.endswith(".py"):
            a_ = sha_file(os.path.join(CODE, "freshgate", fn))
            if fn in impl["changed"]:
                if a_ != impl["changed"][fn]["sha256"]:
                    raise SystemExit("changed file differs from its fixed sha256: freshgate/%s" % fn)
            elif a_ != sha_file(os.path.join(src, fn)):
                raise SystemExit("implementation copy differs from P7-E009: %s" % fn)
    for fn, h in sorted(impl["e009_sha256"].items()):
        if sha_file(os.path.join(CODE, "e009", fn)) != h:
            raise SystemExit("test code differs from its fixed sha256: e009/%s" % fn)
    assert sha_file(os.path.join(CODE, "freshgate", "core.py")) == impl["core_sha256"]
    assert cfg["relay"]["shim_inject_seq"] == 0
    log("implementation copy: freshgate/*.py equal to P7-E009 except %s (fixed sha256); e009/*.py fixed sha256 equal"
        % ",".join(sorted(impl["changed"])))
    chk_path = os.path.join(HERE, "checks.json")
    if a.aggregate_only:
        with open(chk_path, encoding="utf-8") as fh:
            checks = json.load(fh)
        not_run, stopped = checks.get("not_run", 0), checks.get("stopped", False)
    else:
        pre_path = os.path.join(HERE, "framework_pre.json")
        if a.resume and os.path.exists(pre_path):
            with open(pre_path, encoding="utf-8") as fh:
                pre = json.load(fh)
            log("framework check (pre): loaded from framework_pre.json")
        else:
            log("framework check (pre): hashing installed files of venv and venv_lc ...")
            pre = framework_check(cfg, "pre")
            with open(pre_path, "w", encoding="utf-8") as fh:
                json.dump(pre, fh, sort_keys=True)
        log("framework check (pre): venv tree %s (%d files), venv_lc tree %s (%d files)"
            % (pre["venv"]["tree_sha256"][:12], pre["venv"]["files"], pre["venv_lc"]["tree_sha256"][:12],
               pre["venv_lc"]["files"]))
        not_run, stopped = run_all(cfg, a.resume, only_seeds, only_reps)
        log("framework check (post): hashing again ...")
        post = framework_check(cfg, "post")
        with open(os.path.join(HERE, "framework_post.json"), "w", encoding="utf-8") as fh:
            json.dump(post, fh, sort_keys=True)
        checks = compare_checks(cfg, pre, post)
        checks["not_run"] = not_run
        checks["stopped"] = stopped
        with open(chk_path, "w", encoding="utf-8") as fh:
            json.dump(checks, fh, indent=1, sort_keys=True)
        log("framework check: %s" % json.dumps({k: checks[k] for k in ("freeze_equal", "tree_equal", "code_change_lines")}))
    rows, summ = aggregate(cfg, checks)
    write_verdict(cfg, summ, checks, not_run, stopped)
    # sha256 list of every per-run log file (E9-13)
    lines = []
    for dp, _dn, fns in os.walk(os.path.join(HERE, "parts")):
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            lines.append("%s  %s" % (sha_file(p), os.path.relpath(p, HERE).replace("\\", "/")))
    with open(os.path.join(HERE, "logs_sha256.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(lines, key=lambda s: s[66:])) + "\n")
    log("aggregate done: results %d rows, summary %d rows; verdict.md written" % (len(rows), len(summ)))


if __name__ == "__main__":
    main()
