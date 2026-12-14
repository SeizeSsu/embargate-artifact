"""E37 / E38 local copy outside the synced folder (registration 01_B11 0절 환경, as ).

python -B stage_local.py --stage     copy E37 and E38 (this folder and its sibling) to <home>/p7_b11_local,
                                     then write local_copy_sha256.txt in each local folder (source sha256, local sha256,
                                     same/DIFF, path). An existing local folder is renamed <name>_old<N> first.
python -B stage_local.py --collect   copy result files from the local folders back (files that do not exist here;
                                     files that exist here with other content are not overwritten and are listed)
Only exact folder paths are used; nothing else under 실험/ is read.
"""
import argparse
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
RUNS = ["E37", "E38"]
LOCAL = "<home>/p7_b11_local"
SKIP_DIRS = {"__pycache__"}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def files(root):
    out = []
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in fs:
            out.append(os.path.relpath(os.path.join(d, f), root).replace("\\", "/"))
    return sorted(out)


def stage():
    os.makedirs(LOCAL, exist_ok=True)
    for r in RUNS:
        src = os.path.join(EXP, r)
        dst = os.path.join(LOCAL, r)
        if os.path.exists(dst):
            i = 1
            while os.path.exists("%s_old%d" % (dst, i)):
                i += 1
            os.rename(dst, "%s_old%d" % (dst, i))
            print("existing %s renamed to %s_old%d" % (dst, dst, i))
        lines = []
        for rel in files(src):
            s = os.path.join(src, rel)
            t = os.path.join(dst, rel)
            os.makedirs(os.path.dirname(t), exist_ok=True)
            shutil.copy2(s, t)
            a, b = sha256(s), sha256(t)
            lines.append("%s  %s  %s  %s" % (b, a, "same" if a == b else "DIFF", rel))
        with open(os.path.join(dst, "local_copy_sha256.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        nd = sum(1 for l in lines if "  DIFF  " in l)
        print("%s: %d files copied to %s, DIFF %d" % (r, len(lines), dst, nd))
        if nd:
            sys.exit(1)


def collect():
    for r in RUNS:
        src = os.path.join(LOCAL, r)
        dst = os.path.join(EXP, r)
        new = kept = same = 0
        for rel in files(src):
            s = os.path.join(src, rel)
            t = os.path.join(dst, rel)
            if os.path.exists(t):
                if sha256(s) == sha256(t):
                    same += 1
                else:
                    kept += 1
                    print("not overwritten (differs): %s/%s" % (r, rel))
                continue
            os.makedirs(os.path.dirname(t), exist_ok=True)
            shutil.copy2(s, t)
            new += 1
        print("%s: %d new files copied back, %d identical, %d differing left as they are" % (r, new, same, kept))


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--stage", action="store_true")
    g.add_argument("--collect", action="store_true")
    a = ap.parse_args()
    stage() if a.stage else collect()


if __name__ == "__main__":
    main()
