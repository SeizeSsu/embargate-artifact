# -*- coding: utf-8 -*-
"""E36 part O analysis (01_B10_사전등록.md v1, 4-4 re-encoding, 5절 R-36-O1 / R-36-O2 / 결정성 점검, 6절 H16 / H17 and
paired differences, 7-1 table S10b). Called by run_o.py."""
import json
import os

import common36 as C

COND_ORDER = ["K0", "O1", "O4", "O12", "C1", "C4", "C12", "W1", "W4", "W12"]
METHOD_ORDER = ["chain", "chainw", "e"]


def i0(v):
    return int(v) if v not in ("", None) else 0


def analyse(cfg, out, seeds, jobs1, jobs2, res, tabs, log, RES_COLS, HOST_COLS, reenc_item, E034_DIR):
    from freshgate import canon
    O = cfg["O"]
    cells = O["cells"]
    keyf = lambda r: (COND_ORDER.index(r["cond"]), METHOD_ORDER.index(r["method"]), cells.index(r["cell"]),  # noqa: E731
                      int(r["seed"]), int(r.get("host", 0)))

    def collect(p, jobs):
        rows, retry, hosts = [], [], []
        for j in jobs:
            r, rt, h = res[(p, j[1])]
            rows += r; retry += rt; hosts += h
        rows.sort(key=keyf); retry.sort(key=keyf); hosts.sort(key=keyf)
        return rows, retry, hosts
    rows, retry, hosts = collect("1", jobs1)
    rows2, retry2, hosts2 = collect("2", jobs2)
    C.write_text(os.path.join(out, "results.csv"), C.csv_text(RES_COLS, rows))
    C.write_text(os.path.join(out, "hosts.csv"), C.csv_text(HOST_COLS, hosts))
    if retry:
        C.write_text(os.path.join(out, "results_retry.csv"), C.csv_text(RES_COLS, retry))
    checks = []

    def add(name, n, p, note=""):
        checks.append({"check": name, "n": n, "pass": p, "ok": int(n == p and n > 0), "note": note})

    ok = [r for r in rows if r["status"] in ("ok", "gate_exception")]
    # ---------------- 결정성 점검
    d = O["d36_seeds_to"]
    t1 = C.csv_text(RES_COLS, [r for r in rows if int(r["seed"]) <= d]) + C.csv_text(HOST_COLS, [h for h in hosts if int(h["seed"]) <= d])
    t2 = C.csv_text(RES_COLS, rows2) + C.csv_text(HOST_COLS, hosts2)
    add("결정성 점검 part O seeds 1-%d second pass: results + hosts rows byte-identical (sha256 %s / %s)" % (
        d, C.sha_bytes(t1.encode())[:16], C.sha_bytes(t2.encode())[:16]), 1, int(t1 == t2))
    # ---------------- R-36-O1: chain K0 = E34 RC300 K0 log sha256
    e34 = {(r["cell"], r["seed"]): r["log_sha256"] for r in C.read_csv(os.path.join(E034_DIR, "results.csv"))
           if r["cond"] == "K0" and r["method"] == "RC300"}
    ck = [r for r in ok if r["cond"] == "K0" and r["method"] == "chain"]
    add("R-36-O1 K0 chain (RC300) log sha256 = E034 results.csv RC300 K0 same (cell, seed)", len(ck),
        sum(1 for r in ck if e34.get((r["cell"], str(r["seed"]))) == r["log_sha256"]))
    # ---------------- R-36-O2: e K0 = E18 implementation (e) same cell, seeds 1-30
    e18 = {}
    for cid, spec in O["e018_impl_results"].items():
        p = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), spec["path"]))
        if C.sha_file(p) != spec["sha256"]:
            raise RuntimeError("E018 impl results sha256 mismatch " + cid)
        for r in C.read_csv(p):
            if r["method"] == "e":
                e18[(cid, r["seed"])] = r["log_sha256"]
    ce = [r for r in ok if r["cond"] == "K0" and r["method"] == "e" and (r["cell"], str(r["seed"])) in e18]
    add("R-36-O2 K0 (e) log sha256 = E018 implementation direct (e) same (cell, seed), seeds 1-30", len(ce),
        sum(1 for r in ce if e18[(r["cell"], str(r["seed"]))] == r["log_sha256"]))
    # ---------------- I-36-6
    coll = sum(tb[r0]["coll"] for tb in tabs.values() for r0 in cfg["rev0"])
    add("I-36-6 pre-loaded hashes vs workload definition hashes: collisions 0 over (cell, seed, rev0)",
        len(tabs) * len(cfg["rev0"]), len(tabs) * len(cfg["rev0"]) if coll == 0 else 0, "collisions %d" % coll)
    # ---------------- re-encoding (4-4)
    _PE, _PH, PJ = C.pre_tables(canon.cbytes, max(cfg["rev0"]))

    def reenc(h, r0):
        tab = tabs[(h["cell"], int(h["seed"]))][r0]
        tab0 = tabs[(h["cell"], int(h["seed"]))][0]
        items = [x for x in str(h.get("rec_items", "")).split(";") if x]
        rb = sum(reenc_item(tab, x) for x in items) if h.get("t_fresh", "") != "" else ""
        jb = sum(reenc_item(tab, x) for x in items if int(x.split(":")[2]) >= 1) if h["cond"][0] in ("C", "W") else ""
        k = int(h["state_k"])
        if h["method"] == "e":
            sb = tab["crl"][k] if k >= 0 else 0
        else:
            sb = (int(h["state_bytes"]) + (tab["ec"][k] - tab0["ec"][k]) +
                  (C.list_delta(PJ, r0, int(h["state_deny"])))) if k >= 0 else 0
        cb = ""
        if h["method"] == "chainw":
            hist = [x for x in str(h.get("ckpt_k_hist", "")).split(";") if x]
            nw = 0; extra = 0
            for x in hist:
                kk, n = (int(y) for y in x.split(":"))
                nw += n
                extra += n * (tab["ec"][kk] - tab0["ec"][kk])
            ne = int(h.get("ckpt_empty_deny") or 0)
            cb = int(h["ckpt_bytes"]) + extra + (nw * (PJ[r0] + r0) - ne if r0 else 0)
        return rb, jb, sb, cb
    n = p = 0
    for h in hosts:
        rb, jb, sb, cb = reenc(h, 0)
        n += 1
        p += int(str(rb) == str(h.get("rec_bytes", "")) and str(jb) == str(h.get("join_bytes", "")) and
                 sb == int(h["state_bytes"]) and str(cb) == str(h.get("ckpt_bytes", "")))
    add("O-reenc-0 re-encoding at rev0 = 0 reproduces the measured rec_bytes, join_bytes, state_bytes, ckpt_bytes", n, p)
    rx = []
    for h in hosts:
        for r0 in cfg["rev0"]:
            rb, jb, sb, cb = reenc(h, r0)
            rx.append({"cond": h["cond"], "method": h["method"], "cell": h["cell"], "seed": h["seed"], "host": h["host"],
                       "rev0": r0, "established": h["established"], "rec_bytes": rb, "join_bytes": jb,
                       "state_bytes": sb, "ckpt_bytes": cb})
    RX_COLS = ["cond", "method", "cell", "seed", "host", "rev0", "established", "rec_bytes", "join_bytes", "state_bytes",
               "ckpt_bytes"]
    C.write_text(os.path.join(out, "hosts_bytes_rev0.csv"), C.csv_text(RX_COLS, rx))
    planned = len(seeds) * sum(len(m) for _c, m in O["conds"]) * len(cells)
    acct = {"planned": planned, "first_ok": len(ok), "first_fail": sum(1 for r in rows if r["status"] == "first_fail"),
            "gate_exception_runs": sum(1 for r in ok if r["status"] == "gate_exception"),
            "retry_rows": len(retry)}
    add("accounting: first-attempt completed = planned", planned, len(ok))
    valid = all(c["ok"] for c in checks if not c["check"].startswith("accounting"))
    C.write_text(os.path.join(out, "checks.csv"), C.csv_text(["check", "n", "pass", "ok", "note"], checks))
    for c in checks:
        log("check %-110s n %7d pass %7d ok %d %s" % (c["check"], c["n"], c["pass"], c["ok"], c["note"]))
    log("accounting %s" % acct)

    # ---------------- summary S10b per (cond, method, cell, rev0)
    hb = {}
    for x in rx:
        hb.setdefault((x["cond"], x["method"], x["cell"], x["rev0"]), []).append(x)
    hg = {}
    for h in hosts:
        hg.setdefault((h["cond"], h["method"], h["cell"]), []).append(h)
    summ = []
    pq = lambda v, q: C.q_near(v, q)  # noqa: E731
    for cond, methods in O["conds"]:
        for m in methods:
            for c in cells:
                rs = [r for r in ok if r["cond"] == cond and r["method"] == m and r["cell"] == c]
                hs = hg.get((cond, m, c), [])
                he = [h for h in hs if i0(h["established"]) == 1]
                judged = [r for r in rs if cond == "K0" or i0(r["hosts_established"]) > 0]
                bound = O["n1_bound"][c]
                for r0 in cfg["rev0"]:
                    xs = [x for x in hb.get((cond, m, c, r0), []) if i0(x["established"]) == 1]
                    s = {"cond": cond, "method": m, "cell": c, "rev0": r0, "runs": len(rs),
                         "hosts": len(hs), "hosts_established": len(he) if cond != "K0" else "",
                         "not_established": (len(hs) - len(he)) if cond != "K0" else ""}
                    for col in ("rec_bytes", "join_bytes", "state_bytes"):
                        v = [int(x[col]) for x in xs if x[col] != ""] if cond != "K0" or col == "state_bytes" else []
                        if cond == "K0" and col == "state_bytes":
                            v = [int(x["state_bytes"]) for x in hb.get((cond, m, c, r0), [])]
                        s[col + "_p50"] = pq(v, 0.5); s[col + "_p95"] = pq(v, 0.95); s[col + "_max"] = max(v) if v else ""
                        s[col + "_min"] = min(v) if v else ""
                    if cond != "K0":
                        for col in ("rec_req", "rec_ver", "R_rec"):
                            v = [i0(h[col]) for h in he]
                            s[col + "_p50"] = pq(v, 0.5); s[col + "_p95"] = pq(v, 0.95); s[col + "_max"] = max(v) if v else ""
                        fd = [i0(h["t_fresh"]) - i0(h["t_e"]) for h in he]
                        s["fresh_delay_p50"] = pq(fd, 0.5); s["fresh_delay_p95"] = pq(fd, 0.95)
                        s["fresh_delay_max"] = max(fd) if fd else ""
                        s["stuck"] = sum(i0(h["stuck"]) for h in he)
                        s["censored"] = sum(i0(h["censored"]) for h in he)
                        on = sum(i0(h["N2_out_num"]) for h in he); od = sum(i0(h["N2_out_den"]) for h in he)
                        rn = sum(i0(h["N2_rec_num"]) for h in he); rd = sum(i0(h["N2_rec_den"]) for h in he)
                        s.update({"N2_out": ("%.6f" % (on / od)) if od else "", "N2_out_num": on, "N2_out_den": od,
                                  "N2_rec": ("%.6f" % (rn / rd)) if rd else "", "N2_rec_num": rn, "N2_rec_den": rd})
                    s.update({"N1_run_max": max([i0(r["N1_run"]) for r in rs] or [""]), "n1_bound": bound,
                              "allow_stale": sum(i0(r["allow_stale"]) for r in rs),
                              "dec_apply": sum(i0(r["dec_apply"]) for r in rs),
                              "held": sum(i0(r["held"]) for r in rs), "timeout": sum(i0(r["timeout_rejects"]) for r in rs),
                              "N2_run": ("%.6f" % (sum(i0(r["N2_num"]) for r in rs) / sum(i0(r["N2_den"]) for r in rs)))
                              if sum(i0(r["N2_den"]) for r in rs) else "",
                              "gate_exception_runs": sum(1 for r in rs if r["status"] == "gate_exception"),
                              "safety_ok": int(all(i0(r["N1_run"]) <= bound and i0(r["allow_stale"]) == 0 and
                                                   i0(r["dec_apply"]) == 0 for r in judged))})
                    if m == "chainw":
                        v = [int(x["ckpt_bytes"]) for x in hb.get((cond, m, c, r0), []) if x["ckpt_bytes"] != ""]
                        s["ckpt_bytes_host_p50"] = pq(v, 0.5); s["ckpt_bytes_host_max"] = max(v) if v else ""
                        s["ckpt_bytes_sum"] = sum(v)
                    summ.append(s)
    scols = []
    for s in summ:
        for k in s:
            if k not in scols:
                scols.append(k)
    C.write_text(os.path.join(out, "summary.csv"), C.csv_text(scols, summ))

    # ---------------- H16
    lines = []
    h16_ok = True
    n_groups = 0
    for cond in ("O1", "O4", "O12"):
        for c in cells:
            for r0 in [x for x in cfg["rev0"] if x > 0]:
                a = [int(x["rec_bytes"]) for x in hb.get((cond, "chain", c, r0), []) if i0(x["established"]) == 1]
                b = [int(x["rec_bytes"]) for x in hb.get((cond, "e", c, r0), []) if i0(x["established"]) == 1]
                n_groups += 1
                if not a or not b:
                    h16_ok = False
                    lines.append("%s/%s/%d: empty (chain %d, e %d)" % (cond, c, r0, len(a), len(b)))
                    continue
                okg = max(a) < min(b)
                h16_ok = h16_ok and okg
                lines.append("%s/%s/%d: chain max %d %s e min %d" % (cond, c, r0, max(a), "<" if okg else ">=", min(b)))
    # ---------------- H17 (E34 3-8 S rule)
    judged = [r for r in ok if r["cond"] == "K0" or i0(r["hosts_established"]) > 0]
    bad = [r for r in judged if i0(r["N1_run"]) > O["n1_bound"][r["cell"]] or i0(r["allow_stale"]) >= 1 or
           i0(r["dec_apply"]) >= 1]
    bad_all = [r for r in ok if i0(r["N1_run"]) > O["n1_bound"][r["cell"]] or i0(r["allow_stale"]) >= 1 or
               i0(r["dec_apply"]) >= 1]
    # ---------------- paired differences : chain - e, same (cell, cond, seed, host), O and C conditions
    hx = {(h["cond"], h["method"], h["cell"], h["seed"], h["host"]): h for h in hosts}
    pair = []
    for cond in ("O1", "O4", "O12", "C1", "C4", "C12"):
        for c in cells:
            dif = {"R_rec": [], "rec_req": [], "rec_ver": [], "N2_rec": [], "fresh_delay": []}
            for sd in seeds:
                for hh in range(10):
                    a = hx.get((cond, "chain", c, str(sd), str(hh))) or hx.get((cond, "chain", c, sd, hh))
                    b = hx.get((cond, "e", c, str(sd), str(hh))) or hx.get((cond, "e", c, sd, hh))
                    if a is None or b is None or i0(a["established"]) != 1 or i0(b["established"]) != 1:
                        continue
                    for col in ("R_rec", "rec_req", "rec_ver"):
                        dif[col].append(i0(a[col]) - i0(b[col]))
                    dif["fresh_delay"].append((i0(a["t_fresh"]) - i0(a["t_e"])) - (i0(b["t_fresh"]) - i0(b["t_e"])))
                    if i0(a["N2_rec_den"]) and i0(b["N2_rec_den"]):
                        dif["N2_rec"].append(i0(a["N2_rec_num"]) / i0(a["N2_rec_den"]) - i0(b["N2_rec_num"]) / i0(b["N2_rec_den"]))
            for col, v in dif.items():
                pair.append({"cond": cond, "cell": c, "metric": col, "pairs": len(v), "diff_p50": C.fmt(C.q_near(v, 0.5)),
                             "diff_p95": C.fmt(C.q_near(v, 0.95)), "diff_max": C.fmt(max(v)) if v else "",
                             "diff_min": C.fmt(min(v)) if v else "",
                             "chain_larger": sum(1 for x in v if x > 0), "note": "distribution only, no rank claim "})
    C.write_text(os.path.join(out, "pair_diff.csv"), C.csv_text(list(pair[0].keys()), pair))
    # ---------------- verdict lines
    high = [s for s in summ if s["cond"] != "K0" and s["rev0"] == 0 and s["hosts"] and
            (s["not_established"] or 0) / s["hosts"] > 0.05]
    verd = [{"line": "invalid (5절)", "result": "valid" if valid else "INVALID",
             "basis": "checks.csv ok column: %s" % ",".join(str(c["ok"]) for c in checks)},
            {"line": "H16 max chain rec_bytes < min (e) rec_bytes, 27 groups (O1/O4/O12 x 3 cells x rev0 10^3-10^5)",
             "result": ("성립" if h16_ok and n_groups == 27 else "기각") if valid else "무효",
             "basis": "hosts_bytes_rev0.csv established hosts: " + " | ".join(lines)},
            {"line": "H17 N1_run <= bound, allow_stale = 0, dec_apply = 0 (judged runs, all conditions / methods)",
             "result": ("성립" if not bad else "기각") if valid else "무효",
             "basis": "results.csv judged runs %d, violations %d (all completed runs: %d violations): %s" % (
                 len(judged), len(bad), len(bad_all),
                 ";".join("%s/%s/%s/%s N1 %s as %s da %s" % (r["cond"], r["method"], r["cell"], r["seed"], r["N1_run"],
                                                             r["allow_stale"], r["dec_apply"]) for r in bad[:20]) or "none")},
            {"line": "injection not established > 5% (3-3)", "result": "yes" if high else "no",
             "basis": ";".join("%s/%s/%s=%d/%d" % (s["cond"], s["method"], s["cell"], s["not_established"], s["hosts"])
                               for s in high) or "none"}]
    C.write_text(os.path.join(out, "verdicts.csv"), C.csv_text(["line", "result", "basis"], verd))
    for v in verd:
        log("verdict %s: %s (%s)" % (v["line"], v["result"], v["basis"][:3000]))
    C.write_text(os.path.join(out, "status.json"), json.dumps({"valid": valid, "accounting": acct, "checks": checks,
                                                               "H16": verd[1]["result"], "H17": verd[2]["result"]},
                                                              ensure_ascii=False, indent=1, sort_keys=True))
