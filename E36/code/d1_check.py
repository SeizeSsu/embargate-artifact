# -*- coding: utf-8 -*-
"""E36  extra check: part S |Rev_0| = 0 summary rows = E18 summary.csv (S_chain_sim_seq / X_chain_sim_crn),
columns bytes_per1000, req_total_per1000, N3, catch-up per run (|diff| < 5e-7), N1 max, N2 numerator / denominator, held.
Usage: python -B d1_check.py <path to E18/summary.csv>   (writes out/S/d1_rev0_vs_e018_summary.csv)"""
import csv
import sys

src = sys.argv[1]
ref = {}
for r in csv.DictReader(open(src, encoding="utf-8")):
    if r["group"] in ("S_chain_sim_seq", "X_chain_sim_crn") and r["method"] in ("P_fix", "e"):
        ref[("seq" if r["group"].startswith("S") else "crn", r["cell"], r["method"])] = r
rows = []
n = p = 0
for r in csv.DictReader(open("out/S/summary.csv", encoding="utf-8")):
    if r["rev0"] != "0":
        continue
    e = ref[(r["delay"], r["cell"], r["method"])]
    ok = all(abs(float(r[a]) - float(e[b])) < 5e-7 for a, b in [("bytes_per1000", "bytes_per1000"),
                                                                  ("req_total_per1000", "req_total_per1000"),
                                                                  ("N3_per1000", "N3_full_per1000"),
                                                                  ("catchup_per_run", "range_per_run")]) \
        and r["N1_max"] == e["N1"] and r["N2_num"] == e["N2_num"] and r["N2_den"] == e["N2_den"] and r["held"] == e["held"]
    n += 1
    p += ok
    rows.append([r["delay"], r["cell"], r["method"], r["bytes_per1000"], e["bytes_per1000"], int(ok)])
w = csv.writer(open("out/S/d1_rev0_vs_e018_summary.csv", "w", encoding="utf-8", newline=""), lineterminator="\n")
w.writerow(["delay", "cell", "method", "bytes_per1000_e036", "bytes_per1000_e018_summary", "equal_all_compared"])
w.writerows(rows)
print(n, p)
