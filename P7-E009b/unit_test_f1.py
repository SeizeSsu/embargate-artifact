# -*- coding: utf-8 -*-
"""P7-E009b pre-run unit test (README E9b-08). No server, framework or child process is started.

T1-T7: call freshgate.proxy.assign_call_idx directly (the F-1 fix).
T8:    the fixed config: implementation check of run.py (sha256 of code files) and the E009b keys.
T9:    read-only replay of P7-E009 server-side rows: in every completed E009 run (proxy and direct) the
       'call' rows appear in the order 0, 1, ..., n-1 of the injected key. Because assign_call_idx numbers
       calls in the order on_call_tool runs (= the order of these rows), the self-assigned index would have
       equalled the E009 key in every completed run (seq_key_mismatch 0 in the E009 traffic).
Usage: ../P7-E008/_env/venv/Scripts/python.exe -B unit_test_f1.py  (prints one line per test, exit 1 on failure)
"""
import sys
sys.dont_write_bytecode = True

import csv  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))

from freshgate.ctl import CALL_META  # noqa: E402
from freshgate.proxy import assign_call_idx  # noqa: E402

FAIL = []


def check(name, cond, detail=""):
    print("%s %s %s" % ("PASS" if cond else "FAIL", name, detail), flush=True)
    if not cond:
        FAIL.append(name)


def fresh():
    # the counts dict the proxy creates at freshgate/reset (proxy.py ProxyState.reset)
    return {"lists": 0, "calls": 0, "forwarded": 0, "registry_requests": 0, "seq_key_present": 0, "seq_key_mismatch": 0}


# T1 no _meta at all (unmodified hosts, e.g. langchain-mcp-adapters 0.3.1): 13 calls -> 0..12
c = fresh()
got = [assign_call_idx(c, None) for _ in range(13)]
check("T1 meta=None numbers 0..12", got == list(range(13)) and c["calls"] == 13
      and c["seq_key_present"] == 0 and c["seq_key_mismatch"] == 0, str(got))

# T2 empty _meta and _meta with only protocol envelope keys
c = fresh()
got = [assign_call_idx(c, {}), assign_call_idx(c, {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}),
       assign_call_idx(c, {"progressToken": 7})]
check("T2 meta without the key", got == [0, 1, 2] and c["seq_key_present"] == 0 and c["seq_key_mismatch"] == 0, str(got))

# T3 key present and equal to the proxy's own number (E009 relay behaviour): compared only, mismatch 0
c = fresh()
got = [assign_call_idx(c, {CALL_META: k}) for k in range(13)]
check("T3 key equal", got == list(range(13)) and c["seq_key_present"] == 13 and c["seq_key_mismatch"] == 0,
      "present=%d mismatch=%d" % (c["seq_key_present"], c["seq_key_mismatch"]))

# T4 key present but different: the index is still the proxy's own number; mismatches counted
c = fresh()
keys = [5, 1, 2, 99]
got = [assign_call_idx(c, {CALL_META: k}) for k in keys]
check("T4 key differs -> own index, mismatch counted", got == [0, 1, 2, 3] and c["seq_key_present"] == 4
      and c["seq_key_mismatch"] == 2, "idx=%s mismatch=%d" % (got, c["seq_key_mismatch"]))

# T5 key as string / non-integer
c = fresh()
got = [assign_call_idx(c, {CALL_META: "0"}), assign_call_idx(c, {CALL_META: "x"}), assign_call_idx(c, {CALL_META: None})]
check("T5 key string/non-int", got == [0, 1, 2] and c["seq_key_present"] == 3 and c["seq_key_mismatch"] == 2,
      "mismatch=%d" % c["seq_key_mismatch"])

# T6 mixed: some calls with key, some without
c = fresh()
got = [assign_call_idx(c, None), assign_call_idx(c, {CALL_META: 1}), assign_call_idx(c, {}), assign_call_idx(c, {CALL_META: 2})]
check("T6 mixed", got == [0, 1, 2, 3] and c["seq_key_present"] == 2 and c["seq_key_mismatch"] == 1,
      "present=%d mismatch=%d" % (c["seq_key_present"], c["seq_key_mismatch"]))

# T7 reset: a new counts dict (freshgate/reset) starts at 0 again; old counts untouched
c1 = fresh()
[assign_call_idx(c1, None) for _ in range(3)]
c2 = fresh()
check("T7 reset restarts at 0", assign_call_idx(c2, None) == 0 and c1["calls"] == 3)


# T8 config + run.py implementation check (same rule as run.py main, without running anything)
def sha_file(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


with open(os.path.join(HERE, "config.yaml"), encoding="utf-8") as fh:
    cfg = json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))
impl = cfg["implementation"]
src = os.path.normpath(os.path.join(HERE, impl["source"]))
bad = []
for fn in sorted(os.listdir(os.path.join(HERE, "code", "freshgate"))):
    if fn.endswith(".py"):
        a = sha_file(os.path.join(HERE, "code", "freshgate", fn))
        if fn in impl["changed"]:
            if a != impl["changed"][fn]["sha256"] or sha_file(os.path.join(src, fn)) != impl["changed"][fn]["e009_sha256"]:
                bad.append(fn)
        elif a != sha_file(os.path.join(src, fn)):
            bad.append(fn)
for fn, h in impl["e009_sha256"].items():
    if sha_file(os.path.join(HERE, "code", "e009", fn)) != h:
        bad.append("e009/" + fn)
plan = cfg["repeats"] * len(cfg["seeds"]) * len(cfg["config_order"]) * len(cfg["mode_order"])
check("T8 config/implementation", not bad and plan == 480 and cfg["relay"]["shim_inject_seq"] == 0
      and cfg["resource"]["stop_after_minutes"] == 180 and cfg["parallelism"] == 1
      and sha_file(os.path.join(HERE, "code", "freshgate", "core.py")) == impl["core_sha256"],
      "bad=%s plan=%d" % (bad, plan))

# T9 read-only replay of P7-E009 server rows (completed runs only)
e9 = os.path.normpath(os.path.join(HERE, "..", "P7-E009"))
n_runs = n_calls = n_bad = 0
with open(os.path.join(e9, "results.csv"), encoding="utf-8", newline="") as fh:
    for r in csv.DictReader(fh):
        if r["status"] != "ok":
            continue
        pd = os.path.join(e9, "parts", r["run_id"] if r["attempts"] == "1" else "%s_attempt%s" % (r["run_id"], r["attempts"]))
        with open(os.path.join(pd, "server_rows.json"), encoding="utf-8") as f2:
            rows = json.load(f2)["rows"]
        keys = [x["idx"] for x in rows if x["ev"] == "call"]
        c = fresh()
        own = [assign_call_idx(c, {CALL_META: k}) for k in keys]
        n_runs += 1
        n_calls += len(keys)
        if c["seq_key_mismatch"] != 0 or own != keys:
            n_bad += 1
check("T9 E009 replay: self index == injected key", n_runs > 0 and n_bad == 0,
      "runs=%d calls=%d runs_with_mismatch=%d" % (n_runs, n_calls, n_bad))

print("RESULT %s (%d failed)" % ("PASS" if not FAIL else "FAIL", len(FAIL)))
sys.exit(1 if FAIL else 0)
