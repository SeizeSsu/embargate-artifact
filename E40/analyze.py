"""E40 aggregation and verdicts (registration B13 4-1). Standard library only; reads <out>/blocks/*.json.

Main values = first attempts. Variants:
  valid           first attempts, r > 0 blocks with hold_late p99 > 2.5 ms left out    (primary verdict)
  all             first attempts, every block                                          (reported next to it)
  valid_retry / all_retry   the same, but a block whose first attempt gave no values uses its retry (auxiliary; written
                  only when such a block exists)
python analyze.py --out <folder>                     recompute the csv files
python analyze.py --compare <main folder> <repro folder>   verdicts and percentiles side by side -> repro_compare.csv
python analyze.py --selftest                         check of the code with made-up numbers (no measurement)
"""
import argparse
import csv
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PS = (50, 95, 99)


def load_cfg(path=None):
    with open(path or os.path.join(HERE, "config.yaml"), encoding="utf-8") as fh:
        return json.loads("\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith("#")))


def rank_value(v, p):
    return v[max((p * len(v) + 99) // 100, 1) - 1]


def us(ns):
    return "%.3f" % (ns / 1000.0)


def split(c):
    return (c[:2], int(c[2:])) if c[:2] in ("PA", "PH") else (c, None)


def block_order(cfg, rounds):
    rng = random.Random(cfg["order_seed"])
    out = []
    for r in range(cfg["rounds"]):
        o = list(cfg["conditions"])
        rng.shuffle(o)
        for pos, c in enumerate(o):
            out.append((len(out), r + 1, pos + 1, c))
    return [b for b in out if b[1] <= rounds]


def tag(bid, cond, att):
    return "b%02d_%s_a%d" % (bid, cond, att)


def hold_info(res, warm):
    """(late ms list of measured calls, number of early answers over all requests)."""
    req_idx = res["counts_post"]["e040"]["req_idx"]
    late, early = [], 0
    for row in res["relay_rows"]:
        x = (row[6] - row[5]) - row[7]           # realised hold - r
        early += x < 0
        if req_idx[row[1]] >= warm:
            late.append(x / 1e6)
    return late, early


def violations(cond, res, warm, meas):
    """R-40-1, I-40-1, I-40-2 and the definition of PH for one completed block; list of texts."""
    kind, r = split(cond)
    bad = []
    mix = res.get("verdict_mix_meas", {})
    if kind in ("D", "PT", "PG") and res["err"]:
        bad.append("R-40-1 err=%d" % res["err"])
    if kind == "PG" and (mix != {"ALLOW": meas} or res["reg_req_meas"] or res["query_rows_meas"]):
        bad.append("R-40-1 mix=%s reg_req=%s query=%s" % (mix, res["reg_req_meas"], res["query_rows_meas"]))
    if kind in ("PA", "PH"):
        e = res["counts_post"]["e040"]
        one = {"1": meas}
        if kind == "PA" and (e["queries_per_call"] != one or e["verifies_per_call"] != one):
            bad.append("I-40-1 queries=%s verifies=%s" % (e["queries_per_call"], e["verifies_per_call"]))
        if kind == "PH" and (e["defers_per_call"] != one or "0" in e["queries_per_call"]):
            bad.append("PH call not held: defers=%s queries=%s" % (e["defers_per_call"], e["queries_per_call"]))
        early = res["relay_early"] if "relay_early" in res else hold_info(res, warm)[1]
        if early:
            bad.append("I-40-2 early=%d" % early)
    return bad


def read_blocks(cfg, out, rounds):
    att = {}
    for bid, rnd, pos, c in block_order(cfg, rounds):
        for a in (1, 2):
            p = os.path.join(out, "blocks", tag(bid, c, a) + ".json")
            if os.path.exists(p):
                with open(p, encoding="utf-8") as fh:
                    att[(bid, a)] = json.load(fh)
    return att


def write(path, head, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)


def boot(cfg, per):
    """per: cond -> list of sorted latency lists. Returns {(a, b, p): (diff, lo, hi)} for pairs with data."""
    conds = [c for c in cfg["conditions"] if per.get(c)]
    pairs = [tuple(x) for x in cfg["pairs"] if per.get(x[0]) and per.get(x[1])]
    rng = random.Random(cfg["bootstrap"]["seed"])
    n = cfg["bootstrap"]["replicates"]
    rep = {(a, b, p): [] for a, b in pairs for p in PS}
    for _ in range(n):
        q = {}
        for c in conds:
            nb = len(per[c])
            pool = []
            for _k in range(nb):
                pool.extend(per[c][rng.randrange(nb)])
            pool.sort()
            q[c] = [rank_value(pool, p) for p in PS]
        for a, b in pairs:
            for i, p in enumerate(PS):
                rep[(a, b, p)].append(q[a][i] - q[b][i])
    pt = {c: {p: rank_value(sorted(x for b in per[c] for x in b), p) for p in PS} for c in conds}
    out = {}
    for (a, b, p), v in rep.items():
        v.sort()
        out[(a, b, p)] = (pt[a][p] - pt[b][p], v[max((25 * n + 999) // 1000, 1) - 1], v[max((975 * n + 999) // 1000, 1) - 1])
    return pt, out


def verdicts(cfg, pt, d):
    th = cfg["rel_threshold"]
    rows = []
    if ("PA0", "PG", 50) in d:
        ok = []
        txt = []
        for p in (50, 99):
            lo, lim = d[("PA0", "PG", p)][1], th * pt["PG"][p]
            ok.append(lo > lim)
            txt.append("p%d: ci_lo=%s us, limit=%s us" % (p, us(lo), us(lim)))
        rows.append(["H26", "supported" if all(ok) else "rejected", "; ".join(txt)])
    else:
        rows.append(["H26", "undecidable", "no PA0 or PG blocks"])
    rej, miss, txt = False, [], []
    for r in (0, 10, 50):
        k = ("PA%d" % r, "PH%d" % r, 50)
        if k not in d:
            miss.append(r)
            continue
        lo, lim = d[k][1], th * pt[k[0]][50]
        rej = rej or lo > lim
        txt.append("r%d p50: ci_lo=%s us, limit=%s us" % (r, us(lo), us(lim)))
    if rej:
        v = "rejected"
    elif miss:
        v = "undecidable"
        txt.append("no blocks at r=%s" % miss)
    else:
        v = "supported"
    rows.append(["H27", v, "; ".join(txt)])
    return rows


def aggregate(cfg, out, rounds, log=print):
    order = block_order(cfg, rounds)
    warm, meas = cfg["warmup_calls"], cfg["measured_calls"]
    att = read_blocks(cfg, out, rounds)
    events = []
    p = os.path.join(out, "attempts.jsonl")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            events = [json.loads(x) for x in fh if x.strip()]
    load = {(e["block_id"], e["attempt"]): e.get("load", []) for e in events if e["ev"] == "start"}
    n_start = {}
    for e in events:
        if e["ev"] == "start":
            k = (e["block_id"], e["attempt"])
            n_start[k] = n_start.get(k, 0) + 1
    res_rows, blk_rows, late_rows, vio_rows = [], [], [], []
    invalid = {}
    for bid, rnd, pos, c in order:
        kind, r = split(c)
        for a in (1, 2):
            res = att.get((bid, a))
            if res is None:
                continue
            ld = load.get((bid, a), [])
            base = [bid, rnd, pos, c, a, int(bool(res.get("ok")))]
            if not res.get("ok"):
                blk_rows.append(base + [0] + [""] * 16 + [n_start.get((bid, a), 1) - 1, " ".join("%.2f" % x for x in ld),
                                                          res.get("block_start", ""), "", res.get("error", "")])
                continue
            es = set(e[0] for e in res["errors"])
            for i, v in enumerate(res["lat_ns"]):
                res_rows.append([bid, rnd, pos, c, a, i, v, int(i in es)])
            lat = sorted(res["lat_ns"])
            lp50 = lp99 = lmax = ""
            inv = 0
            if r is not None:
                late, early = hold_info(res, warm)
                if r > 0:
                    s = sorted(late)
                    lp50, lp99, lmax = ("%.4f" % x for x in (rank_value(s, 50), rank_value(s, 99), s[-1]))
                    inv = int(rank_value(s, 99) > cfg["hold_late_p99_limit_ms"])
                    late_rows += [[bid, rnd, c, a, i, "%.6f" % x] for i, x in enumerate(late)]
            invalid[(bid, a)] = inv
            for x in violations(c, res, warm, meas):
                vio_rows.append([bid, rnd, c, a, x])
            mix = res.get("verdict_mix_meas", {})
            rq = "" if kind == "D" else res["reg_req_meas"]
            rqm = "" if kind == "D" else res["query_rows_meas"]
            blk_rows.append(base + [len(lat), res["err"]] + [us(rank_value(lat, p)) for p in PS] + [us(lat[0]), us(lat[-1])]
                            + [rq, rqm, "" if kind == "D" else "%.6f" % (rqm / meas),
                               mix.get("ALLOW", 0), mix.get("DEFER", 0), mix.get("REJECT", 0)]
                            + [lp50, lp99, lmax, inv, n_start.get((bid, a), 1) - 1, " ".join("%.2f" % x for x in ld),
                               res.get("wall_start", ""), res.get("wall_end", ""), ""])
    write(os.path.join(out, "results.csv"), ["block_id", "round", "pos", "cond", "attempt", "call_i", "lat_ns", "err"], res_rows)
    write(os.path.join(out, "blocks.csv"),
          ["block_id", "round", "pos", "cond", "attempt", "ok", "n_meas", "err", "p50_us", "p95_us", "p99_us", "min_us", "max_us",
           "reg_req_warm_meas", "reg_req_meas", "reg_req_per_call", "allow", "defer", "reject", "hold_late_p50_ms",
           "hold_late_p99_ms", "hold_late_max_ms", "invalid_timer", "interrupted_before", "load_pct", "wall_start", "wall_end",
           "error"], blk_rows)
    write(os.path.join(out, "hold_late.csv"), ["block_id", "round", "cond", "attempt", "req_i", "hold_late_ms"], late_rows)
    write(os.path.join(out, "violations.csv"), ["block_id", "round", "cond", "attempt", "violation"], vio_rows)

    def ok(bid, a):
        return bool(att.get((bid, a), {}).get("ok"))

    fill = any(not ok(b[0], 1) and ok(b[0], 2) for b in order)
    srows, drows, hrows = [], [], []
    for name in ["valid", "all"] + (["valid_retry", "all_retry"] if fill else []):
        per = {}
        use = {}
        for bid, rnd, pos, c in order:
            a = 1 if ok(bid, 1) else (2 if name.endswith("_retry") and ok(bid, 2) else None)
            if a is None or (name.startswith("valid") and invalid.get((bid, a))):
                continue
            per.setdefault(c, []).append(sorted(att[(bid, a)]["lat_ns"]))
            use.setdefault(c, []).append(att[(bid, a)])
        if not per:
            continue
        pt, d = boot(cfg, per)
        for c in cfg["conditions"]:
            if c not in per:
                srows.append([name, c, 0] + [""] * 12)
                continue
            mix = {}
            for x in use[c]:
                for k, v in x.get("verdict_mix_meas", {}).items():
                    mix[k] = mix.get(k, 0) + v
            n = sum(len(x) for x in per[c])
            p50s = [rank_value(x, 50) for x in per[c]]
            srows.append([name, c, len(per[c]), n] + [us(pt[c][p]) for p in PS]
                         + [us(min(x[0] for x in per[c])), us(max(x[-1] for x in per[c])), us(min(p50s)), us(max(p50s)),
                            "" if c == "D" else "%.6f" % (sum(x["query_rows_meas"] for x in use[c]) / n),
                            mix.get("ALLOW", 0), mix.get("DEFER", 0), mix.get("REJECT", 0)])
        for (a, b, p), (x, lo, hi) in d.items():
            drows.append([name, "%s-%s" % (a, b), "p%d" % p, us(x), us(lo), us(hi), us(pt[b][p])])
        hrows += [[name] + x for x in verdicts(cfg, pt, d)]
        log("aggregated variant %s" % name)
    write(os.path.join(out, "summary.csv"),
          ["variant", "cond", "blocks", "n_calls", "p50_us", "p95_us", "p99_us", "min_us", "max_us", "block_p50_min_us",
           "block_p50_max_us", "reg_req_per_call", "allow", "defer", "reject"], srows)
    write(os.path.join(out, "diffs.csv"), ["variant", "pair", "stat", "diff_us", "ci_lo_us", "ci_hi_us", "base_us"], drows)
    write(os.path.join(out, "hypotheses.csv"), ["variant", "hypothesis", "verdict", "detail"], hrows)
    first_run = [b for b in order if (b[0], 1) in att]
    acc = [["planned", len(order)], ["first_ok", sum(ok(b[0], 1) for b in order)],
           ["first_failed", sum(not ok(b[0], 1) for b in first_run)],
           ["first_ok_with_call_errors", sum(ok(b[0], 1) and att[(b[0], 1)]["err"] > 0 for b in order)],
           ["retries", sum((b[0], 2) in att for b in order)],
           ["missing_after_retry", sum((b[0], 2) in att and not ok(b[0], 1) and not ok(b[0], 2) for b in order)],
           ["excluded", 0], ["not_run", len(order) - len(first_run)],
           ["invalid_timer_first", sum(invalid.get((b[0], 1), 0) for b in order)],
           ["interrupted_attempts", sum(v - 1 for v in n_start.values())
            + sum(1 for k in n_start if k not in att)],
           ["ended_without_orchestrator", len(set(n_start) & set(att)
                                              - set((e["block_id"], e["attempt"]) for e in events if e["ev"] == "end"))],
           ["violations", len(vio_rows)]]
    write(os.path.join(out, "accounting.csv"), ["item", "blocks"], acc)
    return acc, hrows


def compare(main, repro):
    def rd(d, f):
        with open(os.path.join(d, f), encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    rows = []
    for f, keys, vals in (("hypotheses.csv", ("variant", "hypothesis"), ("verdict",)),
                          ("summary.csv", ("variant", "cond"), ("p50_us", "p95_us", "p99_us"))):
        a = {tuple(r[k] for k in keys): r for r in rd(main, f)}
        b = {tuple(r[k] for k in keys): r for r in rd(repro, f)}
        for k in a:
            for v in vals:
                x, y = a[k][v], b.get(k, {}).get(v, "")
                rows.append(list(k) + [v, x, y, int(x == y) if v == "verdict" else ""])
    write(os.path.join(repro, "repro_compare.csv"), ["variant", "item", "stat", "main", "repro", "same_verdict"], rows)
    return rows


def selftest():
    """Made-up latencies with known answers: order, percentile, verdict lines, invalid-timer, retry, accounting."""
    import tempfile
    cfg = load_cfg()
    cfg.update(warmup_calls=2, measured_calls=20)
    cfg["bootstrap"] = dict(cfg["bootstrap"], replicates=400)
    assert [rank_value(list(range(1, 101)), p) for p in PS] == [50, 95, 99]
    o = block_order(cfg, 10)
    assert len(o) == 90 and block_order(cfg, 3) == o[:27]
    assert all(sorted(x[3] for x in o[i:i + 9]) == sorted(cfg["conditions"]) for i in range(0, 90, 9))

    def scenario(level, late=None, fail=(), drop=()):
        with tempfile.TemporaryDirectory() as t:
            os.mkdir(os.path.join(t, "blocks"))
            rng = random.Random(1)
            n_c = {}
            for bid, rnd, pos, c in o:
                kind, r = split(c)
                n_c[c] = n_c.get(c, 0) + 1
                for a in ((1, 2) if (c, rnd) in fail else (1,)):
                    if (c, rnd) in drop:
                        continue
                    if (c, rnd) in fail and a == 1:
                        res = {"ok": False, "error": "x"}
                    else:
                        res = {"ok": True, "err": 0, "errors": [], "lat_ns": [int(level[c] * 1000) + rng.randrange(1000) for _ in range(20)]}
                        if kind != "D":
                            res.update(reg_req_meas=0, query_rows_meas=0, verdict_mix_meas={"ALLOW": 20})
                        if r is not None:
                            lt = int((late or {}).get((c, rnd), 0.1) * 1e6)
                            res.update(reg_req_meas=22, query_rows_meas=20, counts_post={"e040": {
                                "queries_per_call": {"1": 20}, "verifies_per_call": {"1": 20},
                                "defers_per_call": {"1": 20}, "req_idx": list(range(22))}},
                                relay_rows=[[0, i, r, "", 0, 0, r * 10**6 + lt, r * 10**6, 0, 0, 0, lt] for i in range(22)])
                    with open(os.path.join(t, "blocks", tag(bid, c, a) + ".json"), "w") as fh:
                        json.dump(res, fh)
            acc, h = aggregate(cfg, t, 10, log=lambda m: None)
            return dict(acc), {(x[0], x[1]): x[2] for x in h}

    L = {"D": 100, "PT": 200, "PG": 220, "PA0": 400, "PA10": 1400, "PA50": 5400, "PH0": 410, "PH10": 1410, "PH50": 5410}
    acc, h = scenario(L)
    assert h == {("valid", "H26"): "supported", ("valid", "H27"): "supported", ("all", "H26"): "supported",
                 ("all", "H27"): "supported"}, h
    assert acc["violations"] == 0 and acc["first_ok"] == 90 and acc["not_run"] == 0, acc
    _a, h = scenario(dict(L, PA0=230))
    assert h[("valid", "H26")] == "rejected"
    _a, h = scenario(dict(L, PH50=3000))
    assert h[("valid", "H27")] == "rejected"
    acc, h = scenario(dict(L, PH50=3000), late={("PH50", r): 3.0 for r in range(1, 11)})
    assert h[("valid", "H27")] == "undecidable" and h[("all", "H27")] == "rejected" and acc["invalid_timer_first"] == 10
    acc, h = scenario(L, fail={("PA0", 2)}, drop={("D", 10)})
    assert acc["first_failed"] == 1 and acc["retries"] == 1 and acc["not_run"] == 1 and ("valid_retry", "H26") in h
    print("selftest ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--out")
    g.add_argument("--compare", nargs=2)
    g.add_argument("--selftest", action="store_true")
    ap.add_argument("--rounds", type=int, default=10)
    a = ap.parse_args()
    if a.selftest:
        selftest()
    elif a.compare:
        for r in compare(*a.compare):
            print(r)
    else:
        aggregate(load_cfg(), a.out, a.rounds)
    sys.exit(0)
