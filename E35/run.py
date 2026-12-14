"""E35 -- per-call wall-clock round trip of tools/call: D (no proxy) / PT (relay-only proxy) / PG (proxy + P_fix gate).

Registration: 01_B09_사전등록.md v1 0절 · 4절 · 7절 (design 02_설계.md v1.5), .
Descriptive statistics only (4-4): no test, no p-value, no threshold, no ranking.

python -B run.py --config config.yaml            full run (10 rounds x D, PT, PG; warm-up 200 + measured 2,000)
python -B run.py --config config.yaml --smoke    harness check (1 round, warm-up 20 + measured 200) into smoke/
python -B run.py --config config.yaml --aggregate-only   recompute the csv files from blocks/*.json

Order: random.Random(20261209), per round shuffle of [D, PT, PG]. Before each block: 5 s CPU load sample (Get-Counter).
Validity (4-5): a block with err > 0 is run once more after all blocks (the re-run is the main value, the first
kept as auxiliary). PG with reg_req_meas > 0 or a non-ALLOW verdict = harness defect -> the run stops (invalid).
"""
import argparse
import csv
import hashlib
import json
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CONDS = ["D", "PT", "PG"]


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


def rank_value(sorted_vals, p):
    """Nearest rank: 1-based rank = ceil(p * n / 100)."""
    n = len(sorted_vals)
    r = (p * n + 99) // 100
    return sorted_vals[max(r, 1) - 1]


def us(ns):
    return "%.3f" % (ns / 1000.0)


def block_order(cfg):
    rng = random.Random(cfg["order_seed"])
    out = []
    for r in range(cfg["rounds"]):
        o = list(CONDS)
        rng.shuffle(o)
        for pos, c in enumerate(o):
            out.append((len(out), r + 1, pos + 1, c))
    return out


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


def run_one(cfg, cfg_path, out_dir, bid, cond, attempt, warm, meas, log):
    bdir = os.path.join(out_dir, "blocks")
    os.makedirs(bdir, exist_ok=True)
    tag = "b%02d_%s_a%d" % (bid, cond, attempt)
    out_json = os.path.join(bdir, tag + ".json")
    errlog = os.path.join(bdir, tag + "_stderr.txt")
    load = load_sample(log)
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    cmd = [cfg["python"], "-B", os.path.join(HERE, cfg["code_dir"], "block.py"), "--cond", cond,
           "--config", os.path.abspath(cfg_path), "--warm", str(warm), "--meas", str(meas),
           "--out", out_json, "--errlog", errlog]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=cfg["resource"]["block_timeout_s"], env=env)
        rc, so, se = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as exc:
        rc, so, se = "timeout", str(exc.stdout or ""), str(exc.stderr or "")
    dt = time.time() - t0
    if os.path.exists(out_json):
        with open(out_json, encoding="utf-8") as fh:
            res = json.load(fh)
    else:
        res = {"ok": False, "error": "no output (rc=%s)" % rc}
    if so.strip() or se.strip():
        log("block %s client stdout=%r stderr=%r" % (tag, so.strip()[:500], se.strip()[:2000]))
    res["load"] = load
    res["block_id"] = bid
    res["attempt"] = attempt
    res["rc"] = rc
    res["wall_seconds"] = round(dt, 3)
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)
    if not res.get("ok"):
        log("block %s FAILED rc=%s error=%s" % (tag, rc, res.get("error")))
        if res.get("traceback"):
            log("traceback:\n" + res["traceback"])
    else:
        lat = sorted(res["lat_ns"])
        extra = ""
        if cond != "D":
            extra = " reg_req_meas=%s query_rows_meas=%s verdict_mix_meas=%s calls=%s" % (
                res.get("reg_req_meas"), res.get("query_rows_meas"), res.get("verdict_mix_meas"),
                res.get("call_rows_meas"))
        log("block %s n=%d err=%d p50=%sus p99=%sus load_mean=%s (%.1fs)%s" % (
            tag, len(lat), res["err"], us(rank_value(lat, 50)) if lat else "-", us(rank_value(lat, 99)) if lat else "-",
            "%.1f" % (sum(load) / len(load)) if load else "-", dt, extra))
    return res


def harness_defect(res, meas):
    if res.get("cond") != "PG" or not res.get("ok"):
        return None
    mix = res.get("verdict_mix_meas", {})
    if res.get("reg_req_meas", 0) != 0 or res.get("query_rows_meas", 0) != 0:
        return "reg_req_meas=%s query_rows_meas=%s" % (res.get("reg_req_meas"), res.get("query_rows_meas"))
    if set(mix) - {"ALLOW"} or mix.get("ALLOW", 0) != meas:
        return "verdict_mix_meas=%s" % mix
    return None


def measure(cfg, cfg_path, out_dir, smoke, log):
    rounds = cfg["smoke"]["rounds"] if smoke else cfg["rounds"]
    warm = cfg["smoke"]["warmup_calls"] if smoke else cfg["warmup_calls"]
    meas = cfg["smoke"]["measured_calls"] if smoke else cfg["measured_calls"]
    order = [b for b in block_order(cfg) if b[1] <= rounds]
    with open(os.path.join(out_dir, "block_order.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["block_id", "round", "pos", "cond"])
        w.writerows(order)
    log("order (Random(%d)): %s" % (cfg["order_seed"], " ".join("%d:%s" % (b[1], b[3]) for b in order)))
    stop_s = cfg["resource"]["stop_after_minutes"] * 60
    t_start = time.time()
    first = {}
    for bid, rnd, pos, cond in order:
        if time.time() - t_start > stop_s:
            log("RESOURCE STOP after %.1f min before block %d" % ((time.time() - t_start) / 60, bid))
            return "resource_stop"
        res = run_one(cfg, cfg_path, out_dir, bid, cond, 1, warm, meas, log)
        first[bid] = res
        d = harness_defect(res, meas)
        if d:
            log("HARNESS DEFECT (4-5) block %d: %s -- run stops, invalid" % (bid, d))
            return "harness_defect"
    reruns = [b for b in order if (not first[b[0]].get("ok")) or first[b[0]].get("err", 0) > 0]
    log("blocks with err > 0 or failure: %s" % ([b[0] for b in reruns]))
    for bid, rnd, pos, cond in reruns:
        res = run_one(cfg, cfg_path, out_dir, bid, cond, 2, warm, meas, log)
        d = harness_defect(res, meas)
        if d:
            log("HARNESS DEFECT (4-5) block %d attempt 2: %s -- run stops, invalid" % (bid, d))
            return "harness_defect"
    log("measurement loop done in %.1f min" % ((time.time() - t_start) / 60))
    return "done"


def _dec(b):
    """PowerShell console output: UTF-8 if it decodes, else the Korean OEM code page (cp949)."""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp949", errors="replace")


def env_capture(cfg, out_dir, label, log):
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                        os.path.join(HERE, "env_capture.ps1"), "-Py", cfg["python"], "-Label", label],
                       capture_output=True, timeout=300)
    so, se = _dec(p.stdout), _dec(p.stderr)
    with open(os.path.join(out_dir, "env.txt"), "a", encoding="utf-8") as fh:
        fh.write(so)
        if se.strip():
            fh.write("\n[stderr]\n" + se)
    log("env %s captured (rc=%s)" % (label, p.returncode))


# ---------------------------------------------------------------- aggregation
def aggregate(cfg, out_dir, log):
    order = []
    with open(os.path.join(out_dir, "block_order.csv"), encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            order.append((int(r["block_id"]), int(r["round"]), int(r["pos"]), r["cond"]))
    bdir = os.path.join(out_dir, "blocks")
    att = {}
    for bid, rnd, pos, cond in order:
        for a in (1, 2):
            p = os.path.join(bdir, "b%02d_%s_a%d.json" % (bid, cond, a))
            if os.path.exists(p):
                with open(p, encoding="utf-8") as fh:
                    att[(bid, a)] = json.load(fh)
    primary = {}
    for bid, rnd, pos, cond in order:
        if (bid, 2) in att:
            primary[bid] = 2
        elif (bid, 1) in att:
            primary[bid] = 1
    # results.csv: one row per measured call
    with open(os.path.join(out_dir, "results.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["block_id", "round", "pos", "cond", "attempt", "primary", "call_i", "lat_ns", "err"])
        for bid, rnd, pos, cond in order:
            for a in (1, 2):
                res = att.get((bid, a))
                if not res or not res.get("ok"):
                    continue
                errset = set(e[0] for e in res["errors"])
                for i, v in enumerate(res["lat_ns"]):
                    w.writerow([bid, rnd, pos, cond, a, int(primary.get(bid) == a), i, v, int(i in errset)])
    # blocks.csv
    with open(os.path.join(out_dir, "blocks.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["block_id", "round", "pos", "cond", "attempt", "primary", "ok", "n_meas", "err",
                    "p50_us", "p95_us", "p99_us", "min_us", "max_us", "load_mean_pct", "load_max_pct", "load_samples",
                    "reg_req_meas", "query_rows_meas", "verdict_allow_meas", "verdict_other_meas", "tool_name",
                    "argument_bytes", "result_bytes", "wall_start", "wall_end", "wall_seconds"])
        for bid, rnd, pos, cond in order:
            for a in (1, 2):
                res = att.get((bid, a))
                if not res:
                    continue
                load = res.get("load", [])
                row = [bid, rnd, pos, cond, a, int(primary.get(bid) == a), int(bool(res.get("ok")))]
                if res.get("ok"):
                    lat = sorted(res["lat_ns"])
                    mix = res.get("verdict_mix_meas", {})
                    row += [len(lat), res["err"], us(rank_value(lat, 50)), us(rank_value(lat, 95)),
                            us(rank_value(lat, 99)), us(lat[0]), us(lat[-1])]
                else:
                    mix = {}
                    row += ["", "", "", "", "", "", ""]
                row += ["%.2f" % (sum(load) / len(load)) if load else "", "%.2f" % max(load) if load else "",
                        " ".join("%.2f" % x for x in load),
                        res.get("reg_req_meas", "") if cond != "D" else "",
                        res.get("query_rows_meas", "") if cond != "D" else "",
                        mix.get("ALLOW", "") if cond == "PG" else "",
                        sum(v for k, v in mix.items() if k != "ALLOW") if cond == "PG" else "",
                        res.get("tool_name", ""), res.get("argument_bytes", ""), res.get("result_bytes", ""),
                        res.get("wall_start", ""), res.get("wall_end", ""), res.get("wall_seconds", "")]
                w.writerow(row)
    # pooled per condition (primary attempts only)
    pooled = {c: [] for c in CONDS}
    per_block = {c: [] for c in CONDS}
    info = {c: {"err": 0, "reg": 0, "allow": 0, "other": 0, "blocks": 0, "load": []} for c in CONDS}
    for bid, rnd, pos, cond in order:
        a = primary.get(bid)
        res = att.get((bid, a)) if a else None
        if not res or not res.get("ok"):
            continue
        pooled[cond].extend(res["lat_ns"])
        per_block[cond].append(sorted(res["lat_ns"]))
        info[cond]["err"] += res["err"]
        info[cond]["blocks"] += 1
        info[cond]["load"].extend(res.get("load", []))
        if cond != "D":
            info[cond]["reg"] += res.get("reg_req_meas", 0)
        if cond == "PG":
            mix = res.get("verdict_mix_meas", {})
            info[cond]["allow"] += mix.get("ALLOW", 0)
            info[cond]["other"] += sum(v for k, v in mix.items() if k != "ALLOW")
    stats = {}
    with open(os.path.join(out_dir, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cond", "blocks", "n_calls", "p50_us", "p95_us", "p99_us", "min_us", "max_us",
                    "block_p50_min_us", "block_p50_max_us", "err", "reg_req_meas", "verdict_allow", "verdict_non_allow",
                    "load_mean_pct", "load_max_pct"])
        for c in CONDS:
            v = sorted(pooled[c])
            if not v:
                w.writerow([c, 0, 0] + [""] * 13)
                continue
            st = {p: rank_value(v, p) for p in (50, 95, 99)}
            stats[c] = st
            bp50 = [rank_value(b, 50) for b in per_block[c]]
            ld = info[c]["load"]
            w.writerow([c, info[c]["blocks"], len(v), us(st[50]), us(st[95]), us(st[99]), us(v[0]), us(v[-1]),
                        us(min(bp50)), us(max(bp50)), info[c]["err"],
                        info[c]["reg"] if c != "D" else "", info[c]["allow"] if c == "PG" else "",
                        info[c]["other"] if c == "PG" else "",
                        "%.2f" % (sum(ld) / len(ld)) if ld else "", "%.2f" % max(ld) if ld else ""])
    # overhead + block bootstrap CI
    pairs = [("PG", "D"), ("PT", "D"), ("PG", "PT")]
    bs = cfg["bootstrap"]
    ok = all(len(per_block[c]) > 0 for c in CONDS)
    boot = {(a, b, p): [] for a, b in pairs for p in (50, 95, 99)}
    if ok:
        rng = random.Random(bs["seed"])
        t0 = time.time()
        for _rep in range(bs["replicates"]):
            q = {}
            for c in CONDS:
                nb = len(per_block[c])
                pool = []
                for _k in range(nb):
                    pool.extend(per_block[c][rng.randrange(nb)])
                pool.sort()
                q[c] = {p: rank_value(pool, p) for p in (50, 95, 99)}
            for a, b in pairs:
                for p in (50, 95, 99):
                    boot[(a, b, p)].append(q[a][p] - q[b][p])
        log("bootstrap %d replicates in %.1fs" % (bs["replicates"], time.time() - t0))
    with open(os.path.join(out_dir, "overhead.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["pair", "stat", "diff_us", "ci_lo_us", "ci_hi_us", "replicates", "boot_seed"])
        for a, b in pairs:
            for p in (50, 95, 99):
                if not ok:
                    w.writerow(["%s-%s" % (a, b), "p%d" % p, "", "", "", 0, bs["seed"]])
                    continue
                bv = sorted(boot[(a, b, p)])
                lo = bv[max((25 * len(bv) + 999) // 1000, 1) - 1]     # nearest rank 2.5 %
                hi = bv[max((975 * len(bv) + 999) // 1000, 1) - 1]    # nearest rank 97.5 %
                w.writerow(["%s-%s" % (a, b), "p%d" % p, us(stats[a][p] - stats[b][p]), us(lo), us(hi),
                            bs["replicates"], bs["seed"]])
    log("aggregation written: results.csv blocks.csv summary.csv overhead.csv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--aggregate-only", action="store_true")
    a = ap.parse_args()
    cfg = load_cfg(a.config)
    out_dir = os.path.join(HERE, cfg["smoke"]["out_dir"]) if a.smoke else HERE
    os.makedirs(out_dir, exist_ok=True)
    log = Log(os.path.join(out_dir, "log.txt"))
    if a.aggregate_only:
        log("aggregate-only")
        aggregate(cfg, out_dir, log)
        return
    files = ["run.py", "config.yaml", "env_capture.ps1", "code/block.py", "code/e035proxy.py"] + \
        sorted("code/freshgate/" + f for f in os.listdir(os.path.join(HERE, "code", "freshgate")) if f.endswith(".py"))
    log("START %s %s python=%s" % (cfg["run_id"], "SMOKE" if a.smoke else "MAIN", sys.version.split()[0]))
    for f in files:
        log("sha256 %s %s" % (sha256(os.path.join(HERE, f)), f))
    env_capture(cfg, out_dir, "BEFORE", log)
    status = measure(cfg, a.config, out_dir, a.smoke, log)
    env_capture(cfg, out_dir, "AFTER", log)
    log("measurement status: %s" % status)
    aggregate(cfg, out_dir, log)
    log("END %s" % status)


if __name__ == "__main__":
    main()
