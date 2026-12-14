"""E37 / E38 pre-run check P0-3 (registration 01_B11 0절 P0-3; v1.1 V5 table S11c): clock information,
lateness of asyncio.sleep on the default Windows event loop, lateness of the v1.1 wait_until, comparability of
perf_counter_ns between two processes, cost of reading perf_counter_ns, timer resolution. Recorded only; kappa is set
by the rule of v1.1 V1-4 (smoke S1 / S2), not by these values.

Start it through pinrun.py with --timer-period 0 (core mask, power throttling off, NO timeBeginPeriod), so that
the first state is the default timer state of this process:
python -B pinrun.py --mask <p1> --timer-period 0 --tag p0_timer --target p0_timer.py -- --out p0_timer.json

  states        "default" (this process has not called timeBeginPeriod), then timeBeginPeriod(1) is called here and
                the same measurements run again as "period1"; timeEndPeriod(1) at the end
  sleep         per state: s in {0, 5, 50, 300} ms x 200: lateness = (perf_counter_ns after - before) - s, in ns
                (negative = woke early); one call of asyncio.sleep(s) each, no re-check
  wait_until    per state: 200 absolute deadlines 5 ms apart (D_i = D_0 + i * 5 ms), lateness from e037rt.wait_until
  cross         per state: a child process (started through pinrun.py with the same mask and timer period as the
                state) answers 20 pings with its perf_counter_ns; diff = child - (before + after) / 2
  read_cost     perf_counter_ns 10^6 consecutive calls: mean ns per call, smallest non-zero step (once)
  resolution    NtQueryTimerResolution and timeGetDevCaps before, in each state, and after
python -B p0_timer.py --child      (internal) the ping child
"""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pinrun  # noqa: E402
from e037rt import wait_until  # noqa: E402

SLEEP_MS = [0, 5, 50, 300]
REPS = 200
PINGS = 20
WU_PERIOD_NS = 5_000_000
WU_REPS = 200


def rank(sorted_vals, p):
    n = len(sorted_vals)
    r = (p * n + 99) // 100
    return sorted_vals[max(r, 1) - 1]


def summ(vals):
    s = sorted(vals)
    return {"n": len(s), "p50_ns": rank(s, 50), "p99_ns": rank(s, 99), "max_ns": s[-1], "min_ns": s[0],
            "early_count": sum(1 for x in s if x < 0), "values_ns": vals}


async def sleeps():
    out = {}
    for ms in SLEEP_MS:
        late = []
        for _ in range(REPS):
            a = time.perf_counter_ns()
            await asyncio.sleep(ms / 1000.0)
            b = time.perf_counter_ns()
            late.append((b - a) - ms * 1000000)
        out[str(ms)] = summ(late)
    return out


async def waits():
    d0 = time.perf_counter_ns() + WU_PERIOD_NS
    late = []
    for i in range(WU_REPS):
        late.append(await wait_until(d0 + i * WU_PERIOD_NS))
    return summ(late)


def cross(mask_hex, period):
    cmd = pinrun.command(sys.executable, mask_hex, ["--child"], "p0_timer_child", target=os.path.abspath(__file__),
                         timer_period=period)
    child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    rows = []
    for _ in range(PINGS):
        a = time.perf_counter_ns()
        child.stdin.write("x\n")
        child.stdin.flush()
        c = int(child.stdout.readline())
        b = time.perf_counter_ns()
        rows.append({"before": a, "child": c, "after": b, "diff_ns": c - (a + b) // 2, "inside": int(a <= c <= b),
                     "rtt_ns": b - a})
    child.stdin.close()
    child.wait(timeout=10)
    err = child.stderr.read()
    return {"pings": rows, "max_abs_diff_ns": max(abs(r["diff_ns"]) for r in rows),
            "all_inside": int(all(r["inside"] for r in rows)), "max_rtt_ns": max(r["rtt_ns"] for r in rows),
            "child_pinrun": err.strip().splitlines()[0] if err.strip() else None}


def state(mask_hex, period):
    return {"resolution": pinrun.timer_resolution(), "sleep": asyncio.run(sleeps()), "wait_until": asyncio.run(waits()),
            "cross": cross(mask_hex, period), "resolution_after": pinrun.timer_resolution()}


def child():
    for _line in sys.stdin:
        sys.stdout.write("%d\n" % time.perf_counter_ns())
        sys.stdout.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--child", action="store_true")
    a = ap.parse_args()
    if a.child:
        child()
        return
    me = getattr(sys, "_pinrun_info", None) or {}
    mask_hex = me.get("mask_req")
    info = {}
    for name in ("perf_counter", "monotonic", "time"):
        ci = time.get_clock_info(name)
        info[name] = {"implementation": ci.implementation, "resolution": ci.resolution, "monotonic": ci.monotonic,
                      "adjustable": ci.adjustable}
    _loop = asyncio.new_event_loop()
    loop_cls = type(_loop).__name__
    _loop.close()
    res = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "python": sys.version, "clock_info": info,
           "event_loop": loop_cls, "pinrun_self": me, "timer_caps": pinrun.timer_caps(),
           "resolution_before": pinrun.timer_resolution(), "read_cost": pinrun.perf_counter_cost(1000000),
           "spin_ns": 3000000}
    if me.get("tbp_period"):
        res["warning"] = "process started with a timer period; the default state is not the default"
    res["states"] = {"default": state(mask_hex, 0)}
    _k, w, _n = pinrun._libs()
    rc = int(w.timeBeginPeriod(1))
    try:
        res["tbp_rc"] = rc
        res["states"]["period1"] = state(mask_hex, 1)
    finally:
        res["tep_rc"] = int(w.timeEndPeriod(1))
    res["resolution_end"] = pinrun.timer_resolution()
    res["ended"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)
    print("read_cost mean %.1f ns, min non-zero step %s ns; timeGetDevCaps %s; timeBeginPeriod rc %d" % (
        res["read_cost"]["mean_ns"], res["read_cost"]["min_nonzero_step_ns"], res["timer_caps"], rc))
    for st in ("default", "period1"):
        S = res["states"][st]
        print("[%s] resolution %s" % (st, S["resolution"]))
        for ms in SLEEP_MS:
            s = S["sleep"][str(ms)]
            print("[%s] sleep %d ms: p50 %.3f ms p99 %.3f ms max %.3f ms min %.3f ms early %d/%d" % (
                st, ms, s["p50_ns"] / 1e6, s["p99_ns"] / 1e6, s["max_ns"] / 1e6, s["min_ns"] / 1e6, s["early_count"],
                s["n"]))
        wu = S["wait_until"]
        print("[%s] wait_until 5 ms period x %d: p50 %.3f ms p99 %.3f ms max %.3f ms early %d" % (
            st, wu["n"], wu["p50_ns"] / 1e6, wu["p99_ns"] / 1e6, wu["max_ns"] / 1e6, wu["early_count"]))
        print("[%s] cross-process max |diff| %.3f ms, all inside %d" % (st, S["cross"]["max_abs_diff_ns"] / 1e6,
                                                                       S["cross"]["all_inside"]))
    print("clock_info %s loop %s" % (json.dumps(info), loop_cls))


if __name__ == "__main__":
    main()
