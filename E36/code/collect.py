# -*- coding: utf-8 -*-
"""E36: copy code, config, environment, logs and results from the local copy into the synced folder run folder and write
manifest_sha256.csv (file, bytes, sha256) and log.txt (the part logs concatenated in run order, unchanged).
Usage: python -B collect.py <destination folder>   (destination must not exist yet or be empty)"""
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
dst = sys.argv[1]
os.makedirs(dst, exist_ok=True)
if os.listdir(dst):
    raise SystemExit("destination not empty: %s" % dst)

CODE = ["config.yaml", "common36.py", "p0_checks.py", "run_l.py", "run_s.py", "analyse_s.py", "run_o.py", "analyse_o.py",
        "run_v.py", "d1_check.py", "collect.py", "sims/sim_e036.py", "code/e036h.py", "code/prereg36.py"]
OUT = {
    "P0": ["p0_checks.txt"],
    "L": ["L_table.csv", "L_catchup.csv", "L_kstar.csv", "L_checks.csv", "log.txt"],
    "L_pass2_d36": ["L_table.csv", "L_catchup.csv", "L_kstar.csv", "L_checks.csv", "log.txt"],
    "S": ["results.csv", "results_pass2_d36.csv", "summary.csv", "ratio.csv", "pair_ci.csv", "fig_bytes_rev0.csv",
          "pre_table.csv", "checks.csv", "verdicts.csv", "status.json", "d1_rev0_vs_e018_summary.csv", "log.txt"],
    "O": ["results.csv", "hosts.csv", "hosts_bytes_rev0.csv", "summary.csv", "pair_diff.csv", "checks.csv",
          "verdicts.csv", "status.json", "log.txt"],
    "V": ["vs_results.csv", "vo_results.csv", "vo_hosts.csv", "checks.csv", "verdicts.csv", "log_vs.txt", "log_vo.txt",
          "log_cmp.txt"],
}
TOP = ["env.txt", "local_copy_sha256.csv", "d36_L.csv"]
CONSOLE = ["out_L_console.txt", "out_L_stderr.txt", "out_L2_console.txt", "out_L2_stderr.txt", "out_S_console.txt",
           "out_S_stderr.txt", "out_O_console.txt", "out_O_stderr.txt", "out_V_console.txt", "out_V_stderr.txt", "out_V_rc.txt"]

copied = []


def cp(src, rel):
    d = os.path.join(dst, rel)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(src, d)
    copied.append(rel)


for f in CODE:
    cp(os.path.join(HERE, f), os.path.join("code", f) if f != "config.yaml" else f)
for part, files in OUT.items():
    for f in files:
        p = os.path.join(HERE, "out", part, f)
        if os.path.exists(p):
            cp(p, os.path.join(part, f))
for f in TOP:
    p = os.path.join(HERE, "out", f)
    if os.path.exists(p):
        cp(p, f)
for f in CONSOLE:
    p = os.path.join(HERE, f)
    if os.path.exists(p):
        cp(p, os.path.join("console", f))
# log.txt = part logs in run order, unchanged
with open(os.path.join(dst, "log.txt"), "w", encoding="utf-8", newline="\n") as fh:
    for part, name in (("P0", "p0_checks.txt"), ("L", "log.txt"), ("L_pass2_d36", "log.txt"), ("S", "log.txt"),
                       ("O", "log.txt"), ("V", "log_vs.txt"), ("V", "log_vo.txt"), ("V", "log_cmp.txt")):
        p = os.path.join(HERE, "out", part, name)
        if os.path.exists(p):
            fh.write("===== out/%s/%s =====\n" % (part, name))
            with open(p, encoding="utf-8") as g:
                fh.write(g.read())
copied.append("log.txt")
rows = []
for rel in sorted(copied):
    p = os.path.join(dst, rel)
    h = hashlib.sha256(open(p, "rb").read()).hexdigest()
    rows.append("%s,%d,%s" % (rel.replace("\\", "/"), os.path.getsize(p), h))
with open(os.path.join(dst, "manifest_sha256.csv"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("file,bytes,sha256\n" + "\n".join(rows) + "\n")
print("copied %d files" % len(copied))
