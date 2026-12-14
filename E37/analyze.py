"""E37 aggregation (registration 01_B11 4-1절, 5-1절, 6절, 7-1절). Reads parts/<run>/run.json.gz and
logical_ref.csv; writes results.csv (one row per run attempt x host), runs.csv is written by run.py,
summary.csv (one row per cell x N), hypotheses.csv (H18-H20), paired.csv , replay.csv (I-37-2a).

python -B analyze.py --config config.yaml [--dir <folder with parts/ and runs.csv>]

Registration v1.1 additions: lateness components L_ev (gate scheduler waits), L_net (relay holds), L_drv (driver call
times) inside the judgment window (scheduled tick in [warm, T]) per run (lateness_runs.csv); invalid-timer = any
component p99 > kappa/2 or a timeBeginPeriod rc != 0 in the run's pinrun lines (V1-3); H18 on all first attempts,
H19 / H20 as "valid" (primary: valid-timer runs only, both sides of a pair) and "all"; Spearman lag-1 of lat_dec_ms
in decision order per host-run (V3-4); table_S11c_timer.csv (V5); pinrun_runs.csv (V4 masks, P0-11).
kappa = kappa_decision.json (V1-4) when present, else the config value.

Definitions used here (fixed before the run, README "Implementation choices"):
  call label     v = catalogue version of the definition hash the proxy saw (by_hash[h]); legitimate / update /
                 sibling = freshgate.harness.labels_from_script(script, x, v, call_t) with call_t = the proxy's
                 wall-clock tick of the call; the gate never sees the labels
  N1_tick, N2    freshgate.evlog.metrics on the registry judge rows + the host's gate rows (unchanged code)
  N1_ms          per allowed call of a revoked version with tau <= decision tick: (decision snapshot ns -
                 (t0 + tau * kappa)) / 1e6; run value = maximum
  allow_stale    final ALLOW with k_H < k*(decision tick) recorded at the decision (P_fix freshness rule)
  held / timeout / range_req   all ticks (as E19 K-4, K-10); N2 after warm-up (evlog)
  replay (I-37-2a) the host's trace (calls, responses, fired events, each with its tick) is fed in recorded
                 order to an unchanged P_fix gate on a logical freshgate.sched.Scheduler; the verdict sequence
                 (idx, verdict, reason, tick) is compared with the proxy's verdict rows
"""
import argparse
import base64
import csv
import gzip
import hashlib
import heapq
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
from freshgate import evlog  # noqa: E402
from freshgate import sched as S  # noqa: E402
from freshgate.catalog import Catalog, synthetic_profile  # noqa: E402
from freshgate.core import CallCtx  # noqa: E402
from freshgate.e015 import make_gate_e015  # noqa: E402
from freshgate.evlog import EventLog  # noqa: E402
from freshgate.harness import labels_from_script  # noqa: E402
from freshgate.script import Script  # noqa: E402

CLS_CALL, CLS_ARRIVE = S.CALL, S.ARRIVE


def load_cfg(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith("#")))


def rank_value(sorted_vals, p):
    n = len(sorted_vals)
    r = (p * n + 99) // 100
    return sorted_vals[max(r, 1) - 1]


def dist(vals):
    s = sorted(vals)
    if not s:
        return {"n": 0, "p50": "", "p95": "", "p99": "", "max": "", "min": ""}
    return {"n": len(s), "p50": rank_value(s, 50), "p95": rank_value(s, 95), "p99": rank_value(s, 99),
            "max": s[-1], "min": s[0]}


def f3(x):
    return "" if x in ("", None) else ("%.6f" % x)


def load_json_gz(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if path.endswith(".gz"):
        data = gzip.decompress(data)
    return json.loads(data.decode("utf-8"))


_SC = {}


def script_cat(seed, W, g):
    key = (seed, g)
    if key not in _SC:
        sc = Script(seed, W, g)
        _SC[key] = (sc, Catalog([synthetic_profile(i) for i in range(sc.n_servers)], sc))
    return _SC[key]


# ------------------------------------------------------------------ replay (I-37-2a)
class _ReplayLink:
    def __init__(self):
        self.cbs = []
        self.sends = []

    def send(self, path, params, cb):
        self.cbs.append(cb)
        self.sends.append([path, params])
        return 0


def replay(host, cell, consts, pk, trace):
    sched = S.Scheduler()
    log = EventLog(sched.clock)
    link = _ReplayLink()
    gate = make_gate_e015("P_fix", host, cell, consts, sched, link, log, pk)
    gate.start()
    problem = None
    try:
        for e in trace:
            kind = e[0]
            if kind == "send":
                continue
            if kind == "ev":
                _, tick, _ns, n, t, c = e[:6]
                q = sched._q
                pos = next((i for i, it in enumerate(q) if it[2] == n), None)
                if pos is None or q[pos][0] != t or q[pos][1] != c:
                    problem = "event n=%s t=%s cls=%s not queued in the replay" % (n, t, c)
                    break
                item = q.pop(pos)
                heapq.heapify(q)
                sched.clock.now = tick
                item[3](*item[4])
            elif kind == "call":
                _, tick, _ns, idx, ct, origin, name, h = e[:8]
                sched.clock.now = tick
                gate.submit(CallCtx(host, idx, ct, origin, name, h, None, None))
            elif kind == "arr":
                _, tick, _ns, no, body = e[:5]
                if no >= len(link.cbs):
                    problem = "response %s has no request in the replay" % no
                    break
                sched.clock.now = tick
                link.cbs[no](base64.b64decode(body))
    except Exception as exc:  # noqa: BLE001 -- a replay that raises is a disagreement, recorded
        problem = "replay raised %s: %s" % (type(exc).__name__, str(exc)[:200])
    verdicts = [[r["idx"], r["verdict"], r["reason"], r["t"]] for r in log.rows if r["ev"] == "verdict"]
    return verdicts, link.sends, problem


def sha_obj(o):
    return hashlib.sha256(json.dumps(o, separators=(",", ":")).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ v1.1 timer (V1-2, V1-3, V3-4, V5)
def pct(vals, p):
    """Nearest rank (1-based rank = ceil(p n / 100)), p may be fractional (99.9)."""
    s = sorted(vals)
    if not s:
        return None
    r = -(-int(round(p * 10)) * len(s) // 1000)
    return s[max(r, 1) - 1]


def run_lateness(run, warm=None, T=None):
    """Lateness components of one run inside the judgment window (scheduled tick in [warm, T], v1.1 V1-3):
    L_ev = wait_until lateness of the gate schedulers (all hosts), L_drv = of the driver's call times, L_net = of the
    relay holds (due tick = (registry answer ns + hold - t0) // kappa). Values in ns. Reads no verdict and no metric."""
    spec = run["spec"]
    k = int(spec["kappa_ns"])
    t0 = int(run["t0_ns"])
    warm = spec["consts"]["warm"] if warm is None else warm
    T = spec["consts"]["T"] if T is None else T
    out = {"L_ev": [], "L_drv": [], "L_net": [], "drv_prev_list_busy": 0}
    for hrec in run["hosts"].values():
        lg = hrec.get("log")
        if lg:
            for t, late, _c in lg["counts"]["rt"]["stats"].get("L_ev", []):
                if warm <= t <= T:
                    out["L_ev"].append(late)
        for c in hrec.get("calls", []):
            if warm <= c["t"] <= T and c.get("late_drv_ns") is not None:
                out["L_drv"].append(c["late_drv_ns"])
                out["drv_prev_list_busy"] += int(c.get("prev_list_busy") or 0)
    for r in (run.get("relay") or {}).get("rows", []):
        tick = (r[5] + r[7] - t0) // k
        if warm <= tick <= T:
            out["L_net"].append(r[11] if len(r) > 11 else r[6] - r[5] - r[7])
    return out


def pinrun_lines(*paths):
    out = []
    for p in paths:
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if line.startswith('{"pinrun"'):
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
    return out


def timer_validity(lat, kappa_ns, pins):
    """v1.1 V1-3: invalid-timer if any of L_ev, L_net, L_drv has p99 > kappa/2, or a process has
    timeBeginPeriod rc != 0. Returns (0/1, reasons, p99 by component in ns)."""
    reasons = []
    p99 = {}
    for c in ("L_ev", "L_net", "L_drv"):
        v = pct(lat[c], 99)
        p99[c] = v
        if v is not None and v > kappa_ns / 2:
            reasons.append("%s p99 %.3f ms > kappa/2 %.3f ms" % (c, v / 1e6, kappa_ns / 2e6))
    bad = sum(1 for x in pins if x.get("tbp_rc") not in (None, 0))
    if bad:
        reasons.append("timeBeginPeriod rc != 0 in %d process(es)" % bad)
    return int(bool(reasons)), reasons, p99


def spearman_lag1(x):
    """Spearman rank correlation of (x_i, x_{i+1}); ties get average ranks (V3-4, standard library)."""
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
            for q in range(i, j + 1):
                r[idx[q]] = (i + j) / 2.0 + 1.0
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
    return sab / (saa * sbb) ** 0.5


def kappa_of(cfg, d):
    """kappa used by the runs: kappa_decision.json (v1.1 V1-4) in the run folder or next to this file, else config."""
    for p in (os.path.join(d, "kappa_decision.json"), os.path.join(HERE, "kappa_decision.json")):
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                return int(round(json.load(fh)["kappa_ms"] * 1e6)), p
    return int(cfg["kappa_ns"]), "config"


# ------------------------------------------------------------------ one host of one run
def reorder_pairs(trace):
    """Pairs (a before b) inside one tick whose class order is inverted (a's class > b's class)."""
    by_tick = {}
    for e in trace:
        if e[0] == "ev":
            by_tick.setdefault(e[1], []).append(e[5])
        elif e[0] == "call":
            by_tick.setdefault(e[1], []).append(CLS_CALL)
        elif e[0] == "arr":
            by_tick.setdefault(e[1], []).append(CLS_ARRIVE)
    n = 0
    for seq in by_tick.values():
        for i in range(len(seq)):
            for j in range(i + 1, len(seq)):
                if seq[i] > seq[j]:
                    n += 1
    return n


def host_metrics(cfg, run, h):
    spec = run["spec"]
    cell, consts, W = spec["cell"], spec["consts"], spec["W"]
    k = int(spec["kappa_ns"])
    t0 = int(run["t0_ns"])
    sc, cat = script_cat(spec["seed"], W, cell["g"])
    hrec = run["hosts"][str(h)]
    lg = hrec["log"]
    rows = [dict(r) for r in lg["rows"]]
    rt = lg["counts"]["rt"]
    reg_rows = [r for r in run["registry"]["rows"] if r["ev"] == "judge"]
    out = {"host": h}
    h_missing = v_nominal_diff = 0
    for r in rows:
        if r["ev"] == "call":
            t_nom, x = sc.calls[h][r["idx"]]
            v = cat.by_hash.get(r["h"])
            v_nom = sc.version_at(x, t_nom)
            if v is None:
                h_missing += 1
                v = v_nom
            v_nominal_diff += int(v != v_nom)
            normal, upd, sib = labels_from_script(sc, x, v, r["call_t"])
            r.update({"x": x, "v": v, "normal": normal, "upd": upd, "sib": sib})
    out["h_missing"] = h_missing
    out["v_nominal_diff"] = v_nominal_diff
    tau = {r["v"]: (r["t"], r["i"]) for r in reg_rows if r["kind"] == "REVOKE_DEF"}
    try:
        m, first, final, calls = evlog.metrics(reg_rows + rows, consts["warm"], consts["Delta"], len(sc.revocations))
        out["metrics_error"] = ""
    except RuntimeError as exc:
        out["metrics_error"] = str(exc)
        return out
    fin = rt["final"]
    sub = rt["submit_ns"]
    n1_ms = []
    i373 = 0
    stale = 0
    for key, c in calls.items():
        idx = key[1]
        f = final[key]
        rec = fin.get(str(idx))
        if rec is None:
            i373 += 1
            continue
        if rec[2] != f["t"] or rec[2] != (rec[3] - t0) // k:
            i373 += 1
        if rec[0] == "ALLOW" and rec[5] < rec[6]:
            stale += 1
        if f["verdict"] == "ALLOW" and c["v"] in tau and tau[c["v"]][0] <= f["t"]:
            ti = tau[c["v"]][0]
            n1_ms.append((rec[3] - (t0 + ti * k)) / 1e6)
            if not (0 <= (rec[3] - t0) / k - f["t"] < 1):
                i373 += 1
    out.update({"calls": m["calls"], "calls_all": len(calls), "N1_tick": m["N1_run"],
                "N1_ms": max(n1_ms) if n1_ms else 0.0, "n1_ms_events": ";".join("%.3f" % x for x in n1_ms),
                "revoked_allowed": m["revoked_allowed"], "allow_stale": stale, "i373_violations": i373,
                "N2_num": m["normal_err"], "N2_den": m["normal"], "N2_block": m["normal_err_block"],
                "N2_timeout": m["normal_err_timeout"], "wrongful_rev_blocks": m["wrongful_rev_blocks"]})
    held_ms, lat = [], {"allow_now": [], "defer_allow": [], "reject": []}
    seq = []
    held_all = timeout = 0
    for key, c in calls.items():
        idx = key[1]
        rec = fin.get(str(idx))
        s0 = sub.get(str(idx))
        if rec is None or s0 is None:
            continue
        ms = (rec[4] - s0) / 1e6
        seq.append((rec[4], ms))
        if first[key]["verdict"] == "DEFER":
            held_all += 1
            held_ms.append(ms)
            lat["defer_allow" if final[key]["verdict"] == "ALLOW" else "reject"].append(ms)
        else:
            lat["allow_now" if final[key]["verdict"] == "ALLOW" else "reject"].append(ms)
        if final[key]["verdict"] == "REJECT" and final[key]["reason"] == "timeout":
            timeout += 1
    rho = spearman_lag1([v for _ns, v in sorted(seq)])
    out["rho1_lat_dec"] = "" if rho is None else round(rho, 4)
    out["held"] = held_all
    out["held_warm"] = m["held"]
    out["timeout"] = timeout
    out["range_req"] = sum(1 for r in rows if r["ev"] == "catchup" and r["what"] == "query")
    out["_held_ms"] = held_ms
    out["_lat"] = lat
    trace = rt["trace"]
    out["_late_ev"] = [(e[2] - (t0 + e[4] * k)) / 1e6 for e in trace if e[0] == "ev"]
    out["reorder"] = reorder_pairs(trace)
    # head-of-line : ALLOW-at-once calls submitted while another call of this host was held
    spans = []
    for key in calls:
        idx = key[1]
        rec, s0 = fin.get(str(idx)), sub.get(str(idx))
        if rec is not None and s0 is not None and first[key]["verdict"] == "DEFER":
            spans.append((s0, rec[4]))
    hol_with, hol_without = [], []
    for key in calls:
        idx = key[1]
        rec, s0 = fin.get(str(idx)), sub.get(str(idx))
        if rec is None or s0 is None or first[key]["verdict"] != "ALLOW":
            continue
        busy = any(a < s0 < b for a, b in spans)
        (hol_with if busy else hol_without).append((rec[4] - s0) / 1e6)
    out["_hol_with"] = hol_with
    out["_hol_without"] = hol_without
    # client side: issue lateness and round trip of tools/call
    issue_late, rtt = [], []
    for c in hrec["calls"]:
        issue_late.append((c["issue_ns"] - (t0 + c["t"] * k)) / 1e6)
        if c["end_ns"] is not None:
            rtt.append((c["end_ns"] - c["list_ns"]) / 1e6)
    out["_issue_late"] = issue_late
    out["_client_rtt"] = rtt
    out["client_errors"] = sum(1 for c in hrec["calls"] if c["exc"])
    out["undecided"] = hrec.get("undecided", 0)
    # relay rows of this host (late_net_ms; early = I-37-4)
    rel = [r for r in run["relay"]["rows"] if r[0] == h]
    out["_late_net"] = [(r[6] - r[5] - r[7]) / 1e6 for r in rel]
    out["relay_early"] = sum(1 for r in rel if r[6] - r[5] < r[7])
    out["relay_requests"] = len(rel)
    out["late_responses"] = sum(1 for r in rel if r[2] > cell["d"])
    out["past_schedule"] = rt["stats"]["past_schedule"]
    out["rt_errors"] = len(rt["stats"]["errors"])
    rn = rt["row_ns"]
    out["clock_nonmonotonic"] = sum(1 for a, b in zip(rn, rn[1:]) if b < a)
    # replay
    pk = base64.b64decode(run["pk"]) if run.get("pk") else None
    if pk is None:
        out["replay"] = "no pk"
    else:
        rv, rsends, problem = replay(h, cell, consts, pk, trace)
        real = [[r["idx"], r["verdict"], r["reason"], r["t"]] for r in lg["rows"] if r["ev"] == "verdict"]
        tsends = [[e[4], e[5]] for e in trace if e[0] == "send"]
        out["replay"] = "agree" if (problem is None and rv == real) else "disagree"
        out["replay_problem"] = problem or ""
        out["replay_sends_equal"] = int(rsends == tsends)
        out["replay_sha_real"] = sha_obj(real)
        out["replay_sha_replay"] = sha_obj(rv)
    return out


# ------------------------------------------------------------------ bootstrap
def boot_ratio_diff(pairs, reps, seed):
    """pairs: per seed (num_a, den_a, num_b, den_b); statistic = sum num_a / sum den_a - sum num_b / sum den_b."""
    def stat(sel):
        na = sum(p[0] for p in sel); da = sum(p[1] for p in sel)
        nb = sum(p[2] for p in sel); db = sum(p[3] for p in sel)
        if da == 0 or db == 0:
            return None
        return na / da - nb / db
    point = stat(pairs)
    rng = random.Random(seed)
    n = len(pairs)
    vals = []
    for _ in range(reps):
        v = stat([pairs[rng.randrange(n)] for _ in range(n)])
        if v is not None:
            vals.append(v)
    vals.sort()
    if not vals:
        return point, None, None
    lo = vals[max((25 * len(vals) + 999) // 1000, 1) - 1]
    hi = vals[max((975 * len(vals) + 999) // 1000, 1) - 1]
    return point, lo, hi


def _boot_rel(pairs, reps, seed):
    """pairs: per seed (count_a, count_b); statistic = sum a / sum b - 1 (relative difference of counts)."""
    def stat(sel):
        b = sum(p[1] for p in sel)
        return None if b == 0 else sum(p[0] for p in sel) / b - 1.0
    point = stat(pairs)
    rng = random.Random(seed)
    n = len(pairs)
    vals = sorted(v for v in (stat([pairs[rng.randrange(n)] for _ in range(n)]) for _ in range(reps)) if v is not None)
    if not vals:
        return point, None, None
    return point, vals[max((25 * len(vals) + 999) // 1000, 1) - 1], vals[max((975 * len(vals) + 999) // 1000, 1) - 1]


# ------------------------------------------------------------------ main
def _h19(items_by_seed, ref, cid, cfg, bs, valid_seeds=None):
    seeds = sorted(s for s in items_by_seed if valid_seeds is None or s in valid_seeds)
    pairs = []
    for s in seeds:
        hs = items_by_seed[s]
        er = sum(hm["N2_num"] for hm in hs); dr = sum(hm["N2_den"] for hm in hs)
        el = sum(int(ref[(cid, s, hm["host"])]["normal_err"]) for hm in hs)
        dl = sum(int(ref[(cid, s, hm["host"])]["normal"]) for hm in hs)
        pairs.append((er, dr, el, dl))
    pt, lo, hi = boot_ratio_diff(pairs, bs["replicates"], bs["seed"]) if pairs else (None, None, None)
    if len(seeds) < cfg["min_seeds"]:
        v = "not decidable (time window or invalid-timer)" if seeds else "no data"
    else:
        v = "rejected" if (lo is not None and lo > cfg["eps2"]) else "not rejected"
    return seeds, pairs, pt, lo, hi, v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--dir", default=HERE)
    a = ap.parse_args()
    cfg = load_cfg(a.config)
    d = a.dir
    runs = []
    with open(os.path.join(d, "runs.csv"), encoding="utf-8") as fh:
        runs = list(csv.DictReader(fh))
    ref = {}
    with open(os.path.join(d, "logical_ref.csv"), encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            ref[(r["cell"], int(r["seed"]), int(r["host"]))] = r
    kappa_ns, kappa_src = kappa_of(cfg, d)
    kappa_ms = kappa_ns / 1e6
    bs = cfg["bootstrap"]
    res_rows = []
    agg = {}
    primary = {}
    run_valid = {}          # (cell, N, seed) -> 0/1 invalid-timer, first attempts
    late_rows = []
    late_pool = {}
    tbp_counts = {}
    pin_rows = []
    for r in runs:
        if r["status"] != "ok":
            continue
        run = load_json_gz(os.path.join(d, r["part"], "run.json.gz"))
        n = int(r["n_hosts"])
        rk = int(run["spec"]["kappa_ns"])
        lat = run_lateness(run)
        pins = pinrun_lines(os.path.join(d, r["part"], "stderr.txt"), os.path.join(d, r["part"], "driver_stdout.txt"))
        inv, reasons, p99 = timer_validity(lat, rk, pins)
        for x in pins:
            tbp_counts[str(x.get("tbp_rc"))] = tbp_counts.get(str(x.get("tbp_rc")), 0) + 1
        pin_rows.append([r["run_id"], r["attempt"], len(pins), 3 + 6 * n, sum(1 for x in pins if x.get("mask_match")),
                         sum(1 for x in pins if x.get("tbp_rc") == 0), sum(1 for x in pins if x.get("pt_ok")),
                         " ".join(sorted(set("%s=%s" % (x.get("tag", "")[:6], x.get("mask_proc")) for x in pins)))])
        for comp in ("L_ev", "L_net", "L_drv"):
            v = lat[comp]
            late_rows.append([r["run_id"], r["attempt"], r["seed"], r["cell"], n, rk / 1e6, comp, len(v),
                              ms_(pct(v, 50)), ms_(pct(v, 90)), ms_(pct(v, 99)), ms_(pct(v, 99.9)),
                              ms_(max(v) if v else None), inv, "; ".join(reasons),
                              lat["drv_prev_list_busy"] if comp == "L_drv" else ""])
            if r["attempt"] == "1":
                late_pool.setdefault((r["cell"], n, comp), []).extend(v)
        if r["attempt"] == "1":
            run_valid[(r["cell"], n, int(r["seed"]))] = inv
        for h in range(n):
            hm = host_metrics(cfg, run, h)
            row = {"run_id": r["run_id"], "attempt": r["attempt"], "seed": r["seed"], "cell": r["cell"],
                   "n_hosts": n, "kappa_ms": rk / 1e6, "invalid_timer": inv}
            row.update({k2: v for k2, v in hm.items() if not k2.startswith("_")})
            res_rows.append(row)
            if r["attempt"] == "1":
                key = (r["cell"], n)
                agg.setdefault(key, []).append((int(r["seed"]), hm))
                primary[(r["cell"], n, int(r["seed"]), h)] = hm
    cols = ["run_id", "attempt", "seed", "cell", "n_hosts", "kappa_ms", "invalid_timer", "host", "metrics_error",
            "calls", "calls_all", "N1_tick", "N1_ms", "n1_ms_events", "revoked_allowed", "allow_stale",
            "i373_violations", "N2_num", "N2_den", "N2_block", "N2_timeout", "wrongful_rev_blocks", "held", "held_warm",
            "timeout", "range_req", "reorder", "rho1_lat_dec", "client_errors", "undecided", "relay_requests",
            "relay_early", "late_responses", "past_schedule", "rt_errors", "clock_nonmonotonic", "h_missing",
            "v_nominal_diff", "replay", "replay_problem", "replay_sends_equal", "replay_sha_real", "replay_sha_replay"]
    with open(os.path.join(d, "results.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for row in res_rows:
            w.writerow(row)
    write_csv(os.path.join(d, "lateness_runs.csv"),
              ["run_id", "attempt", "seed", "cell", "n_hosts", "kappa_ms", "component", "n", "p50_ms", "p90_ms", "p99_ms",
               "p99_9_ms", "max_ms", "invalid_timer", "invalid_reasons", "drv_prev_list_busy"], late_rows)
    write_csv(os.path.join(d, "pinrun_runs.csv"),
              ["run_id", "attempt", "pinrun_lines", "expected_processes", "mask_match", "tbp_rc0", "power_throttling_off",
               "masks_seen"], pin_rows)
    # summary + hypotheses
    hyp = []
    summ = []
    paired = []
    h18_viol = []
    for cid in cfg["cell_order"]:
        B = cfg["bounds"][cid]
        for n in cfg["n_hosts"]:
            items = agg.get((cid, n), [])
            seeds = sorted(set(s for s, hm in items if not hm.get("metrics_error")))
            hms = [hm for s, hm in items if not hm.get("metrics_error")]
            n1ms = [x for hm in hms for x in ([float(v) for v in hm["n1_ms_events"].split(";")] if hm.get("n1_ms_events") else [])]
            for s, hm in items:
                if hm.get("metrics_error"):
                    continue
                if hm["N1_ms"] >= (B + 1) * kappa_ms or hm["N1_tick"] > B or hm["allow_stale"] >= 1:
                    h18_viol.append((cid, n, s, hm["host"], hm["N1_ms"], hm["N1_tick"], hm["allow_stale"],
                                     "invalid-timer" if run_valid.get((cid, n, s)) else "valid-timer"))
            by_seed = {}
            for s, hm in items:
                if not hm.get("metrics_error"):
                    by_seed.setdefault(s, []).append(hm)
            valid = set(s for s in by_seed if not run_valid.get((cid, n, s)))
            res19 = {}
            for variant, vs in (("valid", valid), ("all", None)):
                ss, pairs, pt, lo, hi, v19 = _h19(by_seed, ref, cid, cfg, bs, vs)
                res19[variant] = (ss, pairs, pt, lo, hi)
                hyp.append({"hyp": "H19", "variant": variant, "cell": cid, "n_hosts": n, "seeds": len(ss), "point": pt,
                            "lo": lo, "hi": hi, "threshold": cfg["eps2"], "verdict": v19})
            for met in ("held", "timeout", "range_req"):
                pp = []
                for s in seeds:
                    hs = [hm for s2, hm in items if s2 == s]
                    refk = {"held": "held", "timeout": "timeout", "range_req": "range"}[met]
                    pp.append((sum(hm[met] for hm in hs), sum(int(ref[(cid, s, hm["host"])][refk]) for hm in hs)))
                p2, l2, h2 = _boot_rel(pp, bs["replicates"], bs["seed"]) if pp else (None, None, None)
                paired.append({"cell": cid, "n_hosts": n, "metric": met, "seeds": len(seeds),
                               "real_sum": sum(p[0] for p in pp), "logical_sum": sum(p[1] for p in pp),
                               "rel_point": p2, "rel_lo": l2, "rel_hi": h2,
                               "label": "higher" if (l2 is not None and l2 > cfg["eps3"]) else "undecided"})
            ss, pairs, pt, lo, hi = res19["all"]
            n2r = sum(p[0] for p in pairs); d2r = sum(p[1] for p in pairs)
            n2l = sum(p[2] for p in pairs); d2l = sum(p[3] for p in pairs)
            ssv, pairsv, ptv, lov, hiv = res19["valid"]
            held_ms = [x for hm in hms for x in hm["_held_ms"]]
            late_net = [x for hm in hms for x in hm["_late_net"]]
            late_ev = [x for hm in hms for x in hm["_late_ev"]]
            rhos = sorted(hm["rho1_lat_dec"] for hm in hms if hm.get("rho1_lat_dec") not in ("", None))
            row = {"cell": cid, "n_hosts": n, "kappa_ms": kappa_ms, "seeds_complete": len(seeds),
                   "seeds_valid_timer": len(valid), "runs_invalid_timer": len(seeds) - len(valid),
                   "host_runs": len(hms), "bound_B": B, "bound_ms": (B + 1) * kappa_ms,
                   "N1_ms_max": max((hm["N1_ms"] for hm in hms), default=""),
                   "N1_ms_p50": dist(n1ms)["p50"], "N1_ms_p95": dist(n1ms)["p95"],
                   "N1_tick_max": max((hm["N1_tick"] for hm in hms), default=""),
                   "allow_stale": sum(hm["allow_stale"] for hm in hms),
                   "N2_real": n2r / d2r if d2r else "", "N2_logical": n2l / d2l if d2l else "",
                   "dN2_rl": pt, "dN2_rl_lo": lo, "dN2_rl_hi": hi,
                   "dN2_rl_valid": ptv, "dN2_rl_valid_lo": lov, "dN2_rl_valid_hi": hiv,
                   "held": sum(hm["held"] for hm in hms), "timeout": sum(hm["timeout"] for hm in hms),
                   "range_req": sum(hm["range_req"] for hm in hms),
                   "held_ms_p50": dist(held_ms)["p50"], "held_ms_p99": dist(held_ms)["p99"],
                   "reorder": sum(hm["reorder"] for hm in hms),
                   "replay_agree": sum(1 for hm in hms if hm.get("replay") == "agree"),
                   "replay_disagree": sum(1 for hm in hms if hm.get("replay") != "agree"),
                   "i373_violations": sum(hm["i373_violations"] for hm in hms),
                   "relay_early": sum(hm["relay_early"] for hm in hms),
                   "past_schedule": sum(hm["past_schedule"] for hm in hms),
                   "undecided": sum(hm["undecided"] for hm in hms), "rt_errors": sum(hm["rt_errors"] for hm in hms),
                   "rho1_lat_dec_median": rhos[(len(rhos) - 1) // 2] if rhos else "",
                   "rho1_lat_dec_min": rhos[0] if rhos else "", "rho1_lat_dec_max": rhos[-1] if rhos else ""}
            for kind in ("allow_now", "defer_allow", "reject"):
                dd = dist([x for hm in hms for x in hm["_lat"][kind]])
                row["lat_dec_%s_n" % kind] = dd["n"]
                row["lat_dec_%s_p50" % kind] = dd["p50"]
                row["lat_dec_%s_p99" % kind] = dd["p99"]
                row["lat_dec_%s_max" % kind] = dd["max"]
            for name, vals in (("late_net", late_net), ("late_ev", late_ev),
                               ("issue_late", [x for hm in hms for x in hm["_issue_late"]]),
                               ("client_rtt", [x for hm in hms for x in hm["_client_rtt"]]),
                               ("hol_with", [x for hm in hms for x in hm["_hol_with"]]),
                               ("hol_without", [x for hm in hms for x in hm["_hol_without"]])):
                dd = dist(vals)
                row["%s_n" % name] = dd["n"]
                for p in ("p50", "p99", "max", "min"):
                    row["%s_%s" % (name, p)] = dd[p]
            for comp in ("L_ev", "L_net", "L_drv"):
                v = late_pool.get((cid, n, comp), [])
                row["%s_n" % comp] = len(v)
                for p in (50, 90, 99, 99.9):
                    row["%s_p%s_ms" % (comp, str(p).replace(".", "_"))] = ms_(pct(v, p))
                row["%s_max_ms" % comp] = ms_(max(v) if v else None)
            summ.append(row)
        # H20: host 0, N 10 (and 4, report only) against N 1
        for nn in (10, 4):
            a10 = {s: hm for s, hm in agg.get((cid, nn), []) if hm["host"] == 0 and not hm.get("metrics_error")}
            a1 = {s: hm for s, hm in agg.get((cid, 1), []) if hm["host"] == 0 and not hm.get("metrics_error")}
            for variant in ("valid", "all"):
                ss = sorted(set(a10) & set(a1))
                if variant == "valid":
                    ss = [s for s in ss if not run_valid.get((cid, nn, s)) and not run_valid.get((cid, 1, s))]
                pairs = [(a10[s]["N2_num"], a10[s]["N2_den"], a1[s]["N2_num"], a1[s]["N2_den"]) for s in ss]
                pt, lo, hi = boot_ratio_diff(pairs, bs["replicates"], bs["seed"]) if pairs else (None, None, None)
                if nn == 4:
                    v = "report only"
                elif len(ss) < cfg["min_seeds"]:
                    v = "not decidable (time window or invalid-timer)" if ss else "no data"
                else:
                    v = "rejected" if (lo is not None and lo > cfg["eps2"]) else "not rejected"
                hyp.append({"hyp": "H20" if nn == 10 else "H20_N4", "variant": variant, "cell": cid,
                            "n_hosts": "%d vs 1" % nn, "seeds": len(ss), "point": pt, "lo": lo, "hi": hi,
                            "threshold": cfg["eps2"], "verdict": v})
    # H18 overall (all first-attempt runs, valid or not: v1.1 V1-3)
    per_group = {(r["cell"], r["n_hosts"]): r["seeds_complete"] for r in summ}
    if h18_viol:
        v18 = "rejected"
    elif any(v < cfg["min_seeds"] for v in per_group.values()):
        v18 = "not decidable (time window)"
    else:
        v18 = "not rejected"
    hyp.insert(0, {"hyp": "H18", "variant": "all", "cell": "all", "n_hosts": "all",
                   "seeds": min(per_group.values()) if per_group else 0, "point": len(h18_viol), "lo": "", "hi": "",
                   "threshold": "N1_ms < (B+1)*kappa, N1_tick <= B, allow_stale 0", "verdict": v18})
    with open(os.path.join(d, "h18_violations.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "n_hosts", "seed", "host", "N1_ms", "N1_tick", "allow_stale", "timer"])
        w.writerows(h18_viol)
    for name, rows in (("summary.csv", summ), ("hypotheses.csv", hyp), ("paired.csv", paired)):
        if not rows:
            open(os.path.join(d, name), "w").close()
            continue
        keys = list(rows[0].keys())
        with open(os.path.join(d, name), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            for r in rows:
                w.writerow({k2: (f3(v) if isinstance(v, float) else ("" if v is None else v)) for k2, v in r.items()})
    table_s11c(d, kappa_ns, kappa_src, tbp_counts, late_pool, run_valid)
    print("analysis written: results.csv summary.csv hypotheses.csv paired.csv h18_violations.csv lateness_runs.csv "
          "pinrun_runs.csv table_S11c_timer.csv (kappa %.1f ms from %s)" % (kappa_ms, kappa_src))
    for hrow in hyp:
        print("%s %s %s %s seeds=%s point=%s lo=%s hi=%s -> %s" % (hrow["hyp"], hrow["variant"], hrow["cell"],
                                                                 hrow["n_hosts"], hrow["seeds"], hrow["point"],
                                                                 hrow["lo"], hrow["hi"], hrow["verdict"]))


def ms_(ns):
    return "" if ns is None else "%.4f" % (ns / 1e6)


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def table_s11c(d, kappa_ns, kappa_src, tbp_counts, late_pool, run_valid):
    """Table S11c (v1.1 V5): timer and environment rows, from p0_timer.json, kappa_decision.json, p0_env_v11.json /
    env_v11.jsonl and the runs. One row per item: section, item, value, source."""
    rows = []

    def add(sec, item, val, src):
        rows.append([sec, item, val if not isinstance(val, (dict, list)) else json.dumps(val, ensure_ascii=False), src])
    for base in (d, HERE):
        p = os.path.join(base, "p0_timer.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                t = json.load(fh)
            add("clock", "clock_info", t.get("clock_info"), "p0_timer.json")
            add("clock", "timeGetDevCaps", t.get("timer_caps"), "p0_timer.json")
            add("clock", "perf_counter_ns read cost (mean ns, min non-zero step ns)",
                [t["read_cost"]["mean_ns"], t["read_cost"]["min_nonzero_step_ns"]], "p0_timer.json")
            add("clock", "timer resolution before / end (100 ns)", [t.get("resolution_before"), t.get("resolution_end")],
                "p0_timer.json")
            for st, S in t.get("states", {}).items():
                add("P0-3 " + st, "timer resolution (100 ns)", S["resolution"], "p0_timer.json")
                for msv, s in S["sleep"].items():
                    add("P0-3 " + st, "asyncio.sleep %s ms lateness p50/p99/max/min ms, early" % msv,
                        [s["p50_ns"] / 1e6, s["p99_ns"] / 1e6, s["max_ns"] / 1e6, s["min_ns"] / 1e6, s["early_count"]],
                        "p0_timer.json")
                wu = S["wait_until"]
                add("P0-3 " + st, "wait_until 5 ms period x200 lateness p50/p99/max ms, early",
                    [wu["p50_ns"] / 1e6, wu["p99_ns"] / 1e6, wu["max_ns"] / 1e6, wu["early_count"]], "p0_timer.json")
                add("P0-3 " + st, "cross-process max |diff| ms, all inside",
                    [S["cross"]["max_abs_diff_ns"] / 1e6, S["cross"]["all_inside"]], "p0_timer.json")
            break
    for base in (d, HERE):
        p = os.path.join(base, "kappa_decision.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                k = json.load(fh)
            add("kappa rule (V1-4)", "S1 / S2 / chosen kappa", {"S1": k.get("S1"), "S2": k.get("S2"),
                                                                 "kappa_ms": k.get("kappa_ms")}, "kappa_decision.json")
            break
    add("kappa rule (V1-4)", "kappa used in analysis (ms)", kappa_ns / 1e6, kappa_src)
    add("processes", "timeBeginPeriod rc counts (all pinrun lines of all runs)", tbp_counts, "parts/*/stderr.txt")
    add("runs", "invalid-timer first-attempt runs / first-attempt runs",
        [sum(run_valid.values()), len(run_valid)], "lateness_runs.csv")
    for (cid, n, comp), v in sorted(late_pool.items()):
        add("lateness %s N%d" % (cid, n), comp + " n p50 p90 p99 p99.9 max (ms)",
            [len(v), ms_(pct(v, 50)), ms_(pct(v, 90)), ms_(pct(v, 99)), ms_(pct(v, 99.9)), ms_(max(v) if v else None)],
            "parts/*/run.json.gz")
    for name in ("p0_env_v11.json", "env_v11.jsonl"):
        p = os.path.join(d, name)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                for line in fh.read().splitlines():
                    if not line.strip():
                        continue
                    e = json.loads(line)
                    lab = e.get("label", name)
                    add("environment " + str(lab), "cpu_model / build / power plan",
                        [e.get("cpu_model"), e.get("getwindowsversion", {}).get("build"), e.get("os_UBR"),
                         e.get("powercfg_getactivescheme")], name)
                    add("environment " + str(lab), "timer resolution (100 ns)", e.get("timer_resolution"), name)
    write_csv(os.path.join(d, "table_S11c_timer.csv"), ["section", "item", "value", "source"], rows)


if __name__ == "__main__":
    main()
