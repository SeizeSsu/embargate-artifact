"""P7-E017 information check (no verdict): is every P_fix row of results.csv / results_extra.csv equal to the
P row with the same (cell, seed) in all columns except the method column? Usage: python check_pfix_eq_P.py"""
import csv
import os
here = os.path.dirname(os.path.abspath(__file__))
for name, mcol, scol, ccol in (("results.csv", 8, 10, 1), ("results_extra.csv", 2, 4, 1)):
    rows = list(csv.reader(open(os.path.join(here, name), encoding="utf-8", newline="")))
    P, F = {}, {}
    for r in rows[1:]:
        key = (r[ccol], r[scol])
        rest = r[:mcol] + r[mcol + 1:]
        if r[mcol] == "P":
            P[key] = rest
        elif r[mcol] == "P_fix":
            F[key] = rest
    same = sum(1 for k in F if P.get(k) == F[k])
    print("%s: P_fix rows %d, P rows %d, P_fix row equal to P row (all columns but method) %d" % (name, len(F), len(P), same))
