# -*- coding: utf-8 -*-
"""E44 -- sign and verify time (01_B13 4-5; timing method of E27, 01_B07 section 3).

  python -B run.py --make-config                      write config.yaml once, before any measurement
  python -B run.py --config config.yaml --smoke       path check: every input, 3 samples; no time value is kept
  python -B run.py --config config.yaml --out main    main run (PYTHONHASHSEED=20261124 must be set)

One process, one thread, pinned to one logical CPU. bench/timer.py, bench/checks.py and code/freshgate are byte copies
of E27. config.yaml is JSON (a YAML subset), because the venv has no YAML package."""
import argparse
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
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "code"))

from freshgate import canon, crypto                        # noqa: E402
from bench import checks, timer                            # noqa: E402
import objects as O                                        # noqa: E402

pcns = time.perf_counter_ns
FIXED = ["bench/timer.py", "bench/checks.py", "code/e039enc.py", "code/common36.py", "ref/L39_table.csv", "objects.py",
         "run.py", "analyze.py"] + ["code/freshgate/" + f for f in (
             "__init__.py baselines.py canon.py catalog.py core.py crypto.py e015.py evlog.py link.py registry.py "
             "sched.py tufrepo.py").split()]
MODE = {"sign": "single", "verify": "single", "jcs": "single", "sha256": "batch",
        "sign_obj": "single", "verify_obj": "single"}


def table_order(cfg):
    it = ["Z|%s|%d" % (op, n) for op in cfg["Z"]["ops"] for n in cfg["Z"]["n_bytes"]]
    return it + ["O|%s|%s|%d|%s" % (op, lam, r0, name) for op in cfg["O"]["ops"] for lam in cfg["O"]["lambda"]
                 for r0 in cfg["O"]["rev0"] for name in O.object_names(cfg)]


def shuffled(cfg):
    it = table_order(cfg)
    random.Random(cfg["seeds"]["shuffle"]).shuffle(it)
    return it


def make_config(a):
    path = os.path.join(HERE, "config.yaml")
    if os.path.exists(path) and not a.force:
        raise SystemExit("config.yaml exists")
    cfg = {"run_id": "E44",
           "registration": "01_B13_사전등록.md v1 (commit c0bbdfc2) 0, 4-5, 8; timing method 01_B07_사전등록.md 3-5 to 3-8",
           "seeds": {"shuffle": 20261214, "PYTHONHASHSEED": "20261124"},
           "L": 300, "d": 60, "key": ["registry-cert", 1],
           "Z": {"n_bytes": [2 ** i for i in range(8, 25)], "body_form": a.z_body, "ops": a.z_ops.split(",")},
           "O": {"K": 1000, "lambda": ["1", "10"], "rev0": [0, 1000, 100000], "ops": ["sign_obj", "verify_obj"]},
           "f_configs": [["T_M1", 1, 1], ["T_M4", 4, 1], ["T_M16", 16, 1], ["T_M64", 64, 1], ["T_M256", 256, 1],
                         ["T_M1024", 1024, 1], ["T_Minf", None, 1], ["S_w4", 1, 4], ["S_w16", 1, 16],
                         ["S_w64", 1, 64], ["S_w256", 1, 256], ["S_w1024", 1, 1024]],
           "repeats": {"batch_B": timer.B, "batch_warmup_ops": timer.BATCH_WARMUP, "batch_target_ns": timer.BATCH_TARGET_NS,
                       "single_warmup": timer.SINGLE_WARMUP, "single_N": timer.N_SINGLE,
                       "single_N_slow": timer.N_SINGLE_SLOW, "slow_warmup_median_ns": timer.SLOW_WARMUP_MEDIAN_NS},
           "mode": MODE}
    cfg["order"] = shuffled(cfg)
    cfg["sha256"] = {f: checks.sha256_file(os.path.join(HERE, f)) for f in FIXED}
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("config.yaml written:", len(cfg["order"]), "inputs")
    return 0


# ---------------------------------------------------------------- operations
class Op:
    @staticmethod
    def restore():
        pass

    @staticmethod
    def between():
        pass


def single(fn, args, check):
    o = Op()
    o.mode, o.fn, o.args, o.check = "single", fn, args, check
    return o


def hash_op(buf):
    """Same loop as the control operation of E27 run.py (op_control)."""
    o = Op()
    o.mode = "batch"
    ref = hashlib.new("sha256", buf).digest()
    o.make_seq = lambda n: [buf] * n

    def batch(seq, pc=pcns):
        t0 = pc()
        for b in seq:
            hashlib.sha256(b).digest()
        t1 = pc()
        return t1 - t0

    def empty(seq, pc=pcns):
        t0 = pc()
        for b in seq:
            pass
        t1 = pc()
        return t1 - t0
    o.batch, o.empty, o.check = batch, empty, lambda: hashlib.sha256(buf).digest() == ref
    return o


def verifies(pk_raw, signed, body):
    try:
        return crypto.verify_obj(pk_raw, signed) == body
    except ValueError:
        return False


def build(iid, cfg, sk, pk, pk_raw, combos):
    """Operation and item count (part Z) of one input."""
    p = iid.split("|")
    op = p[1]
    if p[0] == "O":
        signed = combos[(p[2], int(p[3]))].o[p[4]]
        body, q = signed["body"], ""
    else:
        body, q = O.z_body(cfg, int(p[2]))
        signed = crypto.sign_obj(sk, body) if op.endswith("_obj") else None
    if op == "sign_obj":
        return single(crypto.sign_obj, (sk, body), lambda: crypto.sign_obj(sk, body) == signed
                      and verifies(pk_raw, signed, body)), q
    if op == "verify_obj":
        return single(crypto.verify_obj, (pk_raw, signed), lambda: verifies(pk_raw, signed, body)), q
    msg = canon.cbytes(body)
    if len(msg) != int(p[2]):
        raise RuntimeError("message length " + iid)
    if op == "jcs":
        return single(canon.cbytes, (body,), lambda: canon.cbytes(body) == O.ref_bytes(body)), q
    if op == "sha256":
        return hash_op(msg), q
    sig = sk.sign(msg)

    def check():
        try:
            pk.verify(sig, msg)
        except Exception:
            return False
        return sk.sign(msg) == sig
    if op == "sign":
        return single(sk.sign, (msg,), check), q
    if op == "verify":
        return single(pk.verify, (sig, msg), check), q
    raise ValueError(op)


def write_samples(path, rows):
    with gzip.GzipFile(path, "wb", mtime=0) as gz:
        gz.write(("kind,i,ns\n" + "".join(",".join(map(str, r)) + "\n" for r in rows)).encode("ascii"))


def scrub(res, mode):
    """Smoke mode: replace every time by a fixed dummy value before anything is logged or stored."""
    if mode == "batch":
        res["n_per_batch"], res["totals"], res["empties"] = 1, [2000000] * len(res["totals"]), [100] * len(res["empties"])
    else:
        res["samples"] = [1000000] * len(res["samples"])
    res["process_ns"] = 0
    return res


def main_run(cfg, out, smoke):
    os.makedirs(os.path.join(out, "samples"))              # fails if the folder exists: no attempt is overwritten
    logf = open(os.path.join(out, "log.txt"), "w", encoding="utf-8")

    def log(m):
        line = m if smoke else "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), m)      # smoke: no clock value in the log
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()
    raw = {"smoke": smoke, "checks": [], "items": []}

    def chk(cid, when, value, ok):
        raw["checks"].append({"id": cid, "when": when, "value": value, "pass": bool(ok)})
        log("%s %s pass=%s %s" % (cid, when, bool(ok), value))
        if not ok:
            raise RuntimeError("%s failed at %s" % (cid, when))

    def kt7(when):
        bad = [f for f, h in cfg["sha256"].items() if checks.sha256_file(os.path.join(HERE, f)) != h]
        chk("K-T7", when, "files=%d bad=%s" % (len(cfg["sha256"]), bad), not bad)
    try:
        log("P7-E044 start%s argv=%r" % (" SMOKE (no time value kept)" if smoke else "", sys.argv))
        if os.environ.get("PYTHONHASHSEED") != cfg["seeds"]["PYTHONHASHSEED"]:
            raise RuntimeError("PYTHONHASHSEED must be " + cfg["seeds"]["PYTHONHASHSEED"])
        if cfg["order"] != shuffled(cfg):
            raise RuntimeError("config order is not Random(%d).shuffle of the table order" % cfg["seeds"]["shuffle"])
        if cfg["mode"] != MODE or tuple(cfg["repeats"].values()) != (
                timer.B, timer.BATCH_WARMUP, timer.BATCH_TARGET_NS, timer.SINGLE_WARMUP, timer.N_SINGLE,
                timer.N_SINGLE_SLOW, timer.SLOW_WARMUP_MEDIAN_NS):
            raise RuntimeError("config repeats or modes differ from the code")
        if smoke:
            timer.B, timer.BATCH_WARMUP, timer.BATCH_TARGET_NS = 3, 1, 1
            timer.SINGLE_WARMUP, timer.N_SINGLE, timer.N_SINGLE_SLOW = 1, 3, 3
        import cryptography
        from cryptography.hazmat.backends.openssl.backend import backend
        env = {"executable": sys.executable, "python": sys.version, "flags": str(sys.flags),
               "platform": platform.platform(), "cryptography": cryptography.__version__,
               "openssl": backend.openssl_version_text(), "pid": os.getpid(),
               "clocks": {c: vars(time.get_clock_info(c)) for c in ("perf_counter", "monotonic", "process_time", "time")}}
        kt7("start")
        lp, mask, sets = timer.pin_to_fastest()
        env["cpu_sets"] = sets
        raw["env"] = env
        log("env " + json.dumps(env))
        chk("K-T5", "start", "lp=%d set=%#x read=%#x" % (lp, mask, timer.affinity()[0]), timer.affinity()[0] == mask)
        cc = timer.clock_checks()
        r = cc["min_nonzero_increment_ns"]
        mono = time.get_clock_info("perf_counter").monotonic
        chk("K-T1", "start", "monotonic=%s decreases=%d" % (mono, cc["decreases"]), mono and cc["decreases"] == 0)
        chk("K-T2", "start", "r_ns=%s" % r, r is not None and r <= checks.KT2_MAX_RES_NS)
        raw["r_ns"], raw["read_p50_ns"] = r, cc["consecutive_diff_p50_ns"]
        sk = crypto.derive_key(*cfg["key"])
        pk = sk.public_key()
        pk_raw = crypto.pub_bytes(pk)
        table = O.read_table(os.path.join(HERE, "ref", "L39_table.csv"))
        combos, nc, bad = {}, 0, []
        raw["object_bytes"], raw["reissued_at_K"] = [], []
        for lam in cfg["O"]["lambda"]:
            for r0 in cfg["O"]["rev0"]:
                c = combos[(lam, r0)] = O.Combo(cfg, lam, r0, sk)
                if sorted(c.o) != sorted(O.object_names(cfg)):
                    raise RuntimeError("object names")
                for m, got, ref in c.check_e039(table, cfg, lam, r0):
                    nc += 1
                    if got != ref:
                        bad.append([lam, r0, m, got, ref])
                raw["object_bytes"] += [{"lambda": lam, "rev0": r0, "object": k, "signed_bytes": v[0], "body_bytes": v[1]}
                                        for k, v in c.length.items()]
                raw["reissued_at_K"].append(c.reissued_at_K)
                raw["fmap"] = c.fmap
        chk("K-C2", "start", "object byte lengths against P7-E039 L39_table.csv: compared %d, different %s" % (nc, bad),
            not bad and nc > 0)

        def measure(iid, op, meta):
            pre = op.check()
            res = timer.run_batch(op) if op.mode == "batch" else timer.run_single(op)
            if smoke:
                res = scrub(res, op.mode)
            post = op.check()
            if op.mode == "batch":
                rows = [("op", i, x) for i, x in enumerate(res["totals"])] + \
                       [("empty", i, x) for i, x in enumerate(res["empties"])]
            else:
                rows = [("op", i, x) for i, x in enumerate(res["samples"])]
            write_samples(os.path.join(out, "samples", iid.replace("|", "_") + ".csv.gz"), rows)
            raw["items"].append(dict(meta, item=iid, mode=op.mode, n_per_batch=res.get("n_per_batch", 1),
                                     reduced=res.get("reduced", ""), kc1_pre=bool(pre), kc1_post=bool(post),
                                     gc_ok=res["gc_ok"], process_ns=res["process_ns"], memory=timer.memory_info()))
            return "K-C1=%s/%s K-T6=%s" % (bool(pre), bool(post), res["gc_ok"])
        ctl = bytes((i * 37 + 11) & 0xFF for i in range(1024))
        log("K1 " + measure("K|sha256|K1", hash_op(ctl), {}))
        order = cfg["order"]
        for pos, iid in enumerate(order):
            op, q = build(iid, cfg, sk, pk, pk_raw, combos)
            log("[%d/%d] %s %s" % (pos + 1, len(order), iid, measure(iid, op, {"pos": pos, "z_items": q})))
            del op
            if pos + 1 == len(order) // 2:
                log("K2 " + measure("K|sha256|K2", hash_op(ctl), {}))
        log("K3 " + measure("K|sha256|K3", hash_op(ctl), {}))
        chk("K-T5", "end", "read=%#x" % timer.affinity()[0], timer.affinity()[0] == mask)
        kt7("end")
        raw["status"] = "completed"
    except BaseException:
        raw["status"], raw["traceback"] = "failed", traceback.format_exc()
        log("FAILED\n" + raw["traceback"])
    with open(os.path.join(out, "raw.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(raw, fh, ensure_ascii=False, indent=1)
    log("P7-E044 end status=%s items=%d" % (raw["status"], len(raw["items"])))
    logf.close()
    return 0 if raw["status"] == "completed" else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--make-config", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--z-body", choices=["cert", "list"], default="cert")
    ap.add_argument("--z-ops", default="sign,verify,jcs,sha256")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.make_config:
        return make_config(a)
    with open(a.config, encoding="utf-8") as fh:
        cfg = json.load(fh)
    return main_run(cfg, a.out or ("smoke" if a.smoke else "main"), a.smoke)


if __name__ == "__main__":
    sys.exit(main())
