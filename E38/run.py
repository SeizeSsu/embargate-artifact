"""E38 -- round trip of tools/call in one MCP client session: D (no proxy) / PT (relay-only proxy) / PG (P_fix
gate, logical clock still, ALLOW path) / PGR (wall-clock gate with registry traffic through the delay relay).
Registration: 01_B11_사전등록.md v1 0절 · 3-2절 · 4-2절 · 5-1절 (H21) · 5-2절 · 6절 (I-38-1,
I-38-2) and v1.1 (V1 timer, V2 closed + open loop, V3 restarts / warm-up / block bootstrap / Spearman lag-1, V4 cores,
V5 tables S11c / S11d, V7 order and cuts).

python -B run.py --config config.yaml --calibrate        P0 X1: closed loop C = 1, one block each of D, PT, PG
                                                         (warm-up 200, measured 2,000) -> calibration/x1.json
python -B run.py --config config.yaml                    main: closed loop 60 blocks, then open loop 40 blocks
python -B run.py --config config.yaml --smoke            harness check into smoke/ (4 closed blocks C = 4, warm-up 20
                                                         + measured 200; 4 open blocks, rate 100/s, 1 s + 2 s + 2 s)
python -B run.py --config config.yaml --repro            reproduction units into repro/: closed round 1, then open
                                                         round 1; a unit starts only if now + (mean unit time of the
                                                         main run) <= stop_at
python -B run.py --config config.yaml --aggregate-only   csv files from blocks/ (main folder)

kappa: from ../E37/kappa_decision.json (v1.1 V1-4, written by the E37 P0 phase); main and repro refuse to
start without it. X1: from calibration/x1.json; the open loop refuses to start without it.
Closed-loop order (K38-1): random.Random(20261211); per round: o = [(cond, C) for cond in D, PT, PG, PGR for C in
1, 4, 16]; rng.shuffle(o). Open-loop order (V2-2): a new random.Random(20261211); per round 1-5:
o = [(cond, lam) for cond in D, PT, PG, PGR for lam in lam1, lam2]; rng.shuffle(o). Schedule of (lam i, round r):
random.Random(20261211 + 1000 * i + r), shared by the four conditions.
Before each block: 5 s CPU load sample (Get-Counter, as E35 K35-6), list of python processes (leftover check after
the block, V3-1). Execution error (client failure, err > 0, leftover processes) -> one more attempt at the end of the
same round (attempt 2 = auxiliary). I-38-1: a PG block with registry requests, query rows in the measurement or a
non-ALLOW verdict = harness defect -> the run stops (invalid). I-38-2: a PGR block without registry requests is marked
"no traffic". No block starts at or after stop_at (KST). Resource stops: closed loop 30 min, open loop 35 min.
Open-loop rounds 4 and 5 start only if their start time is <= open_late_round_start_by (22:00).
This process itself runs on the E cores with a 1 ms timer period (pinrun.setup, v1.1 V1-1 / V4).
"""
import argparse
import bisect
import csv
import datetime as dt
import hashlib
import json
import math
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "code")
sys.path.insert(0, CODE)
import pinrun  # noqa: E402

CONDS = ["D", "PT", "PG", "PGR"]
INF = float("inf")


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
    if isinstance(b, str):
        return b
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp949", errors="replace")


def rank_value(sorted_vals, p):
    n = len(sorted_vals)
    r = (p * n + 99) // 100
    return sorted_vals[max(r, 1) - 1]


def us(ns):
    if ns is None or ns == "":
        return ""
    if ns == INF:
        return "inf"
    return "%.3f" % (ns / 1000.0)


def ms(ns):
    if ns is None or ns == "":
        return ""
    if ns == INF:
        return "inf"
    return "%.4f" % (ns / 1e6)


def dist(vals, ps=(50, 90, 99, 99.9)):
    s = sorted(vals)
    out = {"n": len(s)}
    for p in ps:
        key = "p%s" % (str(p).replace(".", "_"))
        if not s:
            out[key] = ""
        else:
            r = math.ceil(p * len(s) / 100.0)
            out[key] = s[max(r, 1) - 1]
    out["max"] = s[-1] if s else ""
    return out


# ---------------------------------------------------------------- order
def block_order(cfg):
    rng = random.Random(cfg["order_seed"])
    out = []
    for r in range(cfg["rounds"]):
        o = [(c, k) for c in CONDS for k in cfg["concurrency"]]
        rng.shuffle(o)
        for pos, (c, k) in enumerate(o):
            out.append((len(out), r + 1, pos + 1, c, k))
    return out


def open_order(cfg, lams):
    """(block_id, round, pos, cond, lam_index, lam, schedule seed); ids continue after the closed blocks."""
    op = cfg["open_loop"]
    rng = random.Random(op["order_seed"])
    base = cfg["rounds"] * len(CONDS) * len(cfg["concurrency"])
    out = []
    for r in range(1, op["rounds"] + 1):
        o = [(c, i) for c in CONDS for i in (1, 2)]
        rng.shuffle(o)
        for pos, (c, i) in enumerate(o):
            out.append((base + len(out), r, pos + 1, c, i, lams[i], op["sched_seed_base"] + 1000 * i + r))
    return out


# ---------------------------------------------------------------- environment
def load_sample(log):
    cmd = ("(Get-Counter '\\Processor(_Total)\\% Processor Time' -SampleInterval 1 -MaxSamples 5).CounterSamples | "
           "ForEach-Object { $_.CookedValue.ToString([cultureinfo]::InvariantCulture) }")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                           capture_output=True, timeout=60)
        vals = [float(x) for x in _dec(p.stdout).split() if x.strip()]
        if p.returncode != 0 or not vals:
            log("load sample failed rc=%s stderr=%s" % (p.returncode, _dec(p.stderr).strip()[:200]))
        return vals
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
    log("env %s captured (rc=%s); cpu=%s build=%s power=%s timer=%s" % (
        label, p.returncode, info.get("cpu_model"), info.get("getwindowsversion", {}).get("build"),
        (info.get("powercfg_getactivescheme") or "")[:80], info.get("timer_resolution")))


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


LEFTOVER_MARKERS = [CODE, "freshgate."]


def read_kappa(cfg, log, required):
    p = os.path.normpath(os.path.join(HERE, cfg["kappa_decision"]))
    if not os.path.exists(p):
        if required:
            log("kappa decision file %s missing -- run the P7-E037 P0 phase first; stop" % p)
            raise SystemExit(2)
        return int(cfg["pgr"]["kappa_ns"]), None
    with open(p, encoding="utf-8") as fh:
        d = json.load(fh)
    log("kappa decision %s: kappa_ms=%s (sha256 %s)" % (p, d["kappa_ms"], sha256(p)))
    return int(round(d["kappa_ms"] * 1e6)), d


# ---------------------------------------------------------------- one block
def run_one(cfg, cfg_path, out_dir, ctx, b, attempt, log, mode, warm=0, meas=0, open_times=None):
    """b = (block_id, cond, conc) for closed; (block_id, cond, lam_index, lam, sched_seed) for open."""
    bdir = os.path.join(out_dir, "blocks")
    os.makedirs(bdir, exist_ok=True)
    bid, cond = b[0], b[1]
    if mode == "closed":
        tag = "b%02d_%s_C%02d_a%d" % (bid, cond, b[2], attempt)
        extra = ["--mode", "closed", "--conc", str(b[2]), "--warm", str(warm), "--meas", str(meas)]
    else:
        tag = "b%03d_%s_L%d_a%d" % (bid, cond, b[2], attempt)
        ws, mss, dr = open_times
        extra = ["--mode", "open", "--lam", repr(float(b[3])), "--sched-seed", str(b[4]), "--open-warm-s", repr(ws),
                 "--open-meas-s", repr(mss), "--open-drain-s", repr(dr)]
    out_json = os.path.join(bdir, tag + ".json")
    errlog = os.path.join(bdir, tag + "_stderr.txt")
    t_epoch0 = time.time()
    load = load_sample(log)
    before = pinrun.python_exe_pids()
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    rest = ["--cond", cond, "--config", os.path.abspath(cfg_path), "--masks", json.dumps(ctx["masks"]),
            "--kappa-ns", str(ctx["kappa_ns"]), "--out", out_json, "--errlog", errlog] + extra
    cmd = pinrun.command(cfg["python"], ctx["masks"]["client"], rest, "client",
                         target=os.path.join(CODE, "e038block.py"))
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=cfg["resource"]["block_timeout_s"], env=env, cwd=CODE)
        rc, so, se = p.returncode, _dec(p.stdout), _dec(p.stderr)
    except subprocess.TimeoutExpired as exc:
        rc, so, se = "timeout", _dec(exc.stdout or b""), _dec(exc.stderr or b"")
    dt_s = time.time() - t0
    with open(os.path.join(bdir, tag + "_client_stderr.txt"), "w", encoding="utf-8") as fh:
        fh.write(se)
        if so.strip():
            fh.write("\n[stdout]\n" + so)
    lo = pinrun.leftover(before, LEFTOVER_MARKERS)
    leftover = lo["pids"]
    if os.path.exists(out_json):
        with open(out_json, encoding="utf-8") as fh:
            res = json.load(fh)
    else:
        res = {"ok": False, "error": "no output (rc=%s)" % rc}
    res.update({"load": load, "block_id": bid, "attempt": attempt, "rc": rc, "wall_seconds": round(dt_s, 3),
                "cond": cond, "mode": mode, "tag": tag, "t_epoch_start": t_epoch0, "t_epoch_end": time.time(),
                "leftover_pids": leftover, "leftover": lo})
    if mode == "closed":
        res["conc"] = b[2]
    else:
        res.update({"lam_index": b[2], "lam": b[3], "sched_seed": b[4]})
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)
    if not res.get("ok"):
        log("block %s FAILED rc=%s error=%s" % (tag, rc, res.get("error")))
        if res.get("traceback"):
            log("traceback:\n" + res["traceback"])
    else:
        lat = sorted(res["lat_ns"])
        extra_s = ""
        if cond != "D":
            extra_s = " reg_req_meas=%s query_rows_meas=%s verdict_mix_meas=%s defer=%s" % (
                res.get("reg_req_meas"), res.get("query_rows_meas"), res.get("verdict_mix_meas"), res.get("defer_meas"))
        if mode == "open":
            o = res["open"]
            extra_s += " sent=%d unanswered=%d max_out=%d saturated=%d" % (o["n_meas"], o["unanswered"],
                                                                            o["max_outstanding"], o["saturated"])
        log("block %s n=%d err=%d p50=%sus p99=%sus thr=%s/s load_mean=%s (%.1fs) leftover=%d%s" % (
            tag, len(lat), res["err"], us(rank_value(lat, 50)) if lat else "-", us(rank_value(lat, 99)) if lat else "-",
            "%.1f" % res["thr_per_s"] if res.get("thr_per_s") else "-",
            "%.1f" % (sum(load) / len(load)) if load else "-", dt_s, len(leftover), extra_s))
    if leftover:
        log("block %s: %d processes of this block left after %.1f s wait, ended %s (execution error, V3-1)" % (
            tag, len(leftover), lo["waited_s"], lo["killed"]))
    return res


def exec_error(res):
    return (not res.get("ok")) or res.get("err", 0) > 0 or bool(res.get("leftover_pids"))


def harness_defect(res, meas):
    if res.get("cond") != "PG" or not res.get("ok"):
        return None
    mix = res.get("verdict_mix_meas", {})
    if res.get("reg_req_meas", 0) != 0 or res.get("query_rows_meas", 0) != 0:
        return "reg_req_meas=%s query_rows_meas=%s" % (res.get("reg_req_meas"), res.get("query_rows_meas"))
    if res.get("mode", "closed") == "closed":
        if set(mix) - {"ALLOW"} or mix.get("ALLOW", 0) != meas:
            return "verdict_mix_meas=%s" % mix
    elif set(mix) - {"ALLOW"}:
        return "verdict_mix_meas=%s" % mix
    return None


# ---------------------------------------------------------------- loops
def run_closed(cfg, cfg_path, out_dir, ctx, order, warm, meas, log, stop_at, stop_s):
    t_start = time.time()
    status = "done"
    not_run = []
    for rnd in sorted(set(b[1] for b in order)):
        failed = []
        for bid, r, pos, cond, conc in [b for b in order if b[1] == rnd]:
            if status != "done":
                not_run.append((bid, cond, conc, "first attempt", status))
                continue
            if dt.datetime.now() >= stop_at:
                log("STRICT STOP %s reached before block %d" % (stop_at.strftime("%H:%M"), bid))
                status = "time_window"
                not_run.append((bid, cond, conc, "first attempt", status))
                continue
            if time.time() - t_start > stop_s:
                log("RESOURCE STOP after %.1f min before block %d" % ((time.time() - t_start) / 60, bid))
                status = "resource_stop"
                not_run.append((bid, cond, conc, "first attempt", status))
                continue
            res = run_one(cfg, cfg_path, out_dir, ctx, (bid, cond, conc), 1, log, "closed", warm, meas)
            d = harness_defect(res, meas)
            if d:
                log("HARNESS DEFECT (I-38-1) block %d: %s -- run stops, invalid" % (bid, d))
                return "harness_defect", not_run
            if exec_error(res):
                failed.append((bid, cond, conc))
        for bid, cond, conc in failed:
            if status != "done" or dt.datetime.now() >= stop_at:
                not_run.append((bid, cond, conc, "retry", status))
                continue
            res = run_one(cfg, cfg_path, out_dir, ctx, (bid, cond, conc), 2, log, "closed", warm, meas)
            d = harness_defect(res, meas)
            if d:
                log("HARNESS DEFECT (I-38-1) block %d attempt 2: %s -- run stops, invalid" % (bid, d))
                return "harness_defect", not_run
    log("closed loop %s in %.1f min; not run %d" % (status, (time.time() - t_start) / 60, len(not_run)))
    return status, not_run


def run_open(cfg, cfg_path, out_dir, ctx, order, times, log, stop_at, stop_s, late_by):
    t_start = time.time()
    status = "done"
    not_run = []
    for rnd in sorted(set(b[1] for b in order)):
        if status == "done" and late_by is not None and rnd in cfg["open_loop"]["late_rounds"] \
                and dt.datetime.now() > late_by:
            log("CUT: open-loop round %d not started (start after %s, V7 cut order 2)" % (rnd, late_by.strftime("%H:%M")))
            status = "cut_round_start_time"
        failed = []
        for bid, r, pos, cond, li, lam, seed in [b for b in order if b[1] == rnd]:
            if status != "done":
                not_run.append((bid, cond, li, "first attempt", status))
                continue
            if dt.datetime.now() >= stop_at:
                log("STRICT STOP %s reached before block %d" % (stop_at.strftime("%H:%M"), bid))
                status = "time_window"
                not_run.append((bid, cond, li, "first attempt", status))
                continue
            if time.time() - t_start > stop_s:
                log("RESOURCE STOP after %.1f min before block %d" % ((time.time() - t_start) / 60, bid))
                status = "resource_stop"
                not_run.append((bid, cond, li, "first attempt", status))
                continue
            res = run_one(cfg, cfg_path, out_dir, ctx, (bid, cond, li, lam, seed), 1, log, "open", open_times=times)
            d = harness_defect(res, None)
            if d:
                log("HARNESS DEFECT (I-38-1) open block %d: %s -- run stops, invalid" % (bid, d))
                return "harness_defect", not_run
            if exec_error(res):
                failed.append((bid, cond, li, lam, seed))
        for bid, cond, li, lam, seed in failed:
            if status != "done" or dt.datetime.now() >= stop_at:
                not_run.append((bid, cond, li, "retry", status))
                continue
            res = run_one(cfg, cfg_path, out_dir, ctx, (bid, cond, li, lam, seed), 2, log, "open", open_times=times)
            d = harness_defect(res, None)
            if d:
                log("HARNESS DEFECT (I-38-1) open block %d attempt 2: %s -- run stops, invalid" % (bid, d))
                return "harness_defect", not_run
    log("open loop %s in %.1f min; not run %d" % (status, (time.time() - t_start) / 60, len(not_run)))
    return status, not_run


def write_rows(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


# ---------------------------------------------------------------- statistics helpers
def spearman_lag1(x):
    """Spearman rank correlation of (x_i, x_{i+1}), ties = average ranks (standard library)."""
    if len(x) < 3:
        return None
    a, b = x[:-1], x[1:]

    def ranks(v):
        idx = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[idx[j + 1]] == v[idx[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                r[idx[k]] = avg
            i = j + 1
        return r
    ra, rb = ranks(a), ranks(b)
    n = len(ra)
    ma, mb = sum(ra) / n, sum(rb) / n
    sab = sum((p - ma) * (q - mb) for p, q in zip(ra, rb))
    saa = sum((p - ma) ** 2 for p in ra)
    sbb = sum((q - mb) ** 2 for q in rb)
    if saa == 0 or sbb == 0:
        return None
    return sab / math.sqrt(saa * sbb)


def half_p50_diff(x):
    """p50 of the second half minus p50 of the first half (measurement order), V3-2."""
    if len(x) < 2:
        return None
    h = len(x) // 2
    return rank_value(sorted(x[h:]), 50) - rank_value(sorted(x[:h]), 50)


class Group:
    """Sorted blocks of one (condition, setting); nearest-rank percentile of a pooled multiset of drawn blocks,
    computed by counting (equal to sorting the pooled values)."""

    def __init__(self, blocks):
        self.blocks = [sorted(b) for b in blocks]
        self.allv = sorted(set(x for b in self.blocks for x in b))

    def pooled(self, counts, p):
        n = sum(c * len(b) for b, c in zip(self.blocks, counts) if c)
        if n == 0:
            return None
        k = max((p * n + 99) // 100, 1)
        lo, hi = 0, len(self.allv) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            v = self.allv[mid]
            cnt = 0
            for b, c in zip(self.blocks, counts):
                if c:
                    cnt += c * bisect.bisect_right(b, v)
            if cnt >= k:
                hi = mid
            else:
                lo = mid + 1
        return self.allv[lo]


def boot_pair(ga, gb, ps, reps, seed):
    """Block bootstrap of the difference a - b (V3-3): a fresh random.Random(seed) for this comparison; per replicate
    draw len(a) blocks of a with replacement, then len(b) blocks of b; nearest-rank 2.5 / 97.5% of the replicates."""
    rng = random.Random(seed)
    na, nb = len(ga.blocks), len(gb.blocks)
    vals = {p: [] for p in ps}
    for _ in range(reps):
        ca = [0] * na
        for _i in range(na):
            ca[rng.randrange(na)] += 1
        cb = [0] * nb
        for _i in range(nb):
            cb[rng.randrange(nb)] += 1
        for p in ps:
            x, y = ga.pooled(ca, p), gb.pooled(cb, p)
            if x is None or y is None or x == INF or y == INF:
                vals[p].append(None)
            else:
                vals[p].append(x - y)
    out = {}
    for p in ps:
        v = vals[p]
        if any(x is None for x in v) or not v:
            out[p] = (None, None, sum(1 for x in v if x is None))
            continue
        v.sort()
        out[p] = (v[max((25 * len(v) + 999) // 1000, 1) - 1], v[max((975 * len(v) + 999) // 1000, 1) - 1], 0)
    return out


def pinrun_lines(path):
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith('{"pinrun"'):
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def timer_validity(res, kappa_ns, open_thr_ns):
    """v1.1 V1-3. Returns (invalid 0/1, reasons, lateness lists by component within the judgment window)."""
    comps = {}
    reasons = []
    if res.get("cond") == "PGR":
        lo, hi = res.get("meas_first_start_ns"), res.get("meas_last_end_ns")
        if lo is not None and hi is not None:
            comps["L_ev"] = [e[1] for e in res.get("L_ev", []) if lo <= e[3] <= hi]
            comps["L_net"] = [r[3] for r in res.get("L_net", []) if lo <= r[0] + r[1] <= hi]
        for c in ("L_ev", "L_net"):
            v = comps.get(c, [])
            if v and rank_value(sorted(v), 99) > kappa_ns / 2:
                reasons.append("%s p99 %.3f ms > kappa/2" % (c, rank_value(sorted(v), 99) / 1e6))
    if res.get("mode") == "open":
        v = [x for x in res["open"]["L_open_ns"] if x is not None]
        comps["L_open"] = v
        if v and rank_value(sorted(v), 99) > open_thr_ns:
            reasons.append("L_open p99 %.3f ms > %.1f ms" % (rank_value(sorted(v), 99) / 1e6, open_thr_ns / 1e6))
    tbp = [x.get("tbp_rc") for x in res.get("_pinrun", []) if x.get("tbp_rc") is not None]
    if any(x != 0 for x in tbp):
        reasons.append("timeBeginPeriod rc != 0 in %d process(es)" % sum(1 for x in tbp if x != 0))
    return int(bool(reasons)), reasons, comps


# ---------------------------------------------------------------- aggregation
def load_attempts(out_dir):
    bdir = os.path.join(out_dir, "blocks")
    att = {}
    if not os.path.isdir(bdir):
        return att
    for f in sorted(os.listdir(bdir)):
        if not f.endswith(".json"):
            continue
        with open(os.path.join(bdir, f), encoding="utf-8") as fh:
            res = json.load(fh)
        tag = f[:-5]
        res["_pinrun"] = pinrun_lines(os.path.join(bdir, tag + "_stderr.txt")) + \
            pinrun_lines(os.path.join(bdir, tag + "_client_stderr.txt"))
        att[(res["block_id"], res["attempt"])] = res
    return att


def aggregate(cfg, out_dir, log, kappa_ns):
    att = load_attempts(out_dir)
    bs = cfg["bootstrap"]
    open_thr = int(cfg["timer_rule"]["open_p99_ms"] * 1e6)
    for res in att.values():
        if res.get("ok"):
            inv, reasons, comps = timer_validity(res, kappa_ns, open_thr)
        else:
            inv, reasons, comps = 0, [], {}
        res["_invalid"], res["_inv_reasons"], res["_comps"] = inv, reasons, comps
    closed = {k: v for k, v in att.items() if v.get("mode", "closed") == "closed"}
    opened = {k: v for k, v in att.items() if v.get("mode") == "open"}
    # ---- per-call and per-block rows
    with open(os.path.join(out_dir, "results.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["block_id", "mode", "cond", "conc", "lam", "attempt", "primary", "call_i", "lat_ns", "lat_u_ns",
                    "L_open_ns", "err"])
        for (bid, a), res in sorted(att.items()):
            if not res.get("ok"):
                continue
            errset = set(e[0] for e in res["errors"])
            if res.get("mode") == "open":
                o = res["open"]
                for i, (v, u, lt) in enumerate(zip(o["lat_open_ns"], o["lat_open_u_ns"], o["L_open_ns"])):
                    w.writerow([bid, "open", res["cond"], "", res["lam"], a, int(a == 1), i,
                                "inf" if v is None else v, "inf" if u is None else u, lt, int(i in errset)])
            else:
                for i, v in enumerate(res["lat_ns"]):
                    w.writerow([bid, "closed", res["cond"], res["conc"], "", a, int(a == 1), i, v, "", "",
                                int(i in errset)])
    brow = []
    lat_rows = []
    dep_rows = []
    for (bid, a), res in sorted(att.items()):
        load = res.get("load", [])
        mode = res.get("mode", "closed")
        row = {"block_id": bid, "mode": mode, "cond": res.get("cond"), "conc": res.get("conc", ""),
               "lam": res.get("lam", ""), "attempt": a, "primary": int(a == 1), "ok": int(bool(res.get("ok"))),
               "invalid_timer": res["_invalid"], "invalid_reasons": "; ".join(res["_inv_reasons"]),
               "leftover": len(res.get("leftover_pids", [])), "error": res.get("error", ""),
               "load_mean_pct": "%.2f" % (sum(load) / len(load)) if load else "",
               "load_max_pct": "%.2f" % max(load) if load else "", "wall_seconds": res.get("wall_seconds", ""),
               "timer_res_start_100ns": (res.get("timer_res", {}).get("start") or {}).get("current_100ns", ""),
               "timer_res_end_100ns": (res.get("timer_res", {}).get("end") or {}).get("current_100ns", ""),
               "pinrun_procs": len(res["_pinrun"]),
               "pinrun_mask_match": sum(1 for x in res["_pinrun"] if x.get("mask_match")),
               "pinrun_tbp_rc0": sum(1 for x in res["_pinrun"] if x.get("tbp_rc") == 0),
               "pinrun_pt_ok": sum(1 for x in res["_pinrun"] if x.get("pt_ok")),
               "repin_procs": len(res.get("repin", [])),
               "repin_mask_match": sum(1 for x in res.get("repin", []) if x.get("mask_match"))}
        if res.get("ok"):
            lat = sorted(x for x in res["lat_ns"])
            if mode == "open":
                o = res["open"]
                lo = sorted(INF if x is None else x for x in o["lat_open_ns"])
                lu = sorted(INF if x is None else x for x in o["lat_open_u_ns"])
                row.update({"n_meas": o["n_meas"], "err": res["err"], "p50_us": us(rank_value(lo, 50)) if lo else "",
                            "p95_us": us(rank_value(lo, 95)) if lo else "", "p99_us": us(rank_value(lo, 99)) if lo else "",
                            "u_p50_us": us(rank_value(lu, 50)) if lu else "", "u_p99_us": us(rank_value(lu, 99)) if lu else "",
                            "real_rate_per_s": "%.2f" % o["real_rate_per_s"], "saturated": o["saturated"],
                            "unanswered": o["unanswered"], "max_outstanding": o["max_outstanding"]})
                seq = [INF if x is None else x for x in o["lat_open_ns"]]
            else:
                row.update({"n_meas": len(lat), "err": res["err"], "p50_us": us(rank_value(lat, 50)) if lat else "",
                            "p95_us": us(rank_value(lat, 95)) if lat else "", "p99_us": us(rank_value(lat, 99)) if lat else "",
                            "min_us": us(lat[0]) if lat else "", "max_us": us(lat[-1]) if lat else "",
                            "thr_per_s": "%.1f" % res["thr_per_s"] if res.get("thr_per_s") else ""})
                pairs = sorted(zip(res.get("start_ns", []), res["lat_ns"]))
                seq = [v for _s, v in pairs] if pairs else list(res["lat_ns"])
            if res.get("cond") != "D":
                mix = res.get("final_mix_meas", {})
                row.update({"reg_req_meas": res.get("reg_req_meas", ""), "query_rows_meas": res.get("query_rows_meas", ""),
                            "verdict_allow_meas": mix.get("ALLOW", ""),
                            "verdict_other_meas": sum(v for k, v in mix.items() if k != "ALLOW"),
                            "defer_meas": res.get("defer_meas", ""), "allow_stale_meas": res.get("allow_stale_meas", "")})
            if res.get("cond") == "PGR":
                row["traffic"] = "yes" if res.get("reg_req_meas", 0) >= 1 else "no traffic"
                row["relay_early"] = res.get("relay_early", "")
            rho = spearman_lag1([x for x in seq if x != INF])
            hd = half_p50_diff([x for x in seq if x != INF])
            row["rho1"] = "" if rho is None else "%.4f" % rho
            row["half_p50_diff_us"] = us(hd) if hd is not None else ""
            dep_rows.append([bid, mode, res.get("cond"), res.get("conc", ""), res.get("lam", ""), a, row["rho1"],
                             row["half_p50_diff_us"]])
            for comp, vals in res["_comps"].items():
                dd = dist(vals)
                lat_rows.append([bid, mode, res.get("cond"), res.get("conc", ""), res.get("lam", ""), a, comp, dd["n"],
                                 ms(dd["p50"]), ms(dd["p90"]), ms(dd["p99"]), ms(dd["p99_9"]), ms(dd["max"]),
                                 res["_invalid"]])
        brow.append(row)
    bcols = ["block_id", "mode", "cond", "conc", "lam", "attempt", "primary", "ok", "invalid_timer", "invalid_reasons",
             "n_meas", "err", "p50_us", "p95_us", "p99_us", "u_p50_us", "u_p99_us", "min_us", "max_us", "thr_per_s",
             "real_rate_per_s", "saturated", "unanswered", "max_outstanding", "reg_req_meas", "query_rows_meas",
             "verdict_allow_meas", "verdict_other_meas", "defer_meas", "allow_stale_meas", "traffic", "relay_early",
             "rho1", "half_p50_diff_us", "leftover", "load_mean_pct", "load_max_pct", "timer_res_start_100ns",
             "timer_res_end_100ns", "pinrun_procs", "pinrun_mask_match", "pinrun_tbp_rc0", "pinrun_pt_ok",
             "repin_procs", "repin_mask_match", "wall_seconds", "error"]
    with open(os.path.join(out_dir, "blocks.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=bcols, extrasaction="ignore")
        w.writeheader()
        for r in brow:
            w.writerow({k: r.get(k, "") for k in bcols})
    write_rows(os.path.join(out_dir, "lateness_blocks.csv"),
               ["block_id", "mode", "cond", "conc", "lam", "attempt", "component", "n", "p50_ms", "p90_ms", "p99_ms",
                "p99_9_ms", "max_ms", "invalid_timer"], lat_rows)
    write_rows(os.path.join(out_dir, "dependence.csv"),
               ["block_id", "mode", "cond", "conc", "lam", "attempt", "rho1_spearman_lag1", "half_p50_diff_us"],
               dep_rows)
    summary_rows, over_rows, hyp_rows, s11d_rows, lat_sum = [], [], [], [], []
    # ---- closed loop (S11b)
    keys = [(c, k) for c in CONDS for k in cfg["concurrency"]]
    for variant in ("valid", "all"):
        groups = {}
        info = {}
        for key in keys:
            blocks, ii = [], {"err": 0, "thr": [], "reg": 0, "defer": 0, "allow": 0, "other": 0, "no_traffic": 0,
                              "defer_wait": [], "stale": 0, "invalid": 0, "rho": []}
            for (bid, a), res in sorted(closed.items()):
                if a != 1 or not res.get("ok") or (res["cond"], res.get("conc")) != key or not res["lat_ns"]:
                    continue
                if res["cond"] == "PGR" and res.get("reg_req_meas", 0) < 1:
                    ii["no_traffic"] += 1
                    continue
                if res["_invalid"]:
                    ii["invalid"] += 1
                    if variant == "valid":
                        continue
                blocks.append(res["lat_ns"])
                ii["err"] += res["err"]
                ii["thr"].append(res["thr_per_s"])
                if res["cond"] != "D":
                    ii["reg"] += res.get("reg_req_meas", 0)
                    mix = res.get("final_mix_meas", {})
                    ii["allow"] += mix.get("ALLOW", 0)
                    ii["other"] += sum(v for k, v in mix.items() if k != "ALLOW")
                    ii["defer"] += res.get("defer_meas", 0)
                if res["cond"] == "PGR":
                    ii["defer_wait"].extend(res.get("defer_wait_ms", []))
                    ii["stale"] += res.get("allow_stale_meas", 0)
            groups[key] = Group(blocks)
            info[key] = ii
        for key in keys:
            g, ii = groups[key], info[key]
            v = sorted(x for b in g.blocks for x in b)
            base = info[(key[0], 1)]["thr"]
            thr = sum(ii["thr"]) / len(ii["thr"]) if ii["thr"] else None
            dw = sorted(ii["defer_wait"])
            summary_rows.append(["closed", variant, key[0], key[1], "", len(g.blocks), len(v),
                                 us(rank_value(v, 50)) if v else "", us(rank_value(v, 95)) if v else "",
                                 us(rank_value(v, 99)) if v else "", us(v[0]) if v else "", us(v[-1]) if v else "",
                                 "%.1f" % thr if thr else "",
                                 "%.3f" % (thr / (sum(base) / len(base))) if (thr and base) else "", ii["err"],
                                 ii["reg"] if key[0] != "D" else "", ii["allow"] if key[0] != "D" else "",
                                 ii["other"] if key[0] != "D" else "", ii["defer"] if key[0] != "D" else "",
                                 "%.3f" % rank_value(dw, 50) if dw else "", "%.3f" % dw[-1] if dw else "",
                                 ii["stale"] if key[0] == "PGR" else "", ii["no_traffic"] if key[0] == "PGR" else "",
                                 ii["invalid"]])
        hyp_parts = []
        for a_, b_ in (("PT", "D"), ("PG", "D"), ("PG", "PT"), ("PGR", "PT"), ("PGR", "D")):
            for k in cfg["concurrency"]:
                ga, gb = groups[(a_, k)], groups[(b_, k)]
                if not ga.blocks or not gb.blocks:
                    for p in (50, 95, 99):
                        over_rows.append(["closed", variant, "%s-%s" % (a_, b_), k, "", "p%d" % p] + [""] * 7)
                    continue
                bt = boot_pair(ga, gb, (50, 95, 99), bs["replicates"], bs["seed"])
                for p in (50, 95, 99):
                    pa = ga.pooled([1] * len(ga.blocks), p)
                    pb = gb.pooled([1] * len(gb.blocks), p)
                    lo, hi, _nn = bt[p]
                    thr_v = cfg["eps3"] * pb
                    above = "" if lo is None else int(lo > thr_v)
                    over_rows.append(["closed", variant, "%s-%s" % (a_, b_), k, "", "p%d" % p, us(pa - pb),
                                      "%.2f" % (100.0 * (pa - pb) / pb) if pb else "", us(lo), us(hi), us(pb),
                                      us(thr_v), above])
                    if (a_, b_) == ("PG", "PT") and p in (50, 99):
                        hyp_parts.append((k, p, above))
        if len(set(k for k, _p, _x in hyp_parts)) == len(cfg["concurrency"]) and all(x != "" for _k, _p, x in hyp_parts):
            verdict = "rejected" if any(x == 1 for _k, _p, x in hyp_parts) else "not rejected"
        else:
            verdict = "no data"
        hyp_rows.append(["H21", variant, "any C: lower 95% bound of PG-PT (p50 or p99) > 0.10 x PT (same C, pooled)",
                         " ".join("C%d/p%d:%s" % (k, p, {1: "above", 0: "not_above"}.get(x, "na")) for k, p, x in hyp_parts),
                         verdict])
    # ---- open loop (S11d)
    x1p = os.path.join(HERE, "calibration", "x1.json")
    x1 = None
    if os.path.exists(x1p):
        with open(x1p, encoding="utf-8") as fh:
            x1 = json.load(fh)
    lam_vals = sorted(set(res["lam"] for res in opened.values() if res.get("lam") is not None))
    for variant in ("valid", "all"):
        groups = {}
        info = {}
        for cond in CONDS:
            for lam in lam_vals:
                blocks, blocks_u, ii = [], [], {"rounds_ok": 0, "sat": 0, "unans": 0, "rate": [], "invalid": 0,
                                                 "err": 0, "defer": 0, "reg": 0}
                for (bid, a), res in sorted(opened.items()):
                    if a != 1 or not res.get("ok") or res["cond"] != cond or res["lam"] != lam:
                        continue
                    ii["rounds_ok"] += 1
                    o = res["open"]
                    ii["sat"] += o["saturated"]
                    ii["unans"] += o["unanswered"]
                    if res["_invalid"]:
                        ii["invalid"] += 1
                        if variant == "valid":
                            continue
                    blocks.append([INF if x is None else x for x in o["lat_open_ns"]])
                    blocks_u.append([INF if x is None else x for x in o["lat_open_u_ns"]])
                    ii["rate"].append(o["real_rate_per_s"])
                    ii["err"] += res["err"]
                    ii["defer"] += res.get("defer_meas", 0) or 0
                    ii["reg"] += res.get("reg_req_meas", 0) or 0
                groups[(cond, lam)] = (Group(blocks), Group(blocks_u))
                info[(cond, lam)] = ii
        for cond in CONDS:
            for lam in lam_vals:
                g, gu = groups[(cond, lam)]
                ii = info[(cond, lam)]
                v = sorted(x for b in g.blocks for x in b)
                u = sorted(x for b in gu.blocks for x in b)
                s11d_rows.append([variant, cond, lam, x1["X1"] if x1 else "", len(g.blocks), ii["rounds_ok"],
                                  "%.2f" % (sum(ii["rate"]) / len(ii["rate"])) if ii["rate"] else "",
                                  "%.4f" % (sum(ii["rate"]) / len(ii["rate"]) / lam) if ii["rate"] else "",
                                  us(rank_value(v, 50)) if v else "", us(rank_value(v, 95)) if v else "",
                                  us(rank_value(v, 99)) if v else "", us(rank_value(u, 50)) if u else "",
                                  us(rank_value(u, 99)) if u else "", ii["sat"], ii["sat"] + ii["unans"], ii["unans"],
                                  ii["err"], ii["invalid"], ii["defer"] if cond != "D" else "",
                                  ii["reg"] if cond == "PGR" else ""])
        hyp_parts = []
        notes = []
        for a_, b_ in (("PT", "D"), ("PG", "D"), ("PG", "PT"), ("PGR", "PT"), ("PGR", "D")):
            for lam in lam_vals:
                ga, gb = groups[(a_, lam)][0], groups[(b_, lam)][0]
                if not ga.blocks or not gb.blocks:
                    for p in (50, 95, 99):
                        over_rows.append(["open", variant, "%s-%s" % (a_, b_), "", lam, "p%d" % p] + [""] * 7)
                    continue
                bt = boot_pair(ga, gb, (50, 95, 99), bs["replicates"], bs["seed"])
                for p in (50, 95, 99):
                    pa = ga.pooled([1] * len(ga.blocks), p)
                    pb = gb.pooled([1] * len(gb.blocks), p)
                    lo, hi, nn = bt[p]
                    if pa == INF or pb == INF:
                        over_rows.append(["open", variant, "%s-%s" % (a_, b_), "", lam, "p%d" % p,
                                          "inf" if pa == INF else us(pa - pb), "", "", "", us(pb),
                                          us(cfg["eps3"] * pb) if pb != INF else "", "saturated"])
                        above = ""
                    else:
                        thr_v = cfg["eps3"] * pb
                        above = "" if lo is None else int(lo > thr_v)
                        over_rows.append(["open", variant, "%s-%s" % (a_, b_), "", lam, "p%d" % p, us(pa - pb),
                                          "%.2f" % (100.0 * (pa - pb) / pb) if pb else "", us(lo), us(hi), us(pb),
                                          us(thr_v), above if nn == 0 else "replicates_inf=%d" % nn])
                    if (a_, b_) == ("PG", "PT") and p in (50, 99):
                        hyp_parts.append((lam, p, above))
        parts_v = []
        for lam in lam_vals:
            ipt, ipg = info[("PT", lam)], info[("PG", lam)]
            if ipt["sat"] or ipg["sat"]:
                parts_v.append("lam%s:saturated-not-decidable" % lam)
            elif min(ipt["rounds_ok"], ipg["rounds_ok"]) < cfg["open_loop"]["min_rounds"]:
                parts_v.append("lam%s:not-decidable-time-window" % lam)
            else:
                xs = [x for l2, _p, x in hyp_parts if l2 == lam]
                if not xs or any(x == "" for x in xs):
                    parts_v.append("lam%s:no-data" % lam)
                else:
                    parts_v.append("lam%s:%s" % (lam, "above" if any(x == 1 for x in xs) else "not-above"))
        if not lam_vals:
            verdict = "no data"
        elif any(p.endswith(":above") for p in parts_v):
            verdict = "rejected"
        elif all(p.endswith(":not-above") for p in parts_v):
            verdict = "not rejected"
        else:
            verdict = "partly not decidable"
        notes.append(" ".join(parts_v))
        hyp_rows.append(["H21-open", variant, "any lam: lower 95% bound of PG-PT (p50 or p99) > 0.10 x PT (same lam, "
                         "pooled); saturated PT/PG block -> not decidable; < 3 rounds -> not decidable",
                         " ".join("lam%s/p%d:%s" % (l2, p, {1: "above", 0: "not_above"}.get(x, "na"))
                                  for l2, p, x in hyp_parts) + " | " + notes[-1], verdict])
    # ---- lateness summary (S11c part) and dependence summary
    agg = {}
    for (bid, a), res in att.items():
        if a != 1 or not res.get("ok"):
            continue
        gk = (res.get("mode", "closed"), res.get("cond"), res.get("conc", ""), res.get("lam", ""))
        for comp, vals in res["_comps"].items():
            agg.setdefault(gk + (comp,), []).extend(vals)
    for gk in sorted(agg, key=lambda x: tuple(str(y) for y in x)):
        dd = dist(agg[gk])
        lat_sum.append(list(gk) + [dd["n"], ms(dd["p50"]), ms(dd["p90"]), ms(dd["p99"]), ms(dd["p99_9"]), ms(dd["max"])])
    dep = {}
    for r in dep_rows:
        if r[5] != 1 or r[6] == "":
            continue
        dep.setdefault((r[1], r[2], r[3], r[4]), []).append(float(r[6]))
    dep_sum = []
    for k in sorted(dep, key=lambda x: tuple(str(y) for y in x)):
        v = sorted(dep[k])
        dep_sum.append(list(k) + [len(v), "%.4f" % rank_value(v, 50), "%.4f" % v[0], "%.4f" % v[-1]])
    write_rows(os.path.join(out_dir, "summary.csv"),
               ["mode", "variant", "cond", "conc", "lam", "blocks", "n_calls", "p50_us", "p95_us", "p99_us", "min_us",
                "max_us", "thr_mean_per_s", "thr_ratio_vs_C1", "err", "reg_req_meas", "verdict_allow",
                "verdict_non_allow", "defer_n", "defer_wait_ms_p50", "defer_wait_ms_max", "allow_stale",
                "pgr_blocks_no_traffic", "invalid_timer_blocks"], summary_rows)
    write_rows(os.path.join(out_dir, "overhead.csv"),
               ["mode", "variant", "pair", "conc", "lam", "stat", "diff_us", "diff_pct_of_base", "ci_lo_us", "ci_hi_us",
                "base_us", "threshold_us", "lo_above_threshold"], over_rows)
    write_rows(os.path.join(out_dir, "hypotheses.csv"), ["hyp", "variant", "rule", "parts", "verdict"], hyp_rows)
    write_rows(os.path.join(out_dir, "table_S11d_open_loop.csv"),
               ["variant", "cond", "lam_target_per_s", "X1_per_s", "blocks_used", "blocks_first_attempt_ok",
                "real_rate_per_s", "real_rate_ratio", "lat_open_p50_us", "lat_open_p95_us", "lat_open_p99_us",
                "lat_open_u_p50_us", "lat_open_u_p99_us", "saturated_blocks", "err_open", "unanswered", "err",
                "invalid_timer_blocks", "defer_n", "reg_req_meas"], s11d_rows)
    write_rows(os.path.join(out_dir, "lateness_summary.csv"),
               ["mode", "cond", "conc", "lam", "component", "n", "p50_ms", "p90_ms", "p99_ms", "p99_9_ms", "max_ms"],
               lat_sum)
    write_rows(os.path.join(out_dir, "dependence_summary.csv"),
               ["mode", "cond", "conc", "lam", "blocks", "rho1_median", "rho1_min", "rho1_max"], dep_sum)
    tbp = {}
    for res in att.values():
        for x in res.get("_pinrun", []):
            tbp[str(x.get("tbp_rc"))] = tbp.get(str(x.get("tbp_rc")), 0) + 1
    log("aggregation written: results.csv blocks.csv summary.csv overhead.csv hypotheses.csv table_S11d_open_loop.csv "
        "lateness_blocks.csv lateness_summary.csv dependence.csv dependence_summary.csv; timeBeginPeriod rc counts %s; "
        "%s" % (tbp, " | ".join("%s %s %s" % (h[0], h[1], h[4]) for h in hyp_rows)))


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--smoke", action="store_true")
    g.add_argument("--repro", action="store_true")
    g.add_argument("--calibrate", action="store_true")
    g.add_argument("--aggregate-only", action="store_true")
    ap.add_argument("--stop-at", default=None, help="HH:MM, default config stop_at")
    a = ap.parse_args()
    cfg = load_cfg(a.config)
    mode = "smoke" if a.smoke else ("repro" if a.repro else ("calibrate" if a.calibrate else "main"))
    out_dir = {"main": HERE, "smoke": os.path.join(HERE, cfg["smoke"]["out_dir"]), "repro": os.path.join(HERE, "repro"),
               "calibrate": os.path.join(HERE, "calibration")}[mode]
    os.makedirs(out_dir, exist_ok=True)
    log = Log(os.path.join(out_dir, "log.txt"))
    topo = pinrun.topology()
    plan = pinrun.plan(topo)
    masks = plan["E038"]
    me = pinrun.setup(int(masks["runpy"], 16), 1, "run.py")
    if a.aggregate_only:
        log("aggregate-only")
        kappa_ns, _ = read_kappa(cfg, log, False)
        aggregate(cfg, out_dir, log, kappa_ns)
        return
    hh, mm = (a.stop_at or cfg["stop_at"]).split(":")
    stop_at = dt.datetime.combine(dt.date.today(), dt.time(int(hh), int(mm)))
    lh, lm = cfg["open_loop"]["late_round_start_by"].split(":")
    late_by = dt.datetime.combine(dt.date.today(), dt.time(int(lh), int(lm)))
    log("START %s %s python=%s stop_at=%s" % (cfg["run_id"], mode.upper(), sys.version.split()[0],
                                              stop_at.strftime("%Y-%m-%d %H:%M")))
    log("P0-10 topology: %s" % json.dumps({"p_first": plan["p_first"], "p_full": plan["p_full"], "e_mask": plan["e_mask"]}))
    log("core masks (V4): %s; run.py self: %s" % (json.dumps(masks), json.dumps(me)))
    with open(os.path.join(out_dir, "topology.json"), "w", encoding="utf-8") as fh:
        json.dump({"topology": topo, "plan": plan, "run_py": me}, fh, indent=1)
    log("sha256 %s run.py" % sha256(os.path.join(HERE, "run.py")))
    log("sha256 %s config.yaml" % sha256(os.path.abspath(a.config)))
    bad = check_files(cfg, log, "PRE")
    if bad:
        log("fixed file sha256 differs -- invalid, stop")
        return
    kappa_ns, kdec = read_kappa(cfg, log, mode in ("main", "repro"))
    ctx = {"masks": masks, "kappa_ns": kappa_ns}
    env_capture(cfg, out_dir, "BEFORE", log)
    warm, meas = cfg["warmup_calls"], cfg["measured_calls"]
    statuses = []
    if mode == "calibrate":
        order = [(i, 0, i + 1, c, 1) for i, c in enumerate(cfg["calibration"]["conds"])]
        write_rows(os.path.join(out_dir, "block_order.csv"), ["block_id", "round", "pos", "cond", "conc"], order)
        st, nr = run_closed(cfg, a.config, out_dir, ctx, order, warm, meas, log, stop_at, 10 ** 9)
        thr = {}
        att = load_attempts(out_dir)
        for (bid, at), res in att.items():
            if at == 1 and res.get("ok") and res.get("thr_per_s"):
                thr[res["cond"]] = res["thr_per_s"]
        if len(thr) == len(cfg["calibration"]["conds"]):
            x1v = int(min(thr.values()) // 10 * 10)
            lams = {1: int((0.5 * x1v) // 10 * 10), 2: int((0.8 * x1v) // 10 * 10)}
            d = {"X1": x1v, "thr_per_s": thr, "lam1": lams[1], "lam2": lams[2],
                 "rule": "X1 = min(thr of D, PT, PG at C = 1) rounded down to 10 calls/s; lam = floor(f * X1) to 10 "
                         "calls/s, f = 0.5, 0.8 (v1.1 V2-2)", "time": time.strftime("%Y-%m-%d %H:%M:%S")}
            with open(os.path.join(out_dir, "x1.json"), "w", encoding="utf-8") as fh:
                json.dump(d, fh, indent=1)
            log("X1 calibration: thr %s -> X1 %d, lam1 %d, lam2 %d (not a result; values reported)" % (
                json.dumps(thr), x1v, lams[1], lams[2]))
        else:
            log("X1 calibration incomplete (%s) -- open loop cannot start; report" % json.dumps(thr))
        statuses.append(st)
    elif mode == "smoke":
        sm = cfg["smoke"]
        order = [(i, 1, i + 1, c, sm["concurrency"]) for i, c in enumerate(CONDS)]
        write_rows(os.path.join(out_dir, "block_order.csv"), ["block_id", "round", "pos", "cond", "conc"], order)
        st, nr = run_closed(cfg, a.config, out_dir, ctx, order, sm["warmup_calls"], sm["measured_calls"], log, stop_at,
                            10 ** 9)
        statuses.append(st)
        oo = [(100 + i, 1, i + 1, c, 1, sm["open_lam"], cfg["open_loop"]["sched_seed_base"] + 1000 + 1)
              for i, c in enumerate(CONDS)]
        st2, nr2 = run_open(cfg, a.config, out_dir, ctx, oo, tuple(sm["open_times_s"]), log, stop_at, 10 ** 9, None)
        statuses.append(st2)
    else:
        x1p = os.path.join(HERE, "calibration", "x1.json")
        if not os.path.exists(x1p):
            log("calibration/x1.json missing -- run --calibrate in P0 first; stop")
            return
        with open(x1p, encoding="utf-8") as fh:
            x1 = json.load(fh)
        log("X1 %s lam1 %s lam2 %s (calibration/x1.json sha256 %s)" % (x1["X1"], x1["lam1"], x1["lam2"], sha256(x1p)))
        lams = {1: x1["lam1"], 2: x1["lam2"]}
        corder = block_order(cfg)
        oorder = open_order(cfg, lams)
        write_rows(os.path.join(out_dir, "block_order.csv"), ["block_id", "round", "pos", "cond", "conc"], corder)
        write_rows(os.path.join(out_dir, "open_order.csv"),
                   ["block_id", "round", "pos", "cond", "lam_index", "lam", "sched_seed"], oorder)
        log("closed order (Random(%d)): %s" % (cfg["order_seed"], " ".join("%d:%s/%d" % (b[1], b[3], b[4]) for b in corder)))
        log("open order (Random(%d)): %s" % (cfg["open_loop"]["order_seed"],
                                             " ".join("%d:%s/L%d" % (b[1], b[3], b[4]) for b in oorder)))
        times = (cfg["open_loop"]["warm_s"], cfg["open_loop"]["meas_s"], cfg["open_loop"]["drain_s"])
        not_run = []
        if mode == "main":
            st, nr = run_closed(cfg, a.config, out_dir, ctx, corder, warm, meas, log, stop_at,
                                cfg["resource"]["stop_after_minutes"] * 60)
            statuses.append(st)
            not_run += [("closed",) + x for x in nr]
            if st != "harness_defect":
                st2, nr2 = run_open(cfg, a.config, out_dir, ctx, oorder, times, log, stop_at,
                                    cfg["resource"]["open_stop_after_minutes"] * 60, late_by)
                statuses.append(st2)
                not_run += [("open",) + x for x in nr2]
        else:
            mains = load_attempts(HERE)
            cl = [r for r in mains.values() if r.get("mode", "closed") == "closed" and "t_epoch_start" in r]
            op = [r for r in mains.values() if r.get("mode") == "open" and "t_epoch_start" in r]

            def unit_mean(rs, n_rounds):
                if not rs or not n_rounds:
                    return None
                return sum(r["t_epoch_end"] - r["t_epoch_start"] for r in rs) / n_rounds
            m_closed = unit_mean(cl, len(set((r["block_id"] - 0) // 12 for r in cl if r["attempt"] == 1)))
            m_open = unit_mean(op, len(set(b[1] for b in oorder if any(r["block_id"] == b[0] for r in op))))
            log("repro unit means from the main run: closed round %s s, open round %s s" % (m_closed, m_open))
            for unit, orderx, mean in (("closed", [b for b in corder if b[1] == 1], m_closed),
                                       ("open", [b for b in oorder if b[1] == 1], m_open)):
                if mean is None or dt.datetime.now() + dt.timedelta(seconds=mean) > stop_at:
                    log("repro unit %s round 1 not started (expected end after %s or no main timing)" % (
                        unit, stop_at.strftime("%H:%M")))
                    not_run.append((unit, "round 1", "not started (time window)"))
                    continue
                if unit == "closed":
                    st, nr = run_closed(cfg, a.config, out_dir, ctx, orderx, warm, meas, log, stop_at, 10 ** 9)
                else:
                    st, nr = run_open(cfg, a.config, out_dir, ctx, orderx, times, log, stop_at, 10 ** 9, None)
                statuses.append(st)
                not_run += [(unit,) + x for x in nr]
        with open(os.path.join(out_dir, "not_run.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["loop", "block_id", "cond", "conc_or_lam_index", "what", "status"])
            w.writerows(not_run)
    bad = check_files(cfg, log, "POST")
    log("fixed files after the run: %s" % ("same" if not bad else "DIFF %s" % bad))
    env_capture(cfg, out_dir, "AFTER", log)
    log("measurement status: %s" % statuses)
    if mode in ("main", "repro", "smoke"):
        aggregate(cfg, out_dir, log, kappa_ns)
    pinrun.teardown(me)
    log("END %s" % statuses)


if __name__ == "__main__":
    main()
