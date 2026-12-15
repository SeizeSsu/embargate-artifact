# E42 analysis (01_B13_사전등록.md v1, 4-3절 · 5절 R-42-1). Written and fixed before the main run.
# Reads only: this run's run.py outputs (results.csv, results_extra.csv, summary.csv, ci.csv, compare.csv)
# and the E17 copies (same files) listed with sha256 in e042_manifest.yaml. No new bootstrap, no new
# simulation. Outputs (all e042_*): regression R-42-1, combined-grid crossover (E17-05 rule), indifference
# band (E017 compare rule), N3 query/verification split and weighted crossover N3_w = q + w*v.
import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime

EPS3 = 0.1                      # 0절 / config verdict eps3 (relative)
W_GRID = [0, 0.5, 1, 2]          # 4-3절, fixed before results
PAIRS = [("P_fix", "a"), ("P_fix", "a_cache")]      # E17-05 pairs
SPLIT_METHODS = ["P_fix", "a", "a_cache"]
R42_G = [120, 300, 600]


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def lines(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read().splitlines(keepends=True)


def csv_line(row):
    import io
    buf = io.StringIO()
    csv.writer(buf).writerow(row)
    return buf.getvalue()


def order(x, y, X, Y):          # identical to run.py analyse() order()
    s = (x > y) - (x < y)
    return "%s<%s" % (X, Y) if s < 0 else ("%s>%s" % (X, Y) if s > 0 else "equal")


def crossings(pts, X, Y):
    """E17-05 rule: neighbouring grid points with different order -> (g_lo, g_hi]."""
    out = []
    for (g1, x1, y1), (g2, x2, y2) in zip(pts, pts[1:]):
        o1, o2 = order(x1, y1, X, Y), order(x2, y2, X, Y)
        if o1 != o2:
            out.append([g1, g2, x1, y1, x2, y2, o1, o2])
    if not out:
        out.append(["", "", "", "", "", "", "no crossing in g range", order(pts[0][1], pts[0][2], X, Y)])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=".", help="folder with run.py outputs of P7-E042")
    ap.add_argument("--e017", default="../E17", help="folder with P7-E017 copies")
    ap.add_argument("--manifest", default="e042_manifest.json")
    args = ap.parse_args()
    run, e17 = args.run, args.e017
    logf = open(os.path.join(run, "e042_analysis_log.txt"), "w", encoding="utf-8")

    def log(m):
        print(m, flush=True)
        logf.write(m + "\n")
        logf.flush()
    log("P7-E042 analysis start %s (wall-clock bookkeeping only)" % datetime.now().isoformat(timespec="seconds"))
    with open(os.path.abspath(__file__), "rb") as fh:
        log("e042_analysis.py sha256 %s" % hashlib.sha256(fh.read()).hexdigest())
    man = json.load(open(args.manifest, encoding="utf-8"))
    bad = 0
    for name, exp in man["e017_inputs_sha256"].items():
        got = sha(os.path.join(e17, name))
        log("E17/%s sha256 %s (expected %s)" % (name, got, exp))
        bad += got != exp
    if bad:
        log("STOP: P7-E017 input sha256 differs")
        sys.exit(3)

    # ---------------- R-42-1: g 120/300/600 rows vs E17 (tolerance 0) ----------------
    def keyed(path, gpos, kpos):
        ls = lines(path)
        hdr = ls[0]
        mp = {}
        for ln in ls[1:]:
            f = next(csv.reader([ln]))
            mp[tuple(f[i] for i in kpos)] = (f, ln)
        return hdr, mp
    # results.csv key (g, r, method, sub, seed); results_extra has no g/r -> map via cell id
    h_m, m_res = keyed(os.path.join(run, "results.csv"), 4, (4, 5, 8, 9, 10))
    h_e, e_res = keyed(os.path.join(e17, "results.csv"), 4, (4, 5, 8, 9, 10))
    cell_m = {}
    cell_e = {}
    for (g, r, *_), (f, _ln) in m_res.items():
        cell_m[f[1]] = (g, r)
    for (g, r, *_), (f, _ln) in e_res.items():
        cell_e[(g, r)] = f[1]
    hx_m, x_m = keyed(os.path.join(run, "results_extra.csv"), None, (1, 2, 3, 4))
    hx_e, x_e = keyed(os.path.join(e17, "results_extra.csv"), None, (1, 2, 3, 4))
    reg_rows = []
    n = n_res = n_ext = 0
    seen = set()
    for key, (f, ln) in sorted(m_res.items(), key=lambda kv: (int(kv[0][0]), int(kv[0][1]), kv[0][2], kv[0][3],
                                                               int(kv[0][4]))):
        g = int(key[0])
        if g not in R42_G:
            continue
        seen.add(key)
        ecell = cell_e.get((key[0], key[1]))
        ref = e_res.get(key)
        # replace only the cell id (S.. numbering follows the config grid) with the E017 id for the same (g, r)
        f2 = list(f)
        f2[1] = ecell if ecell else f[1]
        a = int(ref is not None and csv_line(f2) == ref[1])
        xk = (f[1], key[2], key[3], key[4])
        xf, xln = x_m[xk]
        xf2 = list(xf)
        xf2[1] = ecell if ecell else xf[1]
        xref = x_e.get((ecell, key[2], key[3], key[4])) if ecell else None
        b = int(xref is not None and csv_line(xf2) == xref[1])
        n += 1; n_res += a; n_ext += b
        reg_rows.append([key[0], key[1], f[1], ecell, key[2], key[3], key[4], int(ref is not None), a, b])
    ref_keys = set(k for k in e_res if int(k[0]) in R42_G)
    missing = sorted(ref_keys - seen)
    with open(os.path.join(run, "e042_regression_R42.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["g", "r", "cell_E042", "cell_E017", "method", "sub", "seed", "row_in_E017",
                    "results_byte_identical_cell_mapped", "extra_byte_identical_cell_mapped"])
        w.writerows(reg_rows)
        for k in missing:
            w.writerow([k[0], k[1], "", cell_e.get((k[0], k[1])), k[2], k[3], k[4], 1, 0, 0])
    hdr_same = (h_m == h_e and hx_m == hx_e)
    r42_ok = hdr_same and n == n_res == n_ext == len(ref_keys) and not missing
    log("R-42-1 (g %s vs P7-E017, tolerance 0, cell id mapped by (g, r)): rows %d (E017 rows %d); results identical "
        "%d; extra identical %d; E017 rows not produced %d; headers same %s -> %s"
        % (R42_G, n, len(ref_keys), n_res, n_ext, len(missing), hdr_same, "PASS" if r42_ok else "FAIL"))

    # ---------------- combined grid (E017 points + E042 points) ----------------
    s_m = read_csv(os.path.join(run, "summary.csv"))
    s_e = read_csv(os.path.join(e17, "summary.csv"))
    c_m = read_csv(os.path.join(run, "compare.csv"))
    c_e = read_csv(os.path.join(e17, "compare.csv"))
    ci_m = read_csv(os.path.join(run, "ci.csv"))
    ci_e = read_csv(os.path.join(e17, "ci.csv"))
    g_m = sorted(set(int(r["g"]) for r in s_m))
    g_e = sorted(set(int(r["g"]) for r in s_e))
    g_all = sorted(set(g_m) | set(g_e))
    log("grid E017 %s; grid E042 %s; combined %s" % (g_e, g_m, g_all))

    def src_of(g):
        return "E42" if g in g_m else "E17"

    def mname(row):
        return "c2" if row["method"] == "c" else row["method"]
    summ = {}
    for rows, src in ((s_m, "E42"), (s_e, "E17")):
        for r in rows:
            g = int(r["g"])
            if src_of(g) == src:
                summ[(g, int(r["r"]), mname(r) if r["sub"] == "-" else r["sub"])] = r
    comp = {}
    for rows, src in ((c_m, "E42"), (c_e, "E17")):
        for r in rows:
            g = int(r["g"])
            if src_of(g) == src:
                comp[(g, int(r["r"]), r["baseline"], r["versus"])] = r
    cis = {}
    for rows, src in ((ci_m, "E42"), (ci_e, "E17")):
        for r in rows:
            g = int(r["g"])
            if src_of(g) == src:
                cis[(g, int(r["r"]), r["method"], r["metric"])] = r
    rs = sorted(set(k[1] for k in summ))

    # combined crossover, E17-05
    xrows = []
    for acc in ("full", "core"):
        col = "N3_" + acc
        for r in rs:
            for X, Y in PAIRS:
                pts = [(g, float(summ[(g, r, X)][col]), float(summ[(g, r, Y)][col])) for g in g_all]
                for row in crossings(pts, X, Y):
                    xrows.append([acc, r, X, Y] + row)
    with open(os.path.join(run, "e042_crossover_combined.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["accounting", "r", "X", "Y", "g_lo", "g_hi", "N3_X_at_g_lo", "N3_Y_at_g_lo", "N3_X_at_g_hi",
                    "N3_Y_at_g_hi", "order_at_g_lo", "order_at_g_hi"])
        w.writerows(xrows)
    for x in xrows:
        log("crossover combined %s" % (x,))

    # indifference band: E017 compare rule. rel = N3_Y / N3_P_fix - 1 with seed-bootstrap 95% CI (compare.csv,
    # baseline = Y, versus = P_fix). "P_fix lower" iff rel_lo > eps3 (= compare.csv claim column);
    # "Y lower" iff rel_hi < -eps3; otherwise "undecided".
    irows = []
    band = []
    for acc, pre in (("full", "N3full"), ("core", "N3core")):
        for r in rs:
            for X, Y in PAIRS:
                und = []
                for g in g_all:
                    c = comp[(g, r, Y, X)]
                    pt, lo, hi = float(c[pre + "_rel_point"]), float(c[pre + "_rel_lo"]), float(c[pre + "_rel_hi"])
                    if lo > EPS3:
                        lab = "%s_lower" % X
                    elif hi < -EPS3:
                        lab = "%s_lower" % Y
                    else:
                        lab = "undecided"
                        und.append(g)
                    irows.append([acc, r, X, Y, g, src_of(g), pt, lo, hi, c["claim_" + pre + "_better"], lab])
                band.append([acc, r, X, Y, len(und), " ".join(map(str, und)), min(und) if und else "",
                             max(und) if und else ""])
    with open(os.path.join(run, "e042_indifference.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["accounting", "r", "X", "Y", "g", "source", "rel_Y_over_X_minus1", "rel_lo", "rel_hi",
                    "compare_claim_X_better", "label"])
        w.writerows(irows)
    with open(os.path.join(run, "e042_indifference_band.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["accounting", "r", "X", "Y", "n_undecided_g", "undecided_g", "undecided_g_min",
                    "undecided_g_max"])
        w.writerows(band)
    for b in band:
        log("indifference band %s" % (b,))

    # N3 split from raw rows: q = q_total, v_full = v_total, v_core = v_total - v_toolsig; per 1000 calls
    sums = {}
    for path, src in ((os.path.join(run, "results.csv"), "E42"), (os.path.join(e17, "results.csv"), "E17")):
        with open(path, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                g = int(row["g"])
                if src_of(g) != src:
                    continue
                m = "c2" if row["method"] == "c" else row["method"]
                if m not in SPLIT_METHODS or row["status"] != "ok":
                    continue
                t = sums.setdefault((g, int(row["r"]), m), [0, 0, 0, 0, 0])
                t[0] += int(row["calls"]); t[1] += int(row["q_total"]); t[2] += int(row["v_total"])
                t[3] += int(row["v_toolsig"]); t[4] += 1
    srows = []
    chk_bad = 0
    for (g, r, m), (calls, q, v, vt, ns) in sorted(sums.items()):
        sr = summ[(g, r, m)]
        n3f = 1000.0 * (q + v) / calls
        n3c = 1000.0 * (q + v - vt) / calls
        ok = (repr(n3f) == repr(float(sr["N3_full"])) and repr(n3c) == repr(float(sr["N3_core"])))
        chk_bad += not ok
        srows.append([g, r, m, src_of(g), ns, calls, q, v, vt, 1000.0 * q / calls, 1000.0 * v / calls,
                      1000.0 * vt / calls, 1000.0 * (v - vt) / calls, int(ok)])
    with open(os.path.join(run, "e042_n3_split.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["g", "r", "method", "source", "seeds_ok", "calls", "q_sum", "v_full_sum", "v_toolsig_sum",
                    "q_per1000", "v_full_per1000", "v_toolsig_per1000", "v_core_per1000",
                    "w1_equals_summary_N3"])
        w.writerows(srows)
    log("N3 split: %d rows; w=1 equals summary N3_full/N3_core in %d, differs in %d"
        % (len(srows), len(srows) - chk_bad, chk_bad))

    wrows = []
    for wgt in W_GRID:
        for acc in ("full", "core"):
            for r in rs:
                for X, Y in PAIRS:
                    def n3w(g, m):
                        calls, q, v, vt, _ = sums[(g, r, m)]
                        vv = v if acc == "full" else v - vt
                        return 1000.0 * (q + wgt * vv) / calls
                    pts = [(g, n3w(g, X), n3w(g, Y)) for g in g_all]
                    for row in crossings(pts, X, Y):
                        wrows.append([wgt, acc, r, X, Y] + row)
    with open(os.path.join(run, "e042_crossover_w.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["w", "accounting", "r", "X", "Y", "g_lo", "g_hi", "N3w_X_at_g_lo", "N3w_Y_at_g_lo",
                    "N3w_X_at_g_hi", "N3w_Y_at_g_hi", "order_at_g_lo", "order_at_g_hi"])
        w.writerows(wrows)
    for x in wrows:
        log("crossover w %s" % (x,))
    # self-check: w = 1 intervals == combined crossover intervals (orders and g brackets)
    w1 = [(x[1], x[2], x[3], x[4], x[5], x[6], x[11], x[12]) for x in wrows if x[0] == 1]
    cb = [(x[0], x[1], x[2], x[3], x[4], x[5], x[10], x[11]) for x in xrows]
    log("self-check w=1 crossover == combined crossover: %s" % (w1 == cb))

    # figure data (pgfplots): combined grid, N3 full/core with CI for P_fix, a, a_cache
    fm = [("Pfix", "P_fix"), ("a", "a"), ("acache", "a_cache")]
    with open(os.path.join(run, "fig_e042_n3_vs_g.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        hdr = ["r", "g", "source_E042"]
        for nm, _ in fm:
            hdr += ["N3_%s" % nm, "N3_%s_lo" % nm, "N3_%s_hi" % nm, "N3core_%s" % nm, "N3core_%s_lo" % nm,
                    "N3core_%s_hi" % nm]
        w.writerow(hdr)
        for r in rs:
            for g in g_all:
                row = [r, g, int(src_of(g) == "E42")]
                for _nm, m in fm:
                    for met in ("N3_full", "N3_core"):
                        c = cis[(g, r, m, met)]
                        row += [c["point"], c["ci_lo"], c["ci_hi"]]
                w.writerow(row)

    res = {"R_42_1": "PASS" if r42_ok else "FAIL", "R_42_1_rows": n, "R_42_1_results_identical": n_res,
           "R_42_1_extra_identical": n_ext, "R_42_1_reference_rows": len(ref_keys),
           "R_42_1_not_produced": len(missing), "headers_same": hdr_same,
           "split_w1_check_differs": chk_bad, "w1_crossover_equals_combined": w1 == cb,
           "grid_combined": g_all, "grid_E042": g_m}
    with open(os.path.join(run, "e042_checks.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    log("P7-E042 analysis end %s" % datetime.now().isoformat(timespec="seconds"))
    logf.close()


if __name__ == "__main__":
    main()
