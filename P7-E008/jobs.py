#!/usr/bin/env python3
"""Execution convenience for P7-E008 (README '실행 방식'): runs `run.py --modes M --cells C [--methods X]`
jobs with a fixed number of worker processes and skips jobs whose parts/<tag>/results.csv exists
(resume after an interrupted session). Results do not depend on job order or parallelism: every
run is independent and decided on the logical clock only. Afterwards: run.py --aggregate-only.

Usage: python jobs.py [--workers 8]
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CELLS = ["G05", "G07", "G13", "G15"]
ALL = ["P", "P_od", "P_q", "a", "b_plus", "c2", "d"]


def jobs():
    out = []
    # slow jobs first
    for c in CELLS:
        for m in ALL:
            out.append(("sdk_git", c, m))
    for c in CELLS:
        for m in ALL:
            out.append(("sdk_ref", c, m))
    for c in CELLS:
        for m in ["P", "P_od", "P_q"]:
            out.append(("proxy", c, m))
    for c in CELLS:
        out.append(("direct", c, None))
        out.append(("diag_tuf_reuse", c, None))
    return out


def tag(j):
    mode, c, m = j
    return mode + "__" + c + ("" if m is None else "__" + m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    todo = [j for j in jobs() if not os.path.exists(os.path.join(HERE, "parts", tag(j), "results.csv"))]
    os.makedirs(os.path.join(HERE, "parts"), exist_ok=True)
    print("jobs to run: %d" % len(todo), flush=True)
    running = []
    while todo or running:
        while todo and len(running) < a.workers:
            j = todo.pop(0)
            cmd = [sys.executable, os.path.join(HERE, "run.py"), "--modes", j[0], "--cells", j[1]]
            if j[2]:
                cmd += ["--methods", j[2]]
            so = open(os.path.join(HERE, "parts", "stdout_%s.txt" % tag(j)), "w", encoding="utf-8")
            se = open(os.path.join(HERE, "parts", "stderr_%s.txt" % tag(j)), "w", encoding="utf-8")
            running.append((j, subprocess.Popen(cmd, cwd=HERE, env=env, stdout=so, stderr=se), so, se))
            print("start %s" % tag(j), flush=True)
        for item in list(running):
            j, p, so, se = item
            if p.poll() is not None:
                so.close(); se.close()
                running.remove(item)
                print("end %s rc %d" % (tag(j), p.returncode), flush=True)
        time.sleep(2)
    print("all jobs finished", flush=True)


if __name__ == "__main__":
    main()
