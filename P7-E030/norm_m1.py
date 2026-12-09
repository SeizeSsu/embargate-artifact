"""P7-E030 - M1 pre-hash normalization (01_B08_사전등록.md v1, section 3-4, decision #ND-3 = A).

norm(D):
 1. input = canon.restrict(tool) (six HASH_FIELDS, top-level null omitted).
 2. unicodedata.normalize("NFC", s) on every object key and every string value (any depth, lists included).
 3. if the key is "description" or "title" and the value is a string (any depth):
    additionally " ".join(s.split())  (applied after NFC).
 4. every other string keeps its whitespace.
 5. if two keys of the same object become equal after NFC -> the definition is rejected (no hash).
 6. then the current canon (RFC 8785 subset) and SHA-256.
NFKC is not used. Confusables are not handled.
"""
import hashlib
import unicodedata

from fg import canon

WS_KEYS = ("description", "title")


class KeyCollision(Exception):
    """Step 5: two keys of one object are equal after NFC."""


def _nfc(s):
    return unicodedata.normalize("NFC", s)


def _norm_value(v, key):
    if isinstance(v, str):
        s = _nfc(v)
        if key in WS_KEYS:
            s = " ".join(s.split())
        return s
    if isinstance(v, list):
        return [_norm_value(x, None) for x in v]
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            nk = _nfc(k) if isinstance(k, str) else k
            if nk in out:
                raise KeyCollision("NFC key collision: %r" % nk)
            out[nk] = _norm_value(x, nk)
        return out
    return v


def norm(tool):
    """Tool dict -> normalized hash input dict (steps 1-5)."""
    return _norm_value(canon.restrict(tool), None)


def m1_hash(tool):
    """Step 6. Raises KeyCollision on step 5."""
    return hashlib.sha256(canon.cbytes(norm(tool))).hexdigest()
