"""P7-E027 input object generators (01_B07_사전등록.md v1, 3-4절).

Certificate bodies follow registry.py 155-158 / 173-179 (k, L, d, seq, dlog, prev); log entries follow
registry.py 128-129 (seq, kind, target, t_judged). (e) list bodies follow registry.py 184
(k, issued, expires, revoked = sorted list). Key = crypto.derive_key("registry-cert", 1).
Public key handed to the gate = crypto.pub_bytes(...) (bytes), as harness.py 25 (registry.pk) does (P0).
"""
import copy
import hashlib

from freshgate import canon, catalog, crypto, e015
from freshgate.registry import GENESIS, cert_hash
from freshgate.core import CallCtx

L, D = 300, 60
CELL = {"L": L, "d": D}
CONSTS = {"T": 6000, "Delta": 360, "rho": 30}
NOW = 3000                       # k*(now) = (3000 - 60) // 300 = 9
KMAT = 9
SK = crypto.derive_key("registry-cert", 1)
PK = crypto.pub_bytes(SK.public_key())    # bytes (harness.py 25: pk = registry.pk = pub_bytes(...))

NKEYS = 1024


def h_deny(i):
    return hashlib.sha256(("p7e027/deny/%d" % i).encode()).hexdigest()


def h_new(i):
    return hashlib.sha256(("p7e027/new/%d" % i).encode()).hexdigest()


def h_miss(i):
    # implementation choice E27-03: miss keys (not registered by name)
    return hashlib.sha256(("p7e027/miss/%d" % i).encode()).hexdigest()


def deny_set(R):
    return set(h_deny(i) for i in range(R))


def hit_index(i, R):
    # implementation choice E27-02: 1,024 hit keys spread over the R members
    return i % R if R < NKEYS else (i * R) // NKEYS


def hit_keys(R):
    """1,024 new string objects equal to members of deny_set(R)."""
    if R == 0:
        return None
    return [h_deny(hit_index(i, R)) for i in range(NKEYS)]


def miss_keys():
    return [h_miss(i) for i in range(NKEYS)]


# ---------------------------------------------------------------- chained certificates
def _entry(seq, target, k):
    return {"seq": seq, "kind": "REVOKE_DEF", "target": target, "t_judged": max(0, k * L - 1)}


def base_chain(K=40):
    """EC_0 .. EC_K, one REVOKE_DEF entry each (target h_new(k)). Used by (f) and as the prefix of the q variants."""
    certs = []
    nent = 0
    prev = GENESIS
    for k in range(K + 1):
        dlog = [_entry(nent + 1, h_new(k), k)]
        nent += 1
        body = {"k": k, "L": L, "d": D, "seq": nent, "dlog": dlog, "prev": prev}
        s = crypto.sign_obj(SK, body)
        certs.append(s)
        prev = cert_hash(s)
    return certs


def cert_variant(chain, q, k=KMAT):
    """EC_k with q new entries (targets h_new(100000 + i)), prev = H(EC_{k-1}) of the base chain."""
    prev_cert = chain[k - 1]
    nent = prev_cert["body"]["seq"]
    dlog = [_entry(nent + 1 + i, h_new(100000 + i), k) for i in range(q)]
    body = {"k": k, "L": L, "d": D, "seq": nent + q, "dlog": dlog, "prev": cert_hash(prev_cert)}
    return crypto.sign_obj(SK, body)


def crl(R, k=KMAT):
    body = {"k": k, "issued": k * L, "expires": k * L + L + D, "revoked": sorted(h_deny(i) for i in range(R))}
    return crypto.sign_obj(SK, body)


# ---------------------------------------------------------------- gates
def epoch_gate(sched, link, log):
    return e015.EpochFixGate(0, dict(CELL), dict(CONSTS), sched, link, log, PK, "periodic")


def ecrl_gate(sched, link, log):
    return e015.EcrlGate(0, dict(CELL), dict(CONSTS), sched, link, log, PK, "e")


def calls_for(keys, t=NOW, origin="synthetic-0", name="probe_0"):
    return [CallCtx(0, i, t, origin, name, h, None, None) for i, h in enumerate(keys)]


# ---------------------------------------------------------------- tool definitions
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


def fixed_defs():
    """23 fixed definitions: F1-F3 (B06 appendix A) + synthetic_profile(j) slot i as S(4j+i), j 0..4."""
    out = [("F1", F1), ("F2", F2), ("F3", F3)]
    for j in range(5):
        prof = catalog.synthetic_profile(j)
        for i, slot in enumerate(prof["slots"]):
            out.append(("S%02d" % (j * 4 + i), slot["tool"]))
    return out


def sized_def(p):
    """(a2): synthetic_profile(0) slot 0 with inputSchema.properties replaced by p properties."""
    tool = copy.deepcopy(catalog.synthetic_profile(0)["slots"][0]["tool"])
    tool["inputSchema"]["properties"] = {"p%04d" % i: {"type": "string", "description": "field %04d" % i}
                                         for i in range(p)}
    return tool


def tool_list(n):
    """(a3): n tools = synthetic_profile(j) slots, j = 0 .. n/4 - 1."""
    out = []
    for j in range(n // 4):
        for slot in catalog.synthetic_profile(j)["slots"]:
            out.append(slot["tool"])
    assert len(out) == n
    return out


def exposed_table(n_t, keys):
    """(d): proxy exposed map name -> (j, uname, h) with n_t entries (proxy 189-191).
    implementation choice E27-04: entry e takes h = keys[(e * 1024) // n_t]."""
    exposed = {}
    origins = []
    for e in range(n_t):
        j, i = divmod(e, 4)
        if i == 0:
            origins.append("synthetic-%d" % j)
        exposed["synthetic-%d__probe_%d" % (j, i)] = (j, "probe_%d" % i, keys[(e * NKEYS) // n_t])
    return exposed, origins


def ref_def_hash(tool):
    """Independent reference for K-C1 (a): json.dumps(sort_keys) of the restricted object, integral floats -> int.
    Valid for the inputs of this run (ASCII keys, no non-integral floats)."""
    import json

    def norm(v):
        if isinstance(v, float) and v == int(v):
            return int(v)
        if isinstance(v, dict):
            return {k: norm(x) for k, x in v.items()}
        if isinstance(v, list):
            return [norm(x) for x in v]
        return v
    keep = ("name", "title", "description", "inputSchema", "outputSchema", "annotations")
    r = {k: tool[k] for k in keep if k in tool and tool[k] is not None}
    txt = json.dumps(norm(r), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()
