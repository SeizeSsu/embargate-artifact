"""E37 -- wall-clock freshness window with concurrent hosts and emulated delay (registration
01_B11_사전등록.md v1, 0절 · 3-1절 · 4-1절 · 5절 · 6절; author decision;
v1.1 (V0-V12; author decision)).

python -B run.py --config config.yaml --phase p0         pre-run checks after 21:00: code sha256 (I-37-1), pip
                                                          freeze (P0-5), core topology and plan (P0-10), timer
                                                          calibration in two states (P0-3, V5), logical_ref.csv
                                                          (P0-7), logical-mode regression (I-37-5), kappa rule smoke
                                                          S1 (and S2 if S1 fails; V1-4) -> kappa_decision.json;
                                                          child-process cores of S1 (P0-11). S1 / S2 raw data go to
                                                          the scratch folder (config kappa_rule.scratch_dir), lateness
                                                          only is computed and kept
python -B run.py --config config.yaml --phase main       108 runs, seed-first order, strict stop (config stop_at)
python -B run.py --config config.yaml --phase aggregate  analyze.py on runs.csv + parts/
python -B run.py --config config.yaml --phase repro --out repro   reproduction units (seed 1, then seed 2; a unit
                                                          starts only if now + mean seed time of the main run <=
                                                          stop_at; V7 cut order 1)

Order (5-3절): for seed in 1..12: for cell in G15, D06m2, D16m2: for N in 1, 4, 10. A run that ends with an
execution error (including python processes left after the run, V3-1) is run once more at the end of its seed
(attempt 2, auxiliary value). No run starts at or after stop_at; such runs are counted as not run (time window).
Before each run: 5 s CPU load sample and process list. Every child process starts through code/pinrun.py with the
core mask of its role (V4: driver p1; proxies P cores 3-5 with siblings; synthetic servers E cores; registry + relay
p2); this process runs on the E cores with a 1 ms timer period (pinrun.setup).
"""
import argparse
import csv
import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "code")
sys.path.insert(0, CODE)
import pinrun  # noqa: E402

RUN_COLS = ["run_id", "part", "seed", "cell", "n_hosts", "attempt", "status", "reason", "start", "end",
            "wall_seconds", "startup_s", "reset_margin_ms", "load_mean_pct", "load_max_pct", "load_samples",
            "kappa_ms", "leftover_python", "timer_res_start_100ns", "timer_res_end_100ns"]


def load_cfg(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith("#")))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


class Log:
    def __init__(self, path):
        self.fh = open(path, "a", encoding="utf-8")

    def __call__(self, msg):
        line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
        print(line, flush=True)
        self.fh.write(line + "\n")
        self.fh.flush()


def _dec(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp949", errors="replace")


def _analyze():
    spec = importlib.util.spec_from_file_location("p7e037_analyze", os.path.join(HERE, "analyze.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ checks
def check_files(cfg, log, label):
    bad = []
    for rel, want in sorted(cfg["fixed_sha256"].items()):
        got = sha256(os.path.join(HERE, rel))
        if got != want:
            bad.append((rel, got, want))
        log("%s sha256 %s %s %s" % (label, got, "same" if got == want else "DIFF(want %s)" % want, rel))
    for rel in cfg["new_files"]:
        p = os.path.join(HERE, rel)
        got = sha256(p) if os.path.exists(p) else "MISSING"
        want = cfg.get("new_files_sha256", {}).get(rel)
        log("%s sha256 %s new %s%s" % (label, got, rel, "" if want is None else (" (config: same)" if got == want
                                                                                    else " (config: DIFF %s)" % want)))
    return bad


def freeze_check(cfg, log):
    p = subprocess.run([cfg["python"], "-m", "pip", "freeze"], capture_output=True, timeout=120)
    mine = sorted(l.strip() for l in _dec(p.stdout).splitlines() if l.strip())
    with open(os.path.join(HERE, cfg["inputs"]["freeze"]), encoding="utf-8") as fh:
        ref = sorted(l.strip() for l in fh.read().splitlines() if l.strip())
    diff = sorted(set(mine) ^ set(ref))
    with open(os.path.join(HERE, "p0_freeze_diff.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(diff))
    log("P0-5 pip freeze: %d lines vs reference %d lines, symmetric difference %d" % (len(mine), len(ref), len(diff)))
    return diff


def load_sample(out_txt, log):
    cmd = ("$s = (Get-Counter '\\Processor(_Total)\\% Processor Time' -SampleInterval 1 -MaxSamples 5).CounterSamples | "
           "ForEach-Object { $_.CookedValue.ToString([cultureinfo]::InvariantCulture) }; $s -join ' '; '---'; "
           "Get-Process | Sort-Object CPU -Descending | Select-Object -First 15 Name, Id, CPU, WorkingSet64 | "
           "Format-Table -AutoSize | Out-String -Width 200; "
           "'python count: ' + (Get-Process python*, pythonw* -ErrorAction SilentlyContinue | Measure-Object).Count; "
           "'Dropbox count: ' + (Get-Process Dropbox -ErrorAction SilentlyContinue | Measure-Object).Count")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                           timeout=60)
        txt = _dec(p.stdout)
        with open(out_txt, "w", encoding="utf-8") as fh:
            fh.write(txt)
            if p.stderr:
                fh.write("\n[stderr]\n" + _dec(p.stderr))
        first = txt.split("---", 1)[0]
        return [float(x) for x in first.split() if x.strip()]
    except Exception as exc:  # noqa: BLE001
        log("load sample exception %s" % exc)
        return []


def env_capture(cfg, out_dir, label, log):
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                        os.path.join(HERE, "env_capture.ps1"), "-Py", cfg["python"], "-Label", label],
                       capture_output=True, timeout=300)
    with open(os.path.join(out_dir, "env.txt"), "a", encoding="utf-8") as fh:
        fh.write(_dec(p.stdout))
        if p.stderr.strip():
            fh.write("\n[stderr]\n" + _dec(p.stderr))
    info = pinrun.env_info()
    info["label"] = label
    info["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(os.path.join(out_dir, "env_v11.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(info, ensure_ascii=False) + "\n")
    log("env %s captured (rc=%s); cpu=%s build=%s.%s power=%s timer=%s" % (
        label, p.returncode, info.get("cpu_model"), info.get("getwindowsversion", {}).get("build"), info.get("os_UBR"),
        (info.get("powercfg_getactivescheme") or "")[:90], info.get("timer_resolution")))


LEFTOVER_MARKERS = [CODE, "freshgate."]


# ------------------------------------------------------------------ logical reference (P0-7)
def logical_ref(cfg, log):
    path = os.path.join(HERE, cfg["simulator"]["file"])
    got = sha256(path)
    if got != cfg["simulator"]["sha256"]:
        raise SystemExit("sim_e018.py sha256 %s != %s" % (got, cfg["simulator"]["sha256"]))
    spec = importlib.util.spec_from_file_location("p7e037_sim", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class RecSim(mod.ObsSim):
        """Observer only: every drawn delay per host in draw order (as E19 run.py load_sim)."""

        def __init__(self, *a, **k):
            mod.ObsSim.__init__(self, *a, **k)
            self.x_delay = [[] for _ in range(mod.N_HOSTS)]

        def delay(self, h, lab=None):
            v = mod.Sim.delay(self, h, lab)
            self.x_delay[h].append(v)
            return v

    from freshgate.script import Script
    consts = cfg["consts"]
    rows = []
    same = 0
    for cid in cfg["cell_order"]:
        cell = cfg["cells"][cid]
        cp = {"L": cell["L"], "d": cell["d"], "r": cell["r"], "p_late": cell["p_late"], "dist": cell["dist"],
              "Delta": consts["Delta"], "rho": consts["rho"], "T": consts["T"], "warm": consts["warm"],
              "g": cell["g"], "late_max_mult": cell["late_max_mult"], "crn": False}
        for seed in cfg["seeds"]:
            wl = mod.gen_workload(seed, cfg["workload"], cell["g"])
            same += int(Script(seed, cfg["workload"], cell["g"]).same_as_sim(wl))
            sim = RecSim("P_fix", cp, wl, seed)
            sim.run()
            for h in range(mod.N_HOSTS):
                cs = sim.calls[h]
                normal = err = 0
                n1 = 0
                for c in cs:
                    if c["t"] >= consts["warm"] and c["normal"]:
                        normal += 1
                        if c["dec"] != "allow" or c["at"] - c["t"] > consts["Delta"]:
                            err += 1
                    if c["dec"] == "allow" and c["v"] in sim.R_revoked and sim.R_revoked[c["v"]][0] <= c["at"]:
                        n1 = max(n1, c["at"] - sim.R_revoked[c["v"]][0])
                rows.append({"cell": cid, "seed": seed, "host": h, "calls": len(cs), "normal": normal,
                             "normal_err": err, "N1_run": n1,
                             "held": sum(1 for c in cs if c.get("entered_hold")),
                             "timeout": sum(1 for c in cs if c.get("reason") == "timeout"),
                             "range": len(sim.x_range[h]),
                             "late": sum(1 for x in sim.x_delay[h] if x > cell["d"]),
                             "requests": len(sim.x_delay[h])})
    out = os.path.join(HERE, "logical_ref.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    log("P0-7 logical_ref.csv rows=%d script_equal=%d/%d sha256 %s" % (len(rows), same,
                                                                     len(cfg["cell_order"]) * len(cfg["seeds"]), sha256(out)))
    return same == len(cfg["cell_order"]) * len(cfg["seeds"])


# ------------------------------------------------------------------ runs
def make_spec(cfg, cid, seed, n, kappa_ns, masks):
    return {"python": cfg["python"], "method": cfg["method"], "cell_name": cid, "cell": cfg["cells"][cid],
            "consts": cfg["consts"], "W": cfg["workload"], "seed": seed, "n_hosts": n,
            "kappa_ns": int(kappa_ns), "t0_margin_ms": cfg["t0_margin_ms"],
            "ready_timeout_s": cfg["ready_timeout_s"], "end_grace_s": cfg["end_grace_s"], "host": 0,
            "masks": masks}


def run_one(cfg, out_dir, cid, seed, n, attempt, log, kappa_ns, masks):
    rid = "s%02d_%s_N%02d" % (seed, cid, n)
    part = os.path.join("parts", "%s_a%d" % (rid, attempt))
    pdir = os.path.join(out_dir, part)
    os.makedirs(pdir, exist_ok=True)
    load = load_sample(os.path.join(pdir, "load.txt"), log)
    spec = make_spec(cfg, cid, seed, n, kappa_ns, masks)
    with open(os.path.join(pdir, "spec.json"), "w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=1)
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = pinrun.command(cfg["python"], masks["client"],
                         ["--spec", os.path.join(pdir, "spec.json"), "--out", os.path.join(pdir, "run.json.gz"),
                          "--errlog", os.path.join(pdir, "stderr.txt")], "driver",
                         target=os.path.join(CODE, "e037drive.py"))
    before = pinrun.python_exe_pids()
    start = time.strftime("%Y-%m-%d %H:%M:%S")
    t_a = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=cfg["run_timeout_s"], env=env, cwd=CODE)
        rc, so, se = p.returncode, _dec(p.stdout), _dec(p.stderr)
    except subprocess.TimeoutExpired as exc:
        rc, so, se = "timeout", _dec(exc.stdout or b""), _dec(exc.stderr or b"")
    wall = time.time() - t_a
    lo = pinrun.leftover(before, LEFTOVER_MARKERS)
    leftover = lo["pids"]
    if leftover:
        with open(os.path.join(pdir, "leftover.json"), "w", encoding="utf-8") as fh:
            json.dump(lo, fh, ensure_ascii=False, indent=1)
        log("run %s a%d: %d processes of this run left after %.1f s wait, ended: %s" % (
            rid, attempt, len(leftover), lo["waited_s"], lo["killed"]))
    with open(os.path.join(pdir, "driver_stdout.txt"), "w", encoding="utf-8") as fh:
        fh.write(so + "\n[stderr]\n" + se)
    row = {"run_id": rid, "part": part, "seed": seed, "cell": cid, "n_hosts": n, "attempt": attempt,
           "start": start, "end": time.strftime("%Y-%m-%d %H:%M:%S"), "wall_seconds": "%.1f" % wall,
           "load_mean_pct": "%.2f" % (sum(load) / len(load)) if load else "",
           "load_max_pct": "%.2f" % max(load) if load else "", "load_samples": " ".join("%.2f" % x for x in load),
           "kappa_ms": "%g" % (kappa_ns / 1e6), "leftover_python": " ".join(str(x) for x in leftover)}
    reason = ""
    res = None
    rp = os.path.join(pdir, "run.json.gz")
    if os.path.exists(rp):
        with open(rp, "rb") as fh:
            res = json.loads(gzip.decompress(fh.read()).decode("utf-8"))
    if res is None:
        reason = "no output (rc=%s)" % rc
    elif not res.get("ok"):
        reason = "driver: %s" % (res.get("fatal") or res.get("error"))
    else:
        und = sum(h.get("undecided", 0) for h in res["hosts"].values())
        rterr = sum(len(h["log"]["counts"]["rt"]["stats"]["errors"]) for h in res["hosts"].values() if h.get("log"))
        cerr = sum(1 for h in res["hosts"].values() for c in h["calls"] if c.get("exc"))
        if und or rterr or cerr:
            reason = "undecided=%d rt_errors=%d call_exceptions=%d" % (und, rterr, cerr)
        m = res.get("marks", {})
        if "ready" in m:
            row["startup_s"] = "%.2f" % ((m["ready"] - m["start"]) / 1e9)
        resets = [h["reset_ns"] for h in res["hosts"].values() if h.get("reset_ns")]
        if resets and res.get("t0_ns"):
            row["reset_margin_ms"] = "%.1f" % ((res["t0_ns"] - max(resets)) / 1e6)
        tr = res.get("timer_res") or {}
        row["timer_res_start_100ns"] = (tr.get("start") or {}).get("current_100ns", "")
        row["timer_res_end_100ns"] = (tr.get("end") or {}).get("current_100ns", "")
    if leftover:
        reason = (reason + "; " if reason else "") + "leftover python processes %d" % len(leftover)
    row["status"] = "ok" if not reason else "failed"
    row["reason"] = reason
    log("run %s a%d %s %s wall=%.1fs startup=%ss reset_margin=%sms load=%s kappa=%sms" % (
        rid, attempt, row["status"], reason, wall, row.get("startup_s", "-"), row.get("reset_margin_ms", "-"),
        row["load_mean_pct"] or "-", row["kappa_ms"]))
    return row, res


def write_runs(out_dir, rows):
    with open(os.path.join(out_dir, "runs.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=RUN_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in RUN_COLS})


def deadline(cfg, override):
    hh, mm = (override or cfg["stop_at"]).split(":")
    today = dt.date.today()
    return dt.datetime.combine(today, dt.time(int(hh), int(mm)))


def seed_unit_mean(main_runs_csv):
    """Mean wall time of one complete seed (all first attempts and retries) in the main run (V7 cut order 1)."""
    if not os.path.exists(main_runs_csv):
        return None
    with open(main_runs_csv, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    by = {}
    for r in rows:
        a = dt.datetime.strptime(r["start"], "%Y-%m-%d %H:%M:%S")
        b = dt.datetime.strptime(r["end"], "%Y-%m-%d %H:%M:%S")
        lo, hi, cnt = by.get(r["seed"], (a, b, 0))
        by[r["seed"]] = (min(lo, a), max(hi, b), cnt + int(r["attempt"] == "1"))
    full = [(hi - lo).total_seconds() for lo, hi, cnt in by.values() if cnt >= 9]
    return sum(full) / len(full) if full else None


def measure(cfg, out_dir, seeds, log, stop_at, kappa_ns, masks, unit_mean=None):
    order = [(s, c, n) for s in seeds for c in cfg["cell_order"] for n in cfg["n_hosts"]]
    with open(os.path.join(out_dir, "run_order.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["pos", "seed", "cell", "n_hosts"])
        for i, (s, c, n) in enumerate(order):
            w.writerow([i + 1, s, c, n])
    rows = []
    not_run = []
    stopped = False
    for s in seeds:
        if unit_mean is not None and not stopped and dt.datetime.now() + dt.timedelta(seconds=unit_mean) > stop_at:
            log("CUT: seed %d unit not started (expected end after %s; mean seed time %.0f s)" % (
                s, stop_at.strftime("%H:%M"), unit_mean))
            stopped = True
        failed = []
        for c in cfg["cell_order"]:
            for n in cfg["n_hosts"]:
                if stopped or dt.datetime.now() >= stop_at:
                    if not stopped:
                        log("STRICT STOP %s reached before seed %d %s N %d" % (stop_at.strftime("%H:%M"), s, c, n))
                    stopped = True
                    not_run.append((s, c, n))
                    continue
                r, _res = run_one(cfg, out_dir, c, s, n, 1, log, kappa_ns, masks)
                rows.append(r)
                write_runs(out_dir, rows)
                if r["status"] != "ok":
                    failed.append((c, n))
        for c, n in failed:
            if dt.datetime.now() >= stop_at:
                log("STRICT STOP: retry of seed %d %s N %d not started" % (s, c, n))
                not_run.append((s, c, n, "retry"))
                continue
            r, _res = run_one(cfg, out_dir, c, s, n, 2, log, kappa_ns, masks)
            rows.append(r)
            write_runs(out_dir, rows)
    with open(os.path.join(out_dir, "not_run.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["seed", "cell", "n_hosts", "what"])
        for x in not_run:
            w.writerow(list(x[:3]) + [x[3] if len(x) > 3 else "first attempt"])
    log("measurement done: first attempts %d (ok %d, failed %d), retries %d, not run (time window) %d" % (
        sum(1 for r in rows if r["attempt"] == 1), sum(1 for r in rows if r["attempt"] == 1 and r["status"] == "ok"),
        sum(1 for r in rows if r["attempt"] == 1 and r["status"] != "ok"), sum(1 for r in rows if r["attempt"] == 2),
        len(not_run)))
    return rows, not_run


def regression(cfg, log, masks):
    """I-37-5: logical mode (FG_RT=0) through the same launcher, unchanged harness.run_proxy, G15 seed 1;
    host 0 projection = E15 G15 P_fix log host 0 projection."""
    from freshgate.harness import host_projection
    spec = make_spec(cfg, "G15", 1, 10, cfg["kappa_ns"], masks)
    pdir = os.path.join(HERE, "i375")
    os.makedirs(pdir, exist_ok=True)
    with open(os.path.join(pdir, "spec.json"), "w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=1)
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    cmd = pinrun.command(cfg["python"], masks["client"],
                         ["--spec", os.path.join(pdir, "spec.json"), "--out", os.path.join(pdir, "logical.json"),
                          "--errlog", os.path.join(pdir, "stderr.txt"), "--logical"], "driver",
                         target=os.path.join(CODE, "e037drive.py"))
    p = subprocess.run(cmd, capture_output=True, timeout=600, env=env, cwd=CODE)
    with open(os.path.join(pdir, "logical.json"), encoding="utf-8") as fh:
        mine = json.load(fh)
    if not mine.get("ok"):
        log("I-37-5 logical run FAILED rc=%s %s" % (p.returncode, mine.get("error")))
        return False
    data = gzip.decompress(open(os.path.join(HERE, cfg["inputs"]["e015_g15_pfix_log"]), "rb").read()).decode("utf-8")
    runs, cur = {}, None
    for line in data.splitlines():
        d = json.loads(line)
        if d.get("ev") == "run":
            cur = int(d["seed"])
            runs[cur] = []
        else:
            runs[cur].append(d)
    ref = [list(x) for x in host_projection(runs[1], 0)]
    eq = mine["projection"] == ref
    log("I-37-5 logical-mode regression G15 seed 1 host 0: rows %d vs %d -> %s" % (
        len(mine["projection"]), len(ref), "EQUAL" if eq else "DIFFERENT"))
    with open(os.path.join(pdir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump({"equal": eq, "rows_mine": len(mine["projection"]), "rows_ref": len(ref)}, fh)
    return eq


def kappa_rule(cfg, log, masks):
    """v1.1 V1-4: S1 = G15 seed 1 N 10 full length at kappa 5 ms; only L_ev, L_net, L_drv (judgment window) are
    computed. All three p99 <= kappa/2 -> kappa 5 ms; else S2 = D06m2 seed 1 N 10; pass -> 5 ms; else 10 ms.
    Raw data in the scratch folder (not kept). An execution error is retried once (0절); a second failure leaves the
    rule undecided (stop, report). Writes kappa_decision.json."""
    kr = cfg["kappa_rule"]
    sdir = os.path.normpath(os.path.join(HERE, kr["scratch_dir"]))
    os.makedirs(sdir, exist_ok=True)
    an = _analyze()
    k5 = int(kr["base_kappa_ns"])
    dec = {"rule": kr["rule"], "base_kappa_ms": k5 / 1e6, "threshold_ms": k5 / 2e6, "S1": None, "S2": None,
           "time": time.strftime("%Y-%m-%d %H:%M:%S"), "scratch_dir": sdir}
    for name, (cid, seed, n) in (("S1", kr["S1"]), ("S2", kr["S2"])):
        rec = None
        for attempt in (1, 2):
            row, res = run_one(cfg, sdir, cid, seed, n, attempt, log, k5, masks)
            if row["status"] == "ok" and res is not None:
                lat = an.run_lateness(res)
                pins = an.pinrun_lines(os.path.join(sdir, row["part"], "stderr.txt"),
                                       os.path.join(sdir, row["part"], "driver_stdout.txt"))
                inv, reasons, p99 = an.timer_validity(lat, k5, pins)
                rec = {"cell": cid, "seed": seed, "n_hosts": n, "attempt": attempt, "pass": not inv,
                       "reasons": reasons, "pinrun_lines": len(pins), "expected_processes": 3 + 6 * n,
                       "mask_match": sum(1 for x in pins if x.get("mask_match")),
                       "tbp_rc0": sum(1 for x in pins if x.get("tbp_rc") == 0),
                       "masks_seen": sorted(set("%s=%s" % (x.get("tag", "")[:6], x.get("mask_proc")) for x in pins)),
                       "startup_s": row.get("startup_s"), "wall_seconds": row.get("wall_seconds")}
                for c in ("L_ev", "L_net", "L_drv"):
                    v = lat[c]
                    rec[c] = {"n": len(v), "p50_ms": None if not v else an.pct(v, 50) / 1e6,
                              "p99_ms": None if not v else an.pct(v, 99) / 1e6,
                              "max_ms": None if not v else max(v) / 1e6}
                rec["drv_prev_list_busy"] = lat["drv_prev_list_busy"]
                break
            log("kappa rule %s attempt %d failed: %s" % (name, attempt, row["reason"]))
        dec[name] = rec
        if rec is None:
            dec["kappa_ms"] = None
            dec["outcome"] = "%s failed twice -- rule undecided; stop and report" % name
            break
        log("kappa rule %s (%s seed %d N %d): L_ev p99 %s ms, L_net p99 %s ms, L_drv p99 %s ms -> %s" % (
            name, cid, seed, n, rec["L_ev"]["p99_ms"], rec["L_net"]["p99_ms"], rec["L_drv"]["p99_ms"],
            "pass" if rec["pass"] else "fail (%s)" % "; ".join(rec["reasons"])))
        if rec["pass"]:
            dec["kappa_ms"] = k5 / 1e6
            dec["outcome"] = "%s passed -> kappa %g ms" % (name, k5 / 1e6)
            break
    else:
        dec["kappa_ms"] = kr["fallback_kappa_ns"] / 1e6
        dec["outcome"] = "S1 and S2 failed -> kappa %g ms" % (kr["fallback_kappa_ns"] / 1e6)
    with open(os.path.join(HERE, "kappa_decision.json"), "w", encoding="utf-8") as fh:
        json.dump(dec, fh, indent=1)
    log("V1-4 kappa decision: %s (kappa_decision.json sha256 %s)" % (dec["outcome"],
                                                                      sha256(os.path.join(HERE, "kappa_decision.json"))))
    return dec


def read_kappa(log):
    p = os.path.join(HERE, "kappa_decision.json")
    if not os.path.exists(p):
        log("kappa_decision.json missing -- run --phase p0 first; stop")
        raise SystemExit(2)
    with open(p, encoding="utf-8") as fh:
        d = json.load(fh)
    if d.get("kappa_ms") is None:
        log("kappa rule undecided (%s) -- stop" % d.get("outcome"))
        raise SystemExit(2)
    log("kappa %g ms from kappa_decision.json (%s; sha256 %s)" % (d["kappa_ms"], d.get("outcome"), sha256(p)))
    return int(round(d["kappa_ms"] * 1e6))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--phase", choices=["p0", "main", "aggregate", "repro"], required=True)
    ap.add_argument("--stop-at", default=None, help="HH:MM, default config stop_at")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    cfg = load_cfg(a.config)
    stop_at = deadline(cfg, a.stop_at)
    if a.phase == "aggregate":
        subprocess.run([cfg["python"], "-B", os.path.join(HERE, "analyze.py"), "--config", os.path.abspath(a.config), "--dir", HERE])
        return
    topo = pinrun.topology()
    plan = pinrun.plan(topo)
    masks = plan["E037"]
    me = pinrun.setup(int(masks["runpy"], 16), 1, "run.py")
    if a.phase == "p0":
        log = Log(os.path.join(HERE, "p0_log.txt"))
        log("START %s P0 python=%s stop_at=%s" % (cfg["run_id"], sys.version.split()[0], stop_at))
        log("run.py self (V1-1, V4): %s" % json.dumps(me))
        bad = check_files(cfg, log, "P0")
        if bad:
            log("I-37-1 FAILED before the run: %s -- stop" % bad)
            return
        freeze_check(cfg, log)
        log("P0-10 topology: %d cores, %d logical; P cores (first logical) %s, P cores (full) %s, E mask %s" % (
            topo["n_cores"], topo["n_logical"], plan["p_first"], plan["p_full"], plan["e_mask"]))
        log("P0-10 masks E037 %s | E038 %s | P0-3 %s" % (json.dumps(plan["E037"]), json.dumps(plan["E038"]),
                                                       json.dumps(plan["P0_3"])))
        info = pinrun.env_info()
        info["label"] = "P0"
        with open(os.path.join(HERE, "p0_env_v11.json"), "w", encoding="utf-8") as fh:
            json.dump(info, fh, ensure_ascii=False)
        with open(os.path.join(HERE, "p0_topology.json"), "w", encoding="utf-8") as fh:
            json.dump({"topology": topo, "plan": plan}, fh, indent=1)
        log("V5 environment: cpu=%s build=%s.%s power=%s timer_res=%s caps=%s" % (
            info.get("cpu_model"), info.get("getwindowsversion", {}).get("build"), info.get("os_UBR"),
            info.get("powercfg_getactivescheme"), info.get("timer_resolution"), info.get("timer_caps")))
        cmd = pinrun.command(cfg["python"], plan["P0_3"]["timer"], ["--out", os.path.join(HERE, "p0_timer.json")],
                             "p0_timer", target=os.path.join(CODE, "p0_timer.py"), timer_period=0)
        p = subprocess.run(cmd, capture_output=True, timeout=900, cwd=CODE)
        log("P0-3 timer calibration (two states) rc=%s\n%s%s" % (p.returncode, _dec(p.stdout), _dec(p.stderr)))
        logical_ref(cfg, log)
        regression(cfg, log, masks)
        log("P0-8: the kappa-rule smoke binds 127.0.0.1 only; watch the screen for a firewall prompt")
        dec = kappa_rule(cfg, log, masks)
        if dec.get("S1"):
            log("P0-11 child cores (S1 pinrun lines %s of %s expected; mask matches %s): %s" % (
                dec["S1"]["pinrun_lines"], dec["S1"]["expected_processes"], dec["S1"]["mask_match"],
                dec["S1"]["masks_seen"]))
        log("END P0 (S1 / S2 raw data stay in %s and are not results)" % dec.get("scratch_dir"))
        pinrun.teardown(me)
        return
    out_dir = HERE if a.phase == "main" else os.path.join(HERE, a.out or "repro")
    os.makedirs(out_dir, exist_ok=True)
    log = Log(os.path.join(out_dir, "log.txt"))
    seeds = cfg["seeds"] if a.phase == "main" else cfg["repro_seeds"]
    log("START %s %s python=%s stop_at=%s seeds=%s" % (cfg["run_id"], a.phase.upper(), sys.version.split()[0],
                                                       stop_at.strftime("%Y-%m-%d %H:%M"), seeds))
    log("sha256 %s run.py" % sha256(os.path.join(HERE, "run.py")))
    log("sha256 %s config.yaml" % sha256(os.path.abspath(a.config)))
    log("sha256 %s analyze.py" % sha256(os.path.join(HERE, "analyze.py")))
    lr = os.path.join(HERE, "logical_ref.csv")
    log("sha256 %s logical_ref.csv" % (sha256(lr) if os.path.exists(lr) else "MISSING"))
    log("core masks (V4) %s; run.py self %s" % (json.dumps(masks), json.dumps(me)))
    kappa_ns = read_kappa(log)
    bad = check_files(cfg, log, "PRE")
    if bad:
        log("I-37-1 FAILED before the run -- invalid, stop")
        return
    env_capture(cfg, out_dir, "BEFORE", log)
    unit_mean = None
    if a.phase == "repro":
        unit_mean = seed_unit_mean(os.path.join(HERE, "runs.csv"))
        log("repro: mean seed time of the main run %s s" % unit_mean)
        if unit_mean is None:
            unit_mean = float("inf")
    measure(cfg, out_dir, seeds, log, stop_at, kappa_ns, masks, unit_mean)
    bad = check_files(cfg, log, "POST")
    log("I-37-1 after the run: %s" % ("pass" if not bad else "FAILED %s" % bad))
    env_capture(cfg, out_dir, "AFTER", log)
    if out_dir != HERE:
        import shutil
        for f in ("logical_ref.csv", "kappa_decision.json", "p0_timer.json"):
            if os.path.exists(os.path.join(HERE, f)):
                shutil.copyfile(os.path.join(HERE, f), os.path.join(out_dir, f))
    p = subprocess.run([cfg["python"], "-B", os.path.join(HERE, "analyze.py"), "--config", os.path.abspath(a.config), "--dir", out_dir],
                       capture_output=True)
    log("analysis rc=%s\n%s%s" % (p.returncode, _dec(p.stdout), _dec(p.stderr)))
    pinrun.teardown(me)
    log("END")


if __name__ == "__main__":
    main()
