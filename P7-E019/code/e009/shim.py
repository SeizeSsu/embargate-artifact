"""P7-E009 test-driver relay hub between an unmodified framework host and the server side (README E9-06).

Started by the test driver (drive_one.py) before the framework connects. It starts the real server
side as a child process:
  --mode proxy   python -B -m freshgate.proxy --servers 5   (K3, P7-E008b copy, unchanged)
  --mode direct  python -B e009/direct_server.py            (no gate, README E9-07)
waits until the child is serving (liveness only, README E9-06), then accepts ONE loopback data
connection from connector.py (the framework's stdio command) and copies newline-delimited JSON-RPC
messages both ways. P7-E009 changed one thing in the host's traffic: every tools/call request got
params._meta["io.freshgate/call"] = <running call counter> (defect F-1 workaround). P7-E009b turns this
off with --inject-seq 0 (README E9b): host lines are then relayed unchanged, and the number of
injections (expected 0) is written to --stats as {"shim_seq_injected": n}.
Logical-clock control (freshgate/reset, /advance, /log) comes from the driver over a second loopback
connection and is sent to the child as JSON-RPC requests with string ids "fgctl-<n>"; in 2026-07-28
sessions they carry the host's latest protocol envelope keys (io.modelcontextprotocol/*) unchanged.
Their responses go back to the driver, never to the host.
Every relayed line is recorded in --traffic (jsonl: dir, seq, raw line). No wall-clock value is used
for any decision or metric (waits below are liveness only).
"""
import argparse
import ctypes
import json
import os
import socket
import subprocess
import sys
import threading
import time

CALL_META = "io.freshgate/call"
ENVELOPE_PREFIX = "io.modelcontextprotocol/"


def descendants(root_pid):
    """Number of live descendant processes of root_pid (Windows Toolhelp snapshot)."""
    from ctypes import wintypes

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    pe = PE()
    pe.dwSize = ctypes.sizeof(PE)
    kids = {}
    ok = k32.Process32FirstW(snap, ctypes.byref(pe))
    while ok:
        kids.setdefault(pe.th32ParentProcessID, []).append(pe.th32ProcessID)
        ok = k32.Process32NextW(snap, ctypes.byref(pe))
    k32.CloseHandle(snap)
    seen = set()
    stack = [root_pid]
    while stack:
        p = stack.pop()
        for c in kids.get(p, []):
            if c not in seen and c != p:
                seen.add(c)
                stack.append(c)
    return len(seen)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["proxy", "direct"], required=True)
    ap.add_argument("--ctl-port", type=int, required=True)
    ap.add_argument("--code", required=True)
    ap.add_argument("--traffic", required=True)
    ap.add_argument("--stderr", required=True)
    ap.add_argument("--ready-file", required=True)
    ap.add_argument("--expect-descendants", type=int, required=True)
    ap.add_argument("--ready-margin-s", type=float, required=True)
    ap.add_argument("--ready-limit-s", type=float, required=True)
    ap.add_argument("--inject-seq", type=int, choices=[0, 1], required=True)
    ap.add_argument("--stats", required=True)
    a = ap.parse_args()

    env = dict(os.environ)
    env["PYTHONPATH"] = a.code
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if a.mode == "proxy":
        cmd = [sys.executable, "-B", "-m", "freshgate.proxy", "--servers", "5"]
    else:
        cmd = [sys.executable, "-B", os.path.join(a.code, "e009", "direct_server.py"), "--ready-file", a.ready_file]
    errf = open(a.stderr, "w", encoding="utf-8")
    child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errf, env=env, cwd=a.code)

    ctl_sock = socket.create_connection(("127.0.0.1", a.ctl_port))
    ctl_f = ctl_sock.makefile("rwb")

    # ---- readiness (liveness only)
    t0 = time.monotonic()
    ready_how = None
    while time.monotonic() - t0 < a.ready_limit_s:
        if child.poll() is not None:
            ready_how = "child exited rc=%s" % child.returncode
            break
        if a.mode == "proxy":
            n = descendants(child.pid)
            if n >= a.expect_descendants:
                ready_how = "descendants=%d" % n
                break
        elif os.path.exists(a.ready_file):
            ready_how = "ready_file"
            break
        time.sleep(0.1)
    if ready_how is None:
        ready_how = "limit reached"
    time.sleep(a.ready_margin_s)

    data_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    data_srv.bind(("127.0.0.1", 0))
    data_srv.listen(1)
    ctl_f.write((json.dumps({"event": "ready", "how": ready_how, "data_port": data_srv.getsockname()[1]}) + "\n")
                .encode("utf-8"))
    ctl_f.flush()
    conn, _ = data_srv.accept()
    data_srv.close()
    host_in = conn.makefile("rb")

    tlock = threading.Lock()
    traffic = open(a.traffic, "w", encoding="utf-8")
    seq = [0]

    def rec(direction, raw):
        with tlock:
            seq[0] += 1
            traffic.write(json.dumps({"dir": direction, "seq": seq[0], "raw": raw}, ensure_ascii=False) + "\n")
            traffic.flush()

    wlock = threading.Lock()

    def to_child(line_bytes):
        with wlock:
            child.stdin.write(line_bytes)
            child.stdin.flush()

    olock = threading.Lock()
    pending = {}
    plock = threading.Lock()
    ncall = [0]
    injected = [0]
    envelope = {}

    def host_to_child():
        for raw in host_in:
            line = raw.rstrip(b"\r\n")
            if not line:
                continue
            txt = line.decode("utf-8")
            try:
                msg = json.loads(txt)
            except ValueError:
                msg = None
            if isinstance(msg, dict) and isinstance(msg.get("params"), dict) \
                    and isinstance(msg["params"].get("_meta"), dict):
                env_keys = {k: v for k, v in msg["params"]["_meta"].items() if k.startswith(ENVELOPE_PREFIX)}
                if env_keys:
                    envelope.clear()
                    envelope.update(env_keys)
            if a.inject_seq and isinstance(msg, dict) and msg.get("method") == "tools/call":
                params = msg.setdefault("params", {})
                meta = params.get("_meta")
                if not isinstance(meta, dict):
                    meta = {}
                meta[CALL_META] = ncall[0]
                params["_meta"] = meta
                ncall[0] += 1
                injected[0] += 1
                txt2 = json.dumps(msg, separators=(",", ":"), ensure_ascii=False)
                rec("host>child(meta)", txt2)
                to_child(txt2.encode("utf-8") + b"\n")
            else:
                rec("host>child", txt)
                to_child(line + b"\n")
        try:
            child.stdin.close()
        except OSError:
            pass

    def child_to_host():
        for raw in child.stdout:
            line = raw.rstrip(b"\r\n")
            if not line:
                continue
            txt = line.decode("utf-8")
            try:
                msg = json.loads(txt)
            except ValueError:
                msg = None
            mid = msg.get("id") if isinstance(msg, dict) else None
            if isinstance(mid, str) and mid.startswith("fgctl-"):
                rec("child>ctl", txt)
                with plock:
                    ev, box = pending.pop(mid)
                box["msg"] = msg
                ev.set()
                continue
            rec("child>host", txt)
            with olock:
                try:
                    conn.sendall(line + b"\n")
                except OSError:
                    pass

    def ctl_loop():
        n = 0
        for raw in ctl_f:
            req = json.loads(raw)
            if req["method"] == "relay/close":
                # host framework left its session but kept the stdio command alive (pydantic_ai
                # StdioTransport keep_alive): end the relay as if the host had closed its stdin
                rec("ctl>relay", raw.decode("utf-8").strip())
                try:
                    conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                ctl_f.write(b'{"result":{"payload":{"closed":true}}}\n')
                ctl_f.flush()
                continue
            n += 1
            mid = "fgctl-%d" % n
            ev = threading.Event()
            box = {}
            with plock:
                pending[mid] = (ev, box)
            msg = {"jsonrpc": "2.0", "id": mid, "method": req["method"], "params": {"payload": req["payload"]}}
            if envelope:
                msg["params"]["_meta"] = dict(envelope)
            txt = json.dumps(msg, separators=(",", ":"), ensure_ascii=False)
            rec("ctl>child", txt)
            to_child(txt.encode("utf-8") + b"\n")
            ev.wait()
            ctl_f.write(json.dumps(box["msg"], separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n")
            ctl_f.flush()

    t1 = threading.Thread(target=host_to_child, daemon=True)
    t2 = threading.Thread(target=child_to_host, daemon=True)
    t3 = threading.Thread(target=ctl_loop, daemon=True)
    t1.start(); t2.start(); t3.start()
    t1.join()
    try:
        child.wait(timeout=30)
    except subprocess.TimeoutExpired:
        child.kill()
    t2.join(timeout=5)
    try:
        conn.close()
    except OSError:
        pass
    traffic.close()
    errf.close()
    with open(a.stats, "w", encoding="utf-8") as fh:
        json.dump({"inject_seq": a.inject_seq, "shim_seq_injected": injected[0]}, fh)


if __name__ == "__main__":
    main()
