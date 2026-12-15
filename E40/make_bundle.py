"""Builds e040_bundle.zip from the files of manifest_sha256.csv (+ the manifest). Not part of the bundle.
python -B make_bundle.py      checks every file against the manifest, scans for private strings, writes the zip"""
import csv
import hashlib
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
user = re.escape(os.path.basename(os.path.expanduser("~")))
PRIVATE = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]|%s|sk-[A-Za-z0-9_-]{16,}|api[_-]?key|BEGIN [A-Z ]*PRIVATE KEY" % user, re.I)

with open(os.path.join(HERE, "manifest_sha256.csv"), encoding="utf-8") as fh:
    man = {r["file"]: r["sha256"] for r in csv.DictReader(fh)}
names = sorted(man) + ["manifest_sha256.csv"]
bad = []
data = {}
for f in names:
    with open(os.path.join(HERE, f), "rb") as fh:
        data[f] = fh.read()
    if f in man and hashlib.sha256(data[f]).hexdigest() != man[f]:
        bad.append("%s: differs from the manifest" % f)
    for m in PRIVATE.finditer(data[f].decode("utf-8")):
        bad.append("%s: private string %r" % (f, m.group(0)))
if bad:
    sys.exit("\n".join(bad))
out = os.path.join(HERE, "e040_bundle.zip")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in names:
        zi = zipfile.ZipInfo(f, (2026, 12, 14, 0, 0, 0))      # fixed time: the same files give the same zip bytes
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        z.writestr(zi, data[f])
with open(out, "rb") as fh:
    print("%d files, %d bytes, sha256 %s" % (len(names), os.path.getsize(out), hashlib.sha256(fh.read()).hexdigest()))
