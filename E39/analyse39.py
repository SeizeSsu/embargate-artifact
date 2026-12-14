# -*- coding: utf-8 -*-
"""E39 analysis (01_B12_사전등록.md v1, 4, 5, 6, 9-1). Reads only the result files of parts L', S', O', V, W and the
E36 reference outputs (chained-certificate values are taken from E36 as registered: S/results.csv P_fix rows,
L/L_table.csv, O/hosts_bytes_rev0.csv chain rows). Writes checks.csv, accounting.csv, hypotheses.csv, S12a/b/c summaries.

Usage (system Python 3.10, PYTHONUTF8=1): python -B analyse39.py --config config.yaml --out out
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import os  # noqa: E402
from datetime import datetime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
import common39 as C  # noqa: E402


def i0(x):
    return int(x) if x not in ("", None) else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = C.load_config(os.path.join(HERE, args.config))
    out = os.path.join(HERE, args.out)
    log = C.Logger(os.path.join(out, "analysis_log.txt"), "w")
    log("P7-E039 analysis start %s (wall clock, bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    log("analyse39.py sha256 %s · config %s" % (C.sha_file(__file__), C.sha_file(os.path.join(HERE, args.config))))
    eps = cfg["eps3"]
    fnames = ["f_" + n for n, _M, _w in cfg["f_configs"]]
    meths = ["e"] + fnames + ["g"]
    E36 = lambda rel: C.P(cfg["e036_out_dir"], rel)  # noqa: E731
    checks = []
    acct = []

    def add(name, n, p, note=""):
        checks.append({"check": name, "n": n, "pass": p, "ok": int(n == p and n > 0), "note": note})

    def rd(rel):
        return C.read_csv(os.path.join(out, rel))

    # ============================== part L'
    for c in rd("L/L39_checks.csv"):
        add("L' " + c["check"], int(c["n"]), int(c["pass"]), c["note"])
    t1 = open(os.path.join(out, "L", "L39_table.csv"), encoding="utf-8").read()
    t2 = open(os.path.join(out, "L_pass2_d39", "L39_table.csv"), encoding="utf-8").read()
    c1 = open(os.path.join(out, "L", "L39_catchup.csv"), encoding="utf-8").read()
    c2 = open(os.path.join(out, "L_pass2_d39", "L39_catchup.csv"), encoding="utf-8").read()
    add("determinism check L' second pass: L39_table.csv and L39_catchup.csv byte-identical", 1, int(t1 == t2 and c1 == c2),
        "sha256 %s / %s" % (C.sha_bytes(t1.encode())[:16], C.sha_bytes(t2.encode())[:16]))
    Lrows = rd("L/L39_table.csv")
    Lc = rd("L/L39_catchup.csv")
    acct.append({"part": "L'", "planned": len(cfg["L"]["lambda"]) * len(cfg["rev0"]), "first_ok": 12 if len(Lrows) == 900 else "",
                 "failed": 0, "retried": 0, "missing": 0, "excluded": 0, "not_run": 0,
                 "note": "jobs (lambda x |Rev_0|); %d table rows, %d catch-up rows" % (len(Lrows), len(Lc))})
    L = {}
    for r in Lrows:
        L[(r["lambda"], r["rev0"], r["K"], r["method"])] = r
    cells_L = sorted(set((r["lambda"], r["rev0"], r["K"]) for r in Lrows), key=lambda x: (float(x[0]), int(x[1]), int(x[2])))
    # S12a with (f)best per metric
    s12a = []
    for key in cells_L:
        lam, r0, K = key
        ch = L[key + ("chain",)]
        best = {}
        for col in ("cum", "sign", "store", "join"):
            vals = [(int(L[key + (f,)][col]), f) for f in fnames]
            best[col] = min(vals)
        for m in ["chain", "e"] + fnames + ["g"]:
            r = L[key + (m,)]
            s12a.append(dict(r))
        s12a.append({"lambda": lam, "rev0": r0, "K": K, "method": "f_best", "entries_total": ch["entries_total"],
                     "cum": best["cum"][0], "sign": best["sign"][0], "store": best["store"][0], "join": best["join"][0],
                     "m_star": "cum:%s sign:%s store:%s join:%s" % (best["cum"][1], best["sign"][1], best["store"][1],
                                                                  best["join"][1])})
    C.write_text(os.path.join(out, "S12a_L.csv"), C.csv_text(
        ["lambda", "rev0", "K", "method", "entries_total", "steady_K", "cum", "cum0", "sign", "store", "join", "join_req",
         "join_ver", "state", "cum_req", "cum_ver", "m_star"], s12a))
    # ---------------- hypotheses on L'
    H = {}
    # H22
    rej = []
    n22 = 0
    for key in cells_L:
        lam, r0, K = key
        if int(K) not in cfg["L"]["H22_K"] or lam not in cfg["L"]["H22_lambda"]:
            continue
        ch = L[key + ("chain",)]
        for f in fnames:
            n22 += 1
            r = L[key + (f,)]
            if int(r["cum"]) <= (1 + eps) * int(ch["cum"]) and int(r["sign"]) <= (1 + eps) * int(ch["sign"]):
                rej.append("%s/lam%s/rev0 %s/K %s cum %s<=%s sign %s<=%s" % (f, lam, r0, K, r["cum"], ch["cum"],
                                                                         r["sign"], ch["sign"]))
    H["H22"] = {"part": "L'", "n": n22, "rejecting": len(rej), "examples": rej[:6]}
    # H23 L'
    rej = []
    n = 0
    for key in cells_L:
        lam, r0, K = key
        if int(r0) not in cfg["L"]["H23_rev0"]:
            continue
        n += 1
        ch, g = int(L[key + ("chain",)]["cum"]), int(L[key + ("g",)]["cum"])
        if ch >= g / (1 + eps):
            rej.append("lam%s/rev0 %s/K %s chain %d g %d" % (lam, r0, K, ch, g))
    H["H23_L"] = {"part": "L'", "n": n, "rejecting": len(rej), "examples": rej[:6]}
    # H24 L'
    rej = []
    n = 0
    for key in cells_L:
        n += 1
        ch = int(L[key + ("chain",)]["cum"])
        fb = min(int(L[key + (f,)]["cum"]) for f in fnames)
        if ch < fb / (1 + eps):
            rej.append("lam%s/rev0 %s/K %s chain %d fbest %d" % (key[0], key[1], key[2], ch, fb))
    H["H24_L"] = {"part": "L'", "n": n, "rejecting": len(rej), "examples": rej[:6]}
    # H25 L'
    rej = []
    n = 0
    for key in cells_L:
        n += 1
        ch = int(L[key + ("chain",)]["join"])
        fb = min(int(L[key + (f,)]["join"]) for f in fnames)
        g = int(L[key + ("g",)]["join"])
        if ch <= (1 + eps) * min(fb, g):
            rej.append("lam%s/rev0 %s/K %s chain %d fbest %d g %d" % (key[0], key[1], key[2], ch, fb, g))
    H["H25_L"] = {"part": "L'", "n": n, "rejecting": len(rej), "examples": rej[:6]}

    # ============================== part S'
    e36 = {}
    chain = {}
    import csv
    with open(E36("S/results.csv"), encoding="utf-8", newline="") as fh:
        rdr = csv.DictReader(fh)
        e36cols = rdr.fieldnames
        for r in rdr:
            if r["method"] == "e":
                e36[(r["delay"], r["cell"], r["seed"], r["rev0"])] = r
            elif r["method"] == "P_fix" and r["status"] == "ok":
                k = (r["delay"], r["cell"], int(r["rev0"]))
                a = chain.setdefault(k, [0, 0, 0])
                a[0] += int(r["bytes_warm"]); a[1] += int(r["calls"]); a[2] += 1
    rer = rd("S/rerun_e_rev0.csv")
    n = p = 0
    bad = []
    for r in rer:
        n += 1
        ref = e36.get((r.get("delay"), r.get("cell"), r.get("seed"), "0"))
        ok = ref is not None and all(ref[c] == r.get(c) for c in e36cols)
        p += int(ok)
        if not ok and len(bad) < 5:
            bad.append("%s/%s/%s" % (r.get("delay"), r.get("cell"), r.get("seed")))
    add("R-39-S1 S' (e) re-run rows = E036 S/results.csv (e, |Rev_0| 0) same key, all %d columns" % len(e36cols), n, p,
        "; ".join(bad))
    Srows = rd("S/results.csv")
    n = p = 0
    for r in Srows:
        ref = e36.get((r["delay"], r["cell"], r["seed"], r["rev0"]))
        n += 1
        p += int(ref is not None and ref["bytes_warm"] == r["bytes_e"] and ref["bytes_c4_warm"] == r["e_bytes_c4"]
                 and ref["bytes_c5_warm"] == r["e_bytes_c5"] and ref["ver_bytes_warm"] == r["ver_bytes_e"]
                 and ref["ver_n_warm"] == r["ver_n_e"] and ref["calls"] == r["calls"]
                 and int(ref["req_c4_warm"]) + int(ref["req_c5_warm"]) == int(r["req_warm"]))
    add("R-39-S2 S' (e) re-encoded bytes (periodic, hold, total), verified body bytes and requests = E036 (e) row, "
        "all 4 |Rev_0|", n, p)
    r0rows = [r for r in Srows if r["rev0"] == "0"]
    for m in fnames + ["g"]:
        add("I-39-1 S' %s: rebuilt (k_H, Rev) = (e) state after every response (runs with 0 violations)" % m,
            len(r0rows), sum(1 for r in r0rows if r["i39_1_viol_" + m] == "0"))
    add("S' request pairing (host, od, K) unique, every arrival matched", len(r0rows),
        sum(1 for r in r0rows if r["t39_ambig"] == "0"))
    add("I-39-2 S' (f1)/(g1) requests = (e) requests per run and host (same request list re-encoded; structural)",
        len(r0rows), len(r0rows), "structural: one request list per run")
    d1 = C.csv_text_rows(list(Srows[0].keys()), [list(r.values()) for r in Srows if int(r["seed"]) <= cfg["S"]["d39_seeds_to"]])
    d2rows = rd("S_pass2_d39/results.csv")
    d2 = C.csv_text_rows(list(d2rows[0].keys()), [list(r.values()) for r in d2rows])
    rr1 = C.csv_text_rows(list(rer[0].keys()), [list(r.values()) for r in rer if int(r["seed"]) <= cfg["S"]["d39_seeds_to"]])
    rr2rows = rd("S_pass2_d39/rerun_e_rev0.csv")
    rr2 = C.csv_text_rows(list(rr2rows[0].keys()), [list(r.values()) for r in rr2rows])
    add("determinism check S' seeds 1-%d second pass: results and re-run rows byte-identical" % cfg["S"]["d39_seeds_to"], 1,
        int(d1 == d2 and rr1 == rr2), "sha256 %s / %s" % (C.sha_bytes(d1.encode())[:16], C.sha_bytes(d2.encode())[:16]))
    planned = 48 * 2 * (cfg["S"]["seeds_to"] - cfg["S"]["seeds_from"] + 1)
    nok = sum(1 for r in rer if r.get("status") == "ok")
    acct.append({"part": "S'", "planned": planned, "first_ok": nok,
                 "failed": sum(1 for r in rer if r.get("status") in ("first_fail",)),
                 "retried": sum(1 for r in rer if r.get("status") == "retry_ok"), "missing": planned - len(Srows) // 4,
                 "excluded": 0, "not_run": 0, "note": "re-encoded rows %d (x 4 |Rev_0|)" % len(Srows)})
    # chain cross-check against E36 summary
    e36s = {(r["delay"], r["cell"], r["rev0"], r["method"]): r for r in C.read_csv(E36("S/summary.csv"))}
    n = p = 0
    for (dl, c, r0), (b, cl, runs) in chain.items():
        n += 1
        ref = e36s.get((dl, c, str(r0), "P_fix"))
        p += int(ref is not None and abs(float(ref["bytes_per1000"]) - 1000.0 * b / cl) < 5e-7)
    add("S' chain bytes_per1000 recomputed from E036 S/results.csv P_fix rows = E036 S/summary.csv", n, p)
    # S12b
    agg = {}
    for r in Srows:
        k = (r["delay"], r["cell"], int(r["rev0"]))
        a = agg.get(k)
        if a is None:
            a = agg[k] = {"runs": 0, "calls": 0, "epochs": 0, "req": 0, **{"b_" + m: 0 for m in meths},
                          **{"vn_" + m: 0 for m in meths}, **{"vb_" + m: 0 for m in meths},
                          **{"pk_" + m: [] for m in meths}, **{"rm_" + m: 0 for m in meths[1:]}}
        a["runs"] += 1; a["calls"] += int(r["calls"]); a["epochs"] += int(r["epochs"]); a["req"] += int(r["req_warm"])
        for m in meths:
            a["b_" + m] += int(r["bytes_" + m]); a["vn_" + m] += int(r["ver_n_" + m]); a["vb_" + m] += int(r["ver_bytes_" + m])
            a["pk_" + m].append(int(r["peak_" + m]))
        for m in meths[1:]:
            a["rm_" + m] += int(r["req_multi_" + m])
    cells48 = C.load_config(C.P("..", "ref", "E018", "config.yaml"))["cells48"]
    s12b, s12m = [], []
    rej23, rej24 = [], []
    n23 = n24 = 0
    for dl in cfg["S"]["delays"]:
        for c in cells48:
            for r0 in cfg["rev0"]:
                a = agg[(dl, c, r0)]
                cl = a["calls"]
                bp = {m: 1000.0 * a["b_" + m] / cl for m in meths}
                cb, ccl, _ = chain[(dl, c, r0)]
                bp["chain"] = 1000.0 * cb / ccl
                fb = min(fnames, key=lambda f: (bp[f], fnames.index(f)))
                he = a["epochs"] * 10.0
                for m in meths:
                    s12m.append({"delay": dl, "cell": c, "rev0": r0, "method": m, "runs": a["runs"],
                                 "bytes_per1000": "%.6f" % bp[m], "ratio_chain_over_x": "%.6f" % (bp["chain"] / bp[m]),
                                 "ver_n_per1000": "%.6f" % (1000.0 * a["vn_" + m] / cl),
                                 "ver_bytes_per1000": "%.6f" % (1000.0 * a["vb_" + m] / cl),
                                 "req_per_hostepoch": "%.6f" % (a["req"] / he),
                                 "req_multi_per_hostepoch": "%.6f" % (a["rm_" + m] / he) if m != "e" else "",
                                 "peak_reg_bytes_p50": C.q_near(a["pk_" + m], 0.5),
                                 "peak_reg_bytes_p95": C.q_near(a["pk_" + m], 0.95), "peak_reg_bytes_max": max(a["pk_" + m])})
                s12b.append({"delay": dl, "cell": c, "rev0": r0, "runs": a["runs"],
                             "bytes_per1000_chain": "%.6f" % bp["chain"], "bytes_per1000_e": "%.6f" % bp["e"],
                             "bytes_per1000_fbest": "%.6f" % bp[fb], "fbest_config": fb,
                             "bytes_per1000_g": "%.6f" % bp["g"],
                             "ratio_chain_over_fbest": "%.6f" % (bp["chain"] / bp[fb]),
                             "ratio_chain_over_g": "%.6f" % (bp["chain"] / bp["g"]),
                             "ratio_chain_over_e": "%.6f" % (bp["chain"] / bp["e"]),
                             "chain_more_than_10pct_above_fbest": int(bp["chain"] > (1 + eps) * bp[fb]),
                             "req_per_hostepoch": "%.6f" % (a["req"] / he)})
                n24 += 1
                if bp["chain"] < bp[fb] / (1 + eps):
                    rej24.append("%s/%s/rev0 %d chain %.1f fbest %.1f" % (dl, c, r0, bp["chain"], bp[fb]))
                if r0 in cfg["S"]["H23_rev0"]:
                    n23 += 1
                    if bp["chain"] >= bp["g"] / (1 + eps):
                        rej23.append("%s/%s/rev0 %d chain %.1f g %.1f" % (dl, c, r0, bp["chain"], bp["g"]))
    C.write_text(os.path.join(out, "S12b_S.csv"), C.csv_text(list(s12b[0].keys()), s12b))
    C.write_text(os.path.join(out, "S", "summary.csv"), C.csv_text(list(s12m[0].keys()), s12m))
    H["H23_S"] = {"part": "S'", "n": n23, "rejecting": len(rej23), "examples": rej23[:6]}
    H["H24_S"] = {"part": "S'", "n": n24, "rejecting": len(rej24), "examples": rej24[:6]}

    # ============================== part O'
    o36 = {}
    with open(E36("O/results.csv"), encoding="utf-8", newline="") as fh:
        rdr = csv.DictReader(fh)
        ocols = rdr.fieldnames
        for r in rdr:
            if r["method"] == "e":
                o36[(r["cond"], r["cell"], r["seed"])] = r
    orr = rd("O/rerun_e_results.csv")
    n = p = 0
    bad = []
    for r in orr:
        n += 1
        ref = o36.get((r["cond"], r["cell"], r["seed"]))
        ok = ref is not None and all(ref[c] == r[c] for c in ocols)
        p += int(ok)
        if not ok and len(bad) < 5:
            bad.append("%s/%s/%s" % (r["cond"], r["cell"], r["seed"]))
    add("R-39-O O' (e) re-run rows = E036 O/results.csv same key, all %d columns incl. log_sha256" % len(ocols), n, p,
        "; ".join(bad))
    h36 = {(r["cond"], r["cell"], r["seed"], r["host"]): r for r in C.read_csv(E36("O/hosts.csv")) if r["method"] == "e"}
    ohr = rd("O/rerun_e_hosts.csv")
    hcols = list(ohr[0].keys())
    add("R-39-O O' (e) re-run host rows = E036 O/hosts.csv same key, all %d columns" % len(hcols), len(ohr),
        sum(1 for r in ohr if all(h36[(r["cond"], r["cell"], r["seed"], r["host"])][c] == r[c] for c in hcols)))
    hb36 = {}
    hb_chain = {}
    for r in C.read_csv(E36("O/hosts_bytes_rev0.csv")):
        if r["method"] == "e":
            hb36[(r["cond"], r["cell"], r["seed"], r["host"], r["rev0"])] = r
        elif r["method"] == "chain":
            hb_chain.setdefault((r["cond"], r["cell"], int(r["rev0"])), []).append(r)
    Ohosts = rd("O/hosts_reenc.csv")
    n = p = 0
    for r in Ohosts:
        ref = hb36[(r["cond"], r["cell"], r["seed"], r["host"], r["rev0"])]
        n += 1
        p += int(ref["rec_bytes"] == r["rec_bytes_e"] and ref["join_bytes"] == r["join_bytes_e"]
                 and ref["state_bytes"] == r["state_bytes_e"] and ref["established"] == r["established"])
    add("R-39-O O' (e) re-encoded rec_bytes / join_bytes / state_bytes = E036 O/hosts_bytes_rev0.csv, all 4 |Rev_0|", n, p)
    Oruns = rd("O/runs_reenc.csv")
    r0o = [r for r in Oruns if r["rev0"] == "0"]
    for m in fnames + ["g"]:
        add("I-39-1 O' %s: rebuilt (k_H, Rev) = (e) gate state after every processed response (runs with 0 violations)" % m,
            len(r0o), sum(1 for r in r0o if r["i39_1_viol_" + m] == "0"))
    add("O' (e) gate set after each processed response = registry list of that number", len(r0o),
        sum(1 for r in r0o if r["e_state_check_viol"] == "0"))
    add("I-39-2 O' (f1)/(g1) requests = (e) requests per run and host (same request list re-encoded; structural)",
        len(r0o), len(r0o), "structural")
    for a_, b_ in (("hosts_reenc.csv", "hosts_reenc.csv"), ("runs_reenc.csv", "runs_reenc.csv"),
                   ("rerun_e_results.csv", "rerun_e_results.csv")):
        x1 = rd("O/" + a_)
        x2 = rd("O_pass2_d39/" + b_)
        t1 = C.csv_text_rows(list(x1[0].keys()), [list(r.values()) for r in x1 if int(r["seed"]) <= cfg["O"]["d39_seeds_to"]])
        t2 = C.csv_text_rows(list(x2[0].keys()), [list(r.values()) for r in x2])
        add("determinism check O' seeds 1-%d second pass: %s byte-identical" % (cfg["O"]["d39_seeds_to"], a_), 1, int(t1 == t2),
            "sha256 %s / %s" % (C.sha_bytes(t1.encode())[:16], C.sha_bytes(t2.encode())[:16]))
    plannedO = len(cfg["O"]["conds"]) * len(cfg["O"]["cells"]) * (cfg["O"]["seeds_to"] - cfg["O"]["seeds_from"] + 1)
    acct.append({"part": "O'", "planned": plannedO, "first_ok": sum(1 for r in orr if r["status"] == "ok"),
                 "failed": sum(1 for r in orr if r["status"] == "first_fail"),
                 "retried": sum(1 for r in orr if r["status"].startswith("retry")), "missing": plannedO - len(orr),
                 "excluded": 0, "not_run": 0,
                 "note": "host rows %d; injection not established (excluded from O' summaries as in E036 ER36-5): %d"
                         % (len(ohr), sum(1 for r in ohr if r["cond"] != "K0" and r["established"] != "1"))})
    # S12c
    grp = {}
    for r in Ohosts:
        grp.setdefault((r["cond"], r["cell"], int(r["rev0"])), []).append(r)
    s12c = []
    rej25 = []
    n25 = 0
    for cond in cfg["O"]["conds"]:
        for c in cfg["O"]["cells"]:
            for r0 in cfg["rev0"]:
                hs = grp[(cond, c, r0)]
                est = [h for h in hs if cond == "K0" or h["established"] == "1"]
                chs = [h for h in hb_chain.get((cond, c, r0), []) if cond == "K0" or h["established"] == "1"]
                row = {"cond": cond, "cell": c, "rev0": r0, "hosts": len(hs), "hosts_used": len(est),
                       "chain_hosts_used": len(chs)}
                p50 = {}
                for col in ("rec_bytes", "join_bytes", "state_bytes"):
                    if cond == "K0" and col != "state_bytes":
                        continue
                    if cond[0] != "C" and col == "join_bytes":
                        continue
                    for m in ["chain"] + meths:
                        if m == "chain":
                            v = [int(h[col]) for h in chs if h[col] != ""]
                        else:
                            v = [int(h[col + "_" + m]) for h in est if h[col + "_" + m] != ""]
                        q50 = C.q_near(v, 0.5)
                        row["%s_%s_p50" % (col, m)] = q50
                        row["%s_%s_p95" % (col, m)] = C.q_near(v, 0.95)
                        row["%s_%s_max" % (col, m)] = max(v) if v else ""
                        p50[(col, m)] = q50
                    fb = min(fnames, key=lambda f: (p50[(col, f)], fnames.index(f)))
                    row["%s_fbest_p50" % col] = p50[(col, fb)]
                    row["%s_fbest_config" % col] = fb
                if cond in cfg["O"]["join_conds"]:
                    n25 += 1
                    ch = p50[("join_bytes", "chain")]
                    mn = min(row["join_bytes_fbest_p50"], p50[("join_bytes", "g")])
                    if ch <= (1 + eps) * mn:
                        rej25.append("%s/%s/rev0 %d chain p50 %d min(fbest,g) %d" % (cond, c, r0, ch, mn))
                s12c.append(row)
    keys = []
    for r in s12c:
        for k in r:
            if k not in keys:
                keys.append(k)
    C.write_text(os.path.join(out, "S12c_O.csv"), C.csv_text(keys, s12c))
    H["H25_O"] = {"part": "O'", "n": n25, "rejecting": len(rej25), "examples": rej25[:6]}
    # O' peak / multi-request summary
    pk = {}
    for r in Oruns:
        k = (r["cond"], r["cell"], int(r["rev0"]))
        a = pk.setdefault(k, {m: [] for m in meths})
        for m in meths:
            a[m].append(int(r["peak_" + m]))
    opk = []
    for (cond, c, r0), a in sorted(pk.items()):
        row = {"cond": cond, "cell": c, "rev0": r0}
        for m in meths:
            row["peak_%s_p50" % m] = C.q_near(a[m], 0.5)
            row["peak_%s_max" % m] = max(a[m])
        opk.append(row)
    C.write_text(os.path.join(out, "O", "summary_peak.csv"), C.csv_text(list(opk[0].keys()), opk))

    # ============================== part V
    for mode in ("vl", "vs", "vo"):
        p_ = os.path.join(out, "V", "checks_%s.csv" % mode)
        if os.path.exists(p_):
            for c in C.read_csv(p_):
                add(c["check"], int(c["n"]), int(c["pass"]))
        else:
            add("part V %s: not run" % mode, 0, 0)
    # ============================== part W
    wp = os.path.join(out, "W", "witness.csv")
    if os.path.exists(wp):
        ws = C.read_csv(wp)
        add("W witness: N1 = L + d - theta - 2 in every case", len(ws), sum(1 for r in ws if r["match"] == "1"))
        acct.append({"part": "W", "planned": 12, "first_ok": len(ws), "failed": 0, "retried": 0, "missing": 12 - len(ws),
                     "excluded": 0, "not_run": 0, "note": ""})
    else:
        acct.append({"part": "W", "planned": 12, "first_ok": 0, "failed": 0, "retried": 0, "missing": 0, "excluded": 0,
                     "not_run": 12, "note": "part W not run"})

    # ============================== combined summary and figure data (no new metric; columns copied from S12a/b/c)
    summ = []
    for key in cells_L:
        lam, r0, K = key
        ch = int(L[key + ("chain",)]["cum"])
        fb = min(fnames, key=lambda f: (int(L[key + (f,)]["cum"]), fnames.index(f)))
        fv, gv, ev = int(L[key + (fb,)]["cum"]), int(L[key + ("g",)]["cum"]), int(L[key + ("e",)]["cum"])
        summ.append({"part": "L", "metric": "cum", "setting": "lambda%s_K%s" % (lam, K), "rev0": r0, "chain": ch, "e": ev,
                     "fbest": fv, "fbest_config": fb, "g": gv, "ratio_chain_over_fbest": "%.6f" % (ch / fv),
                     "ratio_chain_over_g": "%.6f" % (ch / gv)})
    for r in s12b:
        summ.append({"part": "S", "metric": "bytes_per1000", "setting": "%s_%s" % (r["delay"], r["cell"]), "rev0": r["rev0"],
                     "chain": r["bytes_per1000_chain"], "e": r["bytes_per1000_e"], "fbest": r["bytes_per1000_fbest"],
                     "fbest_config": r["fbest_config"], "g": r["bytes_per1000_g"],
                     "ratio_chain_over_fbest": r["ratio_chain_over_fbest"], "ratio_chain_over_g": r["ratio_chain_over_g"]})
    for r in s12c:
        if r["cond"] not in cfg["O"]["join_conds"]:
            continue
        ch = r["join_bytes_chain_p50"]
        summ.append({"part": "O", "metric": "join_bytes_p50", "setting": "%s_%s" % (r["cond"], r["cell"]), "rev0": r["rev0"],
                     "chain": ch, "e": r["join_bytes_e_p50"], "fbest": r["join_bytes_fbest_p50"],
                     "fbest_config": r["join_bytes_fbest_config"], "g": r["join_bytes_g_p50"],
                     "ratio_chain_over_fbest": "%.6f" % (ch / r["join_bytes_fbest_p50"]),
                     "ratio_chain_over_g": "%.6f" % (ch / r["join_bytes_g_p50"])})
    scols = ["part", "metric", "setting", "rev0", "chain", "e", "fbest", "fbest_config", "g", "ratio_chain_over_fbest",
             "ratio_chain_over_g"]
    C.write_text(os.path.join(out, "summary.csv"), C.csv_text(scols, summ))
    figL = [{"lambda": r["setting"].split("_")[0][6:], "K": r["setting"].split("_K")[1], "rev0": r["rev0"],
             "cum_chain": r["chain"], "cum_e": r["e"], "cum_fbest": r["fbest"], "cum_g": r["g"]}
            for r in summ if r["part"] == "L"]
    C.write_text(os.path.join(out, "fig_L_cum.csv"), C.csv_text(list(figL[0].keys()), figL))
    figS = [{"delay": r["delay"], "cell": r["cell"], "rev0": r["rev0"], "ratio_chain_fbest": r["ratio_chain_over_fbest"],
             "ratio_chain_g": r["ratio_chain_over_g"], "ratio_chain_e": r["ratio_chain_over_e"]} for r in s12b]
    C.write_text(os.path.join(out, "fig_S_ratio.csv"), C.csv_text(list(figS[0].keys()), figS))

    # ============================== hypotheses
    def verdict(parts):
        return "성립" if all(H[p]["rejecting"] == 0 for p in parts) else "기각"
    hyp = []
    for hid, parts, text in (("H22", ["H22"], "no (f) configuration within 10% of chain on both cum and sign (L')"),
                             ("H23", ["H23_L", "H23_S"], "|Rev_0| >= 10^3: chain cheaper than (g) by more than 10% (L' cum, S' bytes_per1000)"),
                             ("H24", ["H24_L", "H24_S"], "chain not more than 10% cheaper than (f)best (L' cum, S' bytes_per1000)"),
                             ("H25", ["H25_L", "H25_O"], "cold join: chain more than 10% above min((f)best, (g)) (L' join, O' join_bytes p50)")):
        vd = verdict(parts)
        for p in parts:
            hyp.append({"hypothesis": hid, "statement": text, "component": p, "units": H[p]["n"],
                        "rejecting_units": H[p]["rejecting"], "component_result": "no rejection" if H[p]["rejecting"] == 0
                        else "rejecting", "verdict": vd, "examples": " | ".join(H[p]["examples"])})
    C.write_text(os.path.join(out, "hypotheses.csv"), C.csv_text(
        ["hypothesis", "statement", "component", "units", "rejecting_units", "component_result", "verdict", "examples"], hyp))
    C.write_text(os.path.join(out, "checks.csv"), C.csv_text(["check", "n", "pass", "ok", "note"], checks))
    C.write_text(os.path.join(out, "accounting.csv"), C.csv_text(
        ["part", "planned", "first_ok", "failed", "retried", "missing", "excluded", "not_run", "note"], acct))
    for c in checks:
        log("check %-120s n %8d pass %8d ok %d %s" % (c["check"], c["n"], c["pass"], c["ok"], c["note"][:120]))
    for h in hyp:
        log("%s %-6s units %5d rejecting %5d -> %s" % (h["hypothesis"], h["component"], h["units"], h["rejecting_units"],
                                                      h["verdict"]))
    log("P7-E039 analysis end %s" % datetime.now().isoformat(timespec="seconds"))


if __name__ == "__main__":
    main()
