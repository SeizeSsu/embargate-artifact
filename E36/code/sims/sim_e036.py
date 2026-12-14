# -*- coding: utf-8 -*-
"""E36 allowed change E36-1 (01_B10_사전등록.md v1, 4-1) as a subclass of sim_e018.ObsSim.

sim_e018.py itself is not edited (byte copy, sha256 ed655ae050f3...). This file is the whole E36-1 diff:
  * config key cp["rev0"] (|Rev_0|); rev0 = 0 -> every inherited path and every inherited byte value is E18's.
  * pre-loaded revocation entries appear only as count + exact encoded length (4-1 (가)-(다)): they are never called,
    so no decision set changes. Response bytes: P0-3 additive JCS array rule with per-entry lengths computed once with
    canon.cbytes (common36.pre_tables) -- EC_0's dlog gets |Rev_0| entries {seq i, kind REVOKE_DEF, target h_i,
    t_judged 0}; every certificate's seq field and every workload dlog entry's seq is shifted by |Rev_0| (encoded for
    real through the inherited _cert_obj); every CRL of (e) gets |Rev_0| more hashes.
  * new observation only: x_keys (response key per request, aligned with x_req), ver_bytes (canonical body bytes of
    every signature verification at t >= warm, same places as Sim.ver: arr_cert c, arr_range missing certificates,
    arr_ecrl CRL). No decision, delay or query code is overridden except by a call to the parent method.
"""


def make_class(mod, cbytes, PE, PH):
    base = mod.ObsSim

    class ObsSim36(base):
        def __init__(self, method, cp, wl, seed):
            base.__init__(self, method, cp, wl, seed)
            self.rev0 = int(cp.get("rev0", 0))
            self.x_keys = []
            self.ver_bytes = 0
            self.ver_n = 0
            self._bl36 = {}
            self._vb36 = {}

        # ---- response bodies with shifted seq numbers (workload entries encoded for real)
        def _cert_obj(self, k):
            obj = base._cert_obj(self, k)
            if self.rev0:
                b = obj["body"]
                b["seq"] += self.rev0
                for e in b["dlog"]:
                    e["seq"] += self.rev0
            return obj

        def _pre_delta(self, key):
            if not self.rev0:
                return 0
            if key[0] == "c" and key[1] == 0 or key[0] == "r" and key[1] == 0:
                n0 = len(self.certs[0][0])                       # workload entries in Dlog_0
                return PE[self.rev0] + self.rev0 - (1 if n0 == 0 else 0)
            if key[0] == "e":
                n = len(self.ecrls[key[1]])
                return PH[self.rev0] + self.rev0 - (1 if n == 0 else 0)
            return 0

        def _len(self, key):
            b = self._bl36.get(key)
            if b is None:
                b = base._len(self, key)
                if b is not None:
                    b += self._pre_delta(key)
                self._bl36[key] = b
            self.x_keys.append(key)
            return b

        # ---- verified body bytes (observation)
        def _body_len(self, key):
            b = self._vb36.get(key)
            if b is None:
                if key[0] == "c":
                    body = self._cert_obj(key[1])["body"]
                else:
                    k = key[1]
                    body = {"k": k, "issued": k * self.L, "expires": k * self.L + self.L + self.d,
                            "revoked": [self.HASH] * len(self.ecrls[k])}
                b = len(cbytes(body)) + self._pre_delta(key)
                self._vb36[key] = b
            return b

        def arr_cert(self, now, h, od, k):
            if now >= self.warm:
                self.ver_bytes += self._body_len(("c", k)); self.ver_n += 1
            base.arr_cert(self, now, h, od, k)

        def arr_range(self, now, h, k):
            if now >= self.warm:
                for j in range(self.H[h].k + 1, k):
                    self.ver_bytes += self._body_len(("c", j)); self.ver_n += 1
            base.arr_range(self, now, h, k)

        def arr_ecrl(self, now, h, od, k, clist):
            if now >= self.warm:
                self.ver_bytes += self._body_len(("e", k)); self.ver_n += 1
            base.arr_ecrl(self, now, h, od, k, clist)

    return ObsSim36
