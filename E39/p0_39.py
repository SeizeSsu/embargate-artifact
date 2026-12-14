# -*- coding: utf-8 -*-
"""E39 pre-run checks P0-1..P0-7 (01_B12_사전등록.md v1, 0 '실행 전 점검 P0'). Reads code and reference outputs only.
Usage (venv, PYTHONUTF8=1): python -B p0_39.py --config config.yaml --out out/P0"""
import sys
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "code"))
import common39 as C  # noqa: E402


def lines(path, a, b):
    with open(path, encoding="utf-8") as fh:
        ls = fh.read().split("\n")
    return ["%5d  %s" % (i, ls[i - 1]) for i in range(a, b + 1)]


def grep(path, pats):
    out = []
    with open(path, encoding="utf-8") as fh:
        for i, ln in enumerate(fh, 1):
            if any(p in ln for p in pats):
                out.append("%5d  %s" % (i, ln.rstrip("\n")))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = C.load_config(os.path.join(HERE, args.config))
    out = os.path.join(HERE, args.out)
    os.makedirs(out, exist_ok=True)
    rep = []
    bad = 0
    w = rep.append
    # ---------------- P0-1
    w("P0-1 reused files sha256")
    man = {r["file"]: r["sha256"] for r in C.read_csv(C.P(cfg["e036_meta"]["manifest"]))}
    e36 = C.P(cfg["e036_dir"])
    for rel in sorted(os.listdir(e36)) + ["code/e036h.py", "code/prereg36.py", "sims/sim_e036.py"]:
        p = os.path.join(e36, rel)
        if not os.path.isfile(p):
            continue
        key = "config.yaml" if rel == "config.yaml" else "code/" + rel
        got = C.sha_file(p)
        ok = man.get(key) == got
        pre = cfg["e036_code_prefix"].get(rel)
        okp = pre is None or got.startswith(pre)
        bad += int(not (ok and okp))
        w("  E036 %-22s %s manifest %s prefix %s" % (rel, got, "ok" if ok else "MISMATCH", "-" if pre is None else
                                                    ("ok " + pre if okp else "MISMATCH " + pre)))
    loc = C.read_csv(C.P(cfg["e036_meta"]["local_copy"]))
    n = p_ = 0
    for r in loc:
        got = C.sha_file(C.P("..", r["local"]))
        n += 1
        p_ += int(got == r["sha256_source"])
        if got != r["sha256_source"]:
            w("  MISMATCH %s" % r["local"])
    bad += int(n != p_)
    w("  ref files (E036 local_copy_sha256.csv, sha256 of the source in 실험/): %d/%d equal" % (p_, n))
    for rel, pre in sorted(cfg["reuse_prefix"].items()):
        got = C.sha_file(C.P("..", "ref", rel))
        ok = got.startswith(pre)
        bad += int(not ok)
        w("  registration prefix %-36s %s %s" % (rel, got[:12], "ok" if ok else "MISMATCH " + pre))
    c36 = C.e036_cfg(cfg)
    for f, want in sorted(c36["freshgate_sha256"].items()):
        got = C.sha_file(C.P("..", "ref", "E034", "code", "freshgate", f))
        bad += int(got != want)
        w("  freshgate (E034 copy) %-14s %s %s" % (f, got[:12], "ok" if got == want else "MISMATCH"))
    w("  E036 reference outputs (read only):")
    for rel in cfg["e036_outputs"]:
        got = C.sha_file(C.P(cfg["e036_out_dir"], rel))
        ok = man.get(rel) == got
        bad += int(not ok)
        w("    %-24s %s %s" % (rel, got, "ok (manifest)" if ok else "MISMATCH"))
    for k in ("run", "config"):
        got = C.sha_file(C.P(cfg["e026"][k]))
        ok = got == cfg["e026"][k + "_sha256"]
        bad += int(not ok)
        w("  E026 %s %s %s" % (k, got, "ok" if ok else "MISMATCH"))
    # ---------------- P0-2
    w("")
    w("P0-2 (e) list object: registry.py _sign_event ecrl branch and /ecrl/latest")
    reg = C.P("..", "ref", "E034", "code", "freshgate", "registry.py")
    rep.extend(lines(reg, 160, 166))
    rep.extend(lines(reg, 207, 210))
    C.setup_freshgate(cfg)
    from freshgate import canon, crypto  # noqa: F401
    from freshgate.registry import Registry
    rg = Registry("e", {"L": 300, "d": 60, "r": 0}, None, None, 1, None, None)
    rg.ecrl_h = {C.pre_hash(1), C.pre_hash(2)}
    rg._sign_event(3)
    obj = json.loads(rg.handle("/ecrl/latest", None))
    w("  /ecrl/latest top keys %s · body keys %s · sig length %d · item = 64-hex string (%d chars)" % (
        sorted(obj), sorted(obj["body"]), len(obj["sig"]), len(obj["body"]["revoked"][0])))
    w("  -> (f) delta {k, base, issued, expires, revoked} and (g) list {version, issued, expires, revoked} use the same"
      " envelope {body, sig} and item form; key names k / issued / expires / revoked equal 2-2 / 2-3 (no rename).")
    # ---------------- P0-3
    w("")
    w("P0-3 sim_e036 / sim_e018 (e) path hook points (observation wrapper E39-2 = subclass of ObsSim36)")
    sim = C.P("..", "ref", "E018", "sims", "sim_e018.py")
    rep.extend(grep(sim, ["def send(self, h, chan, now, od)", "def arr_ecrl(self, now, h, od, k, clist)",
                          "k = self.ecrl_latest", "if k > host.ek:", "host.chan[\"ecrl\"][0] = False"]))
    rep.extend(grep(C.P(cfg["e036_dir"], "sims", "sim_e036.py"), ["def arr_ecrl", "def send", "def _len"]))
    w("  -> request send: ObsSim.send (chan 'ecrl', response number K = ecrl_latest at send); response arrival:"
      " ObsSim36.arr_ecrl -> ObsSim.arr_ecrl -> Sim.arr_ecrl. The wrapper overrides send / arr_ecrl and calls the parent"
      " method unchanged; no decision, delay draw or event push is redefined. Pairing request -> response by"
      " (host, od, K): periodic requests carry distinct K per host (one per epoch, K = epoch), and at most one hold"
      " request per host is in flight (chan busy flag); ambiguous pairings are counted (t39_ambig).")
    # ---------------- P0-4
    w("")
    w("P0-4 E036 part O raw per-response logs")
    od = r"<home>\p7_e036_local\run\out\O"
    if os.path.isdir(od):
        w("  %s exists; entries: %s" % (od, ", ".join(sorted(os.listdir(od)))))
        hh = C.read_csv(C.P(cfg["e036_out_dir"], "O", "hosts.csv"))[:1]
        w("  per-host field rec_items = 'code:object:generation' of delivered responses in [t_e, t_fresh] only; no requester"
          " state at send (have) and no responses outside the window -> not enough for (f1)/(g1) (fields %s)."
          % ",".join(k for k in hh[0].keys() if k.startswith("rec")))
    else:
        w("  %s missing" % od)
    w("  -> part O' re-runs the (e) conditions with the E39-2 wrapper (3-3, P0-4 'no logs' branch); R-39-O compares with"
      " E036 O/results.csv.")
    # ---------------- P0-5
    w("")
    w("P0-5 E036 part S additive table (E36i-1: prefix sums PE / PH)")
    rep.extend(grep(C.P(cfg["e036_dir"], "sims", "sim_e036.py"), ["PH[self.rev0]", "PE[self.rev0]"]))
    w("  -> (e) list in sim = {k, issued, expires, revoked: [HASH]*n} + PH[|Rev_0|] items. (f) base B_j = (e) list_j"
      " (same object), so base lengths use the same table. Deltas carry no pre-loaded item (all at t_judged 0, inside"
      " every base). (g) list D_v carries all items (PH table).")
    # ---------------- P0-6
    w("")
    w("P0-6 clock-offset path (E026 run.py) and same-tick order")
    e26 = C.P(cfg["e026"]["run"])
    rep.extend(grep(e26, ["ts = k * L - self.theta[h]", "if 0 <= ts < T:", "t = (now if m == \"P_fix\" else c[\"t\"])",
                          "if now + self.theta[h] >= host.ek * self.L + self.L + self.d", "PRI_REVOKE, PRI_REG, PRI_SIGN"]))
    rep.extend(lines(C.P("..", "ref", "E034", "code", "freshgate", "sched.py"), 1, 12))
    rep.extend(lines(C.P("..", "ref", "E034", "code", "freshgate", "link.py"), 1, 13))
    w("  -> simulator (E026): host periodic query at host clock kL = registry tick kL - theta; P_fix k* read on the host"
      " clock now + theta; response = latest certificate at send. Implementation (freshgate): no clock offset (theta = 0"
      " only); sched.py class order JUDGE < REG < SIGN < ARRIVE < SEND < CALL < TIMEOUT (arrival before call).")
    # ---------------- P0-7
    w("")
    w("P0-7 Proposition 1 bound (manuscript sections/03_model.tex 135): L + d - theta - 2; cells (theta = 0):"
      " G15 / D16m2 = 300 + 60 - 2 = 358, D06m2 = 300 + 10 - 2 = 308 (E036 config n1_bound %s)." % json.dumps(
          c36["O"]["n1_bound"]))
    # ---------------- MR-4 TUF order
    w("")
    w("MR-4 TUF repository update order ((internal record) 1360-1393): 6.3.1 targets ->"
      " 6.3.2 snapshot -> 6.3.3 timestamp (read before the run). (g) signs list -> snapshot -> timestamp in one tick.")
    w("")
    w("P0 result: %s" % ("PASS" if bad == 0 else "FAIL (%d mismatches)" % bad))
    C.write_text(os.path.join(out, "p0_checks.txt"), "\n".join(rep) + "\n")
    print("\n".join(rep))
    sys.exit(0 if bad == 0 else 1)


if __name__ == "__main__":
    main()
