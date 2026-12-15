# -*- coding: utf-8 -*-
"""E39 E39-1 (01_B12_사전등록.md v1, 0 '코드 — 새로 써도 되는 것', 2-2, 2-3): object builders and length functions for
the baselines (f) delta CRL and (g) TUF-style timestamp + snapshot + list.

Rules kept from the registration:
  * JSON bodies are serialised only with canon.cbytes (JCS); signed envelopes are crypto.sign_obj's {"body", "sig"}.
    Length functions use the same envelope with a fixed 88-character signature string (Ed25519, base64) and 64-character
    hash strings; every value has the same length as the real one, which part V checks byte for byte.
  * Long arrays use the additive JCS rule of E36-1 / P0-3: len([a1..an]) = 2 + sum len(ai) + (n - 1), n >= 1.
  * (e) list body = registry.py _sign_event: {k, issued, expires, revoked}; base B_j of (f) is that same object.
  * (f) delta body = {k, base, issued, expires, revoked}; (g) timestamp {k, issued, expires, snapshot: {version, hash}},
    snapshot {version, issued, expires, denylist: {version, hash}}, list {version, issued, expires, revoked}.
"""
SIG_PH = "A" * 88
HASH_PH = "0" * 64


class FConf:
    """(f) configuration: base period M (None = infinity, base 0 only) and delta window w (2-2)."""

    def __init__(self, name, M, w):
        self.name, self.M, self.w = name, M, w

    def is_base(self, j):
        return j == 0 or (self.M is not None and j % self.M == 0)

    def b(self, k):
        """Base number of Delta_k (k >= 1): the most recent base epoch <= max(0, k - w)."""
        x = max(0, k - self.w)
        if self.M is None:
            return 0
        return (x // self.M) * self.M

    def resp(self, K, have):
        """(f1) one-request response objects for latest number K and requester state have (-1 = none):
        [('D', K)] delta only, [('B', K)] base only (K is a base epoch), or [('B', b(K)), ('D', K)]."""
        if K >= 1 and have >= self.b(K):
            return (("D", K),)
        if self.is_base(K):
            return (("B", K),)
        return (("B", self.b(K)), ("D", K))

    def req_f2(self, K, have):
        """(f2) RFC-order request count: the delta first, then the base if the delta cannot be merged (2-2)."""
        return 1 if (K >= 1 and have >= self.b(K)) else 2


def arr_len(lens):
    n = len(lens)
    return 2 + sum(lens) + (n - 1) if n else 2


def items_add(isum, n):
    """Extra length of an array holding n items whose canonical lengths sum to isum (array frame '[]' counted in the frame)."""
    return isum + n - 1 if n else 0


class Enc:
    """Frame lengths (objects with an empty item array) through canon.cbytes, cached; item parts are added (P0-3 rule)."""

    def __init__(self, cbytes, L, d, sign=None):
        self.cb = cbytes
        self.L, self.d = L, d
        self.sign = sign                  # None -> placeholder envelope (same length as crypto.sign_obj output)
        self._c = {}

    def _env(self, body):
        if self.sign is None:
            return {"body": body, "sig": SIG_PH}
        return self.sign(body)

    def _fr(self, key, body):
        r = self._c.get(key)
        if r is None:
            r = (len(self.cb(self._env(body))), len(self.cb(body)))
            self._c[key] = r
        return r

    # ---- bodies (real builders, also used by part V)
    def list_body(self, k, revoked):
        return {"k": k, "issued": k * self.L, "expires": k * self.L + self.L + self.d, "revoked": revoked}

    def delta_body(self, k, b, revoked):
        return {"k": k, "base": b, "issued": k * self.L, "expires": k * self.L + self.L + self.d, "revoked": revoked}

    def ts_body(self, k, v, h):
        return {"k": k, "issued": k * self.L, "expires": k * self.L + self.L + self.d,
                "snapshot": {"version": v, "hash": h}}

    def snap_body(self, v, issued, expires, h):
        return {"version": v, "issued": issued, "expires": expires, "denylist": {"version": v, "hash": h}}

    def dl_body(self, v, issued, expires, revoked):
        return {"version": v, "issued": issued, "expires": expires, "revoked": revoked}

    # ---- lengths: (signed, body)
    def list_len(self, k, n, isum):
        s, b = self._fr(("L", k), self.list_body(k, []))
        a = items_add(isum, n)
        return s + a, b + a

    def delta_len(self, k, b, n, isum):
        s, bb = self._fr(("D", k, b), self.delta_body(k, b, []))
        a = items_add(isum, n)
        return s + a, bb + a

    def ts_len(self, k, v):
        return self._fr(("T", k, v), self.ts_body(k, v, HASH_PH))

    def snap_len(self, v, issued, expires):
        return self._fr(("S", v, issued, expires), self.snap_body(v, issued, expires, HASH_PH))

    def dl_len(self, v, issued, expires, n, isum):
        s, b = self._fr(("V", v, issued, expires), self.dl_body(v, issued, expires, []))
        a = items_add(isum, n)
        return s + a, b + a


def versions(changed):
    """(g) list / snapshot versions: changed[j] (j = 0..K) True if the cumulative set changed at epoch j (epoch 0 always
    issues version 1). Returns (v_of_epoch list, epoch_of_version dict)."""
    v_of = []
    e_of = {}
    v = 0
    for j, ch in enumerate(changed):
        if j == 0 or ch:
            v += 1
            e_of[v] = j
        v_of.append(v)
    return v_of, e_of
