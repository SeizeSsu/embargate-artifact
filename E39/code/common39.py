# -*- coding: utf-8 -*-
"""E39 helpers. Re-exports the E36 helper module common36.py (byte copy in ../e036, sha256 checked in P0) and adds
path / sha256 helpers. No metric is defined here."""
import os
import sys

RUN_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
E036_DIR = os.path.normpath(os.path.join(RUN_DIR, "..", "e036"))
if E036_DIR not in sys.path:
    sys.path.insert(0, E036_DIR)
import common36 as _C  # noqa: E402

PRE_KIND = _C.PRE_KIND
pre_entries = _C.pre_entries
pre_hash = _C.pre_hash
pre_tables = _C.pre_tables
list_delta = _C.list_delta
sha_file = _C.sha_file
sha_bytes = _C.sha_bytes
csv_text = _C.csv_text
csv_text_rows = _C.csv_text_rows
write_text = _C.write_text
read_csv = _C.read_csv
q_near = _C.q_near
fmt = _C.fmt
Logger = _C.Logger
load_config = _C.load_config


def P(*parts):
    return os.path.normpath(os.path.join(RUN_DIR, *parts))


def setup_freshgate(cfg, which="E034"):
    """Put the E34 copy of freshgate (parts L', O', V) on sys.path."""
    p = P("..", "ref", which, "code") if which == "E034" else P("..", "ref", "E018", "impl", "code")
    if p not in sys.path:
        sys.path.insert(0, p)
    return p


def e036_cfg(cfg):
    return load_config(P(cfg["e036_dir"], "config.yaml"))


def check_freshgate(cfg, log, which="E034"):
    c36 = e036_cfg(cfg)
    fg = os.path.join(setup_freshgate(cfg, which), "freshgate")
    for f, want in sorted(c36["freshgate_sha256"].items()):
        got = sha_file(os.path.join(fg, f))
        if f == "link.py" and which != "E034":
            want = c36["V"]["impl_link_sha256"]
        log("freshgate (%s) %s sha256 %s %s" % (which, f, got, "ok" if got == want else "MISMATCH %s" % want))
        if got != want:
            raise RuntimeError("freshgate sha256 mismatch " + f)
