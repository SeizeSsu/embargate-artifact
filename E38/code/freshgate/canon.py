"""Canonical JSON (RFC 8785 JCS subset) and the definition hash (design 4-2 'h', Alg.4).

README E8-03: canonicalisation = JCS rules for the JSON value space that MCP tool objects use
(objects, arrays, strings, booleans, null, integers, finite floats). Object keys are sorted by
UTF-16 code units; strings use the JSON minimal escape set; numbers use the ECMAScript
Number-to-String form. Non-finite floats raise.
README E8-04: hash input = the Tool object restricted to HASH_FIELDS (design 4-2 row 'h'),
fields absent from the object are omitted, `_meta` and every other field are excluded.
h = lowercase hex SHA-256 of the UTF-8 canonical bytes.
"""
import hashlib
import json
import math

HASH_FIELDS = ("name", "title", "description", "inputSchema", "outputSchema", "annotations")

_ESC = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}


def _str_ref(s):
    """Reference implementation of the JCS string rule (used by run.py's self-check)."""
    out = ['"']
    for ch in s:
        e = _ESC.get(ch)
        if e is not None:
            out.append(e)
        elif ord(ch) < 0x20:
            out.append("\\u%04x" % ord(ch))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _str(s):
    # json.dumps(ensure_ascii=False) escapes exactly the JCS set: quote, backslash, \b \f \n \r \t,
    # and other code points below 0x20 as lowercase \u00xx. Equality with _str_ref is checked by run.py.
    return json.dumps(s, ensure_ascii=False)


def _num(x):
    if isinstance(x, bool):
        raise TypeError("bool is not a number")
    if isinstance(x, int):
        return str(x)
    if not math.isfinite(x):
        raise ValueError("non-finite number in canonical JSON")
    if x == 0:
        return "0"
    if x == int(x) and abs(x) < 1e21:
        return str(int(x))
    # ECMAScript shortest round-trip form
    r = repr(x)
    if "e" in r or "E" in r:
        mant, exp = r.lower().split("e")
        exp_i = int(exp)
        if -7 < exp_i < 21:
            # expand to positional notation as ECMAScript does in this range
            return format(x, "f").rstrip("0").rstrip(".") if "." in format(x, "f") else format(x, "f")
        sign = "+" if exp_i > 0 else "-"
        return "%se%s%d" % (mant, sign, abs(exp_i))
    return r


def _keysort(k):
    return k.encode("utf-16-be")


def dumps(v):
    """Canonical JSON text."""
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, str):
        return _str(v)
    if isinstance(v, (int, float)):
        return _num(v)
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(dumps(x) for x in v) + "]"
    if isinstance(v, dict):
        for k in v:
            if not isinstance(k, str):
                raise TypeError("object keys must be strings")
        items = sorted(v.items(), key=lambda kv: _keysort(kv[0]))
        return "{" + ",".join(_str(k) + ":" + dumps(val) for k, val in items) + "}"
    raise TypeError("unsupported type %r" % type(v))


def cbytes(v):
    return dumps(v).encode("utf-8")


def restrict(tool):
    """Tool object (camelCase JSON dict) -> hash input dict (E8-04)."""
    return {k: tool[k] for k in HASH_FIELDS if k in tool and tool[k] is not None}


def def_hash(tool):
    return hashlib.sha256(cbytes(restrict(tool))).hexdigest()


def sha256_hex(b):
    return hashlib.sha256(b).hexdigest()
