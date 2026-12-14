# -*- coding: utf-8 -*-
"""E36 pre-run checks P0 (01_B10_사전등록.md v1, 0절 P0-1..P0-7). Writes out/P0/p0_checks.txt. Venv python.
Only reads files and computes small examples; no experiment value is produced here."""
import sys
sys.dont_write_bytecode = True
import json  # noqa: E402
import os  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common36 as C  # noqa: E402

cfg = C.load_config(os.path.join(HERE, "config.yaml"))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, cfg["L"]["freshgate_parent"])))
from freshgate import canon, crypto  # noqa: E402
from freshgate.registry import Registry  # noqa: E402

out = []
p = out.append
F = cfg["S"]["files"]
p("P0-1 sim_e018.py sha256 %s (expected %s)" % (C.sha_file(os.path.join(HERE, F["sim_e018"])), F["sim_e018_sha256"]))
p("P0-3 additive JCS array length: len(enc([a1..an])) = 2 + sum len(enc(ai)) + (n-1); object field the same at the key")
ok = 0; n = 0
for k in range(0, 8):
    arr = [C.pre_entry(i) for i in range(1, k + 1)]
    lhs = len(canon.cbytes(arr))
    rhs = 2 + sum(len(canon.cbytes(a)) for a in arr) + max(0, k - 1)
    n += 1; ok += int(lhs == rhs)
    arr2 = [C.pre_hash(i) for i in range(1, k + 1)]
    lhs2 = len(canon.cbytes({"k": 3, "revoked": arr2, "z": [1]}))
    base = len(canon.cbytes({"k": 3, "revoked": [], "z": [1]}))
    rhs2 = base + C.list_delta([0] + [sum(len(canon.cbytes(C.pre_hash(i))) for i in range(1, j + 1)) for j in range(1, k + 1)], k, 0)
    n += 1; ok += int(lhs2 == rhs2)
    p("  n=%d array of entries: %d vs %d ; object with hash array: %d vs %d" % (k, lhs, rhs, lhs2, rhs2))
p("P0-3 result: %d/%d equal" % (ok, n))
# P0-2: log entry form and the kind written by _judge_event
reg = Registry("P_fix", {"L": 300, "d": 60, "r": 0}, None, None, 1, None, None)
reg.entries = C.pre_entries(3)
reg._sign_event(0)
p("P0-2 registry cert 0 with 3 pre-loaded entries (dlog keys): %s ; seq field %d ; kind %s" % (
    sorted(reg.certs[0]["body"]["dlog"][0].keys()), reg.certs[0]["body"]["seq"], reg.certs[0]["body"]["dlog"][0]["kind"]))
s = crypto.sign_obj(reg.sk, {"x": 1})
p("P0-2 signature string length %d" % len(s["sig"]))
# P0-7: E18 cells and constants
e18 = C.load_config(os.path.join(HERE, F["e018_config"]))
p("P0-7 E018 cells48 (%d): %s" % (len(e18["cells48"]), ",".join(e18["cells48"])))
p("P0-7 E018 consts %s workload %s methods48 %s" % (json.dumps(e18["consts"], sort_keys=True),
                                                   json.dumps(e18["workload"], sort_keys=True), e18["methods48"]))
e14 = C.load_config(os.path.join(HERE, F["e014_config"]))
p("P0-7 E014 L %s late_cells %s sync_cells %s late_max_mult %s warmup_end %s rho %s Delta %s" % (
    e14["L"], json.dumps(e14["late_cells"]), json.dumps(e14["sync_cells"]), e14["late_max_mult"], e14["warmup_end"],
    e14["rho"], e14["verdict"]["Delta"]))
os.makedirs(os.path.join(HERE, "out", "P0"), exist_ok=True)
C.write_text(os.path.join(HERE, "out", "P0", "p0_checks.txt"), "\n".join(out) + "\n")
print("\n".join(out))
