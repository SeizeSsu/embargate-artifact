"""Process start-up wrapper and Windows helpers (registration 01_B11 v1.1 V1-1, V4, V5, V6 E11-1).
Standard library only (ctypes, winreg, runpy).

python -B pinrun.py --mask <hex|none> [--timer-period 1|0] [--tag NAME] (--target FILE.py | --module NAME) -- ARGS...
  1. SetProcessAffinityMask(current process, mask), then GetProcessAffinityMask (read back)
  2. timeBeginPeriod(1) (skipped with --timer-period 0); timeEndPeriod(1) in a finally block
  3. SetProcessInformation(ProcessPowerThrottling): version 1, control EXECUTION_SPEED | IGNORE_TIMER_RESOLUTION,
     state 0 (throttling off, timer-resolution requests honoured); a failure is recorded, the process goes on
  4. one JSON line on stderr: {"pinrun": 1, ...} (stdout is left to the target: MCP stdio servers use it)
  5. sys.argv = [target, ARGS...]; runpy.run_path(target, run_name="__main__"), or runpy.run_module(NAME,
     run_name="__main__", alter_sys=True) for a module inside a package (relative imports)
python -B pinrun.py --topology    core topology (P0-10) and the core plan of both runs, as JSON on stdout

Library use (no wrapper process): setup(mask, timer_period, tag) does steps 1-3 in the calling process and returns
the record of step 4; topology(), plan(), timer_resolution(), timer_caps(), children(), pin_pid(), env_info().
"""
import ctypes
import json
import os
import platform
import subprocess
import sys
import time
from ctypes import wintypes

PROCESS_SET_INFORMATION = 0x0200
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_QUERY_INFORMATION = 0x0400
TH32CS_SNAPPROCESS = 0x00000002
RELATION_PROCESSOR_CORE = 0
PROCESS_POWER_THROTTLING = 4                 # PROCESS_INFORMATION_CLASS ProcessPowerThrottling
PT_VERSION = 1                               # PROCESS_POWER_THROTTLING_CURRENT_VERSION
PT_EXECUTION_SPEED = 0x1
PT_IGNORE_TIMER_RESOLUTION = 0x4

_k32 = None
_winmm = None
_ntdll = None


class _PT_STATE(ctypes.Structure):
    _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]


class _TIMECAPS(ctypes.Structure):
    _fields_ = [("wPeriodMin", wintypes.UINT), ("wPeriodMax", wintypes.UINT)]


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


def _libs():
    global _k32, _winmm, _ntdll
    if _k32 is not None:
        return _k32, _winmm, _ntdll
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.GetCurrentProcess.argtypes = []
    k.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    k.SetProcessAffinityMask.restype = wintypes.BOOL
    k.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t),
                                         ctypes.POINTER(ctypes.c_size_t)]
    k.GetProcessAffinityMask.restype = wintypes.BOOL
    k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.SetProcessInformation.restype = wintypes.BOOL
    k.GetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.GetProcessInformation.restype = wintypes.BOOL
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.OpenProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CloseHandle.restype = wintypes.BOOL
    k.GetLogicalProcessorInformationEx.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    k.GetLogicalProcessorInformationEx.restype = wintypes.BOOL
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    k.Process32FirstW.restype = wintypes.BOOL
    k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    k.Process32NextW.restype = wintypes.BOOL
    w = ctypes.WinDLL("winmm")
    w.timeBeginPeriod.argtypes = [wintypes.UINT]
    w.timeBeginPeriod.restype = wintypes.UINT
    w.timeEndPeriod.argtypes = [wintypes.UINT]
    w.timeEndPeriod.restype = wintypes.UINT
    w.timeGetDevCaps.argtypes = [ctypes.POINTER(_TIMECAPS), wintypes.UINT]
    w.timeGetDevCaps.restype = wintypes.UINT
    n = ctypes.WinDLL("ntdll")
    n.NtQueryTimerResolution.argtypes = [ctypes.POINTER(wintypes.ULONG)] * 3
    n.NtQueryTimerResolution.restype = wintypes.LONG
    _k32, _winmm, _ntdll = k, w, n
    return k, w, n


# ------------------------------------------------------------------ affinity
def _affinity(handle):
    k, _w, _n = _libs()
    pm, sm = ctypes.c_size_t(0), ctypes.c_size_t(0)
    ok = k.GetProcessAffinityMask(handle, ctypes.byref(pm), ctypes.byref(sm))
    return (pm.value, sm.value) if ok else (None, None)


def _power_throttling_off(handle):
    k, _w, _n = _libs()
    st = _PT_STATE(PT_VERSION, PT_EXECUTION_SPEED | PT_IGNORE_TIMER_RESOLUTION, 0)
    ok = k.SetProcessInformation(handle, PROCESS_POWER_THROTTLING, ctypes.byref(st), ctypes.sizeof(st))
    return bool(ok), (0 if ok else ctypes.get_last_error())


def setup(mask, timer_period=1, tag=""):
    """Steps 1-3 in the calling process. Returns the record (also kept as sys._pinrun_info)."""
    k, w, _n = _libs()
    me = k.GetCurrentProcess()
    rec = {"pinrun": 1, "tag": tag, "pid": os.getpid(), "ppid": os.getppid() if hasattr(os, "getppid") else None,
           "mask_req": None if mask is None else hex(mask), "aff_set_ok": None, "aff_err": 0}
    if mask is not None:
        ok = k.SetProcessAffinityMask(me, mask)
        rec["aff_set_ok"] = bool(ok)
        rec["aff_err"] = 0 if ok else ctypes.get_last_error()
    pm, sm = _affinity(me)
    rec["mask_proc"] = None if pm is None else hex(pm)
    rec["mask_sys"] = None if sm is None else hex(sm)
    rec["mask_match"] = (mask is None) or (pm == mask)
    if timer_period:
        rec["tbp_rc"] = int(w.timeBeginPeriod(int(timer_period)))
        rec["tbp_period"] = int(timer_period)
    else:
        rec["tbp_rc"] = None
        rec["tbp_period"] = 0
    ok, err = _power_throttling_off(me)
    rec["pt_ok"] = ok
    rec["pt_err"] = err
    rec["ns"] = time.perf_counter_ns()
    sys._pinrun_info = rec
    return rec


def teardown(rec):
    if rec and rec.get("tbp_period"):
        _k, w, _n = _libs()
        return int(w.timeEndPeriod(int(rec["tbp_period"])))
    return None


# ------------------------------------------------------------------ topology (P0-10)
def topology():
    """Physical cores from GetLogicalProcessorInformationEx(RelationProcessorCore): efficiency class and mask."""
    k, _w, _n = _libs()
    n = wintypes.DWORD(0)
    k.GetLogicalProcessorInformationEx(RELATION_PROCESSOR_CORE, None, ctypes.byref(n))
    buf = ctypes.create_string_buffer(n.value)
    if not k.GetLogicalProcessorInformationEx(RELATION_PROCESSOR_CORE, buf, ctypes.byref(n)):
        raise OSError(ctypes.get_last_error(), "GetLogicalProcessorInformationEx failed")
    raw = buf.raw[:n.value]
    cores = []
    off = 0
    while off < len(raw):
        rel = int.from_bytes(raw[off:off + 4], "little")
        size = int.from_bytes(raw[off + 4:off + 8], "little")
        if rel == RELATION_PROCESSOR_CORE:
            flags = raw[off + 8]
            eff = raw[off + 9]
            gcount = int.from_bytes(raw[off + 30:off + 32], "little")
            masks = []
            for g in range(gcount):
                b = off + 32 + 16 * g
                masks.append({"mask": int.from_bytes(raw[b:b + 8], "little"),
                              "group": int.from_bytes(raw[b + 8:b + 10], "little")})
            cores.append({"flags": flags, "smt": bool(flags & 1), "efficiency_class": eff, "groups": masks})
        off += size
    for c in cores:
        m = c["groups"][0]["mask"] if c["groups"] else 0
        c["mask"] = m
        c["logical"] = [i for i in range(64) if m >> i & 1]
    return {"cores": cores, "n_cores": len(cores), "n_logical": sum(len(c["logical"]) for c in cores),
            "groups": sorted(set(g["group"] for c in cores for g in c["groups"]))}


def plan(topo):
    """Core plan (V4 table). P cores = highest efficiency class, ordered by first logical number: p0 ... p5.
    Each P core is used by its first logical processor only, except the E37 proxies (P cores 3-5 with siblings)."""
    cores = topo["cores"]
    if topo["groups"] != [0]:
        raise RuntimeError("more than one processor group: %r" % (topo["groups"],))
    top = max(c["efficiency_class"] for c in cores)
    P = sorted([c for c in cores if c["efficiency_class"] == top], key=lambda c: c["logical"][0])
    E = sorted([c for c in cores if c["efficiency_class"] != top], key=lambda c: c["logical"][0])
    if len(P) < 6 or not E:
        raise RuntimeError("topology differs from the plan (P cores %d, E cores %d)" % (len(P), len(E)))
    p = [1 << c["logical"][0] for c in P]
    pfull = [c["mask"] for c in P]
    emask = 0
    for c in E:
        emask |= c["mask"]
    return {
        "p_first": [hex(x) for x in p], "p_full": [hex(x) for x in pfull], "e_mask": hex(emask),
        "n_p": len(P), "n_e": len(E),
        "E038": {"client": hex(p[1]), "proxy": hex(p[2]), "server": hex(p[3]), "net": hex(p[4]),
                 "runpy": hex(emask), "empty": [hex(p[0]), hex(p[5])]},
        "E037": {"client": hex(p[1]), "proxy": hex(pfull[3] | pfull[4] | pfull[5]), "server": hex(emask),
                 "net": hex(p[2]), "runpy": hex(emask), "empty": [hex(p[0])]},
        "P0_3": {"timer": hex(p[1]), "runpy": hex(emask)},
    }


# ------------------------------------------------------------------ timer information (V5)
def timer_resolution():
    """ntdll NtQueryTimerResolution: coarsest, finest, current (100 ns units)."""
    _k, _w, n = _libs()
    a, b, c = wintypes.ULONG(0), wintypes.ULONG(0), wintypes.ULONG(0)
    st = n.NtQueryTimerResolution(ctypes.byref(a), ctypes.byref(b), ctypes.byref(c))
    return {"status": int(st), "coarsest_100ns": a.value, "finest_100ns": b.value, "current_100ns": c.value}


def timer_caps():
    _k, w, _n = _libs()
    tc = _TIMECAPS()
    rc = w.timeGetDevCaps(ctypes.byref(tc), ctypes.sizeof(tc))
    return {"rc": int(rc), "period_min_ms": tc.wPeriodMin, "period_max_ms": tc.wPeriodMax}


def perf_counter_cost(n=1000000):
    """n consecutive perf_counter_ns() calls: mean ns per call and the smallest non-zero step."""
    f = time.perf_counter_ns
    vals = [0] * n
    a = f()
    for i in range(n):
        vals[i] = f()
    b = f()
    steps = [y - x for x, y in zip(vals, vals[1:]) if y != x]
    return {"n": n, "mean_ns": (b - a) / n, "min_nonzero_step_ns": min(steps) if steps else None,
            "zero_steps": (n - 1) - len(steps)}


# ------------------------------------------------------------------ processes (P0-11 path (b), leftovers)
def processes():
    k, _w, _n = _libs()
    snap = k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap in (None, ctypes.c_void_p(-1).value):
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot failed")
    out = []
    try:
        e = _PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out.append({"pid": e.th32ProcessID, "ppid": e.th32ParentProcessID, "exe": e.szExeFile})
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return out


def children(pid, procs=None, depth=None):
    """Descendants of pid: list of (level, pid, ppid, exe), level 1 = children."""
    procs = processes() if procs is None else procs
    by_parent = {}
    for p in procs:
        by_parent.setdefault(p["ppid"], []).append(p)
    out = []
    frontier = [(1, pid)]
    seen = {pid}
    while frontier:
        lev, q = frontier.pop(0)
        if depth is not None and lev > depth:
            continue
        for c in by_parent.get(q, []):
            if c["pid"] in seen:
                continue
            seen.add(c["pid"])
            out.append((lev, c["pid"], c["ppid"], c["exe"]))
            frontier.append((lev + 1, c["pid"]))
    return out


def pin_pid(pid, mask, throttle_off=True):
    """Path (b) of V4: OpenProcess + SetProcessAffinityMask + read back (+ power throttling off). Returns a record."""
    k, _w, _n = _libs()
    rec = {"pid": pid, "mask_req": hex(mask), "open_ok": False}
    h = k.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        rec["open_err"] = ctypes.get_last_error()
        return rec
    try:
        rec["open_ok"] = True
        ok = k.SetProcessAffinityMask(h, mask)
        rec["aff_set_ok"] = bool(ok)
        rec["aff_err"] = 0 if ok else ctypes.get_last_error()
        pm, sm = _affinity(h)
        rec["mask_proc"] = None if pm is None else hex(pm)
        rec["mask_match"] = pm == mask
        if throttle_off:
            ok2, err2 = _power_throttling_off(h)
            rec["pt_ok"] = ok2
            rec["pt_err"] = err2
        rec["tbp_rc"] = None
    finally:
        k.CloseHandle(h)
    return rec


def python_exe_pids():
    """PIDs of processes named python.exe (venv launcher and interpreter); pythonw.exe is not counted."""
    return set(p["pid"] for p in processes() if p["exe"].lower() == "python.exe")


def cmdlines(pids):
    """Command lines of the given PIDs (Win32_Process through PowerShell); {pid: command line or ''}."""
    pids = sorted(pids)
    if not pids:
        return {}
    flt = " or ".join("ProcessId=%d" % p for p in pids)
    ps = ("Get-CimInstance Win32_Process -Filter '%s' | ForEach-Object { [string]$_.ProcessId + [char]9 + "
          "[string]$_.CommandLine }" % flt)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                           timeout=60)
        raw = r.stdout
        try:
            txt = raw.decode("utf-8")
        except UnicodeDecodeError:
            txt = raw.decode("cp949", errors="replace")
    except Exception:  # noqa: BLE001
        return {p: None for p in pids}
    out = {}
    for line in txt.splitlines():
        if "\t" in line:
            a, b = line.split("\t", 1)
            if a.strip().isdigit():
                out[int(a.strip())] = b
    return out


def leftover(before, markers, wait_s=10.0, kill=True):
    """v1.1 V3-1: python.exe processes that appeared since `before` and whose command line contains one of
    `markers`, after waiting up to wait_s for normal exit. Those still present are ended (taskkill /T /F; they are
    processes of this run). Returns {"pids": [...], "cmd": {...}, "killed": [...], "waited_s": x}."""
    t0 = time.time()
    ours = {}
    while True:
        new = python_exe_pids() - set(before)
        cl = cmdlines(new) if new else {}
        ours = {p: c for p, c in cl.items() if c and any(m in c for m in markers)}
        if not ours or time.time() - t0 >= wait_s:
            break
        time.sleep(0.5)
    killed = []
    if ours and kill:
        for p in sorted(ours):
            r = subprocess.run(["taskkill", "/PID", str(p), "/T", "/F"], capture_output=True, timeout=30)
            killed.append([p, r.returncode])
    return {"pids": sorted(ours), "cmd": {str(k): v[:300] for k, v in ours.items()}, "killed": killed,
            "waited_s": round(time.time() - t0, 2)}


# ------------------------------------------------------------------ environment (V5)
def env_info():
    out = {"python": sys.version, "executable": sys.executable, "platform_version": platform.version(),
           "platform": platform.platform()}
    wv = sys.getwindowsversion()
    out["getwindowsversion"] = {"major": wv.major, "minor": wv.minor, "build": wv.build,
                                "platform": wv.platform, "service_pack": wv.service_pack}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as kk:
            out["cpu_model"] = winreg.QueryValueEx(kk, "ProcessorNameString")[0].strip()
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as kk:
            for name in ("ProductName", "DisplayVersion", "CurrentBuild", "UBR", "EditionID"):
                try:
                    out["os_" + name] = winreg.QueryValueEx(kk, name)[0]
                except OSError:
                    out["os_" + name] = None
    except OSError as exc:
        out["winreg_error"] = str(exc)
    try:
        p = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, timeout=30)
        try:
            out["powercfg_getactivescheme"] = p.stdout.decode("utf-8").strip()
        except UnicodeDecodeError:
            out["powercfg_getactivescheme"] = p.stdout.decode("cp949", errors="replace").strip()
    except Exception as exc:  # noqa: BLE001
        out["powercfg_error"] = str(exc)
    try:
        out["topology"] = topology()
    except Exception as exc:  # noqa: BLE001
        out["topology_error"] = str(exc)
    out["timer_resolution"] = timer_resolution()
    out["timer_caps"] = timer_caps()
    out["clock_info"] = {}
    for name in ("perf_counter", "monotonic"):
        ci = time.get_clock_info(name)
        out["clock_info"][name] = {"implementation": ci.implementation, "resolution": ci.resolution}
    out["pinrun_self"] = getattr(sys, "_pinrun_info", None)
    return out


# ------------------------------------------------------------------ command line
def command(py, mask, rest, tag, target=None, module=None, timer_period=1):
    """Argument list that starts `py` through this wrapper."""
    here = os.path.dirname(os.path.abspath(__file__))
    cmd = [py, "-B", os.path.join(here, "pinrun.py"), "--mask", "none" if mask is None else str(mask),
           "--timer-period", str(timer_period), "--tag", tag]
    cmd += ["--target", target] if target else ["--module", module]
    return cmd + ["--"] + list(rest)


def _parse(argv):
    opts = {"mask": None, "timer_period": 1, "tag": "", "target": None, "module": None, "topology": False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--":
            return opts, argv[i + 1:]
        if a == "--topology":
            opts["topology"] = True
            i += 1
            continue
        if a not in ("--mask", "--timer-period", "--tag", "--target", "--module"):
            raise SystemExit("pinrun: unknown option %r" % a)
        v = argv[i + 1]
        if a == "--mask":
            opts["mask"] = None if v == "none" else int(v, 16)
        elif a == "--timer-period":
            opts["timer_period"] = int(v)
        else:
            opts[a[2:]] = v
        i += 2
    return opts, []


def main():
    opts, rest = _parse(sys.argv[1:])
    if opts["topology"]:
        topo = topology()
        try:
            pl = plan(topo)
        except Exception as exc:  # noqa: BLE001
            pl = {"error": str(exc)}
        sys.stdout.write(json.dumps({"topology": topo, "plan": pl}, indent=1) + "\n")
        return
    if not (opts["target"] or opts["module"]):
        raise SystemExit("pinrun: --target or --module is required")
    rec = setup(opts["mask"], opts["timer_period"], opts["tag"] or (opts["target"] or opts["module"]))
    rec["target"] = opts["target"] or opts["module"]
    sys.stderr.write(json.dumps(rec, separators=(",", ":")) + "\n")
    sys.stderr.flush()
    import runpy
    try:
        if opts["target"]:
            sys.argv = [opts["target"]] + rest
            runpy.run_path(opts["target"], run_name="__main__")
        else:
            sys.argv = [opts["module"]] + rest
            runpy.run_module(opts["module"], run_name="__main__", alter_sys=True)
    finally:
        teardown(rec)


if __name__ == "__main__":
    main()
