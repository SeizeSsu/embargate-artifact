"""E40 orchestrator. Every path is relative to this folder, or given with --out; nothing outside is read.

python -B run.py check             environment check (changes nothing, stops no process)
python -B run.py smoke             one very short block per condition; no time value is kept
python -B run.py main              10 rounds x 9 conditions; the same command continues after an interruption
python -B run.py repro             rounds 1-3 again, into its own folder, and a comparison with main when it exists
python -B run.py collect --to FOLDER   copy finished output into FOLDER (sha256 compared, nothing overwritten)
python -B run.py pack              results, logs, environment records and a sha256 list -> one zip
python -B run.py manifest          (author only) rewrite manifest_sha256.csv

Output: <this folder>/out/{check,smoke,main,repro}; --out FOLDER replaces <this folder>/out.
First attempts are the main values. A block that fails (or a PA / PH block with a failed call) is run once more at the
end of its round (attempt 2). An attempt that was interrupted before it wrote its output left no values: it is kept in
attempts.jsonl and counted, and the block starts again under the same attempt number.
To pause between two blocks, create a file named STOP in the output folder of the run (delete it before going on).
"""
import argparse
import csv
import ctypes
import hashlib
import importlib.metadata as im
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "code")
sys.path.insert(0, HERE)
sys.path.insert(0, CODE)
import analyze as A  # noqa: E402
import pinrun  # noqa: E402

MANIFEST = "manifest_sha256.csv"
TOP_FILES = ["run.py", "analyze.py", "config.yaml", "requirements.txt", "env_capture.ps1", "RUN.md", "origin_sha256.csv"]
SYNC_WORDS = ("dropbox", "onedrive", "google drive", "googledrive", "icloud")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def dec(b):
    for enc in ("utf-8", "mbcs"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("utf-8", "replace")


class Log:
    def __init__(self, path):
        self.path = path

    def __call__(self, msg):
        line = "%s %s" % (now(), msg)
        print(line, flush=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def code_files():
    out = list(TOP_FILES)
    for d in ("code", "code/freshgate"):
        out += sorted(d + "/" + f for f in os.listdir(os.path.join(HERE, d)) if f.endswith(".py"))
    return out


# ------------------------------------------------------------------ cores
def core_plan(topo, override=None):
    """Roles on separate physical cores, first logical processor of each (rule fixed before any measurement).
    T1  >= 5 cores of the fastest class: client p1, proxy p2, servers p3, registry + relay p4 (the E38 plan); p0
        is left free; run.py on the slower cores, or on p5 and later, or on p0 when there is nothing else
    T2  4 cores of the fastest class: client p1, proxy p2, servers p3, registry + relay p0; run.py on the slower cores
        or p0
    otherwise no plan: the run does not start."""
    if override:
        return dict(override, tier="override")
    if topo["groups"] != [0]:
        raise RuntimeError("more than one processor group: %r" % (topo["groups"],))
    cores = sorted(topo["cores"], key=lambda c: c["logical"][0])
    top = max(c["efficiency_class"] for c in cores)
    fast = [1 << c["logical"][0] for c in cores if c["efficiency_class"] == top]
    slow = 0
    for c in cores:
        if c["efficiency_class"] != top:
            slow |= c["mask"]
    if len(fast) >= 5:
        rest = slow or (sum(fast[5:]) if len(fast) > 5 else fast[0])
        m, tier = {"client": fast[1], "proxy": fast[2], "server": fast[3], "net": fast[4], "runpy": rest}, "T1"
    elif len(fast) == 4:
        m, tier = {"client": fast[1], "proxy": fast[2], "server": fast[3], "net": fast[0], "runpy": slow or fast[0]}, "T2"
    else:
        raise RuntimeError("only %d cores of the fastest class; the plan needs at least 4" % len(fast))
    return dict({k: hex(v) for k, v in m.items()}, tier=tier)


# ------------------------------------------------------------------ environment check
class _MEM(ctypes.Structure):
    _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(x, ctypes.c_ulonglong) for x in
               ("total", "avail", "tp", "ap", "tv", "av", "ax")]


class _POW(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]


def load_sample(n=5):
    """The E35 sample: Get-Counter, n seconds. Returns (values, error text)."""
    cmd = ("(Get-Counter '\\Processor(_Total)\\% Processor Time' -SampleInterval 1 -MaxSamples " + str(n) + ").CounterSamples | "
           "ForEach-Object { $_.CookedValue.ToString([cultureinfo]::InvariantCulture) }")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, timeout=90)
        v = [float(x) for x in dec(p.stdout).split()]
        return v, "" if v else (dec(p.stderr).strip()[:200] or "no output")
    except Exception as exc:  # noqa: BLE001
        return [], str(exc)[:200]


def proc_snapshot():
    """{pid: (name, cpu 100 ns, transferred bytes)} of every process (Win32_Process, read only)."""
    cmd = ("Get-CimInstance Win32_Process | ForEach-Object { '{0}|{1}|{2}|{3}' -f $_.ProcessId, $_.Name, "
           "($_.KernelModeTime + $_.UserModeTime), ($_.ReadTransferCount + $_.WriteTransferCount) }")
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, timeout=90)
    out = {}
    for line in dec(p.stdout).splitlines():
        x = line.strip().split("|")
        if len(x) == 4 and x[0].isdigit():
            out[int(x[0])] = (x[1], int(x[2]), int(x[3]))
    return out


def activity(a, b, dt):
    """Per process name: CPU % of one logical processor and MB transferred between two snapshots."""
    by = {}
    for pid, (name, cpu, io) in b.items():
        if pid == 0 or pid == os.getpid() or pid not in a or a[pid][0] != name:
            continue
        x = by.setdefault(name, [0, 0.0, 0.0])
        x[0] += 1
        x[1] += (cpu - a[pid][1]) / 1e7 / dt * 100
        x[2] += (io - a[pid][2]) / 1e6
    return sorted(([n] + v for n, v in by.items()), key=lambda r: -r[2])


def norm(s):
    return re.sub(r"[-_.]+", "-", s).lower()


def check(cfg, out, quick=False):
    """Returns (list of [level, item, text], info). FAIL stops smoke / main / repro; WARN is only reported."""
    rows = []

    def add(level, item, text):
        rows.append([level, item, text])

    bad = []
    with open(os.path.join(HERE, MANIFEST), encoding="utf-8") as fh:
        man = {r["file"]: r["sha256"] for r in csv.DictReader(fh)}
    for f in sorted(set(man) | set(code_files())):
        p = os.path.join(HERE, f)
        if f not in man or not os.path.exists(p) or sha256(p) != man[f]:
            bad.append(f)
    add("FAIL" if bad else "PASS", "sha256 manifest", "different or missing: %s" % bad if bad else "%d files equal" % len(man))
    bad = [f for f, h in cfg["fixed_sha256"].items()
           if not os.path.exists(os.path.join(HERE, f)) or sha256(os.path.join(HERE, f)) != h]
    add("FAIL" if bad else "PASS", "sha256 reused code",
        "different: %s" % bad if bad else "%d reused files equal to their origin" % len(cfg["fixed_sha256"]))
    v = sys.version.split()[0]
    good = v == cfg["python_version"] and struct.calcsize("P") == 8 and sys.implementation.name == "cpython"
    add("PASS" if good else "FAIL", "python", "%s %d bit (needed %s, 64 bit)" % (v, struct.calcsize("P") * 8, cfg["python_version"]))
    if sys.prefix == sys.base_prefix:
        add("WARN", "venv", "this python is not a virtual environment")
    with open(os.path.join(HERE, cfg["requirements"]), encoding="utf-8") as fh:
        req = dict(x.strip().split("==") for x in fh if "==" in x)
    need = {norm(k): x for k, x in req.items()}
    have = {norm(d.metadata["Name"]): d.version for d in im.distributions() if d.metadata["Name"]}
    miss = ["%s==%s (here: %s)" % (k, x, have.get(k, "missing")) for k, x in need.items() if have.get(k) != x]
    add("FAIL" if miss else "PASS", "packages", "; ".join(miss) if miss else "%d packages equal to requirements.txt" % len(need))
    extra = sorted(set(have) - set(need) - {"pip", "setuptools", "wheel"})
    if extra:
        add("WARN", "extra packages", ", ".join(extra))
    low = os.path.abspath(out).lower()
    one = [os.environ.get(k, "").lower() for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")]
    synced = any(w in low for w in SYNC_WORDS) or any(o and low.startswith(o) for o in one)
    add("FAIL" if synced else "PASS", "output folder",
        os.path.abspath(out) + (" is inside a synced folder; move the whole folder to a local one" if synced else ""))
    exes = [p["exe"].lower() for p in pinrun.processes()]
    n = sum(x.startswith("dropbox") for x in exes)
    if n:
        add("WARN", "Dropbox", "%d process(es) running; quit Dropbox by hand before main (this program stops nothing)" % n)
    else:
        add("PASS", "Dropbox", "not running (or not installed)")
    if "onedrive.exe" in exes:
        add("WARN", "OneDrive", "running; consider pausing it by hand")
    free = shutil.disk_usage(HERE).free / 2**30
    add("PASS" if free > 1 else "FAIL", "disk", "%.1f GB free" % free)
    info = {"time": now(), "env": pinrun.env_info()}
    e = info["env"]
    masks = None
    try:
        topo = e["topology"]
        masks = core_plan(topo, cfg.get("core_plan_override"))
        cls = {}
        for c in topo["cores"]:
            cls[c["efficiency_class"]] = cls.get(c["efficiency_class"], 0) + 1
        add("PASS", "cores", "%d physical, %d logical, cores per efficiency class %s (highest = P cores); plan %s" % (
            topo["n_cores"], topo["n_logical"], cls, masks))
    except Exception as exc:  # noqa: BLE001
        add("FAIL", "cores", str(exc))
    info["masks"] = masks
    m = _MEM()
    m.n = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    info["ram_bytes"] = m.total
    add("PASS", "machine", "%s; RAM %.1f GB; %s %s build %s.%s" % (
        e.get("cpu_model"), m.total / 2**30, e.get("os_ProductName"), e.get("os_DisplayVersion"), e.get("os_CurrentBuild"), e.get("os_UBR")))
    add("PASS", "power plan", e.get("powercfg_getactivescheme", "unknown"))
    pw = _POW()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(pw))
    info["ac_line"] = pw.ac
    if pw.ac == 0:
        add("WARN", "power", "running on battery; connect the power supply")
    rec = pinrun.setup(int(masks["runpy"], 16) if masks else None, 1, "run.py")
    info["pinrun_self"] = rec
    good = rec["mask_match"] and rec["tbp_rc"] == 0
    add("PASS" if good else "FAIL", "affinity, 1 ms timer", "mask ok %s, timeBeginPeriod rc %s" % (rec["mask_match"], rec["tbp_rc"]))
    if not rec["pt_ok"]:
        add("WARN", "power throttling", "could not be switched off for the process (error %s); recorded" % rec["pt_err"])
    if not quick:
        t = time.time()
        try:
            s0 = proc_snapshot()
            t = time.time()
        except Exception:  # noqa: BLE001
            s0 = {}
        ld, err = load_sample()
        try:
            act = activity(s0, proc_snapshot(), time.time() - t)
        except Exception:  # noqa: BLE001
            act = []
        info["activity"] = act
        busy = [r for r in act if r[2] >= 5.0][:10]
        if not act:
            add("WARN", "busy processes", "the process list could not be read")
        else:
            add("WARN" if busy else "PASS", "busy processes", "; ".join(
                "%s x%d: CPU %.0f %% of one core, %.1f MB read/written" % tuple(r) for r in busy)
                or "no process used 5 % or more of one core")
        db = [r for r in act if r[0].lower() == "dropbox.exe"]
        if db:
            moving = db[0][2] >= 5.0 or db[0][3] >= 1.0
            add("WARN", "Dropbox activity", "%s in the sample: CPU %.0f %% of one core, %.1f MB read/written (estimate from CPU and I/O; "
                "Dropbox gives no status to other programs)" % ("probably syncing" if moving else "looks idle", db[0][2], db[0][3]))
        info["load"] = ld
        if not ld:
            add("WARN", "load sample", "Get-Counter failed: %s; blocks will have no load value" % err)
        else:
            x = sum(ld) / len(ld)
            add("WARN" if x > 15 else "PASS", "CPU load", "%.1f %% mean over 5 s%s" % (x, "; close other programs" if x > 15 else ""))
    return rows, info


def show(rows):
    for lv, item, text in rows:
        print("[%s] %-22s %s" % (lv, item, text))
    nf, nw = (sum(r[0] == x for r in rows) for x in ("FAIL", "WARN"))
    print("RESULT: %s (%d FAIL, %d WARN)" % ("not ready" if nf else "ready", nf, nw), flush=True)
    return nf == 0


# ------------------------------------------------------------------ blocks
def env_capture(out, label, log):
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                        os.path.join(HERE, "env_capture.ps1"), "-Py", sys.executable, "-Label", label],
                       capture_output=True, timeout=300)
    with open(os.path.join(out, "env.txt"), "a", encoding="utf-8") as fh:
        fh.write(dec(p.stdout).replace("\r\n", "\n"))
        if p.stderr.strip():
            fh.write("\n[stderr]\n" + dec(p.stderr))
    log("environment %s recorded (rc=%s)" % (label, p.returncode))


def kill_tree(proc):
    """Ends the block process that this program started, with its children."""
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=30)
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        pass


def append(path, obj):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def run_block(cfg, out, masks, bid, cond, att, warm, meas, log, smoke=False):
    bdir = os.path.join(out, "blocks")
    t = A.tag(bid, cond, att)
    path = os.path.join(bdir, t + ".json")
    ev = os.path.join(out, "attempts.jsonl")
    load, lerr = ([], "") if smoke else load_sample()
    if lerr:
        log("load sample failed: %s" % lerr)
    append(ev, {"ev": "start", "block_id": bid, "cond": cond, "attempt": att, "time": now(), "load": load})
    before = pinrun.python_exe_pids()
    cmd = pinrun.command(sys.executable, masks["client"],
                         ["--cond", cond, "--config", os.path.join(HERE, "config.yaml"), "--warm", str(warm), "--meas", str(meas),
                          "--masks", json.dumps(masks), "--out", path, "--errlog", os.path.join(bdir, t + "_stderr.txt")]
                         + (["--strip-times"] if smoke else []), "client", target=os.path.join(CODE, "e040block.py"))
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    t0 = time.time()
    with open(os.path.join(bdir, t + "_client.txt"), "ab") as fh:
        p = subprocess.Popen(cmd, cwd=CODE, env=env, stdin=subprocess.DEVNULL, stdout=fh, stderr=fh,
                             creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            while p.poll() is None and time.time() - t0 < cfg["block_timeout_s"]:
                time.sleep(0.25)       # Popen.wait cannot be interrupted with Ctrl+C on Windows
            rc = p.poll()
            if rc is None:
                kill_tree(p)
                rc = "timeout"
        except BaseException:          # Ctrl+C: end this block, keep the record of the interruption
            kill_tree(p)
            pinrun.leftover(before, [CODE], wait_s=5)
            if os.path.exists(path):
                k = 1
                while os.path.exists(path + ".interrupted%d" % k):
                    k += 1
                os.replace(path, path + ".interrupted%d" % k)
            append(ev, {"ev": "interrupted", "block_id": bid, "cond": cond, "attempt": att, "time": now()})
            raise
    left = pinrun.leftover(before, [CODE])
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"ok": False, "cond": cond, "error": "no output (rc=%s)" % rc}, fh)
    with open(path, encoding="utf-8") as fh:
        res = json.load(fh)
    append(ev, {"ev": "end", "block_id": bid, "cond": cond, "attempt": att, "time": now(), "rc": rc, "ok": res.get("ok"),
                "wall_s": round(time.time() - t0, 1), "leftover": left["pids"], "killed": left["killed"]})
    if not res.get("ok"):
        log("block %s FAILED rc=%s %s" % (t, rc, res.get("error")))
        return res, []
    v = A.violations(cond, res, warm, meas)
    log("block %s ok n=%d call errors=%d verdicts=%s queries=%s%s%s" % (
        t, meas, res["err"], res.get("verdict_mix_meas", "-"), res.get("query_rows_meas", "-"),
        " leftover=%s" % left["pids"] if left["pids"] else "", " VIOLATION %s" % v if v else ""))
    return res, v


def pin_lines(out, t):
    """pinrun records of every process of a block (from its stderr files)."""
    recs = []
    for s in ("_stderr.txt", "_stderr.txt.net", "_client.txt"):
        p = os.path.join(out, "blocks", t + s)
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as fh:
                recs += [json.loads(x) for x in fh if x.startswith('{"pinrun"')]
    return recs


def needs_retry(res):
    return not res.get("ok") or res["err"] > 0


def measure(cfg, out, mode, masks, log):
    rounds = cfg["rounds"] if mode == "main" else cfg["repro_rounds"]
    warm, meas = cfg["warmup_calls"], cfg["measured_calls"]
    order = A.block_order(cfg, rounds)
    A.write(os.path.join(out, "block_order.csv"), ["block_id", "round", "pos", "cond"], order)
    stopped = os.path.join(out, "STOPPED.json")
    if os.path.exists(stopped):
        log("this run was stopped by a violation (STOPPED.json); it does not go on. Report it.")
        return "violation"
    t0 = time.time()

    def one(bid, cond, att):
        p = os.path.join(out, "blocks", A.tag(bid, cond, att) + ".json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                res = json.load(fh)
            v = A.violations(cond, res, warm, meas) if res.get("ok") else []
        else:
            if os.path.exists(os.path.join(out, "STOP")):
                raise KeyboardInterrupt("STOP file")
            res, v = run_block(cfg, out, masks, bid, cond, att, warm, meas, log)
        if v:
            with open(stopped, "w", encoding="utf-8") as fh:
                json.dump({"block_id": bid, "cond": cond, "attempt": att, "violations": v, "time": now()}, fh)
        return res, v

    for rnd in range(1, rounds + 1):
        redo = []
        for bid, r, pos, cond in order:
            if r != rnd:
                continue
            res, v = one(bid, cond, 1)
            if v:
                log("STOP: regression or invariant violated in block %d: %s" % (bid, v))
                return "violation"
            if needs_retry(res):
                redo.append((bid, cond))
        for bid, cond in redo:
            _res, v = one(bid, cond, 2)
            if v:
                log("STOP: regression or invariant violated in block %d attempt 2: %s" % (bid, v))
                return "violation"
        log("round %d of %d complete (%.1f min in this session)" % (rnd, rounds, (time.time() - t0) / 60))
    if time.time() - t0 > 2 * 3600 * cfg["time_estimate_h"]:
        log("note: longer than twice the registered estimate")
    return "done"


def smoke(cfg, out, masks, log):
    """One short block per condition; functional checks only, time values are dropped before the file is written."""
    warm, meas = cfg["smoke"]["warmup_calls"], cfg["smoke"]["measured_calls"]
    bad = 0
    for i, cond in enumerate(cfg["conditions"]):
        res, v = run_block(cfg, out, masks, i, cond, 1, warm, meas, log, smoke=True)
        pins = pin_lines(out, A.tag(i, cond, 1))
        kind, r = A.split(cond)
        want = {"D": 2, "PT": 8, "PG": 8, "PA": 9, "PH": 9}[kind]
        errs = list(v)
        if needs_retry(res):
            errs.append("block failed or call error")
        if len(pins) != want or not all(x["mask_match"] and x["tbp_rc"] == 0 for x in pins):
            errs.append("pinned processes %d of %d, or a mask / timer call failed" % (len(pins), want))
        if r is not None and res.get("ok") and (res["relay_row_len"] != [12] or res["relay_hold_ns_set"] != [r * 10**6]
                                                or res["relay_errors"]):
            errs.append("relay record: %s %s %s" % (res["relay_row_len"], res["relay_hold_ns_set"], res["relay_errors"]))
        bad += bool(errs)
        log("SMOKE %-5s %s" % (cond, "FAIL %s" % errs if errs else "PASS (%d pinned processes)" % len(pins)))
    log("SMOKE RESULT: %s" % ("FAIL in %d condition(s)" % bad if bad else "PASS, 9 of 9 conditions"))
    return bad == 0


def session(cfg, root, mode, allow_dropbox):
    out = os.path.join(root, mode)
    if mode == "smoke":
        out = os.path.join(out, time.strftime("%Y%m%d_%H%M%S"))
    rows, info = check(cfg, root, quick=mode == "smoke")
    if not show(rows):
        return 1
    if mode != "smoke" and any(r[1] == "Dropbox" and r[0] == "WARN" for r in rows) and not allow_dropbox:
        print("Dropbox is running. Quit it by hand and start again (or add --allow-dropbox; this is then recorded).")
        return 1
    os.makedirs(os.path.join(out, "blocks"), exist_ok=True)
    import msvcrt
    lock = open(os.path.join(root, "run.lock"), "a+")
    try:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        print("another run.py is using this output folder")
        return 1
    old = [p for p, c in pinrun.cmdlines(pinrun.python_exe_pids()).items() if c and "e040block.py" in c]
    if old:
        print("a block of an earlier session is still running (process %s); wait for it to end and start again" % old)
        return 1
    log = Log(os.path.join(out, "log.txt"))
    head = {"manifest": sha256(os.path.join(HERE, MANIFEST)), "cpu": info["env"].get("cpu_model"), "masks": info["masks"], "mode": mode}
    hp = os.path.join(out, "run_header.json")
    if os.path.exists(hp):
        with open(hp, encoding="utf-8") as fh:
            if json.load(fh) != head:
                log("the code, the machine or the core plan differs from the first session; not continued")
                return 1
    else:
        with open(hp, "w", encoding="utf-8") as fh:
            json.dump(head, fh, indent=1)
    append(os.path.join(out, "sessions.jsonl"), {"check": rows, "info": info, "allow_dropbox": allow_dropbox})
    log("START P7-E040 %s python=%s plan=%s" % (mode, sys.version.split()[0], info["masks"]))
    for f in code_files() + [MANIFEST]:
        log("sha256 %s %s" % (sha256(os.path.join(HERE, f)), f))
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)       # no automatic sleep while this program runs
    if mode == "smoke":
        ok = smoke(cfg, out, info["masks"], log)
        log("END smoke")
        return 0 if ok else 1
    env_capture(out, "BEFORE", log)
    try:
        status = measure(cfg, out, mode, info["masks"], log)
    except KeyboardInterrupt as exc:
        log("INTERRUPTED (%s). The same command continues where it stopped." % (str(exc) or "Ctrl+C"))
        return 2
    env_capture(out, "AFTER", log)
    log("measurement status: %s" % status)
    rounds = cfg["rounds"] if mode == "main" else cfg["repro_rounds"]
    if status == "done":
        log("aggregation (a few minutes)")
        acc, hyp = A.aggregate(cfg, out, rounds, log)
        for x in acc:
            log("accounting %s = %s" % tuple(x))
        for x in hyp:
            log("verdict %s %s: %s (%s)" % tuple(x))
        m = os.path.join(root, "main")
        if mode == "repro" and os.path.exists(os.path.join(m, "hypotheses.csv")):
            for x in A.compare(m, out):
                if x[2] == "verdict":
                    log("reproduction %s %s: main %s, repro %s, same=%s" % (x[0], x[1], x[3], x[4], x[5]))
    log("END %s %s" % (mode, status))
    return 0 if status == "done" else 1


def collect(root, to):
    """Copies main and repro to `to` (same names); a file that exists there is compared, never overwritten."""
    n = same = bad = 0
    for m in ("main", "repro"):
        if os.path.exists(os.path.join(root, m)) and not os.path.exists(os.path.join(root, m, "hypotheses.csv")):
            print("%s is not complete; it is copied as it is only after it ends. Nothing copied." % m)
            return 1
    rows = []
    for m in ("main", "repro"):
        for d, _s, fs in os.walk(os.path.join(root, m)):
            for f in fs:
                p = os.path.join(d, f)
                rel = os.path.relpath(p, root)
                q = os.path.join(to, rel)
                if not os.path.exists(q):
                    os.makedirs(os.path.dirname(q), exist_ok=True)
                    shutil.copy2(p, q)
                    n += 1
                else:
                    same += 1
                a, b = sha256(p), sha256(q)
                bad += a != b
                rows.append([rel.replace("\\", "/"), a, int(a == b)])
    if rows:
        A.write(os.path.join(to, "results_sha256.csv"), ["file", "sha256_local", "copy_equal"], sorted(rows))
    print("copied %d, already there %d, different %d -> %s" % (n, same, bad, to))
    return 0 if rows and not bad else 1


def pack(root):
    """results zip: everything under the output folder plus config, manifest and a sha256 list."""
    files = [(os.path.join(HERE, f), "code_record/" + f) for f in ("config.yaml", MANIFEST, "requirements.txt", "origin_sha256.csv")]
    for d, _s, fs in os.walk(root):
        for f in fs:
            if f != "run.lock":
                p = os.path.join(d, f)
                files.append((p, "out/" + os.path.relpath(p, root).replace("\\", "/")))
    name = os.path.join(HERE, "e040_results_%s.zip" % time.strftime("%Y%m%d_%H%M%S"))
    lines = ["file,bytes,sha256"]
    with zipfile.ZipFile(name, "w", zipfile.ZIP_DEFLATED) as z:
        for p, arc in sorted(files, key=lambda x: x[1]):
            with open(p, "rb") as fh:
                data = fh.read()
            z.writestr(arc, data)
            lines.append("%s,%d,%s" % (arc, len(data), hashlib.sha256(data).hexdigest()))
        z.writestr("results_sha256.csv", "\n".join(lines) + "\n")
    with zipfile.ZipFile(name) as z:
        bad = z.testzip()
    for m in ("main", "repro"):
        done = os.path.exists(os.path.join(root, m, "hypotheses.csv"))
        print("%s: %s" % (m, "complete" if done else "NOT complete (packed as it is)"))
    print("%s\nfiles %d, zip test %s\nsha256 %s" % (name, len(files), "ok" if bad is None else bad, sha256(name)))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["check", "smoke", "main", "repro", "collect", "pack", "manifest"])
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--to")
    ap.add_argument("--allow-dropbox", action="store_true")
    a = ap.parse_args()
    if sys.platform != "win32":
        sys.exit("Windows only")
    cfg = A.load_cfg()
    root = os.path.abspath(a.out)
    if a.command == "manifest":
        A.write(os.path.join(HERE, MANIFEST), ["file", "bytes", "sha256"],
                [[f, os.path.getsize(os.path.join(HERE, f)), sha256(os.path.join(HERE, f))] for f in code_files()])
        return 0
    if a.command == "collect":
        if not a.to:
            sys.exit("collect needs --to FOLDER")
        return collect(root, os.path.abspath(a.to))
    if a.command == "pack":
        return pack(root)
    if a.command == "check":
        rows, info = check(cfg, root)
        ok = show(rows)
        d = os.path.join(root, "check")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, time.strftime("check_%Y%m%d_%H%M%S.json")), "w", encoding="utf-8") as fh:
            json.dump({"rows": rows, "info": info,
                       "freeze": sorted("%s==%s" % (x.metadata["Name"], x.version) for x in im.distributions())},
                      fh, ensure_ascii=False, indent=1)
        return 0 if ok else 1
    return session(cfg, root, a.command, a.allow_dropbox)


if __name__ == "__main__":
    sys.exit(main())
