# -*- coding: utf-8 -*-
"""P7-E011 verdict.md writer (called by run.py stage analyse). Every number comes from files written by code:
regression.csv, agreement.csv, summary.csv and reanalysis/<src>/{spec,rtuf}/ (source analyse() outputs).
Re-judgement rule: the H2/H3/H4 rules of 02_설계.md 2절 as coded in the source analyse() functions (README E11-08);
"changed" = at least one judgement field of the (b+) comparison differs between spec and rtuf (README E11-11)."""
import csv
import hashlib
import json
import os


def _csv(p):
    with open(p, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _json(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def _sha(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def f4(x):
    try:
        return "%.4f" % float(x)
    except (TypeError, ValueError):
        return str(x)


def pair(a, b, num=False):
    if num:
        return "%s → %s" % (f4(a), f4(b))
    return "%s → %s" % (a, b)


def table(lines, head, rows):
    lines.append("| " + " | ".join(head) + " |")
    lines.append("|" + "---|" * len(head))
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    lines.append("")


def split_tables(lines, title, head, keyed, judge_fields):
    """keyed: list of (row_cells, spec_judgement_tuple, rtuf_judgement_tuple)."""
    ch = [r for r, a, b in keyed if a != b]
    un = [r for r, a, b in keyed if a == b]
    lines.append("#### %s — 판정이 바뀐 칸 (%d)" % (title, len(ch)))
    lines.append("")
    lines.append("판정 필드: %s. 칸 값은 `명세 문장대로(spec) → R-TUF(rtuf)`." % ", ".join(judge_fields))
    lines.append("")
    if ch:
        table(lines, head, ch)
    else:
        lines.append("(없음)")
        lines.append("")
    lines.append("#### %s — 판정이 안 바뀐 칸 (%d)" % (title, len(un)))
    lines.append("")
    if un:
        table(lines, head, un)
    else:
        lines.append("(없음)")
        lines.append("")
    return len(ch), len(un)


def bplus_json_keys(js_a, js_b):
    out = []
    for k in js_a:
        va, vb = js_a.get(k), js_b.get(k)
        if isinstance(va, dict) and "b_plus" in va:
            out.append((k, json.dumps(va["b_plus"], ensure_ascii=False), json.dumps(vb.get("b_plus"), ensure_ascii=False)))
    return out


def write(cfg, OUT, log):
    R = os.path.join(OUT, "reanalysis")
    L = ["# P7-E011 판정 보고 (report.py가 생성 — 손으로 적은 수치 없음)", ""]
    L.append("설계서 `02_설계.md` v1.1 + 변경로그 2026-11-16(P7-20 = A) · 8절 P7-E011 행 · 2절 H2·H3·H4 · 7절(허용 오차 0). "
             "출처: `regression.csv` · `agreement.csv` · `summary.csv` · `reanalysis/<원 실험>/{spec,rtuf}/`(원 실험 analyse() 코드 출력). "
             "spec = R-TUF 끔(명세 문장대로, 원 결과와 같아야 함), rtuf = (b⁺)에 R-TUF 켬(본 규칙).")
    L.append("")
    # ---------------------------------------------------------------- regression
    reg = _csv(os.path.join(OUT, "regression.csv"))
    L.append("## ① 회귀 점검 (허용 오차 0)")
    L.append("")
    fails = [r for r in reg if r["pass"] == "False"]
    rows = []
    for r in reg:
        if r["method"] == "(file)":
            continue
        rows.append([r["source"], r["file"], r["variant"], r["method"], r["rows_source"], r["rows_new"],
                     r["byte_identical"], r["expect"], r["pass"]])
    table(L, ["원 실험", "파일", "변형", "방식", "원 행", "새 행", "바이트 동일", "기대", "통과"], rows)
    frows = [[r["source"], r["variant"], r["file"], r["byte_identical"], r["expect"], r["pass"]]
             for r in reg if r["method"] == "(file)"]
    L.append("파일 단위(원 실험 analyse() 출력 = 원 폴더 파일, sha256 비교):")
    L.append("")
    table(L, ["원 실험", "변형", "파일", "바이트 동일", "기대", "통과"], frows)
    L.append("- 실패 행: %d" % len(fails))
    L.append("")
    # ---------------------------------------------------------------- E008 agreement
    agr = _csv(os.path.join(OUT, "agreement.csv"))
    L.append("## ② E008 구현 대조 (direct, (b⁺), 4칸 × 시드 1–30)")
    L.append("")
    L.append("성공 기준(8절 P7-E011 행): 변형 `rtuf`에서 판정 일치 100% · 카운트 차 0.")
    L.append("")
    arows = []
    succ = {}
    for v in cfg["e008"]["variants"]:
        for cell in cfg["e008"]["cells"] + ["합계"]:
            sub = [a for a in agr if a["variant"] == v and (cell == "합계" or a["cell"] == cell) and a["status"] == "ok"]
            n = sum(int(a["n_calls"]) for a in sub); m = sum(int(a["match_calls"]) for a in sub)
            cd = sum(int(a["count_diff_abs"]) for a in sub)
            se = sum(1 for a in sub if a["script_equal"] == "True")
            dts = sum(abs(int(a["d_reuse_ts"])) for a in sub); dsn = sum(abs(int(a["d_reuse_snap"])) for a in sub)
            rts = sum(int(a["sim_reuse_ts"]) for a in sub); rsn = sum(int(a["sim_reuse_snap"]) for a in sub)
            arows.append([v, cell, len(sub), se, n, m, n - m, ("%.6f" % (m / n)) if n else "", cd, rts, rsn, dts, dsn])
            if cell == "합계":
                succ[v] = (n > 0 and m == n and cd == 0 and len(sub) == len(cfg["e008"]["cells"]) * len(cfg["e008"]["seeds"]))
    table(L, ["변형", "칸", "실행", "대본 일치", "호출", "일치", "불일치", "일치율", "|카운트 차| 합",
              "재사용(ts, sim)", "재사용(snap, sim)", "|재사용 차| ts", "|재사용 차| snap"], arows)
    for v in succ:
        L.append("- 변형 `%s`: 성공 기준 충족 = **%s**" % (v, succ[v]))
    L.append("")
    # ---------------------------------------------------------------- H3 / H2 on E003 grid
    L.append("## ③ 재판정 — E003 판정 격자 16칸, (b⁺) 대 P (H2·H3, 원 analyse() 규칙)")
    L.append("")
    e3 = {}
    for v in ("spec", "rtuf"):
        vc = {(r["cell"], r["accounting"]): r for r in _csv(os.path.join(R, "E003", v, "verdict.csv")) if r["baseline"] == "b_plus"}
        cc = {r["cell"]: r for r in _csv(os.path.join(R, "E003", v, "compare.csv")) if r["baseline"] == "b_plus"}
        e3[v] = (vc, cc, _json(os.path.join(R, "E003", v, "verdict.json")))
    sm = {(r["set"], r["cell"]): r for r in _csv(os.path.join(OUT, "summary.csv")) if r["source"] == "E003"}
    keyed = []
    jf = ["S_B(full)", "S_B(core)", "worse_N1", "worse_N2", "worse_N3(full)", "worse_N3(core)",
          "claim_N2_better", "claim_N3full_better", "claim_N3core_better"]
    for cell in sorted({k[0] for k in e3["spec"][0]}):
        def jt(v):
            vc, cc, _ = e3[v]
            f, c = vc[(cell, "full")], vc[(cell, "core")]
            return (f["S_B"], c["S_B"], f["worse_N1"], f["worse_N2"], f["worse_N3"], c["worse_N3"],
                    cc[cell]["claim_N2_better"], cc[cell]["claim_N3full_better"], cc[cell]["claim_N3core_better"])
        a, b = jt("spec"), jt("rtuf")
        fs, fr = e3["spec"][0][(cell, "full")], e3["rtuf"][0][(cell, "full")]
        cs, cr = e3["spec"][0][(cell, "core")], e3["rtuf"][0][(cell, "core")]
        s = sm[("grid", cell)]
        row = ["%s (d %s, g %s, r %s, p %s)" % (cell, s["d"], s["g"], s["r"], s["p_late"]),
               pair(fs["N3_B"], fr["N3_B"], True), pair(cs["N3_B"], cr["N3_B"], True), f4(fs["N3_P"]),
               pair(s["N1_spec"], s["N1_rtuf"]), pair(s["N2_spec"], s["N2_rtuf"], True),
               pair(e3["spec"][1][cell]["N3full_rel_lo"], e3["rtuf"][1][cell]["N3full_rel_lo"], True),
               pair(e3["spec"][1][cell]["N3core_rel_lo"], e3["rtuf"][1][cell]["N3core_rel_lo"], True)] + \
              ["%s→%s" % (x, y) for x, y in zip(a, b)]
        keyed.append((row, a, b))
    head = ["칸", "N3-full (b⁺)", "N3-core (b⁺)", "N3 P", "N1 (b⁺)", "N2 (b⁺)", "N3full 상대차 CI 하한",
            "N3core 상대차 CI 하한"] + jf
    e3c = split_tables(L, "E003", head, keyed, jf)
    L.append("verdict.json의 (b⁺) 항목 (spec → rtuf):")
    L.append("")
    table(L, ["키", "spec", "rtuf"], bplus_json_keys(e3["spec"][2], e3["rtuf"][2]))
    for k in ("plan_row_verdict", "success_N3core_a_acache_b_bplus_all_cells_notS"):
        L.append("- `%s`: %s → %s" % (k, json.dumps(e3["spec"][2].get(k), ensure_ascii=False),
                                      json.dumps(e3["rtuf"][2].get(k), ensure_ascii=False)))
    L.append("")
    # ---------------------------------------------------------------- H3 / H4 on E004b sweep
    L.append("## ④ 재판정 — E004b g 스윕, (b⁺) 대 P (H3 영역 g ≤ L · H2 N2 주장 · H4)")
    L.append("")
    e4 = {}
    for v in ("spec", "rtuf"):
        h3 = {r["cell"]: r for r in _csv(os.path.join(R, "E004b", v, "h3.csv")) if r["baseline"] == "b_plus"}
        cc = {r["cell"]: r for r in _csv(os.path.join(R, "E004b", v, "compare.csv")) if r["baseline"] == "b_plus"}
        e4[v] = (h3, cc, _json(os.path.join(R, "E004b", v, "verdict.json")))
    sm4 = {r["cell"]: r for r in _csv(os.path.join(OUT, "summary.csv")) if r["source"] == "E004b"}
    keyed = []
    jf4 = ["pass_full", "pass_core", "pass_H3", "ci_claim_full", "ci_claim_core", "claim_N2_better"]
    for cell in sorted(sm4):
        s = sm4[cell]
        if cell in e4["spec"][0]:
            def jt(v):
                h, cc, _ = e4[v]
                return (h[cell]["pass_full"], h[cell]["pass_core"], h[cell]["pass_H3"], h[cell]["ci_claim_full"],
                        h[cell]["ci_claim_core"], cc[cell]["claim_N2_better"])
            a, b = jt("spec"), jt("rtuf")
            hs, hr = e4["spec"][0][cell], e4["rtuf"][0][cell]
            row = ["%s (g %s, r %s)" % (cell, s["g"], s["r"]), pair(hs["N3full_B"], hr["N3full_B"], True),
                   pair(hs["N3core_B"], hr["N3core_B"], True), f4(hs["N3full_P"]), pair(s["N1_spec"], s["N1_rtuf"]),
                   pair(s["N2_spec"], s["N2_rtuf"], True)] + ["%s→%s" % (x, y) for x, y in zip(a, b)]
        else:
            def jt(v):
                cc = e4[v][1]
                return ("-", "-", "-", "-", "-", cc[cell]["claim_N2_better"])
            a, b = jt("spec"), jt("rtuf")
            row = ["%s (g %s, r %s) — H3 영역 밖 (g > L)" % (cell, s["g"], s["r"]),
                   pair(s["N3_full_spec"], s["N3_full_rtuf"], True), pair(s["N3_core_spec"], s["N3_core_rtuf"], True),
                   "-", pair(s["N1_spec"], s["N1_rtuf"]), pair(s["N2_spec"], s["N2_rtuf"], True)] + \
                ["%s→%s" % (x, y) for x, y in zip(a, b)]
        keyed.append((row, a, b))
    head4 = ["칸", "N3-full (b⁺)", "N3-core (b⁺)", "N3 P", "N1 (b⁺)", "N2 (b⁺)"] + jf4
    e4c = split_tables(L, "E004b", head4, keyed, jf4)
    L.append("verdict.json의 (b⁺) 항목 (spec → rtuf):")
    L.append("")
    table(L, ["키", "spec", "rtuf"], bplus_json_keys(e4["spec"][2], e4["rtuf"][2]))
    cs = [r for r in _csv(os.path.join(R, "E004b", "spec", "crossover.csv")) if "b_plus" in (r["X"], r["Y"])]
    cr = [r for r in _csv(os.path.join(R, "E004b", "rtuf", "crossover.csv")) if "b_plus" in (r["X"], r["Y"])]
    L.append("- crossover.csv에서 (b⁺)가 낀 행: spec %d · rtuf %d · 같은 행 집합 = %s" % (
        len(cs), len(cr), sorted(json.dumps(r, sort_keys=True) for r in cs) == sorted(json.dumps(r, sort_keys=True) for r in cr)))
    for r in cs:
        L.append("  - spec: %s" % json.dumps(r, ensure_ascii=False, sort_keys=True))
    for r in cr:
        L.append("  - rtuf: %s" % json.dumps(r, ensure_ascii=False, sort_keys=True))
    h4same = _sha(os.path.join(R, "E004b", "spec", "h4.csv")) == _sha(os.path.join(R, "E004b", "rtuf", "h4.csv"))
    L.append("- H4: (b⁺)는 H4 규칙(N3_P_od ≤ 1.1 · min(N3_P, N3_a), N1)에 들어가지 않는다. h4.csv spec = rtuf 바이트 동일: %s · "
             "`H4_verdict` %s → %s" % (h4same, json.dumps(e4["spec"][2].get("H4_verdict"), ensure_ascii=False),
                                      json.dumps(e4["rtuf"][2].get("H4_verdict"), ensure_ascii=False)))
    L.append("")
    # ---------------------------------------------------------------- E006
    L.append("## ⑤ E006 회피 칸 — (b⁺) 값 (보고용, H5 규칙에 (b⁺) 없음)")
    L.append("")
    j6 = {v: _json(os.path.join(R, "E006", v, "verdict.json")) for v in ("spec", "rtuf")}
    rows = []
    for r in [r for r in _csv(os.path.join(OUT, "summary.csv")) if r["source"] == "E006"]:
        rows.append([r["cell"], pair(r["N1_spec"], r["N1_rtuf"]), pair(r["N2_spec"], r["N2_rtuf"], True),
                     pair(r["N3_full_spec"], r["N3_full_rtuf"], True), pair(r["N3_core_spec"], r["N3_core_rtuf"], True),
                     pair(r["ev_window_max_spec"], r["ev_window_max_rtuf"]), pair(r["ev_allowed_spec"], r["ev_allowed_rtuf"])])
    table(L, ["칸", "N1", "N2", "N3-full", "N3-core", "h″ 구간 최댓값", "h″ 허용 수"], rows)
    L.append("- `H5_verdict`: %s → %s" % (json.dumps(j6["spec"].get("H5_verdict"), ensure_ascii=False),
                                         json.dumps(j6["rtuf"].get("H5_verdict"), ensure_ascii=False)))
    L.append("")
    # ---------------------------------------------------------------- N3 change summary
    L.append("## ⑥ (b⁺) N3 변화 요약 (summary.csv `N3_full_rtuf_over_spec`)")
    L.append("")
    rows = []
    for src in cfg["source_order"]:
        sub = [r for r in _csv(os.path.join(OUT, "summary.csv")) if r["source"] == src]
        rat = [float(r["N3_full_rtuf_over_spec"]) for r in sub if r.get("N3_full_rtuf_over_spec")]
        n1c = sum(1 for r in sub if r["N1_spec"] != r["N1_rtuf"])
        n2c = sum(1 for r in sub if r["N2_spec"] != r["N2_rtuf"])
        rows.append([src, len(sub), f4(min(rat)) if rat else "", f4(max(rat)) if rat else "", n1c, n2c])
    table(L, ["원 실험", "칸", "N3-full 비 최소", "N3-full 비 최대", "N1이 바뀐 칸", "N2가 바뀐 칸"], rows)
    L.append("## 종합")
    L.append("")
    L.append("- 회귀 실패 행: %d" % len(fails))
    L.append("- E008 대조 성공(변형 rtuf): %s" % succ.get("rtuf"))
    L.append("- 판정이 바뀐 칸: E003 %d/%d · E004b %d/%d" % (e3c[0], e3c[0] + e3c[1], e4c[0], e4c[0] + e4c[1]))
    with open(os.path.join(OUT, "verdict.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    log("verdict.md written: regression failures %d, E008 rtuf success %s, changed cells E003 %d E004b %d"
        % (len(fails), succ.get("rtuf"), e3c[0], e4c[0]))
