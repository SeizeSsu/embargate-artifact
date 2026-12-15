# Independent recomputation for E44 (does not import run.py / analyze.py / bench).
import csv, gzip, json, math, os, random, sys
from collections import Counter, defaultdict

ROOT, OUTCSV = sys.argv[1], sys.argv[2]
cfg = json.load(open(os.path.join(ROOT, "config.yaml"), encoding="utf-8"))


def nr(xs, num, den):                     # nearest rank, integer arithmetic
    s = sorted(xs)
    return s[max(1, (num * len(s) + den - 1) // den) - 1]


def rows(p):
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load(d):
    d = os.path.join(ROOT, d)
    raw = json.load(open(os.path.join(d, "raw.json"), encoding="utf-8"))
    st, pos, kmed, k3 = {}, {}, [], {}
    for it in raw["items"]:
        n_per = it["n_per_batch"]
        op, empty = [], []
        with gzip.open(os.path.join(d, "samples", it["item"].replace("|", "_") + ".csv.gz"), "rt") as f:
            next(f)
            for i, ln in enumerate(f):
                k, j, ns = ln.strip().split(",")
                (op if k == "op" else empty).append(int(ns))
        p50, p99 = nr(op, 50, 100) / n_per, nr(op, 99, 100) / n_per
        s = dict(min_ns=min(op) / n_per, p50_ns=p50, mean_ns=sum(op) / len(op) / n_per, p99_ns=p99, max_ns=max(op) / n_per,
                 n=len(op), mode=it["mode"], n_per=n_per, reduced=it["reduced"])
        ok3 = min(op) >= 1000 * raw["r_ns"] if it["mode"] == "batch" else \
            nr(op, 50, 100) >= max(100 * raw["r_ns"], 20 * raw["read_p50_ns"])
        if it["item"].startswith("K|"):
            kmed.append(p50)
            continue
        st[it["item"]] = s
        k3[it["item"]] = ok3
        pos[it["item"]] = it["pos"]
        assert it["kc1_pre"] and it["kc1_post"] and it["gc_ok"], it
    return raw, st, pos, kmed, k3


def slope(pts):
    pts = [(math.log(x, 10), math.log(y, 10)) for x, y in pts if x > 0]
    n = len(pts)
    sx, sy = math.fsum(p[0] for p in pts), math.fsum(p[1] for p in pts)
    sxx, sxy = math.fsum(p[0] ** 2 for p in pts), math.fsum(p[0] * p[1] for p in pts)
    return (n * sxy - sx * sy) / (n * sxx - sx * sx)


def grow(st):
    g = defaultdict(list)
    for k, s in st.items():
        p = k.split("|")
        if p[0] == "Z":
            g[("Z", p[1], "", "")].append((int(p[2]), s["p50_ns"]))
        else:
            g[("O", p[1], p[2], p[4])].append((int(p[3]), s["p50_ns"]))
    return {k: (slope(v), max(v)[1] / min(v)[1]) for k, v in g.items()}


def cls(s):
    return "flat" if abs(s) < .1 else "grows" if s > 0 else "falls"


F = dict(T_M1=(1, 1), T_M4=(4, 1), T_M16=(16, 1), T_M64=(64, 1), T_M256=(256, 1), T_M1024=(1024, 1), T_Minf=(None, 1),
         S_w4=(1, 4), S_w16=(1, 16), S_w64=(1, 64), S_w256=(1, 256), S_w1024=(1, 1024))


def epoch(st, lam, r0, K=1000, stat="p50_ns"):
    t = lambda o: st["O|sign_obj|%s|%d|%s" % (lam, r0, o)][stat] / 1000
    ek = {"chain": t("EC"), "e": t("B1000"), "g": t("TS_g") + t("SNAP_g") + t("LIST_g")}
    em = dict(ek)
    for n, (M, w) in F.items():
        x = max(0, K - w)
        b = 0 if M is None else x - x % M
        last = 0 if M is None else K - K % M
        dl = t("D%d" % b)
        ek["f_" + n] = dl + (t("B%d" % last) if M and K % M == 0 else 0)
        em["f_" + n] = dl + (t("B%d" % last) / M if M else 0)
    return ek, em


def rel(a, b):
    return abs(a - b) / abs(b) if b else abs(a - b)


R = {}
for d in ("main", "repro"):
    raw, st, pos, kmed, k3 = load(d)
    R[d] = (raw, st, pos)
    print("==", d, "status", raw["status"], "items", len(st), "r_ns", raw["r_ns"], "read_p50", raw["read_p50_ns"],
          "KT3 fail", [k for k, v in k3.items() if not v], "K medians", kmed, "ratio", max(kmed) / min(kmed))
    print("   order as config:", sorted(pos, key=pos.get) == cfg["order"], "modes", Counter((k.split("|")[1], s["mode"], s["n"]) for k, s in st.items()))
    mx = Counter()
    res = rows(os.path.join(ROOT, d, "results.csv"))
    assert len(res) == len(st)
    for x in res:
        k = "Z|%s|%s" % (x["op"], x["n_bytes"]) if x["part"] == "Z" else "O|%s|%s|%s|%s" % (x["op"], x["lambda"], x["rev0"], x["object"])
        for s in ("min_ns", "p50_ns", "mean_ns", "p99_ns", "max_ns"):
            mx[s] = max(mx[s], rel(st[k][s], float(x[s])))
        assert int(x["n"]) == st[k]["n"] and int(x["kt3_ok"]) == int(k3[k])
    g = grow(st)
    gr = rows(os.path.join(ROOT, d, "growth.csv"))
    assert len(gr) == len(g)
    for x in gr:
        a = g[(x["part"], x["op"], x["lambda"], x["object"])]
        mx["slope_abs"] = max(mx["slope_abs"], abs(a[0] - float(x["slope_loglog"])))
        mx["ratio_p50"] = max(mx["ratio_p50"], rel(a[1], float(x["ratio_p50"])))
    er = rows(os.path.join(ROOT, d, "epoch_sign_calc.csv"))
    for x in er:
        ek, em = epoch(st, x["lambda"], int(x["rev0"]))
        mx["epoch_K"] = max(mx["epoch_K"], rel(ek[x["encoding"]], float(x["calc_sign_us_epoch_K"])))
        mx["epoch_mean"] = max(mx["epoch_mean"], rel(em[x["encoding"]], float(x["calc_sign_us_mean_epoch"])))
    sm = rows(os.path.join(ROOT, d, "summary.csv"))
    for x in sm:
        for o in ("sign", "verify"):
            for q in ("p50", "p99"):
                mx["summary"] = max(mx["summary"], rel(st["O|%s_obj|%s|%s|%s" % (o, x["lambda"], x["rev0"], x["object"])][q + "_ns"] / 1000, float(x["%s_%s_us" % (o, q)])))
    print("   rows results %d growth %d epoch %d summary %d; max deviation csv vs samples:" % (len(res), len(gr), len(er), len(sm)), dict(mx))
print("object bytes same:", R["main"][0]["object_bytes"] == R["repro"][0]["object_bytes"], len(R["main"][0]["object_bytes"]), "fmap same", R["main"][0]["fmap"] == R["repro"][0]["fmap"])
for f in R["main"][0]["fmap"]:
    print("  ", f)

# ---- tolerance
A, B, pos = R["main"][1], R["repro"][1], R["main"][2]
assert set(A) == set(B) and len(A) == 344
out, tot, ratios = [], Counter(), defaultdict(list)
for k in cfg["order"]:
    for s in ("min_ns", "p50_ns", "mean_ns", "p99_ns"):
        a, b = A[k][s], B[k][s]
        tol = .5 if s == "p99_ns" else .15
        ok = abs(b / a - 1) <= tol or (s != "p99_ns" and abs(b - a) <= 20)
        key = (k.split("|")[0], k.split("|")[1], s)
        tot[key] += 1
        ratios[s].append(b / a)
        if not ok:
            out.append(dict(input=k, order_pos=pos[k], stat=s, original_ns=a, repeat_ns=b, ratio=b / a, diff_ns=b - a, tolerance="50%" if s == "p99_ns" else "15% or 20 ns"))
with open(OUTCSV, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, "input order_pos stat original_ns repeat_ns ratio diff_ns tolerance".split(), lineterminator="\n")
    w.writeheader(); w.writerows(out)
print("\nOUT OF TOLERANCE", len(out), "of", sum(tot.values()))
oc = Counter((o["input"].split("|")[0], o["input"].split("|")[1], o["stat"]) for o in out)
for k in sorted(tot):
    print("  ", k, oc[k], "/", tot[k])
print("  by stat", Counter(o["stat"] for o in out), "ratio>1", sum(o["ratio"] > 1 for o in out))
for s, v in ratios.items():
    print("   ratio", s, "min %.3f p5 %.3f median %.3f p95 %.3f max %.3f" % (min(v), nr(v, 5, 100), nr(v, 50, 100), nr(v, 95, 100), max(v)))
for o in out:
    print("   ", o["input"], o["order_pos"], o["stat"], "%.1f -> %.1f us  %.3f" % (o["original_ns"] / 1e3, o["repeat_ns"] / 1e3, o["ratio"]))
cmpf = rows(os.path.join(ROOT, "repro", "compare.csv"))
mine = {(o["input"], o["stat"]) for o in out}
theirs = {(("Z|%s|%s" % (x["op"], x["n_bytes"])) if x["part"] == "Z" else "O|%s|%s|%s|%s" % (x["op"], x["lambda"], x["rev0"], x["object"]), x["stat"]) for x in cmpf if x["within"] == "0"}
print("compare.csv out set equal to mine:", mine == theirs, len(theirs))

# ---- growth
ga, gb = grow(A), grow(B)
diff = [(k, ga[k][0], gb[k][0]) for k in ga if cls(ga[k][0]) != cls(gb[k][0])]
print("\nGROWTH classes", len(ga), "different", diff, Counter((k[0], k[1], cls(v[0])) for k, v in ga.items()))
print("max |slope diff|", max((abs(ga[k][0] - gb[k][0]), k) for k in ga))
print("nearest to the 0.1 limit", sorted((abs(abs(v[0]) - .1), k, v[0], gb[k][0]) for k, v in ga.items())[:6])
for k in ga:
    if k[0] == "Z":
        print("  ", k, "slope %.4f / %.4f ratio %.1f / %.1f" % (ga[k][0], gb[k][0], ga[k][1], gb[k][1]))
for op in ("sign_obj", "verify_obj"):
    for lam in ("1", "10"):
        print("  ", op, lam, "; ".join("%s %.3f/%.3f" % (k[3], ga[k][0], gb[k][0]) for k in sorted(ga) if k[:3] == ("O", op, lam)))

# ---- epoch sums
print("\nEPOCH SIGNING")
for mi, mname in enumerate(("epochK", "mean")):
    for lam in ("1", "10"):
        for r0 in (0, 1000, 100000):
            a, b = epoch(A, lam, r0)[mi], epoch(B, lam, r0)[mi]
            oa, ob = sorted(a, key=a.get), sorted(b, key=b.get)
            flips = [(x, y) for i, x in enumerate(oa) for y in oa[i + 1:] if b[x] > b[y]]
            print("##", mname, "lambda", lam, "rev0", r0, "order same", oa == ob, "flipped pairs", len(flips), "chain rank", oa.index("chain") + 1, ob.index("chain") + 1)
            print("   main ", " < ".join("%s %.1f" % (x, a[x]) for x in oa))
            print("   repro", " < ".join("%s %.1f" % (x, b[x]) for x in ob))
            for x, y in flips:
                print("   flip %s/%s main %.2f %.2f (%.1f%%) repro %.2f %.2f (%.1f%%)" % (x, y, a[x], a[y], 100 * (a[y] / a[x] - 1), b[x], b[y], 100 * (b[y] / b[x] - 1)))
            big = ["chain", "e", "g"]
            print("   chain/e/g order", sorted(big, key=a.get), sorted(big, key=b.get))
            for x in a:
                if x != "chain" and (a[x] < a["chain"] or b[x] < b["chain"]):
                    print("   SMALLER %s: main %.2f vs chain %.2f (diff %.2f, %.1f%%); repro %.2f vs %.2f (diff %.2f, %.1f%%); run-to-run |d chain| %.2f |d f| %.2f |d diff| %.2f" % (
                        x, a[x], a["chain"], a["chain"] - a[x], 100 * (1 - a[x] / a["chain"]), b[x], b["chain"], b["chain"] - b[x], 100 * (1 - b[x] / b["chain"]),
                        abs(a["chain"] - b["chain"]), abs(a[x] - b[x]), abs((a["chain"] - a[x]) - (b["chain"] - b[x]))))
# ---- design
print("\nDESIGN sizes", cfg["Z"]["n_bytes"] == [1 << i for i in range(8, 25)], len(cfg["Z"]["n_bytes"]), "f_configs", {n: (m, w) for n, m, w in cfg["f_configs"]} == F)
print("slow inputs (N=201 single):", sum(s["mode"] == "single" and s["n"] == 201 for s in A.values()), sum(s["mode"] == "single" and s["n"] == 201 for s in B.values()),
      "N differs:", [(k, A[k]["n"], B[k]["n"]) for k in A if A[k]["n"] != B[k]["n"]], "batch n differs:", [(k, A[k]["n_per"], B[k]["n_per"]) for k in A if A[k]["n_per"] != B[k]["n_per"]])
