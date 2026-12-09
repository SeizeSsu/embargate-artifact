"""P7-E027 timing loops, CPU pinning, memory and clock checks (01_B07_사전등록.md v1, 3-5 · 3-6절).

Only time.perf_counter_ns is used for the metric. process_time_ns totals per block are a cross-check column.
"""
import ctypes
import gc
import struct
import time
from ctypes import wintypes

perf_counter_ns = time.perf_counter_ns
process_time_ns = time.process_time_ns

BATCH_TARGET_NS = 2_000_000      # 3-5: smallest power of two with trial batch >= 2 ms
BATCH_WARMUP = 1000
B = 201
SINGLE_WARMUP = 200
N_SINGLE = 2001
N_SINGLE_SLOW = 201
SLOW_WARMUP_MEDIAN_NS = 10_000_000

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.GetCurrentProcess.restype = wintypes.HANDLE
_k32.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
_k32.SetProcessAffinityMask.restype = wintypes.BOOL
_k32.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
_k32.GetProcessAffinityMask.restype = wintypes.BOOL
_k32.GetSystemCpuSetInformation.argtypes = [ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG),
                                            wintypes.HANDLE, wintypes.ULONG]
_k32.GetSystemCpuSetInformation.restype = wintypes.BOOL


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


_k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
_k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL


def memory_info():
    c = PROCESS_MEMORY_COUNTERS()
    c.cb = ctypes.sizeof(c)
    if not _k32.K32GetProcessMemoryInfo(_k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
        raise OSError(ctypes.get_last_error())
    return {"working_set": c.WorkingSetSize, "peak_working_set": c.PeakWorkingSetSize,
            "pagefile": c.PagefileUsage, "peak_pagefile": c.PeakPagefileUsage}


def cpu_sets():
    """GetSystemCpuSetInformation -> list of dict(id, group, lp, core, eff)."""
    n = wintypes.ULONG(0)
    _k32.GetSystemCpuSetInformation(None, 0, ctypes.byref(n), None, 0)
    if n.value == 0:
        raise OSError("GetSystemCpuSetInformation size 0 (err %d)" % ctypes.get_last_error())
    buf = (ctypes.c_ubyte * n.value)()
    if not _k32.GetSystemCpuSetInformation(buf, n, ctypes.byref(n), None, 0):
        raise OSError("GetSystemCpuSetInformation failed (err %d)" % ctypes.get_last_error())
    raw = bytes(buf)
    out = []
    off = 0
    while off < len(raw):
        size, typ = struct.unpack_from("<II", raw, off)
        if size == 0:
            break
        if typ == 0:   # CpuSetInformation
            cid, group, lp, core, llc, numa, eff = struct.unpack_from("<IHBBBBB", raw, off + 8)
            out.append({"id": cid, "group": group, "lp": lp, "core": core, "llc": llc, "numa": numa, "eff": eff})
        off += size
    return out


def affinity():
    pm = ctypes.c_size_t(0)
    sm = ctypes.c_size_t(0)
    if not _k32.GetProcessAffinityMask(_k32.GetCurrentProcess(), ctypes.byref(pm), ctypes.byref(sm)):
        raise OSError(ctypes.get_last_error())
    return pm.value, sm.value


def pin_to_fastest():
    """Pin to the lowest-numbered logical CPU (group 0) with the highest EfficiencyClass (3-5)."""
    sets = [s for s in cpu_sets() if s["group"] == 0]
    if not sets:
        raise RuntimeError("P0: no CPU set information")
    effs = sorted(set(s["eff"] for s in sets))
    if len(effs) < 2:
        raise RuntimeError("P0: EfficiencyClass does not separate cores: %r" % effs)
    top = max(effs)
    lp = min(s["lp"] for s in sets if s["eff"] == top)
    mask = 1 << lp
    if not _k32.SetProcessAffinityMask(_k32.GetCurrentProcess(), mask):
        raise OSError("SetProcessAffinityMask failed (err %d)" % ctypes.get_last_error())
    return lp, mask, sets


def clock_checks(n=1_000_000):
    """K-T1 / K-T2 and the median difference of two consecutive reads (K-T3 single rule)."""
    pc = perf_counter_ns
    xs = [0] * n
    for i in range(n):
        xs[i] = pc()
    dec = 0
    min_pos = None
    diffs = []
    for i in range(1, n):
        dd = xs[i] - xs[i - 1]
        diffs.append(dd)
        if dd < 0:
            dec += 1
        elif dd > 0 and (min_pos is None or dd < min_pos):
            min_pos = dd
    diffs.sort()
    med = diffs[(len(diffs) + 1) // 2 - 1]
    return {"reads": n, "decreases": dec, "min_nonzero_increment_ns": min_pos, "consecutive_diff_p50_ns": med,
            "consecutive_diff_max_ns": diffs[-1]}


# ---------------------------------------------------------------- blocks
class BlockGC:
    """gc.collect(); gc.disable() at block start, gc.enable() at the end; K-T6 reads gc.isenabled() at both ends."""

    def __enter__(self):
        gc.collect()
        gc.disable()
        self.start_enabled = gc.isenabled()
        self.p0 = process_time_ns()
        return self

    def __exit__(self, *exc):
        self.end_enabled = gc.isenabled()
        self.p1 = process_time_ns()
        gc.enable()
        return False

    @property
    def ok(self):
        return (not self.start_enabled) and (not self.end_enabled)


def run_batch(op):
    """op: make_seq(n), batch(seq) -> ns, empty(seq) -> ns, between() (outside timing)."""
    seq = op.make_seq(BATCH_WARMUP)
    op.between()
    op.batch(seq)                                     # warm-up 1,000 operations (time discarded)
    n = 1
    trials = []
    while True:
        seq = op.make_seq(n)
        op.between()
        t = op.batch(seq)
        trials.append((n, t))
        if t >= BATCH_TARGET_NS:
            break
        n *= 2
    seq = op.make_seq(n)
    totals = []
    with BlockGC() as g1:
        for _ in range(B):
            op.between()
            totals.append(op.batch(seq))
    empties = []
    with BlockGC() as g2:
        for _ in range(B):
            empties.append(op.empty(seq))
    op.between()
    return {"n_per_batch": n, "totals": totals, "empties": empties, "trials": trials,
            "gc_ok": g1.ok and g2.ok, "gc_detail": (g1.start_enabled, g1.end_enabled, g2.start_enabled, g2.end_enabled),
            "process_ns": g1.p1 - g1.p0, "perf_ns_sum": sum(totals)}


def run_single(op):
    """op: restore() (outside timing), fn, args."""
    pc = perf_counter_ns
    fn = op.fn
    args = op.args
    restore = op.restore
    warm = []
    for _ in range(SINGLE_WARMUP):
        restore()
        t0 = pc()
        fn(*args)
        t1 = pc()
        warm.append(t1 - t0)
    ws = sorted(warm)
    wmed = ws[(len(ws) + 1) // 2 - 1]
    N = N_SINGLE_SLOW if wmed > SLOW_WARMUP_MEDIAN_NS else N_SINGLE
    samples = []
    with BlockGC() as g:
        for _ in range(N):
            restore()
            t0 = pc()
            fn(*args)
            t1 = pc()
            samples.append(t1 - t0)
    restore()
    return {"n": N, "reduced": N == N_SINGLE_SLOW, "warmup_median_ns": wmed, "samples": samples,
            "gc_ok": g.ok, "gc_detail": (g.start_enabled, g.end_enabled),
            "process_ns": g.p1 - g.p0, "perf_ns_sum": sum(samples)}
