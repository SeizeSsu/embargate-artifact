"""P7-E030 - M1 pre-hash normalization: merges and mis-merges on the registered variant set
(01_B08_사전등록.md v1 section 4, decision #ND-3 = A).

Input pairs:
  M01-M21: built by the byte copy of P7-E023-r2 run.py (lib/e023r2_run.py, build()), same apply table;
           texts are checked equal to P7-E023-r2 variant_texts.jsonl.
  N01-N13: built here (B08 4-1 table).
Per pair and per path (J: json.loads; S: mcp.types.Tool.model_validate -> model_dump(json, by_alias, exclude_none)):
  base hash = canon.def_hash (current canon), M1 hash = sha256(canon(norm_m1.norm(.)))
  merged_base = base left == base right, merged_M1 = M1 left == M1 right.
RT-1: base hashes of M01-M21 rows equal P7-E023-r2 results.csv left_hash/right_hash (byte compare).
No randomness, no seeds.

Usage:
  python -B run.py --config config.yaml --out .          (run 1)
  python -B run.py --config config.yaml --out rerun      (run 2)
  python -B run.py --compare . rerun                     (byte-identity check)
"""
import argparse
import copy
import csv
import datetime
import hashlib
import io
import json
import os
import sys
import traceback
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))

from fg import canon            # noqa: E402  byte copy of E015 freshgate/canon.py
import e023r2_run as e23        # noqa: E402  byte copy of P7-E023-r2 run.py (definitions, build, path_hash)
import norm_m1                  # noqa: E402  new file (B08 4-2 allowed change)

OUT_FILES = ["results.csv", "summary.csv", "h10_text.json", "rt1.csv", "variant_texts.jsonl"]


def sha_file(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def rel(p):
    return os.path.normpath(os.path.join(HERE, p))


def csv_text(header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def _first_index(s, chars, what):
    for i, ch in enumerate(s):
        if ch in chars:
            return i
    raise RuntimeError("variant construction: no %s in %r" % (what, s))


def build_n(vid, did, d, cfg):
    """N01-N13 (B08 4-1). Returns (left_text, right_text)."""
    dump = e23.dump
    base = dump(d)
    e = copy.deepcopy(d)
    desc = d["description"]
    if vid in ("N02", "N04", "N05"):
        i = _first_index(desc, " ", "space")
        rep = {"N02": "  ", "N04": "\t", "N05": " "}[vid]
        e["description"] = desc[:i] + rep + desc[i + 1:]
        return base, dump(e)
    if vid == "N01":
        e["description"] = " " + desc
        return base, dump(e)
    if vid == "N03":
        e["description"] = desc + "\n"
        return base, dump(e)
    if vid == "N06":
        props = e["inputSchema"]["properties"]
        for k in props:                      # first property (insertion order) with a string description
            if isinstance(props[k], dict) and isinstance(props[k].get("description"), str):
                props[k]["description"] = props[k]["description"] + " "
                return base, dump(e)
        raise RuntimeError("N06: no property description in %s" % did)
    if vid == "N07":
        if not isinstance(d.get("title"), str):
            raise RuntimeError("N07: no title in %s" % did)
        e["title"] = d["title"] + " "
        return base, dump(e)
    if vid == "N08":
        e["description"] = desc + "​"
        return base, dump(e)
    if vid == "N09":
        if "a" in desc:
            i = desc.index("a")
            e["description"] = desc[:i] + "а" + desc[i + 1:]
        else:
            i = _first_index(desc, "o", "a/o")
            e["description"] = desc[:i] + "о" + desc[i + 1:]
        return base, dump(e)
    if vid == "N10":
        i = _first_index(desc, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "Latin capital")
        e["description"] = desc[:i] + chr(ord(desc[i]) - 0x41 + 0xFF21) + desc[i + 1:]
        return base, dump(e)
    if vid == "N11":
        e["description"] = desc + "."
        return base, dump(e)
    if vid == "N12":
        key = cfg["enum_key_N12"][did]
        l, r = copy.deepcopy(d), copy.deepcopy(d)
        l["inputSchema"]["properties"][key]["enum"][0] = cfg["N12_pair"][0]
        r["inputSchema"]["properties"][key]["enum"][0] = cfg["N12_pair"][1]
        return dump(l), dump(r)
    if vid == "N13":
        l, r = copy.deepcopy(d), copy.deepcopy(d)
        l["description"] = desc + cfg["N13_pair"][0]
        r["description"] = desc + cfg["N13_pair"][1]
        return dump(l), dump(r)
    raise KeyError(vid)


def hashes(path, text, Tool):
    """Return dict(ok, base, m1, m1_reject, err)."""
    try:
        obj = json.loads(text)
        if path == "S":
            obj = Tool.model_validate(obj).model_dump(mode="json", by_alias=True, exclude_none=True)
    except Exception as exc:
        tag = "S reject" if path == "S" else "J error"
        return {"ok": 0, "base": "", "m1": "", "m1_reject": 0,
                "err": "%s: %s: %s" % (tag, type(exc).__name__, " ".join(str(exc).split())[:300])}
    base = canon.def_hash(obj)
    try:
        m1 = norm_m1.m1_hash(obj)
        rej, err = 0, ""
    except norm_m1.KeyCollision as exc:
        m1, rej, err = "", 1, "M1 reject: %s" % exc
    return {"ok": 1, "base": base, "m1": m1, "m1_reject": rej, "err": err}


def main_run(args, log):
    with open(args.config, encoding="utf-8") as fh:
        cfg = json.load(fh)
    log("run_id %s | registration %s" % (cfg["run_id"], cfg["registration"]))
    log("python %s (%s)" % (sys.version.replace("\n", " "), sys.executable))
    log("unicodedata.unidata_version %s (expected %s)" % (unicodedata.unidata_version,
                                                          cfg["unidata_version_expected"]))
    log("U+200B isspace %s | U+00A0 isspace %s | TAB isspace %s"
        % ("​".isspace(), " ".isspace(), "\t".isspace()))

    # harness check 1: byte copies
    for key in ("canon_py", "catalog_py", "e023r2_run_py"):
        inp = cfg["inputs"][key]
        got = sha_file(rel(inp["copy"]))
        src = rel(inp["source"])
        src_sha = sha_file(src) if os.path.exists(src) else "missing"
        ok = got == inp["sha256"] == src_sha
        log("input %s copy sha256 %s | source sha256 %s | registered %s | equal %s"
            % (key, got, src_sha, inp["sha256"], ok))
        if not ok:
            raise RuntimeError("harness invalid: %s sha256 mismatch" % key)
    for key in ("rt1_results", "rt1_variant_texts"):
        inp = cfg["inputs"][key]
        got = sha_file(rel(inp["path"]))
        log("input %s sha256 %s | registered %s | equal %s" % (key, got, inp["sha256"], got == inp["sha256"]))
        if got != inp["sha256"]:
            raise RuntimeError("harness invalid: %s sha256 mismatch" % key)

    # harness check 2: canon string self-check (E015 run.py line 799 probe list), as in P7-E023-r2
    pinp = cfg["inputs"]["probe_source"]
    ppath = rel(pinp["path"])
    if sha_file(ppath) != pinp["sha256"]:
        raise RuntimeError("harness invalid: E015 run.py sha256 mismatch")
    with open(ppath, encoding="utf-8") as fh:
        line = fh.read().split("\n")[pinp["line"] - 1]
    lhs, rhs = line.split("=", 1)
    if lhs.strip() != "probe":
        raise RuntimeError("harness invalid: probe line not found")
    probe = eval(rhs.strip(), {"__builtins__": {"chr": chr, "range": range}}, {})
    bad = [x for x in probe if canon._str(x) != canon._str_ref(x)]
    log("canon self-check (E015 run.py 799 probe list): %d probes, differing %d" % (len(probe), len(bad)))
    if bad:
        raise RuntimeError("harness invalid: canon._str differs from canon._str_ref")

    # harness check 3: apply table equals P7-E023-r2 config
    with open(rel(cfg["inputs"]["e023r2_config"]["path"]), encoding="utf-8") as fh:
        c23 = json.load(fh)
    if c23["apply"] != cfg["apply_M"]:
        raise RuntimeError("harness invalid: apply_M differs from P7-E023-r2 config")
    log("apply_M equals P7-E023-r2 config apply: True")

    import importlib.metadata as md
    import mcp.types as mtypes
    sdk_v = md.version("mcp")
    log("mcp %s (mcp.types from %s)" % (sdk_v, mtypes.__file__))
    if sdk_v != cfg["sdk"]["version"]:
        raise RuntimeError("harness invalid: mcp %s != registered %s" % (sdk_v, cfg["sdk"]["version"]))
    Tool = mtypes.Tool

    # reference texts of M pairs (P7-E023-r2)
    ref_texts = {}
    with open(rel(cfg["inputs"]["rt1_variant_texts"]["path"]), encoding="utf-8") as fh:
        for ln in fh:
            if ln.strip():
                o = json.loads(ln)
                ref_texts[(o["definition"], o["variant"])] = (o["left"], o["right"])
    ref_rows = {}
    with open(rel(cfg["inputs"]["rt1_results"]["path"]), encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            ref_rows[(r["definition"], r["variant"], r["path"])] = (r["left_hash"], r["right_hash"])

    defs = e23.definitions()
    log("definitions: %d" % len(defs))
    cls, expd = cfg["class_of"], cfg["expected_M1"]

    rows, texts, rt1 = [], [], []
    text_mismatch = 0
    for did, d in defs:
        key = did if did in cfg["apply_M"] else "synthetic"
        plan = [(v, "M") for v in cfg["apply_M"][key]] + [(v, "N") for v in cfg["apply_N"][key]]
        for vid, fam in plan:
            if fam == "M":
                left, right, _ref = e23.build(vid, did, d)
                if (left, right) != ref_texts.get((did, vid)):
                    text_mismatch += 1
                    log("TEXT MISMATCH vs P7-E023-r2 variant_texts: %s %s" % (did, vid))
            else:
                left, right = build_n(vid, did, d, cfg)
            texts.append(json.dumps({"definition": did, "variant": vid, "left": left, "right": right},
                                    ensure_ascii=False, sort_keys=True))
            c = cls[vid]
            for path in ("J", "S"):
                hl, hr = hashes(path, left, Tool), hashes(path, right, Tool)
                both = hl["ok"] and hr["ok"]
                mb = int(hl["base"] == hr["base"]) if both else ""
                mm = int(hl["m1"] == hr["m1"]) if both and hl["m1"] and hr["m1"] else ""
                exp = expd[c]
                if exp == "" or mm == "":
                    match = ""
                else:
                    match = int((mm == 1) == (exp == "merged"))
                rows.append([did, vid, c, path, hl["ok"], hr["ok"], hl["base"], hr["base"], mb,
                             hl["m1"], hr["m1"], mm, hl["m1_reject"], hr["m1_reject"], exp, match,
                             " | ".join(x for x in (hl["err"], hr["err"]) if x)])
                if fam == "M":
                    ref = ref_rows.get((did, vid, path))
                    eq = int(ref is not None and ref == (hl["base"], hr["base"]))
                    rt1.append([did, vid, path, hl["base"], hr["base"],
                                ref[0] if ref else "missing", ref[1] if ref else "missing", eq])
    header = ["definition", "variant", "class", "path", "left_ok", "right_ok", "left_hash_base",
              "right_hash_base", "merged_base", "left_hash_m1", "right_hash_m1", "merged_M1",
              "m1_reject_left", "m1_reject_right", "expected_M1", "matches_expected_M1", "error"]

    rt1_ok = (len(rt1) == len(ref_rows)) and all(r[7] == 1 for r in rt1) and text_mismatch == 0
    log("RT-1: rows %d (reference %d) | equal %d | M text mismatches %d | pass %s"
        % (len(rt1), len(ref_rows), sum(r[7] for r in rt1), text_mismatch, rt1_ok))

    # summary.csv
    def agg(key_fn):
        acc = {}
        for r in rows:
            k = key_fn(r)
            a = acc.setdefault(k, {"pairs": 0, "mb": 0, "mm": 0, "rej": 0, "pfail": 0, "mismatch": 0})
            a["pairs"] += 1
            a["mb"] += 1 if r[8] == 1 else 0
            a["mm"] += 1 if r[11] == 1 else 0
            a["rej"] += 1 if (r[12] or r[13]) else 0
            a["pfail"] += 1 if not (r[4] and r[5]) else 0
            a["mismatch"] += 1 if r[15] == 0 else 0
        return acc
    corder = ["equiv_in", "equiv_out", "C_watch", "N12_watch", "N13_known_side_effect",
              "A_same_now", "schema_out_of_scope", "record"]
    srows = []
    ca = agg(lambda r: (r[2], r[3]))
    for c in corder:
        for p in ("J", "S"):
            a = ca.get((c, p))
            if a:
                srows.append(["class", c, p, a["pairs"], a["mb"], a["mm"], a["rej"], a["pfail"], a["mismatch"]])
    for (v, p), a in sorted(agg(lambda r: (r[1], r[3])).items()):
        srows.append(["variant", v, p, a["pairs"], a["mb"], a["mm"], a["rej"], a["pfail"], a["mismatch"]])
    sheader = ["level", "key", "path", "pairs", "merged_base", "merged_M1", "nfc_key_collision_rejects",
               "parse_or_S_reject", "mismatch_vs_expected_M1"]

    # h10_text.json: B08 3-1 H10 rejection rule, text side only (E030); E029 part is not here
    verdict = {"run_id": cfg["run_id"], "rule": "H10 (text side, B08 3-1): reject if grade-C merged_M1 >= 1, "
               "or equiv_out (N08-N11) merged_M1 >= 1, or equiv_in (M12, M13, N01-N07) unmerged >= 1 "
               "(implementation error). E029 ND-c window part is judged in P7-E029.",
               "RT1_pass": rt1_ok, "per_path": {}}
    for p in ("J", "S"):
        g = lambda c: ca.get((c, p), {"pairs": 0, "mm": 0, "rej": 0, "pfail": 0})   # noqa: E731
        ei, eo, cw, n12, n13 = g("equiv_in"), g("equiv_out"), g("C_watch"), g("N12_watch"), g("N13_known_side_effect")
        ei_unmerged = ei["pairs"] - ei["mm"]
        rej_all = sum(a["rej"] for (c, pp), a in ca.items() if pp == p)
        pfail_all = sum(a["pfail"] for (c, pp), a in ca.items() if pp == p)
        h10 = "rejected" if (cw["mm"] >= 1 or eo["mm"] >= 1 or ei_unmerged >= 1) else "holds"
        verdict["per_path"][p] = {
            "equiv_in_merged_M1": ei["mm"], "equiv_in_pairs": ei["pairs"], "equiv_in_unmerged": ei_unmerged,
            "equiv_out_merged_M1": eo["mm"], "equiv_out_pairs": eo["pairs"],
            "C_merged_M1_misMerge": cw["mm"], "C_pairs": cw["pairs"],
            "N12_merged_M1_misMerge": n12["mm"], "N12_pairs": n12["pairs"],
            "N13_merged_M1_known_side_effect": n13["mm"], "N13_pairs": n13["pairs"],
            "nfc_key_collision_rejects": rej_all, "parse_or_S_reject_pairs": pfail_all,
            "H10_text_side": h10}
    if not rt1_ok:
        verdict["invalid"] = "RT-1 mismatch -> run invalid (B08 4-2, 6-1)"

    out = os.path.join(HERE, args.out) if not os.path.isabs(args.out) else args.out
    os.makedirs(out, exist_ok=True)
    write(os.path.join(out, "results.csv"), csv_text(header, rows))
    write(os.path.join(out, "summary.csv"), csv_text(sheader, srows))
    write(os.path.join(out, "h10_text.json"), json.dumps(verdict, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    write(os.path.join(out, "rt1.csv"), csv_text(["definition", "variant", "path", "left_hash_base", "right_hash_base",
                                                  "ref_left_hash", "ref_right_hash", "equal"], rt1))
    write(os.path.join(out, "variant_texts.jsonl"), "\n".join(texts) + "\n")
    log("pairs %d | result rows %d" % (len(texts), len(rows)))
    for p in ("J", "S"):
        log("path %s: %s" % (p, json.dumps(verdict["per_path"][p], sort_keys=True)))
    for f in OUT_FILES:
        log("output %s sha256 %s" % (f, sha_file(os.path.join(out, f))))
    if not rt1_ok:
        raise RuntimeError("RT-1 mismatch: run invalid (outputs kept)")


def main_compare(a, b, log):
    da = os.path.join(HERE, a) if not os.path.isabs(a) else a
    db = os.path.join(HERE, b) if not os.path.isabs(b) else b
    lines, allok = [], True
    for f in OUT_FILES:
        ha, hb = sha_file(os.path.join(da, f)), sha_file(os.path.join(db, f))
        ok = ha == hb
        allok &= ok
        lines.append("%s run1 %s run2 %s identical %s" % (f, ha, hb, ok))
    lines.append("ALL_IDENTICAL %s" % allok)
    for ln in lines:
        log(ln)
    write(os.path.join(HERE, "determinism.txt"), "\n".join(lines) + "\n")
    return 0 if allok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default=".")
    ap.add_argument("--compare", nargs=2)
    ap.add_argument("--log", default=None)
    args = ap.parse_args()
    logp = args.log or os.path.join(HERE, "log.txt")
    fh = open(logp, "a", encoding="utf-8")

    def log(msg):
        s = "[%s] %s" % (datetime.datetime.now().isoformat(timespec="seconds"), msg)
        print(s, flush=True)
        fh.write(s + "\n")
        fh.flush()
    log("START argv %s" % " ".join(sys.argv[1:]))
    rc = 0
    try:
        if args.compare:
            rc = main_compare(args.compare[0], args.compare[1], log)
        else:
            if not os.path.isabs(args.config):
                args.config = os.path.join(HERE, args.config)
            main_run(args, log)
    except Exception:
        log("FAILED\n" + traceback.format_exc())
        rc = 2
    log("END rc %d" % rc)
    fh.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
