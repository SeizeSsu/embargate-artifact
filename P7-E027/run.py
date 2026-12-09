"""P7-E027 -- CallGate single-operation time microbenchmark (01_B07_사전등록.md v1, 3절; commit f90ab1cb).

Usage
  python run.py --make-config            write config.yaml (grid, shuffled order, fixed sha256) -- once, before any attempt
  python run.py --config config.yaml --out attempt1
Environment: PYTHONHASHSEED=20261124 must be set (checked). Interpreter = P7-E008/_env/venv (Python 3.10.11).
One process, one thread, pinned to one logical CPU. No sleep, no IPC, no network. Metric clock = perf_counter_ns.
config.yaml is written as JSON (a YAML 1.2 subset) because the venv has no YAML package (no install).
"""
import argparse
import copy
import csv
import gc
import gzip
import hashlib
import json
import os
import platform
import random
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
sys.path.insert(0, HERE)

from freshgate import canon, crypto, evlog                     # noqa: E402
from freshgate.core import CallCtx                               # noqa: E402
from freshgate.registry import cert_hash                         # noqa: E402
from bench import checks, objs, stubs, timer                     # noqa: E402

perf_counter_ns = time.perf_counter_ns

RUN_ID = "P7-E027"
CODE_FILES = ["__init__.py", "baselines.py", "canon.py", "catalog.py", "core.py", "crypto.py", "e015.py",
              "evlog.py", "link.py", "registry.py", "sched.py", "tufrepo.py"]
SHUFFLE_SEED = 20261124
HASHSEED = "20261124"
E015_CODE = os.path.join("..", "P7-E015", "code", "freshgate")
E023_DEFS = os.path.join("..", "P7-E023-r2", "definitions.csv")

R6 = [1, 10, 100, 1000, 10000, 100000, 1000000]
R6_0 = [0] + R6
R5_0 = [0, 1, 10, 100, 1000, 10000, 100000]
QS = [0, 1, 4, 16, 64, 256]


def grid_items():
    """(op, axis, axis_value, path, mode) in the order of the 3-4절 table."""
    it = []
    for did, _ in objs.fixed_defs():
        it.append(("a1", "def", did, "-", "batch"))
    for p in [1, 4, 16, 64, 256, 1024]:
        it.append(("a2", "p", p, "-", "batch"))
    for n in [20, 80, 100, 400, 2000]:
        it.append(("a3", "n_T", n, "-", "batch"))
    for R in R6:
        for path in ["hit", "miss"]:
            it.append(("b", "R", R, path, "batch"))
    for R in R6_0:
        for path in ["ALLOW", "REJECT", "DEFER"]:
            if path == "REJECT" and R == 0:
                continue
            it.append(("d0", "R", R, path, "batch"))
    for R in R6_0:
        for path in ["ALLOW", "REJECT"]:
            if path == "REJECT" and R == 0:
                continue
            it.append(("d", "R", R, path, "batch"))
    for R in [4, 1000000]:
        for path in ["ALLOW", "REJECT"]:
            it.append(("d-log", "R", R, path, "batch"))
    for q in QS:
        it.append(("c1", "q", q, "-", "single"))
    for q in QS:
        it.append(("c2", "q", q, "-", "single"))
    for R in R5_0:
        it.append(("c3", "R", R, "-", "single"))
    for q in QS:
        it.append(("e1", "q", q, "-", "single"))
    for R in R6:
        it.append(("e2", "R", R, "-", "single"))
    for H in [0, 1, 10, 100, 1000]:
        it.append(("e3", "H", H, "-", "single"))
    for R in R5_0:
        it.append(("e4", "R", R, "-", "single"))
    for m in [2, 4, 8, 16, 32]:
        it.append(("f", "m", m, "-", "single"))
    return it


def item_id(t):
    return "%s|%s|%s|%s" % (t[0], t[1], t[2], t[3])


def shuffled_order():
    items = [item_id(t) for t in grid_items()]
    random.Random(SHUFFLE_SEED).shuffle(items)
    return items


def case_label(op, axis, value, path):
    if op == "a1":
        return "record"
    if op == "b":
        return "normal_call" if path == "miss" else "revoked_call"
    if op in ("d0", "d", "d-log"):
        base = path + "_path"
    else:
        base = ""
    grids = {"a2": [1, 1024], "a3": [20, 2000], "c1": [0, 256], "c2": [0, 256], "c3": [0, 100000],
             "e1": [0, 256], "e2": [1, 1000000], "e3": [0, 1000], "e4": [0, 100000], "f": [2, 32],
             "d0": [0, 1000000], "d": [0, 1000000], "d-log": [4, 1000000]}
    lo, hi = grids[op]
    tag = ""
    if value == lo:
        tag = "smallest_" + axis
    elif value == hi:
        tag = "largest_" + axis
    return "_".join(x for x in (base, tag) if x) or "-"


# ---------------------------------------------------------------- shared inputs
class Inputs:
    def __init__(self, log):
        self.log = log
        self.sets = {}
        self.hits = {}
        self.miss = objs.miss_keys()
        self.chain = objs.base_chain(40)
        self.h8 = cert_hash(self.chain[8])
        self.variants = {}

    def deny(self, R):
        if R not in self.sets:
            t0 = time.perf_counter()
            self.sets[R] = objs.deny_set(R)
            self.log("  built deny set |R|=%d in %.2f s; memory %s" % (R, time.perf_counter() - t0, timer.memory_info()))
        return self.sets[R]

    def hit(self, R):
        if R not in self.hits:
            self.hits[R] = objs.hit_keys(R)
        return self.hits[R]

    def variant(self, q):
        if q not in self.variants:
            self.variants[q] = objs.cert_variant(self.chain, q)
        return self.variants[q]


def _noop():
    pass


def _rt(x):
    return json.loads(json.dumps(x))


# ---------------------------------------------------------------- batch operations
class BatchOp:
    mode = "batch"
    canon_bytes = ""

    def __init__(self):
        self.between = _noop


def op_def_hash(tool, ref_hashes):
    op = BatchOp()
    op.make_seq = lambda n: [tool] * n

    def batch(seq, pc=perf_counter_ns):
        t0 = pc()
        for t in seq:
            canon.def_hash(t)
        t1 = pc()
        return t1 - t0

    def empty(seq, pc=perf_counter_ns):
        t0 = pc()
        for t in seq:
            pass
        t1 = pc()
        return t1 - t0

    def check():
        got = canon.def_hash(tool)
        ok = all(got == r for r in ref_hashes)
        return ok, {"hash": got, "refs": ref_hashes}
    op.batch, op.empty, op.check = batch, empty, check
    op.canon_bytes = len(canon.cbytes(canon.restrict(tool)))
    return op


def op_list_hash(tools):
    op = BatchOp()
    op.make_seq = lambda n: [tools] * n

    def batch(seq, pc=perf_counter_ns):
        t0 = pc()
        for ts in seq:
            for t in ts:
                canon.def_hash(t)
        t1 = pc()
        return t1 - t0

    def empty(seq, pc=perf_counter_ns):
        t0 = pc()
        for ts in seq:
            pass
        t1 = pc()
        return t1 - t0

    refs = [objs.ref_def_hash(t) for t in tools]

    def check():
        got = [canon.def_hash(t) for t in tools]
        return got == refs, {"n": len(tools), "mismatch": sum(1 for a, b in zip(got, refs) if a != b)}
    op.batch, op.empty, op.check = batch, empty, check
    op.canon_bytes = sum(len(canon.cbytes(canon.restrict(t))) for t in tools)
    return op


def op_lookup(gate, keys, expect):
    op = BatchOp()
    op.make_seq = lambda n: [keys[i & 1023] for i in range(n)]

    def batch(seq, pc=perf_counter_ns, gate=gate):
        t0 = pc()
        for h in seq:
            h in gate.deny
        t1 = pc()
        return t1 - t0

    def empty(seq, pc=perf_counter_ns, gate=gate):
        t0 = pc()
        for h in seq:
            pass
        t1 = pc()
        return t1 - t0

    def check():
        res = [(h in gate.deny) for h in keys]
        bad = sum(1 for r in res if r != expect)
        return bad == 0, {"keys": len(keys), "unexpected": bad, "expect": expect}
    op.batch, op.empty, op.check = batch, empty, check
    return op


def op_evaluate(gate, calls, path):
    op = BatchOp()
    op.make_seq = lambda n: [calls[i & 1023] for i in range(n)]

    def batch(seq, pc=perf_counter_ns, gate=gate):
        t0 = pc()
        for c in seq:
            gate.evaluate(c)
        t1 = pc()
        return t1 - t0

    def empty(seq, pc=perf_counter_ns, gate=gate):
        t0 = pc()
        for c in seq:
            pass
        t1 = pc()
        return t1 - t0

    def check():
        res = [gate.evaluate(c)[0] for c in calls]
        bad = sum(1 for r in res if r != path)
        return bad == 0, {"calls": len(calls), "unexpected": bad, "expect": path}
    op.batch, op.empty, op.check = batch, empty, check
    return op


def op_decision(gate, sched, exposed, origins, path):
    """(d): exposed[name] -> CallCtx(...) -> gate.submit(call) (proxy 200 / 210, in-process part)."""
    op = BatchOp()
    names = list(exposed.keys())
    nn = len(names)
    op.make_seq = lambda n: [names[i % nn] for i in range(n)]

    def batch(seq, pc=perf_counter_ns, gate=gate, exposed=exposed, origins=origins, sched=sched):
        t0 = pc()
        for name in seq:
            j, uname, h = exposed[name]
            gate.submit(CallCtx(0, 0, sched.clock.now, origins[j], uname, h, None, None))
        t1 = pc()
        return t1 - t0

    def empty(seq, pc=perf_counter_ns):
        t0 = pc()
        for name in seq:
            pass
        t1 = pc()
        return t1 - t0

    def check():
        saved = gate.log
        rec = stubs.RecLog()
        gate.log = rec
        try:
            for name in names:
                j, uname, h = exposed[name]
                gate.submit(CallCtx(0, 0, sched.clock.now, origins[j], uname, h, None, None))
        finally:
            gate.log = saved
        vs = checks.verdicts(rec.rows)
        ok = len(vs) == nn and all(v == path for v in vs) and not gate.held
        return ok, {"verdicts": len(vs), "unexpected": sum(1 for v in vs if v != path), "held": len(gate.held)}
    op.batch, op.empty, op.check = batch, empty, check
    return op


def op_control():
    buf = bytes((i * 37 + 11) & 0xFF for i in range(1024))
    ref = hashlib.new("sha256", buf).digest()
    op = BatchOp()
    op.make_seq = lambda n: [buf] * n

    def batch(seq, pc=perf_counter_ns):
        t0 = pc()
        for b in seq:
            hashlib.sha256(b).digest()
        t1 = pc()
        return t1 - t0

    def empty(seq, pc=perf_counter_ns):
        t0 = pc()
        for b in seq:
            pass
        t1 = pc()
        return t1 - t0

    def check():
        return hashlib.sha256(buf).digest() == ref, {"buffer_sha256": ref.hex()}
    op.batch, op.empty, op.check = batch, empty, check
    return op


# ---------------------------------------------------------------- single operations
class SingleOp:
    mode = "single"
    canon_bytes = ""

    def __init__(self):
        self.restore = _noop


def op_verify(signed):
    op = SingleOp()
    expect = _rt(signed["body"])
    op.fn, op.args = crypto.verify_obj, (objs.PK, signed)

    def check():
        ret = crypto.verify_obj(objs.PK, signed)
        return ret == expect, {"pk_type": type(objs.PK).__name__}
    op.check = check
    op.canon_bytes = len(canon.cbytes(signed))
    return op


def op_sign(signed):
    op = SingleOp()
    body = signed["body"]
    op.fn, op.args = crypto.sign_obj, (objs.SK, body)

    def check():
        s = crypto.sign_obj(objs.SK, body)
        ok = s["sig"] == signed["sig"]
        try:
            ok = ok and crypto.verify_obj(objs.PK, s) == _rt(body)
        except ValueError:
            ok = False
        return ok, {}
    op.check = check
    op.canon_bytes = len(canon.cbytes(body))
    return op


def op_on_latest(inp, R, q, H):
    """(e1)-(e3): gate._on_latest(bytes, hold=False), chain intact (k: 8 -> 9)."""
    sched = stubs.fixed_scheduler(objs.NOW)
    gate = objs.epoch_gate(sched, stubs.StubLink(), stubs.NullLog())
    gate.deny = inp.deny(R)
    signed = inp.variant(q)
    body = canon.cbytes(signed)
    targets = [e["target"] for e in signed["body"]["dlog"]]
    held0 = {}
    for i, c in enumerate(objs.calls_for(inp.miss[:H] if H <= len(inp.miss) else
                                         [objs.h_miss(10000 + x) for x in range(H)])):
        held0[(0, i)] = c
    h8 = inp.h8
    deny = gate.deny

    def restore():
        gate.k = 8
        gate.last_hash = h8
        for t in targets:
            deny.discard(t)
        gate.held = dict(held0)
        gate.fetching = False
        gate.catchup = None
        gate.buffer = []

    op = SingleOp()
    op.restore = restore
    op.fn, op.args = gate._on_latest, (body, False)

    def check():
        restore()
        saved = gate.log
        rec = stubs.RecLog()
        gate.log = rec
        try:
            gate._on_latest(body, False)
        finally:
            gate.log = saved
        vs = checks.verdicts(rec.rows)
        ok = (gate.k == 9 and all(t in deny for t in targets) and not gate.held
              and len(vs) == H and all(v == "ALLOW" for v in vs))
        info = {"k": gate.k, "targets_in_deny": sum(1 for t in targets if t in deny), "q": len(targets),
                "held_left": len(gate.held), "allow": sum(1 for v in vs if v == "ALLOW"), "H": H}
        restore()
        return ok, info
    op.check = check
    op.canon_bytes = len(body)
    return op


def op_on_ecrl(R):
    """(e4): EcrlGate._on_ecrl(bytes, hold=False) (e015 94-107)."""
    sched = stubs.fixed_scheduler(objs.NOW)
    gate = objs.ecrl_gate(sched, stubs.StubLink(), stubs.NullLog())
    signed = objs.crl(R)
    body = canon.cbytes(signed)
    expect = frozenset(signed["body"]["revoked"])
    prev_deny = frozenset()
    k = signed["body"]["k"]

    def restore():
        gate.ek = k - 1
        gate.deny = prev_deny
        gate.expires = (k - 1) * objs.L + objs.L + objs.D
        gate.busy["ecrl"] = False
        gate.held = {}

    op = SingleOp()
    op.restore = restore
    op.fn, op.args = gate._on_ecrl, (body, False)

    def check():
        restore()
        gate._on_ecrl(body, False)
        ok = gate.ek == k and gate.deny == expect and gate.expires == signed["body"]["expires"]
        info = {"ek": gate.ek, "deny_size": len(gate.deny)}
        restore()
        return ok, info
    op.check = check
    op.canon_bytes = len(body)
    op.signed = signed
    return op


def op_on_range(inp, m):
    """(f): gate._on_range(bytes) (core 231-255), k0 = 8, target = EC_{8+m}."""
    sched = stubs.fixed_scheduler(objs.NOW)
    gate = objs.epoch_gate(sched, stubs.StubLink(), stubs.NullLog())
    gate.deny = inp.deny(4)
    deny = gate.deny
    k0 = 8
    certs = inp.chain[k0 + 1:k0 + m + 1]
    body = canon.cbytes({"certs": certs})
    target = json.loads(canon.cbytes(certs[-1]))
    targets = [e["target"] for s in certs for e in s["body"]["dlog"]]
    h0 = inp.h8

    def restore():
        gate.k = k0
        gate.last_hash = h0
        gate.catchup = target
        gate.fetching = True
        gate.buffer = []
        gate.held = {}
        for t in targets:
            deny.discard(t)

    op = SingleOp()
    op.restore = restore
    op.fn, op.args = gate._on_range, (body,)

    def check():
        restore()
        gate._on_range(body)
        ok = (gate.k == k0 + m and all(t in deny for t in targets) and gate.catchup is None
              and gate.fetching is False)
        info = {"k": gate.k, "m": m}
        restore()
        return ok, info
    op.check = check
    op.canon_bytes = len(body)
    return op


def build_op(t, inp, a1_refs):
    op_name, axis, value, path, mode = t
    if op_name == "a1":
        tool = dict(objs.fixed_defs())[value]
        return op_def_hash(tool, [objs.ref_def_hash(tool), a1_refs[value]])
    if op_name == "a2":
        tool = objs.sized_def(value)
        return op_def_hash(tool, [objs.ref_def_hash(tool)])
    if op_name == "a3":
        return op_list_hash(objs.tool_list(value))
    if op_name == "b":
        sched = stubs.fixed_scheduler(objs.NOW)
        gate = objs.epoch_gate(sched, stubs.StubLink(), stubs.NullLog())
        gate.deny = inp.deny(value)
        keys = inp.hit(value) if path == "hit" else inp.miss
        return op_lookup(gate, keys, path == "hit")
    if op_name in ("d0", "d", "d-log"):
        sched = stubs.fixed_scheduler(objs.NOW)
        log = evlog.EventLog(sched.clock) if op_name == "d-log" else stubs.NullLog()
        gate = objs.epoch_gate(sched, stubs.StubLink(), log)
        gate.deny = inp.deny(value)
        gate.k = 8 if path == "DEFER" else objs.KMAT
        keys = inp.hit(value) if path == "REJECT" else inp.miss
        if op_name == "d0":
            return op_evaluate(gate, objs.calls_for(keys), path)
        exposed, origins = objs.exposed_table(20, keys)
        op = op_decision(gate, sched, exposed, origins, path)
        if op_name == "d-log":
            op.between = log.rows.clear
        return op
    if op_name == "c1":
        return op_verify(inp.variant(value))
    if op_name == "c2":
        return op_sign(inp.variant(value))
    if op_name == "c3":
        return op_verify(objs.crl(value))
    if op_name == "e1":
        return op_on_latest(inp, 4, value, 0)
    if op_name == "e2":
        return op_on_latest(inp, value, 1, 0)
    if op_name == "e3":
        return op_on_latest(inp, 4, 1, value)
    if op_name == "e4":
        return op_on_ecrl(value)
    if op_name == "f":
        return op_on_range(inp, value)
    raise ValueError(op_name)


# ---------------------------------------------------------------- config
def make_config(path):
    src = os.path.normpath(os.path.join(HERE, E015_CODE))
    hashes = checks.code_hashes(src, CODE_FILES)
    defs_path = os.path.normpath(os.path.join(HERE, E023_DEFS))
    a1 = {}
    with open(defs_path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            a1[row["definition"]] = row["def_hash_J"]
    cfg = {
        "run_id": RUN_ID,
        "design": "연구/P7_MCP도구신선도/01_B07_사전등록.md v1 (commit f90ab1cb), 3절 + 0절 P0 + 5절; D-3 = A, D-5 = A",
        "seeds": {"shuffle": SHUFFLE_SEED, "PYTHONHASHSEED": HASHSEED},
        "repeats": {"main_runs": 1, "batch_B": timer.B, "batch_warmup_ops": timer.BATCH_WARMUP,
                    "batch_target_ns": timer.BATCH_TARGET_NS, "single_warmup": timer.SINGLE_WARMUP,
                    "single_N": timer.N_SINGLE, "single_N_slow": timer.N_SINGLE_SLOW,
                    "single_slow_warmup_median_ns": timer.SLOW_WARMUP_MEDIAN_NS},
        "gate": {"class": "e015.EpochFixGate", "host": 0, "cell": objs.CELL, "consts": objs.CONSTS,
                 "mode": "periodic", "now": objs.NOW, "kmat": objs.KMAT, "registry_pk": "bytes (crypto.pub_bytes)",
                 "key": "crypto.derive_key('registry-cert', 1)", "default_R": 4},
        "checks": {"KT2_max_res_ns": checks.KT2_MAX_RES_NS, "KT3_batch_mult": checks.KT3_BATCH_MULT,
                   "KT3_single_mult_r": checks.KT3_SINGLE_MULT_R, "KT3_single_mult_read": checks.KT3_SINGLE_MULT_READ,
                   "KT4_max_ratio": checks.KT4_MAX_RATIO},
        "grid_table_order": [item_id(t) for t in grid_items()],
        "order": shuffled_order(),
        "control_blocks": "K1 before item 1, K2 after item %d, K3 after the last item" % (len(grid_items()) // 2),
        "code_sha256_E015": hashes,
        "code_source": "연구/P7_MCP도구신선도/실험/P7-E015/code/freshgate",
        "a1_reference": {"file": "연구/P7_MCP도구신선도/실험/P7-E023-r2/definitions.csv",
                         "sha256": checks.sha256_file(defs_path), "column": "def_hash_J", "hashes": a1},
        "interpreter": "연구/P7_MCP도구신선도/실험/P7-E008/_env/venv/Scripts/python.exe",
    }
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("wrote", path, "items", len(cfg["order"]))


# ---------------------------------------------------------------- main
def write_samples(path, header, rows):
    with gzip.GzipFile(path, "wb", mtime=0) as gz:
        txt = ",".join(header) + "\n" + "".join(",".join(str(x) for x in r) + "\n" for r in rows)
        gz.write(txt.encode("ascii"))


def main_run(cfg_path, out):
    os.makedirs(os.path.join(out, "samples"), exist_ok=True)
    logf = open(os.path.join(out, "log.txt"), "a", encoding="utf-8")

    def log(msg):
        line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    raw = {"checks": [], "items": []}
    try:
        log("P7-E027 start; out=%s; cwd=%s; argv=%r" % (out, os.getcwd(), sys.argv))
        with open(cfg_path, encoding="utf-8") as fh:
            cfg = json.load(fh)
        if os.environ.get("PYTHONHASHSEED") != cfg["seeds"]["PYTHONHASHSEED"]:
            raise RuntimeError("PYTHONHASHSEED is %r, config says %r" % (os.environ.get("PYTHONHASHSEED"),
                                                                      cfg["seeds"]["PYTHONHASHSEED"]))
        if cfg["order"] != shuffled_order():
            raise RuntimeError("config order differs from Random(%d).shuffle of the table order" % SHUFFLE_SEED)
        code_dir = os.path.join(HERE, "code", "freshgate")
        envr = {"python": sys.executable, "version": sys.version, "flags": str(sys.flags),
                "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"), "platform": platform.platform(),
                "processor": platform.processor(), "pid": os.getpid()}
        try:
            import cryptography
            envr["cryptography"] = cryptography.__version__
            from cryptography.hazmat.backends.openssl.backend import backend as _be
            envr["openssl"] = _be.openssl_version_text()
        except Exception as exc:  # recorded, not fatal
            envr["openssl"] = "unavailable: %r" % (exc,)
        for c in ("perf_counter", "monotonic", "process_time", "time"):
            ci = time.get_clock_info(c)
            envr["clock_" + c] = {"implementation": ci.implementation, "monotonic": ci.monotonic,
                                  "adjustable": ci.adjustable, "resolution": ci.resolution}
        log("env %s" % json.dumps(envr, ensure_ascii=False))

        # K-T7 start
        ok7, got7, bad7 = checks.kt7(code_dir, cfg["code_sha256_E015"])
        raw["checks"].append({"id": "K-T7", "when": "start", "value": "bad=%s" % bad7, "pass": ok7})
        log("K-T7 start pass=%s bad=%s" % (ok7, bad7))
        if not ok7:
            raise RuntimeError("K-T7 failed at start")

        # CPU pinning (3-5) + K-T5 start
        lp, mask, sets = timer.pin_to_fastest()
        envr["cpu_sets"] = sets
        log("cpu sets: %s" % json.dumps(sets))
        pm, sm = timer.affinity()
        ok5 = pm == mask
        raw["checks"].append({"id": "K-T5", "when": "start", "value": "set=%#x read=%#x system=%#x lp=%d" % (mask, pm, sm, lp),
                              "pass": ok5})
        log("pinned to logical CPU %d mask %#x; read %#x (system %#x) K-T5 start pass=%s" % (lp, mask, pm, sm, ok5))
        if not ok5:
            raise RuntimeError("K-T5 failed at start")

        # K-T1 / K-T2
        cc = timer.clock_checks()
        mono = time.get_clock_info("perf_counter").monotonic
        ok1 = mono and cc["decreases"] == 0
        r = cc["min_nonzero_increment_ns"]
        ok2 = r is not None and r <= checks.KT2_MAX_RES_NS
        raw["checks"].append({"id": "K-T1", "when": "start", "value": "monotonic=%s decreases=%d of %d reads" %
                              (mono, cc["decreases"], cc["reads"]), "pass": ok1})
        raw["checks"].append({"id": "K-T2", "when": "start", "value": "r=%s ns" % r, "pass": ok2})
        raw["clock"] = cc
        log("clock checks %s K-T1=%s K-T2=%s" % (json.dumps(cc), ok1, ok2))
        if not (ok1 and ok2):
            raise RuntimeError("K-T1/K-T2 failed")
        raw["r_ns"] = r
        raw["read_p50_ns"] = cc["consecutive_diff_p50_ns"]
        raw["env"] = envr
        raw["memory_start"] = timer.memory_info()

        # (g) bytes, deterministic
        inp = Inputs(log)
        bytes_rows = []
        for q in QS:
            bytes_rows.append(("chained_certificate", "q", q, len(canon.cbytes(inp.variant(q)))))
        for R in R5_0:
            bytes_rows.append(("e_signed_list", "R", R, len(canon.cbytes(objs.crl(R)))))
        for m in [2, 4, 8, 16, 32]:
            bytes_rows.append(("range_response", "m", m, len(canon.cbytes({"certs": inp.chain[9:9 + m]}))))
        with open(os.path.join(out, "bytes.csv"), "w", newline="", encoding="ascii") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["object", "axis", "axis_value", "canon_bytes"])
            w.writerows(bytes_rows)
        log("(g) bytes written: %d rows" % len(bytes_rows))

        a1_refs = cfg["a1_reference"]["hashes"]
        by_id = {item_id(t): t for t in grid_items()}
        order = cfg["order"]
        half = len(order) // 2

        def run_control(name):
            op = op_control()
            okc, infoc = op.check()
            res = timer.run_batch(op)
            okc2, _ = op.check()
            meta = {"item": "K|block|%s|-" % name, "op": "K", "axis": "block", "axis_value": name, "path": "-",
                    "mode": "batch", "case_label": "control", "n_per_batch": res["n_per_batch"], "n": timer.B,
                    "kc1_pre": okc, "kc1_post": okc2, "kc1_info": infoc, "gc_ok": res["gc_ok"],
                    "gc_detail": res["gc_detail"], "process_ns": res["process_ns"], "perf_ns_sum": res["perf_ns_sum"],
                    "trials": res["trials"], "canon_bytes": "", "memory": timer.memory_info()}
            write_samples(os.path.join(out, "samples", "K_%s_-.csv.gz" % name), ["kind", "i", "total_ns", "n_ops"],
                          [("op", i, x, res["n_per_batch"]) for i, x in enumerate(res["totals"])] +
                          [("empty", i, x, res["n_per_batch"]) for i, x in enumerate(res["empties"])])
            raw["items"].append(meta)
            tot = sorted(res["totals"])
            log("control %s n=%d median_batch_ns/op=%.3f gc_ok=%s" % (name, res["n_per_batch"],
                                                                      tot[(len(tot) + 1) // 2 - 1] / res["n_per_batch"],
                                                                      res["gc_ok"]))

        run_control("K1")
        t_all = time.perf_counter()
        for pos, iid in enumerate(order):
            t = by_id[iid]
            op_name, axis, value, path, mode = t
            t_item = time.perf_counter()
            op = build_op(t, inp, a1_refs)
            okp, infop = op.check()
            if mode == "batch":
                res = timer.run_batch(op)
            else:
                res = timer.run_single(op)
            okq, infoq = op.check()
            fn = "%s_%s_%s.csv.gz" % (op_name, value, path)
            if mode == "batch":
                write_samples(os.path.join(out, "samples", fn), ["kind", "i", "total_ns", "n_ops"],
                              [("op", i, x, res["n_per_batch"]) for i, x in enumerate(res["totals"])] +
                              [("empty", i, x, res["n_per_batch"]) for i, x in enumerate(res["empties"])])
            else:
                write_samples(os.path.join(out, "samples", fn), ["kind", "i", "sample_ns"],
                              [("op", i, x) for i, x in enumerate(res["samples"])])
            meta = {"item": iid, "pos": pos, "op": op_name, "axis": axis, "axis_value": value, "path": path,
                    "mode": mode, "case_label": case_label(op_name, axis, value, path),
                    "n_per_batch": res.get("n_per_batch", 1), "n": timer.B if mode == "batch" else res["n"],
                    "reduced_N": res.get("reduced", False), "warmup_median_ns": res.get("warmup_median_ns"),
                    "kc1_pre": okp, "kc1_post": okq, "kc1_info": infop, "kc1_info_post": infoq,
                    "gc_ok": res["gc_ok"], "gc_detail": res["gc_detail"], "process_ns": res["process_ns"],
                    "perf_ns_sum": res["perf_ns_sum"], "trials": res.get("trials"), "canon_bytes": op.canon_bytes,
                    "memory": timer.memory_info(), "item_seconds": time.perf_counter() - t_item}
            raw["items"].append(meta)
            log("[%3d/%d] %s mode=%s n_per_batch=%s n=%s kc1=%s/%s gc_ok=%s %.1fs" %
                (pos + 1, len(order), iid, mode, meta["n_per_batch"], meta["n"], okp, okq, res["gc_ok"],
                 meta["item_seconds"]))
            if not (okp and okq):
                log("  K-C1 FAILED: pre=%r post=%r" % (infop, infoq))
            del op
            if pos + 1 == half:
                run_control("K2")
        run_control("K3")
        log("all items done in %.1f s" % (time.perf_counter() - t_all))

        pm2, sm2 = timer.affinity()
        ok5e = pm2 == mask
        raw["checks"].append({"id": "K-T5", "when": "end", "value": "set=%#x read=%#x" % (mask, pm2), "pass": ok5e})
        ok7e, _, bad7e = checks.kt7(code_dir, cfg["code_sha256_E015"])
        raw["checks"].append({"id": "K-T7", "when": "end", "value": "bad=%s" % bad7e, "pass": ok7e})
        raw["memory_end"] = timer.memory_info()
        log("K-T5 end pass=%s; K-T7 end pass=%s; memory %s" % (ok5e, ok7e, raw["memory_end"]))
        raw["status"] = "completed"
    except Exception:
        tb = traceback.format_exc()
        log("FAILED\n" + tb)
        raw["status"] = "failed"
        raw["traceback"] = tb
    finally:
        with open(os.path.join(out, "raw.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(raw, fh, ensure_ascii=False, indent=1, default=str)
        log("P7-E027 end status=%s" % raw.get("status"))
        logf.close()
    return 0 if raw.get("status") == "completed" else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--make-config", action="store_true")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default="attempt1")
    a = ap.parse_args()
    if a.make_config:
        make_config(os.path.join(HERE, "config.yaml"))
        return 0
    return main_run(a.config, a.out)


if __name__ == "__main__":
    sys.exit(main())
