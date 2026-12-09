"""P7-E027 statistics (01_B07_사전등록.md v1, 3-8절; standard library only).

Usage: python analyze.py --out attempt1
Reads <out>/raw.json and <out>/samples/*.csv.gz written by run.py. Writes results.csv, fig_time.csv,
growth.csv, checks.csv, validity.txt into <out>.
Quantiles: nearest rank x_(max(1, ceil(p n))). mean = total time / total operations. No outlier removal.
"""
import argparse
import csv
import gzip
import io
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from bench import checks  # noqa: E402

RES_COLS = ["op", "mode", "axis", "axis_value", "path", "case_label", "n_per_batch", "n", "min_ns", "p50_ns",
            "mean_ns", "p99_ns", "max_ns", "loop_overhead_p50_ns", "canon_bytes", "kt3_ok", "status"]
FIG_SERIES = [("decision_allow", "d", "ALLOW"), ("decision_reject", "d", "REJECT"), ("lookup_miss", "b", "miss"),
              ("cert_epoch_chained", "e2", "-"), ("crl_epoch_e", "e4", "-")]


def nr(xs, p):
    return checks.nearest_rank(xs, p)


def read_samples(path):
    with gzip.open(path, "rb") as gz:
        txt = gz.read().decode("ascii")
    rows = list(csv.DictReader(io.StringIO(txt)))
    return rows


def stats(values):
    s = sorted(values)
    return {"min": s[0], "p50": nr(s, 0.5), "p99": nr(s, 0.99), "max": s[-1]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="attempt1")
    a = ap.parse_args()
    out = a.out
    with open(os.path.join(out, "raw.json"), encoding="utf-8") as fh:
        raw = json.load(fh)
    r = raw["r_ns"]
    read_p50 = raw["read_p50_ns"]
    results = []
    chk = list(raw["checks"])
    controls = {}
    kc1_all = True
    kt6_all = True
    for it in raw["items"]:
        op, value, path, mode = it["op"], it["axis_value"], it["path"], it["mode"]
        fn = "%s_%s_%s.csv.gz" % (op, value, path)
        rows = read_samples(os.path.join(out, "samples", fn))
        if mode == "batch":
            n_per = int(it["n_per_batch"])
            totals = [int(x["total_ns"]) for x in rows if x["kind"] == "op"]
            empties = [int(x["total_ns"]) for x in rows if x["kind"] == "empty"]
            vals = [t / n_per for t in totals]
            st = stats(vals)
            mean = sum(totals) / (len(totals) * n_per)
            loop = nr(sorted(e / n_per for e in empties), 0.5)
            ok3, info3 = checks.kt3_batch(totals, r)
            n = len(totals)
        else:
            n_per = 1
            vals = [int(x["sample_ns"]) for x in rows if x["kind"] == "op"]
            st = stats(vals)
            mean = sum(vals) / len(vals)
            loop = ""
            ok3, info3 = checks.kt3_single(vals, r, read_p50)
            n = len(vals)
        kc1 = bool(it["kc1_pre"]) and bool(it["kc1_post"])
        kc1_all = kc1_all and kc1
        kt6_all = kt6_all and bool(it["gc_ok"])
        chk.append({"id": "K-C1", "when": it["item"], "value": "pre=%s post=%s" % (it["kc1_pre"], it["kc1_post"]),
                    "pass": kc1})
        chk.append({"id": "K-T6", "when": it["item"], "value": "gc_isenabled(start,end,...)=%s" % (it["gc_detail"],),
                    "pass": bool(it["gc_ok"])})
        if op == "K":
            controls[value] = st["p50"]
        else:
            chk.append({"id": "K-T3", "when": it["item"], "value": json.dumps(info3), "pass": ok3})
        status = "ok" if (kc1 and it["gc_ok"]) else "check_fail"
        if op != "K" and not ok3:
            status = "resolution_fail"
        results.append({"op": op, "mode": mode, "axis": it["axis"], "axis_value": value, "path": path,
                        "case_label": it["case_label"], "n_per_batch": n_per, "n": n, "min_ns": st["min"],
                        "p50_ns": st["p50"], "mean_ns": mean, "p99_ns": st["p99"], "max_ns": st["max"],
                        "loop_overhead_p50_ns": loop, "canon_bytes": it.get("canon_bytes", ""),
                        "kt3_ok": int(ok3) if op != "K" else "", "status": status})
    meds = [controls[k] for k in ("K1", "K2", "K3") if k in controls]
    if len(meds) == 3:
        ok4, kt4_ratio = checks.kt4(meds)
        chk.append({"id": "K-T4", "when": "K1,K2,K3", "value": "medians_ns_per_op=%s ratio=%.6f" % (meds, kt4_ratio),
                    "pass": ok4})
    else:
        ok4, kt4_ratio = False, None
        chk.append({"id": "K-T4", "when": "K1,K2,K3", "value": "missing blocks %s" % sorted(controls), "pass": False})

    # sort results in the table order (registration 3-4) for readability; the run order is in raw.json / config
    order_ops = ["a1", "a2", "a3", "b", "d0", "d", "d-log", "c1", "c2", "c3", "e1", "e2", "e3", "e4", "f", "K"]
    results.sort(key=lambda x: (order_ops.index(x["op"]), x["path"],
                                (0, float(x["axis_value"])) if str(x["axis_value"]).replace(".", "").isdigit()
                                else (1, str(x["axis_value"]))))
    with open(os.path.join(out, "results.csv"), "w", newline="", encoding="ascii") as fh:
        w = csv.DictWriter(fh, fieldnames=RES_COLS, lineterminator="\n")
        w.writeheader()
        for row in results:
            w.writerow(row)

    usable = [x for x in results if x["op"] != "K" and x["status"] == "ok"]

    # fig_time.csv
    with open(os.path.join(out, "fig_time.csv"), "w", newline="", encoding="ascii") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["series", "axis_value", "min_us", "mean_us", "p50_us", "p99_us"])
        for name, op, path in FIG_SERIES:
            rows = sorted([x for x in usable if x["op"] == op and x["path"] == path], key=lambda x: int(x["axis_value"]))
            for x in rows:
                w.writerow([name, x["axis_value"], x["min_ns"] / 1000, x["mean_ns"] / 1000, x["p50_ns"] / 1000,
                            x["p99_ns"] / 1000])

    # growth.csv
    groups = {}
    for x in usable:
        if x["op"] == "a1":
            continue
        key = (x["op"] if x["path"] == "-" else "%s:%s" % (x["op"], x["path"]), x["axis"])
        groups.setdefault(key, []).append(x)
    with open(os.path.join(out, "growth.csv"), "w", newline="", encoding="ascii") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["op", "axis", "ratio_p50", "slope_loglog"])
        for (name, axis), rows in groups.items():
            rows.sort(key=lambda x: int(x["axis_value"]))
            ratio = rows[-1]["p50_ns"] / rows[0]["p50_ns"] if rows[0]["p50_ns"] else ""
            pts = [(math.log10(int(x["axis_value"])), math.log10(x["p50_ns"])) for x in rows
                   if int(x["axis_value"]) > 0 and x["p50_ns"] > 0]
            if len(pts) >= 2:
                mx = sum(p[0] for p in pts) / len(pts)
                my = sum(p[1] for p in pts) / len(pts)
                sxx = sum((p[0] - mx) ** 2 for p in pts)
                sxy = sum((p[0] - mx) * (p[1] - my) for p in pts)
                slope = sxy / sxx if sxx else ""
            else:
                slope = ""
            w.writerow([name, axis, ratio, slope])

    with open(os.path.join(out, "checks.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["check", "when", "value", "pass"])
        for c in chk:
            w.writerow([c["id"], c["when"], c["value"], int(bool(c["pass"]))])

    harness_ok = kc1_all and all(c["pass"] for c in raw["checks"] if c["id"] in ("K-T7",))
    clock_ok = all(c["pass"] for c in raw["checks"] if c["id"] in ("K-T1", "K-T2", "K-T5"))
    kt3_fail = [x["op"] + "|" + str(x["axis_value"]) + "|" + x["path"] for x in results if x["status"] == "resolution_fail"]
    if raw.get("status") != "completed":
        verdict = "failed_run"
    elif not harness_ok:
        verdict = "harness_invalid"
    elif not clock_ok:
        verdict = "invalid_KT1_KT2_KT5"
    elif not (ok4 and kt6_all):
        verdict = "invalid_KT4_or_KT6"
    else:
        verdict = "valid"
    with open(os.path.join(out, "validity.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("verdict=%s\n" % verdict)
        fh.write("run_status=%s\n" % raw.get("status"))
        fh.write("K-C1_all=%s\nK-T4=%s ratio=%s medians=%s\nK-T6_all=%s\n" % (kc1_all, ok4, kt4_ratio, meds, kt6_all))
        fh.write("start/end checks=%s\n" % json.dumps(raw["checks"]))
        fh.write("K-T3 resolution_fail inputs (%d)=%s\n" % (len(kt3_fail), kt3_fail))
        fh.write("items=%d (incl. 3 control blocks)\n" % len(raw["items"]))
    print("verdict", verdict, "K-T4 ratio", kt4_ratio, "kt3 fails", len(kt3_fail))
    return 0


if __name__ == "__main__":
    sys.exit(main())
