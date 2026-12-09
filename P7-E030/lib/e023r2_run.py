"""P7-E023 - definition-variation table (registration 01_B06 v1.2 section 7, appendix A, section 0).

Two hash paths per (definition, variant):
  J: JSON text -> json.loads -> canon.def_hash
  S: JSON text -> json.loads -> mcp.types.Tool.model_validate
                -> model_dump(mode="json", by_alias=True, exclude_none=True) -> canon.def_hash
     (proxy.py 167-169, session.py 39-41, servers.py 101). A validation error = "S reject".
Every variant is a pair (left text, right text); 'changed' = hash(left) != hash(right) on that path.
No randomness, no seeds. Logical outputs only. Run with the E008 venv python (mcp 2.3.0).

Usage:
  python -B run.py --config config.yaml --out .          (run 1)
  python -B run.py --config config.yaml --out rerun      (run 2)
  python -B run.py --compare . rerun                     (byte-identity check of the two runs)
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
import unicodedata              # P7-E023-r2 D-P7M-8

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))

from fg import canon            # noqa: E402  byte copy of E015 freshgate/canon.py
from fg import catalog          # noqa: E402  byte copy of E015 freshgate/catalog.py

OUT_FILES = ["results.csv", "summary.csv", "mismatch_J.csv", "definitions.csv", "variant_texts.jsonl"]

# ---- appendix A, fixed definitions F1-F3 (copied as registered; F2 "cafe" stored as NFC U+00E9) ----
F1 = {"name": "f1_search", "title": "Search",
      "description": "Search the index and return matches.",
      "inputSchema": {"type": "object",
                      "properties": {"q": {"type": "string"}, "limit": {"type": "integer", "default": 10},
                                     "mode": {"type": "string", "enum": ["fast", "full"]},
                                     "filter": {"$ref": "#/$defs/Filter"}},
                      "required": ["q", "limit"],
                      "$defs": {"Filter": {"type": "object", "properties": {"tag": {"type": "string"},
                                                                             "since": {"type": ["string", "null"]}}}}},
      "annotations": {"readOnlyHint": True},
      "_meta": {"io.example/rev": 1}}
F2 = {"name": "f2_note", "description": "Write a café note for 표 entries.",
      "inputSchema": {"type": "object", "properties": {"text": {"type": "string"},
                                                       "weight": {"type": "number", "default": 1.0}},
                      "required": ["text"]},
      "title": None}
F3 = {"name": "f3_export", "title": "Export",
      "description": "Export records.",
      "inputSchema": {"type": "object", "properties": {"fmt": {"type": "string", "enum": ["csv", "json"]},
                                                       "count": {"type": "integer", "default": 100}},
                      "required": ["fmt"]},
      "outputSchema": {"type": "object", "properties": {"rows": {"type": "integer"}}},
      "annotations": {"readOnlyHint": False, "destructiveHint": False},
      "icons": [{"src": "https://example.invalid/i.png"}],
      "execution": {"taskSupport": "optional"},
      "_meta": {"io.example/rev": 3}}


def dump(d):
    """Base serialisation of a definition dict (one line, raw UTF-8, insertion order)."""
    return json.dumps(d, ensure_ascii=False)


def sha_file(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def replace_once(text, old, new):
    n = text.count(old)
    if n != 1:
        raise RuntimeError("variant construction: %r occurs %d times (need 1)" % (old, n))
    return text.replace(old, new)


def reversed_keys(d):
    return {k: d[k] for k in reversed(list(d.keys()))}


# ---- variant builders: (definition id, dict) -> (left_text, right_text, extra) ----
def build(vid, did, d):
    base = dump(d)
    e = copy.deepcopy(d)
    extra = None
    if vid == "M01":
        return base, json.dumps(d, ensure_ascii=False, indent=2), extra
    if vid == "M02":
        e["inputSchema"] = reversed_keys(e["inputSchema"])
        e = reversed_keys(e)
        return base, dump(e), extra
    if vid == "M03":            # F2 weight.default 1.0 <-> 1
        return base, replace_once(base, '"default": 1.0', '"default": 1'), extra
    if vid == "M04":            # F3 count.default 100 <-> 1e2
        return base, replace_once(base, '"default": 100', '"default": 1e2'), extra
    if vid == "M05":            # F2 weight.default: pair 0 <-> -0.0
        return (replace_once(base, '"default": 1.0', '"default": 0'),
                replace_once(base, '"default": 1.0', '"default": -0.0'), extra)
    if vid == "M06":            # F2 description e-acute written as é escape
        return base, replace_once(base, "é", "\\u00e9"), extra
    if vid == "M07":            # F2 top-level title null <-> key absent
        del e["title"]
        return base, dump(e), extra
    if vid == "M08":            # _meta value +1
        e["_meta"]["io.example/rev"] += 1
        return base, dump(e), extra
    if vid == "M09":            # F3 icons src change
        e["icons"][0]["src"] = "https://example.invalid/j.png"
        return base, dump(e), extra
    if vid == "M10":            # F3 execution.taskSupport optional <-> required
        e["execution"]["taskSupport"] = "required"
        return base, dump(e), extra
    if vid == "M11":            # F1 $defs.Filter.properties.since: add "default": null
        e["inputSchema"]["$defs"]["Filter"]["properties"]["since"]["default"] = None
        return base, dump(e), extra
    if vid == "M12":            # description + one trailing space
        e["description"] = e["description"] + " "
        return base, dump(e), extra
    if vid == "M13":            # F2 description NFC <-> NFD (P7-E023-r2, D-P7M-8: whole description NFD)
        e["description"] = unicodedata.normalize("NFD", e["description"])            # P7-E023-r2 D-P7M-8
        if not unicodedata.is_normalized("NFD", e["description"]):                   # P7-E023-r2 D-P7M-8
            raise RuntimeError("M13: right description is not NFD")                  # P7-E023-r2 D-P7M-8
        return base, dump(e), extra
    if vid == "M14":            # F1 required order
        e["inputSchema"]["required"] = list(reversed(e["inputSchema"]["required"]))
        return base, dump(e), extra
    if vid == "M15":            # enum order (F1 mode.enum, F3 fmt.enum)
        key = {"F1": "mode", "F3": "fmt"}[did]
        e["inputSchema"]["properties"][key]["enum"] = list(reversed(e["inputSchema"]["properties"][key]["enum"]))
        return base, dump(e), extra
    if vid == "M16":            # F1 inline $defs.Filter into filter, delete $defs
        e["inputSchema"]["properties"]["filter"] = copy.deepcopy(e["inputSchema"]["$defs"]["Filter"])
        del e["inputSchema"]["$defs"]
        return base, dump(e), extra
    if vid == "M17":            # title delete (F1, F3, synthetic) / add "Note" (F2)
        if did == "F2":
            e["title"] = "Note"
        else:
            del e["title"]
        return base, dump(e), extra
    if vid == "M18":            # annotations readOnlyHint flip
        e["annotations"]["readOnlyHint"] = not e["annotations"]["readOnlyHint"]
        return base, dump(e), extra
    if vid == "M19":            # description + one sentence
        e["description"] = e["description"] + " Results are cached."
        return base, dump(e), extra
    if vid == "M20":            # inputSchema.properties + extra
        e["inputSchema"]["properties"]["extra"] = {"type": "string"}
        return base, dump(e), extra
    if vid == "M21":            # F1 text with "description" twice, later value = original + "!"
        if not base.endswith("}"):
            raise RuntimeError("M21: base text does not end with }")
        later = d["description"] + "!"
        right = base[:-1] + ", " + json.dumps("description") + ": " + json.dumps(later, ensure_ascii=False) + "}"
        e["description"] = later            # reference: single-key object holding the later value
        return base, right, dump(e)
    raise KeyError(vid)


def path_hash(path, text, Tool):
    """Return (ok, hash or None, error message or '')."""
    try:
        obj = json.loads(text)
        if path == "J":
            return True, canon.def_hash(obj), ""
        t = Tool.model_validate(obj)
        dd = t.model_dump(mode="json", by_alias=True, exclude_none=True)
        return True, canon.def_hash(dd), ""
    except Exception as exc:     # recorded, never hidden
        if path == "S":
            return False, None, "S reject: %s: %s" % (type(exc).__name__, " ".join(str(exc).split())[:300])
        return False, None, "J error: %s: %s" % (type(exc).__name__, " ".join(str(exc).split())[:300])


def definitions():
    out = [("F1", F1), ("F2", F2), ("F3", F3)]
    for j in range(5):
        prof = catalog.synthetic_profile(j)
        for i, slot in enumerate(prof["slots"]):
            out.append(("S%02d" % (j * 4 + i), slot["tool"]))
    return out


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


def main_run(args, log):
    with open(args.config, encoding="utf-8") as fh:
        cfg = json.load(fh)
    log("run_id %s | registration %s" % (cfg["run_id"], cfg["registration"]))
    log("python %s (%s)" % (sys.version.replace("\n", " "), sys.executable))

    # harness check 1: canon.py / catalog.py byte copies
    for key in ("canon_py", "catalog_py"):
        inp = cfg["inputs"][key]
        got = sha_file(os.path.join(HERE, inp["copy"]))
        src = os.path.normpath(os.path.join(HERE, inp["source"]))
        src_sha = sha_file(src) if os.path.exists(src) else "missing"
        ok = got == inp["sha256"] == src_sha
        log("input %s copy sha256 %s | source sha256 %s | registered %s | equal %s"
            % (key, got, src_sha, inp["sha256"], ok))
        if not ok:
            raise RuntimeError("harness invalid: %s sha256 mismatch" % key)

    # harness check 2: string self-check with the E015 run.py line-799 probe list
    pinp = cfg["inputs"]["probe_source"]
    ppath = os.path.normpath(os.path.join(HERE, pinp["path"]))
    psha = sha_file(ppath)
    if psha != pinp["sha256"]:
        raise RuntimeError("harness invalid: E015 run.py sha256 %s != registered %s" % (psha, pinp["sha256"]))
    with open(ppath, encoding="utf-8") as fh:
        line = fh.read().split("\n")[pinp["line"] - 1]
    lhs, rhs = line.split("=", 1)
    if lhs.strip() != "probe":
        raise RuntimeError("harness invalid: probe line not found")
    probe = eval(rhs.strip(), {"__builtins__": {"chr": chr, "range": range}}, {})   # E015 run.py 799
    bad = [x for x in probe if canon._str(x) != canon._str_ref(x)]
    log("canon self-check (E015 run.py 799 probe list): %d probes, differing %d" % (len(probe), len(bad)))
    if bad:
        raise RuntimeError("harness invalid: canon._str differs from canon._str_ref")

    import importlib.metadata as md
    import mcp.types as mtypes
    sdk_v = md.version("mcp")
    log("mcp %s (mcp.types from %s)" % (sdk_v, mtypes.__file__))
    if sdk_v != cfg["sdk"]["version"]:
        raise RuntimeError("harness invalid: mcp %s != registered %s" % (sdk_v, cfg["sdk"]["version"]))
    Tool = mtypes.Tool

    defs = definitions()
    grades = cfg["grades"]
    pred = cfg["predicted_J"]

    # definitions.csv: base texts and hashes
    drows = []
    for did, d in defs:
        bt = dump(d)
        okj, hj, ej = path_hash("J", bt, Tool)
        oks, hs, es = path_hash("S", bt, Tool)
        drows.append([did, hashlib.sha256(bt.encode("utf-8")).hexdigest(), hj if okj else "", hs if oks else "",
                      int(okj and oks and hj == hs), ej or es])
    log("definitions: %d (F1-F3 + synthetic S00-S19)" % len(defs))

    rows, texts = [], []
    for did, d in defs:
        vids = cfg["apply"][did] if did in cfg["apply"] else cfg["apply"]["synthetic"]
        for vid in vids:
            left, right, ref = build(vid, did, d)
            texts.append(json.dumps({"definition": did, "variant": vid, "left": left, "right": right,
                                     "m21_reference": ref}, ensure_ascii=False, sort_keys=True))
            for path in ("J", "S"):
                okl, hl, el = path_hash(path, left, Tool)
                okr, hr, er = path_hash(path, right, Tool)
                if okl and okr:
                    changed = int(hl != hr)
                    outcome = "diff" if changed else "same"
                else:
                    changed = ""
                    outcome = "S_reject" if path == "S" else "J_error"
                m21 = ""
                if vid == "M21" and okr:
                    okf, hf, ef = path_hash(path, ref, Tool)
                    m21 = int(okf and hf == hr)
                p = pred[vid] if path == "J" else ""
                if path == "J":
                    if vid == "M21":
                        match = int(m21 == 1)
                    else:
                        match = int(outcome == p)
                else:
                    match = ""
                rows.append([did, vid, grades[vid], path, int(okl), int(okr), hl or "", hr or "", changed,
                             outcome, m21, p, match, " | ".join(x for x in (el, er) if x)])
    header = ["definition", "variant", "grade", "path", "left_ok", "right_ok", "left_hash", "right_hash",
              "changed", "outcome", "m21_equals_last_value_hash", "predicted_J", "matches_prediction_J", "error"]

    # summary.csv: grade x path, and variant x path
    def agg(key_fn):
        acc = {}
        for r in rows:
            k = key_fn(r)
            a = acc.setdefault(k, {"pairs": 0, "diff": 0, "same": 0, "S_reject": 0, "J_error": 0})
            a["pairs"] += 1
            a[r[9]] += 1
        return acc
    srows = []
    order_g = {"A": 0, "B": 1, "C": 2, "record": 3}
    for (g, p), a in sorted(agg(lambda r: (r[2], r[3])).items(), key=lambda kv: (order_g[kv[0][0]], kv[0][1])):
        srows.append(["grade", g, p, a["pairs"], a["diff"], a["same"], a["S_reject"], a["J_error"]])
    for (v, p), a in sorted(agg(lambda r: (r[1], r[3])).items()):
        srows.append(["variant", v, p, a["pairs"], a["diff"], a["same"], a["S_reject"], a["J_error"]])
    for (g, ds, p), a in sorted(agg(lambda r: (r[2], "fixed" if r[0].startswith("F") else "synthetic", r[3])).items(),
                                key=lambda kv: (order_g[kv[0][0]], kv[0][1], kv[0][2])):
        srows.append(["grade_defset", "%s/%s" % (g, ds), p, a["pairs"], a["diff"], a["same"], a["S_reject"],
                      a["J_error"]])
    sheader = ["level", "key", "path", "pairs", "n_diff", "n_same", "n_S_reject", "n_J_error"]

    # mismatch_J.csv: path-J rows whose outcome differs from the registered prediction;
    # plus J-vs-S disagreements (no S prediction was registered; listed as observation)
    mrows = [["J_vs_prediction", r[0], r[1], r[2], r[9], r[11], r[13]] for r in rows if r[3] == "J" and r[12] == 0]
    js = {}
    for r in rows:
        js.setdefault((r[0], r[1]), {})[r[3]] = r
    for (did, vid), pr in js.items():
        if pr["J"][9] != pr["S"][9]:
            mrows.append(["J_vs_S", did, vid, pr["J"][2], "J=%s" % pr["J"][9], "S=%s" % pr["S"][9], pr["S"][13]])
    mheader = ["kind", "definition", "variant", "grade", "observed", "expected_or_other", "error"]

    out = os.path.join(HERE, args.out) if not os.path.isabs(args.out) else args.out
    os.makedirs(out, exist_ok=True)
    write(os.path.join(out, "results.csv"), csv_text(header, rows))
    write(os.path.join(out, "summary.csv"), csv_text(sheader, srows))
    write(os.path.join(out, "mismatch_J.csv"), csv_text(mheader, mrows))
    write(os.path.join(out, "definitions.csv"),
          csv_text(["definition", "base_text_sha256", "def_hash_J", "def_hash_S", "J_equals_S", "error"], drows))
    write(os.path.join(out, "variant_texts.jsonl"), "\n".join(texts) + "\n")
    log("pairs %d | result rows %d | J prediction mismatches %d | J-vs-S disagreements %d"
        % (len(texts), len(rows), sum(1 for m in mrows if m[0] == "J_vs_prediction"),
           sum(1 for m in mrows if m[0] == "J_vs_S")))
    for f in OUT_FILES:
        log("output %s sha256 %s" % (f, sha_file(os.path.join(out, f))))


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
