#!/usr/bin/env python3
"""Execution convenience for P7-E015 (copy of P7-E008d jobs.py; changes: job list of README E15-03, no simulator
pre-check step (the P7-E015 row has none), parallelism 1..12 (caller: parallelism free), log.txt header).
Usage: python jobs.py [--workers 8]
Original P7-E008d text: Execution convenience for P7-E008d (copy of P7-E008c jobs.py; changes: cells D06 / D16, parallelism fixed at 1
(caller CPU constraint: another session measures wall-clock time), run-ID strings).
Original P7-E008c text: Execution convenience for P7-E008c (copy of P7-E008b jobs.py; changes: job list for the two p_late 0.2 cells,
simulator pre-check step first (README E8c-02), parallelism capped at 4 by the caller's constraint).
Original P7-E008b text: Execution convenience for P7-E008b (README '구현 선택'): runs `run.py --modes M --cells C [--methods X]` jobs with
a fixed number of worker processes, skips jobs whose parts/<tag>/results.csv exists (resume), then runs
`run.py --aggregate-only` and writes log.txt = this driver's log + every part log + the aggregate log.
Results do not depend on job order or parallelism: every run is independent and decided on the logical clock only.
Every parallelism value used is written to the driver log (CPU limit during another session's measurement).

Usage: python jobs.py [--workers 4]
"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
from datetime import datetime  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CELLS = ["D06m1", "D06m2", "D06m4", "D16m1", "D16m2", "D16m4", "G15"]     # P7-E015 (README E15-01)


def jobs():
    """P7-E015 job list (README E15-03)."""
    out = []
    for c in CELLS:
        out.append(("direct", c, None))
    for c in ["D16m4", "D06m2"]:
        out.append(("trace", c, None))
    for c in CELLS:
        for m in ["P_fix", "e"]:
            out.append(("proxy", c, m))
    for m in ["P_fix", "e", "e_rx0"]:
        out.append(("sdk_ref", "D16m2", m))
    return out


def tag(j):
    mode, c, m = j
    return mode + "__" + c + ("" if m is None else "__" + m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    if not 1 <= a.workers <= 12:     # P7-E015: parallelism free (caller); at most 12 of 16 logical cores
        raise SystemExit("--workers must be 1..12")
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    os.makedirs(os.path.join(HERE, "parts"), exist_ok=True)
    dlog = open(os.path.join(HERE, "parts", "log_jobs.txt"), "a", encoding="utf-8", newline="\n")

    def say(msg):
        line = "[jobs %s] %s" % (datetime.now().isoformat(timespec="seconds"), msg)
        print(line, flush=True)
        dlog.write(line + "\n"); dlog.flush()

    todo = [j for j in jobs() if not os.path.exists(os.path.join(HERE, "parts", tag(j), "results.csv"))]
    say("python %s; jobs to run %d of %d; parallelism (worker processes) = %d"
        % (sys.executable, len(todo), len(jobs()), a.workers))
    running = []
    while todo or running:
        while todo and len(running) < a.workers:
            j = todo.pop(0)
            cmd = [sys.executable, "-B", os.path.join(HERE, "run.py"), "--modes", j[0], "--cells", j[1]]
            if j[2]:
                cmd += ["--methods", j[2]]
            so = open(os.path.join(HERE, "parts", "stdout_%s.txt" % tag(j)), "w", encoding="utf-8")
            se = open(os.path.join(HERE, "parts", "stderr_%s.txt" % tag(j)), "w", encoding="utf-8")
            running.append((j, subprocess.Popen(cmd, cwd=HERE, env=env, stdout=so, stderr=se), so, se))
            say("start %s" % tag(j))
        for item in list(running):
            j, p, so, se = item
            if p.poll() is not None:
                so.close(); se.close()
                running.remove(item)
                say("end %s rc %d" % (tag(j), p.returncode))
        time.sleep(2)
    say("all jobs finished; aggregate")
    rc = subprocess.call([sys.executable, "-B", os.path.join(HERE, "run.py"), "--aggregate-only"], cwd=HERE, env=env)
    say("aggregate rc %d" % rc)
    dlog.close()
    parts = os.path.join(HERE, "parts")
    with open(os.path.join(HERE, "log.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# P7-E015 log.txt = parts/log_jobs.txt + parts/log_<job>.txt (job order) + log_aggregate.txt\n")
        for name in ["log_jobs.txt"] + ["log_%s.txt" % tag(j) for j in jobs()]:
            p = os.path.join(parts, name)
            fh.write("\n===== parts/%s =====\n" % name)
            if os.path.exists(p):
                with open(p, encoding="utf-8") as src:
                    fh.write(src.read())
            else:
                fh.write("(missing)\n")
            se = os.path.join(parts, "stderr_%s.txt" % name[4:-4])
            if os.path.exists(se) and os.path.getsize(se) > 0:
                fh.write("----- stderr %s -----\n" % os.path.basename(se))
                with open(se, encoding="utf-8", errors="replace") as src:
                    fh.write(src.read())
        fh.write("\n===== log_aggregate.txt =====\n")
        p = os.path.join(HERE, "log_aggregate.txt")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as src:
                fh.write(src.read())
    sys.exit(rc)


if __name__ == "__main__":
    main()
