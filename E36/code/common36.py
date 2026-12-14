# -*- coding: utf-8 -*-
"""E36 common helpers (01_B10_사전등록.md v1, 0절 'pre-loaded revocation entries', 4-1, 4-5).

Pre-loaded entries: i = 1 .. |Rev_0|, hash = sha256(("p7e036-pre-%d" % i).encode()).hexdigest(), kind REVOKE_DEF
(P0-2: the kind of the workload's definition revocation, registry.py _judge_event), t_judged = 0, seq = i.
"""
import csv
import hashlib
import io
import json
import os

REV0_VALUES = [0, 1000, 10000, 100000]
PRE_KIND = "REVOKE_DEF"


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.loads("".join(ln for ln in fh if not ln.lstrip().startswith("#")))


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def pre_hash(i):
    return hashlib.sha256(("p7e036-pre-%d" % i).encode()).hexdigest()


def pre_entry(i):
    return {"seq": i, "kind": PRE_KIND, "target": pre_hash(i), "t_judged": 0}


def pre_entries(n):
    return [pre_entry(i) for i in range(1, n + 1)]


def pre_tables(cbytes, n_max=100000):
    """4-1 (나): per-entry canonical lengths computed once with canon.cbytes (no hand-written constants).
    Returns prefix sums: PE[n] = sum_{i<=n} len(cbytes(pre_entry(i))), PH[n] = sum_{i<=n} len(cbytes(pre_hash(i))),
    PJ[n] = sum_{i<=n} len(json.dumps(pre_hash(i))) (checkpoint JSON form, E34-12)."""
    PE = [0] * (n_max + 1)
    PH = [0] * (n_max + 1)
    PJ = [0] * (n_max + 1)
    for i in range(1, n_max + 1):
        h = pre_hash(i)
        PE[i] = PE[i - 1] + len(cbytes(pre_entry(i)))
        PH[i] = PH[i - 1] + len(cbytes(h))
        PJ[i] = PJ[i - 1] + len(json.dumps(h, separators=(",", ":")))
    return PE, PH, PJ


def list_delta(prefix_sum, n_pre, n_existing):
    """Additive JCS array rule (P0-3): len([a1..an]) = 2 + sum len(ai) + (n - 1) for n >= 1, 2 for n = 0.
    Extra length when n_pre items are added to an array that already has n_existing items."""
    if n_pre == 0:
        return 0
    return prefix_sum[n_pre] + n_pre - (1 if n_existing == 0 else 0)


def csv_text(cols, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow(["" if r.get(c) is None else r.get(c, "") for c in cols])
    return buf.getvalue()


def projection_sha(rows):
    """Decision projection of an event log (5절 I-36-1 / V-2): call number, verdict, reason, tick + request send kind
    (query component, catch-up range query) and tick, in log order."""
    pr = []
    for r in rows:
        ev = r["ev"]
        if ev == "verdict":
            pr.append(("v", r["t"], r.get("host"), r.get("idx"), r.get("verdict"), r.get("reason")))
        elif ev == "query":
            pr.append(("q", r["t"], r.get("host"), r.get("comp")))
        elif ev == "catchup" and r.get("what") == "query":
            pr.append(("r", r["t"], r.get("host")))
    return hashlib.sha256(json.dumps(pr, separators=(",", ":")).encode("utf-8")).hexdigest()


def csv_text_rows(cols, rows):
    """rows already in column order (lists of strings)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    w.writerows(rows)
    return buf.getvalue()


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def fmt(x, nd=6):
    if x is None:
        return ""
    if isinstance(x, float):
        return ("%." + str(nd) + "f") % x
    return x


def q_near(vals, q):
    """Nearest rank (B06 0절 / E34 pct): index max(0, ceil(q n) - 1) of the sorted values."""
    import math
    if not vals:
        return ""
    v = sorted(vals)
    return v[max(0, math.ceil(q * len(v)) - 1)]


class Logger:
    def __init__(self, path, mode="a"):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.fh = open(path, mode, encoding="utf-8", newline="\n")

    def __call__(self, msg):
        try:
            print(msg, flush=True)
        except UnicodeEncodeError:
            print(msg.encode("ascii", "backslashreplace").decode("ascii"), flush=True)
        self.fh.write(msg + "\n")
        self.fh.flush()
