# -*- coding: utf-8 -*-
"""E36 part S analysis (01_B10_사전등록.md v1, 5절 checks, 6절 H15 and paired bootstrap, 7-1 table S10a).
Called by run_s.py after the runs; reads nothing but the run rows and the E18 results.csv (R-36-S)."""
import os
import random

import common36 as C

INV_EXCLUDE = {"rev0", "bytes_c1_warm", "bytes_c2_warm", "bytes_c3_warm", "bytes_c4_warm", "bytes_c5_warm", "bytes_warm",
               "bytes_all", "ver_bytes_warm", "bytes_ec0_warm", "i36_2_ok", "i36_2_pred_bytes_warm"}
KEYS4 = ("delay", "cell", "method", "seed")


def analyse(cfg, out, cols, rows, rows2, cells, seeds, cell_cp, log, P):
    import numpy as np
    S = cfg["S"]
    ix = {c: i for i, c in enumerate(cols)}
    g = lambda r, c: r[ix[c]]  # noqa: E731
    gi = lambda r, c: int(r[ix[c]])  # noqa: E731
    ok = [r for r in rows if g(r, "status") == "ok"]
    checks = []

    def add(name, n, p, note=""):
        checks.append({"check": name, "n": n, "pass": p, "ok": int(n == p and n > 0), "note": note})

    # ---------------- R-36-S: rev0 = 0 rows = E18 part S (seq) / part X chain (crn), all existing columns but 'part'
    e18 = {}
    import csv
    with open(P(S["files"]["e018_results"]), encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        e18cols = rd.fieldnames
        for r in rd:
            if r["model"] == "chain" and r["method"] in ("P_fix", "e") and \
                    ((r["part"] == "S" and r["delay"] == "seq") or (r["part"] == "X" and r["delay"] == "crn")):
                e18[(r["delay"], r["cell"], r["method"], r["seed"])] = r
    cmp_cols = [c for c in e18cols if c != "part"]
    n = p = 0
    bad = []
    for r in rows:
        if g(r, "rev0") != "0":
            continue
        n += 1
        ref = e18.get((g(r, "delay"), g(r, "cell"), g(r, "method"), g(r, "seed")))
        if ref is not None and all(ref[c] == g(r, c) for c in cmp_cols):
            p += 1
        elif len(bad) < 5:
            bad.append("%s/%s/%s/%s %s" % (g(r, "delay"), g(r, "cell"), g(r, "method"), g(r, "seed"),
                                           "missing" if ref is None else ",".join(c for c in cmp_cols if ref[c] != g(r, c))))
    add("R-36-S rev0=0 rows = E018 results.csv S(seq)/X(chain,crn) same key, all columns except part", n, p,
        "; ".join(bad))
    # ---------------- I-36-1: decisions / requests / times identical across rev0
    inv_cols = [c for c in cols if c not in INV_EXCLUDE and c not in ("status", "attempt")]
    grp = {}
    for r in ok:
        grp.setdefault(tuple(g(r, k) for k in KEYS4), {})[g(r, "rev0")] = r
    n = p = 0
    bad = []
    for key, d in grp.items():
        base = d.get("0")
        for r0, r in d.items():
            if r0 == "0":
                continue
            n += 1
            if base is not None and all(g(base, c) == g(r, c) for c in inv_cols if c != "rev0"):
                p += 1
            elif len(bad) < 5:
                bad.append("/".join(key) + " rev0 " + r0)
    add("I-36-1 rev0>0 rows = rev0=0 row on all decision/request/time columns (%d columns)" % len(inv_cols), n, p,
        "; ".join(bad))
    # ---------------- I-36-2
    rr = [r for r in ok if g(r, "rev0") != "0"]
    add("I-36-2 bytes(rev0) per response kind = prediction from the rev0=0 run's keys + 4-1 table", len(rr),
        sum(1 for r in rr if g(r, "i36_2_ok") == "1"))
    # ---------------- I-36-3
    n = p = 0
    for r in ok:
        cp = cell_cp[g(r, "cell")]
        n += 1
        p += int(gi(r, "N1_run") <= cp["L"] + cp["d"] - 2)
    add("I-36-3 N1_run <= L + d - 2 (theta = 0) every run", n, p)
    # ---------------- verification count consistency (observation)
    add("obs ver_n_warm = v_total (verified-body counter aligned with Sim.ver)", len(ok),
        sum(1 for r in ok if g(r, "ver_n_eq_v_total") == "1"))
    # ---------------- 결정성 점검
    t1 = C.csv_text_rows(cols, [r for r in rows if int(g(r, "seed")) <= S["d36_seeds_to"]])
    t2 = C.csv_text_rows(cols, rows2)
    add("결정성 점검 part S seeds 1-%d second pass: rows byte-identical (sha256 %s / %s)" % (
        S["d36_seeds_to"], C.sha_bytes(t1.encode())[:16], C.sha_bytes(t2.encode())[:16]),
        1, int(t1 == t2))
    planned = len(cells) * len(S["methods"]) * len(S["delays"]) * len(cfg["rev0"]) * len(seeds)
    acct = {"planned": planned, "first_ok": len(ok),
            "first_fail": sum(1 for r in rows if g(r, "status") == "first_fail"),
            "retry_ok": sum(1 for r in rows if g(r, "status") == "retry_ok"),
            "retry_fail": sum(1 for r in rows if g(r, "status") == "retry_fail")}
    add("accounting: first-attempt ok = planned", planned, len(ok))
    valid = all(c["ok"] for c in checks)
    C.write_text(os.path.join(out, "checks.csv"), C.csv_text(["check", "n", "pass", "ok", "note"], checks))
    for c in checks:
        log("check %-110s n %7d pass %7d ok %d %s" % (c["check"], c["n"], c["pass"], c["ok"], c["note"][:200]))
    log("accounting %s" % acct)

    # ---------------- summary per (delay, cell, rev0, method)
    agg = {}
    num = ["calls", "bytes_warm", "epochs", "q_total", "v_total", "ver_bytes_warm", "bytes_ec0_warm", "n_ec0_warm",
           "range_all", "normal_err", "normal", "held", "normal_err_timeout"] + \
          ["req_c%d_warm" % c for c in (1, 2, 3, 4, 5)] + ["bytes_c%d_warm" % c for c in (1, 2, 3, 4, 5)]
    for r in ok:
        k = (g(r, "delay"), g(r, "cell"), int(g(r, "rev0")), g(r, "method"))
        a = agg.get(k)
        if a is None:
            a = agg[k] = {c: 0 for c in num}
            a["runs"] = 0; a["N1"] = 0
        a["runs"] += 1
        for c in num:
            a[c] += gi(r, c)
        a["N1"] = max(a["N1"], gi(r, "N1_run"))
    summ = []
    for dl in S["delays"]:
        for c in cells:
            for r0 in cfg["rev0"]:
                for m in S["methods"]:
                    a = agg.get((dl, c, r0, m))
                    if a is None:
                        continue
                    cl = a["calls"]
                    s = {"delay": dl, "cell": c, "late_max_mult": cell_cp[c]["late_max_mult"], "rev0": r0, "method": m,
                         "runs": a["runs"], "calls": cl,
                         "bytes_per1000": 1000.0 * a["bytes_warm"] / cl,
                         "bytes_per_hostepoch": a["bytes_warm"] / (a["epochs"] * 10.0),
                         "bytes_ec0_per1000": 1000.0 * a["bytes_ec0_warm"] / cl,
                         "bytes_ec0_share": a["bytes_ec0_warm"] / a["bytes_warm"] if a["bytes_warm"] else 0.0,
                         "n_ec0_responses": a["n_ec0_warm"],
                         "req_periodic_cert_per1000": 1000.0 * a["req_c1_warm"] / cl,
                         "req_latest_cert_per1000": 1000.0 * a["req_c2_warm"] / cl,
                         "req_range_per1000": 1000.0 * a["req_c3_warm"] / cl,
                         "req_list_per1000": 1000.0 * (a["req_c4_warm"] + a["req_c5_warm"]) / cl,
                         "req_total_per1000": 1000.0 * sum(a["req_c%d_warm" % x] for x in (1, 2, 3, 4, 5)) / cl,
                         "bytes_periodic_cert_per1000": 1000.0 * a["bytes_c1_warm"] / cl,
                         "bytes_latest_cert_per1000": 1000.0 * a["bytes_c2_warm"] / cl,
                         "bytes_range_per1000": 1000.0 * a["bytes_c3_warm"] / cl,
                         "bytes_list_per1000": 1000.0 * (a["bytes_c4_warm"] + a["bytes_c5_warm"]) / cl,
                         "N3_per1000": 1000.0 * (a["q_total"] + a["v_total"]) / cl,
                         "ver_bytes_per1000": 1000.0 * a["ver_bytes_warm"] / cl,
                         "catchup_per_run": a["range_all"] / a["runs"],
                         "N1_max": a["N1"], "N2": a["normal_err"] / a["normal"] if a["normal"] else None,
                         "N2_num": a["normal_err"], "N2_den": a["normal"], "held": a["held"],
                         "timeout_normal": a["normal_err_timeout"]}
                    summ.append(s)
    scols = list(summ[0].keys())
    C.write_text(os.path.join(out, "summary.csv"), C.csv_text(scols, [{k: C.fmt(v) for k, v in s.items()} for s in summ]))
    sm = {(s["delay"], s["cell"], s["rev0"], s["method"]): s for s in summ}

    # ---------------- per-seed arrays and bootstrap (6절; E18 K-10 matrix)
    BS = S["bootstrap"]
    sidx = {sd: i for i, sd in enumerate(seeds)}
    nS = len(seeds)
    brng = random.Random(BS["seed"])
    Cm = np.zeros((BS["resamples"], nS), dtype=np.int64)
    for b in range(BS["resamples"]):
        for _ in range(nS):
            Cm[b, brng.randrange(nS)] += 1
    e2, e3 = S["eps2"], S["eps3"]
    per = {}
    for r in ok:
        k = (g(r, "delay"), g(r, "cell"), int(g(r, "rev0")), g(r, "method"))
        a = per.get(k)
        if a is None:
            a = per[k] = np.zeros((nS, 6), dtype=np.int64)
        a[sidx[int(g(r, "seed"))]] = [gi(r, "normal_err"), gi(r, "normal"), gi(r, "q_total") + gi(r, "v_total"),
                                      gi(r, "calls"), sum(gi(r, "req_c%d_warm" % x) for x in (1, 2, 3, 4, 5)),
                                      gi(r, "bytes_warm")]

    def cls(lo, eps):
        return "높다" if lo > eps else "미결정"

    ratio_rows, pair_rows = [], []
    viol = []
    for dl in S["delays"]:
        for c in cells:
            for r0 in cfg["rev0"]:
                A = per.get((dl, c, r0, "P_fix")); B = per.get((dl, c, r0, "e"))
                sa, sb = sm.get((dl, c, r0, "P_fix")), sm.get((dl, c, r0, "e"))
                if A is None or B is None or sa is None or sb is None:
                    continue
                ratio = sa["bytes_per1000"] / sb["bytes_per1000"]
                seed_ratio = (A[:, 5] / A[:, 3]) / (B[:, 5] / B[:, 3])
                ratio_rows.append({"delay": dl, "cell": c, "rev0": r0, "bytes_per1000_chain": sa["bytes_per1000"],
                                   "bytes_per1000_e": sb["bytes_per1000"], "ratio_bytes": ratio,
                                   "ratio_seed_max": float(seed_ratio.max()), "ratio_seed_min": float(seed_ratio.min()),
                                   "bytes_ec0_share_chain": sa["bytes_ec0_share"],
                                   "bytes_ec0_per1000_chain": sa["bytes_ec0_per1000"],
                                   "ver_bytes_ratio": (sa["ver_bytes_per1000"] / sb["ver_bytes_per1000"])
                                   if sb["ver_bytes_per1000"] else None})
                if r0 > 0 and ratio > S["h15_threshold"]:
                    viol.append("%s/%s/%d=%.6f" % (c, dl, r0, ratio))
                SA, SB = Cm @ A, Cm @ B
                tA, tB = A.sum(axis=0), B.sum(axis=0)
                n2a, n2b = tA[0] / tA[1], tB[0] / tB[1]
                d2lo, d2hi = np.percentile(SA[:, 0] / SA[:, 1] - SB[:, 0] / SB[:, 1], BS["ci_pct"])
                n3a, n3b = 1000.0 * tA[2] / tA[3], 1000.0 * tB[2] / tB[3]
                r3lo, r3hi = np.percentile((SA[:, 2] / SA[:, 3]) / (SB[:, 2] / SB[:, 3]) - 1.0, BS["ci_pct"])
                qa, qb = 1000.0 * tA[4] / tA[3], 1000.0 * tB[4] / tB[3]
                rqlo, rqhi = np.percentile((SA[:, 4] / SA[:, 3]) / (SB[:, 4] / SB[:, 3]) - 1.0, BS["ci_pct"])
                pair_rows.append({"delay": dl, "cell": c, "rev0": r0,
                                  "N2_chain": n2a, "N2_e": n2b, "N2_diff": n2a - n2b, "N2_diff_lo": float(d2lo),
                                  "N2_diff_hi": float(d2hi), "N2_class": cls(d2lo, e2),
                                  "N3_chain": n3a, "N3_e": n3b, "N3_rel": n3a / n3b - 1.0, "N3_rel_lo": float(r3lo),
                                  "N3_rel_hi": float(r3hi), "N3_class": cls(r3lo, e3),
                                  "req_chain": qa, "req_e": qb, "req_rel": qa / qb - 1.0, "req_rel_lo": float(rqlo),
                                  "req_rel_hi": float(rqhi), "req_class": cls(rqlo, e3),
                                  "held_chain": int(tA[1] * 0 + sa["held"]), "held_e": int(sb["held"]),
                                  "N1_max_chain": sa["N1_max"], "N1_max_e": sb["N1_max"],
                                  "note": "no multiple-comparison correction"})
    C.write_text(os.path.join(out, "ratio.csv"), C.csv_text(list(ratio_rows[0].keys()),
                                                            [{k: C.fmt(v) for k, v in x.items()} for x in ratio_rows]))
    C.write_text(os.path.join(out, "pair_ci.csv"), C.csv_text(list(pair_rows[0].keys()),
                                                              [{k: C.fmt(v) for k, v in x.items()} for x in pair_rows]))
    # ---------------- figure data (7-2: x = rev0, y = bytes_per1000, 48-cell min-max band)
    fig = []
    for dl in S["delays"]:
        for r0 in cfg["rev0"]:
            xs = [x for x in ratio_rows if x["delay"] == dl and x["rev0"] == r0]
            fig.append({"delay": dl, "rev0": r0, "chain_min": min(x["bytes_per1000_chain"] for x in xs),
                        "chain_max": max(x["bytes_per1000_chain"] for x in xs),
                        "e_min": min(x["bytes_per1000_e"] for x in xs), "e_max": max(x["bytes_per1000_e"] for x in xs),
                        "ratio_min": min(x["ratio_bytes"] for x in xs), "ratio_max": max(x["ratio_bytes"] for x in xs),
                        "cells": len(xs)})
    C.write_text(os.path.join(out, "fig_bytes_rev0.csv"), C.csv_text(list(fig[0].keys()),
                                                                     [{k: C.fmt(v) for k, v in x.items()} for x in fig]))
    for f in fig:
        log("fig %s rev0 %6d chain %.1f-%.1f  e %.1f-%.1f  ratio %.6f-%.6f (%d cells)" % (
            f["delay"], f["rev0"], f["chain_min"], f["chain_max"], f["e_min"], f["e_max"], f["ratio_min"],
            f["ratio_max"], f["cells"]))
    # ---------------- H15
    n_cmp = sum(1 for x in ratio_rows if x["rev0"] > 0)
    if not valid:
        h15 = "무효"
    else:
        h15 = "성립" if (not viol and n_cmp == 3 * 2 * len(cells)) else "기각"
    rmax = max((x["ratio_bytes"] for x in ratio_rows if x["rev0"] > 0), default=None)
    rmin = min((x["ratio_bytes"] for x in ratio_rows if x["rev0"] > 0), default=None)
    smax = max((x["ratio_seed_max"] for x in ratio_rows if x["rev0"] > 0), default=None)
    verd = [{"line": "invalid (5절)", "result": "valid" if valid else "INVALID",
             "basis": "checks.csv ok column: %s" % ",".join(str(c["ok"]) for c in checks)},
            {"line": "H15 ratio_bytes <= 0.1 in every (cell, rev0 >= 10^3, delay model)", "result": h15,
             "basis": "ratio.csv ratio_bytes over %d (cell, delay, rev0>0) rows: min %s max %s; rows > 0.1: %s; "
                      "seed-level max (report only) %s" % (n_cmp, C.fmt(rmin), C.fmt(rmax), ";".join(viol) or "none",
                                                           C.fmt(smax))}]
    # always-reported lines (7-2 item 3): N2 / requests chain vs (e) by delay model (rev0 = 0; identical across rev0
    # if I-36-1 holds)
    for dl in S["delays"]:
        xs = [x for x in pair_rows if x["delay"] == dl and x["rev0"] == 0]
        verd.append({"line": "pair %s N2: chain point > e" % dl, "result": "%d/%d cells" % (
            sum(1 for x in xs if x["N2_diff"] > 0), len(xs)),
            "basis": "max N2_diff %s; class 높다 %d; pair_ci.csv rev0 0" % (
                C.fmt(max(x["N2_diff"] for x in xs)), sum(1 for x in xs if x["N2_class"] == "높다"))})
        verd.append({"line": "pair %s requests: chain point > e" % dl, "result": "%d/%d cells" % (
            sum(1 for x in xs if x["req_rel"] > 0), len(xs)),
            "basis": "max req_rel %s; class 높다 %d" % (C.fmt(max(x["req_rel"] for x in xs)),
                                                      sum(1 for x in xs if x["req_class"] == "높다"))})
        verd.append({"line": "pair %s N3: chain point > e" % dl, "result": "%d/%d cells" % (
            sum(1 for x in xs if x["N3_rel"] > 0), len(xs)),
            "basis": "max N3_rel %s; class 높다 %d" % (C.fmt(max(x["N3_rel"] for x in xs)),
                                                     sum(1 for x in xs if x["N3_class"] == "높다"))})
        xs0 = [x for x in ratio_rows if x["delay"] == dl and x["rev0"] == 0]
        verd.append({"line": " %s rev0 = 0: chain bytes > e" % dl,
                     "result": "%d/%d cells" % (sum(1 for x in xs0 if x["ratio_bytes"] > 1), len(xs0)),
                     "basis": "ratio.csv rev0 0 ratio_bytes min %s max %s" % (
                         C.fmt(min(x["ratio_bytes"] for x in xs0)), C.fmt(max(x["ratio_bytes"] for x in xs0)))})
    C.write_text(os.path.join(out, "verdicts.csv"), C.csv_text(["line", "result", "basis"], verd))
    for v in verd:
        log("verdict %s: %s (%s)" % (v["line"], v["result"], v["basis"]))
    C.write_text(os.path.join(out, "status.json"), __import__("json").dumps(
        {"valid": valid, "H15": h15, "accounting": acct, "checks": checks}, ensure_ascii=False, indent=1, sort_keys=True))
