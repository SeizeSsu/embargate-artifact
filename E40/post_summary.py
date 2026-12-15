"""Descriptive record after the main run (no verdict, no selection): block load, process pinning, environment.
python -B post_summary.py main     -> load_summary.csv (from main/blocks.csv load_pct), pinning counts on stdout"""
import csv
import glob
import json
import os
import sys

d = sys.argv[1]
with open(os.path.join(d, "blocks.csv"), encoding="utf-8") as fh:
    rows = list(csv.DictReader(fh))
conds = list(dict.fromkeys(["D", "PT", "PG", "PA0", "PA10", "PA50", "PH0", "PH10", "PH50"]))
out = []
for c in conds + ["all"]:
    x = [[float(v) for v in r["load_pct"].split()] for r in rows if c in (r["cond"], "all")]
    m = sorted(sum(v) / len(v) for v in x)
    out.append([c, len(x), "%.2f" % (sum(m) / len(m)), "%.2f" % m[0], "%.2f" % m[-1], "%.2f" % max(max(v) for v in x)])
with open("load_summary.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["cond", "blocks", "load_mean_pct", "block_mean_min_pct", "block_mean_max_pct", "sample_max_pct"])
    w.writerows(out)
for r in out:
    print(r)
n = bad = pt = 0
for p in glob.glob(os.path.join(d, "blocks", "*_stderr.txt*")) + glob.glob(os.path.join(d, "blocks", "*_client.txt")):
    with open(p, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith('{"pinrun"'):
                j = json.loads(line)
                n += 1
                bad += not (j["mask_match"] and j["tbp_rc"] == 0)
                pt += not j["pt_ok"]
print("pinned process starts", n, "mask or timer failed", bad, "power throttling call failed", pt)
for c in ("PH10", "PA10", "PH50", "PA50"):
    print(c, "block p99_us", [r["p99_us"] for r in rows if r["cond"] == c])
with open(os.path.join(d, "attempts.jsonl"), encoding="utf-8") as fh:
    ev = [json.loads(x) for x in fh]
print("leftover processes", sum(len(e.get("leftover", [])) for e in ev if e["ev"] == "end"))
