"""P7-E027 checks (01_B07_사전등록.md v1, 3-6절). Thresholds are fixed here before the run.

K-C1 functional checks run once right before and once right after each input's measurement (outside timing).
K-T3 / K-T4 are evaluated by analyze.py from the raw samples with the functions below.
"""
import hashlib
import math
import os

KT2_MAX_RES_NS = 1000            # K-T2: smallest non-zero increment <= 1 us
KT3_BATCH_MULT = 1000            # K-T3 batch: every batch time >= 1000 r
KT3_SINGLE_MULT_R = 100          # K-T3 single: median >= 100 r
KT3_SINGLE_MULT_READ = 20        #              and >= 20 x median consecutive-read difference
KT4_MAX_RATIO = 1.10             # K-T4: max/min of the K1, K2, K3 block medians


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def code_hashes(code_dir, names):
    return {n: sha256_file(os.path.join(code_dir, n)) for n in names}


def kt7(code_dir, expected):
    got = code_hashes(code_dir, sorted(expected))
    bad = [n for n in expected if got.get(n) != expected[n]]
    return (not bad), got, bad


def nearest_rank(sorted_xs, p):
    n = len(sorted_xs)
    return sorted_xs[max(1, math.ceil(p * n)) - 1]


def kt3_batch(totals, r):
    lim = KT3_BATCH_MULT * r
    return min(totals) >= lim, {"min_batch_total_ns": min(totals), "limit_ns": lim}


def kt3_single(samples, r, read_p50):
    s = sorted(samples)
    med = nearest_rank(s, 0.5)
    lim = max(KT3_SINGLE_MULT_R * r, KT3_SINGLE_MULT_READ * read_p50)
    return med >= lim, {"median_ns": med, "limit_ns": lim}


def kt4(medians):
    ratio = max(medians) / min(medians)
    return ratio <= KT4_MAX_RATIO, ratio


# ---------------------------------------------------------------- K-C1 helpers (called by run.py op objects)
def verdicts(rows):
    return [r["verdict"] for r in rows if r["ev"] == "verdict"]
