"""K4 registry prototype (design 4-2 'Registry R', Alg.1; 6절 baseline artefacts; 5절 honest R).

One registry object per run. It plays every registry-side role of B02 2절 (judge-facing log,
epoch-certificate signer, OCSP-style status responder, MCPS trust authority with CRL and
passports, TUF repository), but only the artefacts of the method under test are produced
(README E8-09). All state changes happen in scheduler events at logical ticks; requests are
answered with the state at the moment they are handled (= send time, link.py).

Judgments arrive as Ed25519-signed objects from the judge key (post_judgment); an unsigned or
wrongly signed judgment is refused (K4 'authenticated judge'). The HTTP app (starlette) exposes
the same handlers: GET /epoch/latest, /epoch/range, /status, /crl, /passports, /tuf/<file>,
POST /judgment.
"""
import hashlib
import json

from . import canon, crypto
from . import sched as S

GENESIS = hashlib.sha256(b"freshgate/P7-E008/genesis").hexdigest()

FEATURES = {
    "P": {"certs"}, "P_od": {"certs"}, "P_q": {"certs", "quarantine"},
    "a": {"status"}, "b_plus": {"tuf"}, "c2": {"crl", "pp_version"}, "d": {"crl", "pp_server"},
    "P_fix": {"certs"}, "e": {"ecrl"}, "e_rx0": {"ecrl"},          # P7-E015 (README E15-02)
}


def cert_hash(signed):
    return hashlib.sha256(canon.cbytes(signed)).hexdigest()


class Registry:
    def __init__(self, method, cell, script, catalog, seed, scheduler, log):
        self.method = method
        self.f = FEATURES[method]
        self.L = cell["L"]; self.d = cell["d"]; self.r = cell["r"]
        self.script = script
        self.cat = catalog
        self.sched = scheduler
        self.log = log
        self.seed = seed
        self.sk = crypto.derive_key("registry-cert", seed)
        self.pk = crypto.pub_bytes(self.sk.public_key())
        self.judge_sk = crypto.derive_key("judge", seed)
        self.judge_pk = self.judge_sk.public_key()
        # append-only log
        self.entries = []            # dict(seq, kind, target, t_judged)
        self.revoked_v = {}          # truth for labels: version id -> (tau, i)
        self.quarantined_tools = set()
        # epoch certificates
        self.certs = []              # index k -> signed cert
        self.seq_signed = 0
        # status (a)
        self.revoked_h = set()
        # CRL / passports (c2, d)
        self.crl = set()
        self.pp_issued = set()       # c2: hashes with an issued per-version passport
        self.gen = {}                # d: origin -> passport generation
        self.pending = {}            # d: origin -> pending re-issue tick
        self.passports = {}          # pid -> signed passport
        # TUF (b+)
        self.tuf = None
        # P7-E015 (README E15-02): definition-hash CRL of (e) / e_rx0 (E012 E12-01)
        self.ecrl_h = set()          # cumulative revoked definition hashes
        self.ecrls = []              # index k -> signed CRL_k

    # ------------------------------------------------------------ schedule (harness calls once)
    def schedule(self):
        sc = self.script
        T = sc.T
        if "pp_version" in self.f:
            for v in range(sc.n_tools):
                self._issue_version_pp(v)          # initial versions hold passports from tick 0
        if "pp_server" in self.f:
            for j in range(sc.n_servers):
                o = self.cat.origin(j)
                self.gen[o] = 0
                self._issue_server_pp(o)
        if "tuf" in self.f:
            from .tufrepo import TufRepo
            self.tuf = TufRepo(self.script, self.cat, self.L, self.d, self.seed)
        for rv in sc.revocations:
            self.sched.at(rv["tau"], S.JUDGE, self._judge_event, rv["i"])
        for v, ver in enumerate(sc.versions):
            if ver["kind"] in ("update", "fix"):
                if "quarantine" in self.f:
                    self.sched.at(ver["pub"] + self.r, S.REG, self._approve_event, v)
                if "pp_version" in self.f:
                    self.sched.at(ver["pub"] + self.r, S.REG, self._issue_version_pp, v)
                if "tuf" in self.f:
                    self.sched.at(ver["pub"] + self.r, S.REG, self._tuf_register, v)
        if self.f & {"certs", "tuf", "ecrl"}:                 # P7-E015: + ecrl (signing at kL)
            k = 0
            while k * self.L < T:
                self.sched.at(k * self.L, S.SIGN, self._sign_event, k)
                k += 1

    # ------------------------------------------------------------ judge side
    def make_judgment(self, kind, target):
        return crypto.sign_obj(self.judge_sk, {"kind": kind, "target": target, "t": self.sched.now})

    def post_judgment(self, signed):
        """Authenticated judge endpoint: verify, then append to the log immediately (4-2 R 1)."""
        body = crypto.verify_obj(self.judge_pk, signed)
        if body["t"] != self.sched.now:
            raise ValueError("judgment time differs from the registry clock")
        e = {"seq": len(self.entries) + 1, "kind": body["kind"], "target": body["target"],
             "t_judged": self.sched.now}
        self.entries.append(e)
        return e

    def _judge_event(self, i):
        rv = self.script.revocations[i]
        v = rv["v"]
        dv = self.cat.defs[v]
        h = dv["h"]
        self.revoked_v[v] = (self.sched.now, i)
        self.post_judgment(self.make_judgment("REVOKE_DEF", h))
        self.log.ev("judge", kind="REVOKE_DEF", v=v, h=h, i=i)
        if "quarantine" in self.f:
            self.quarantined_tools.add(rv["tool"])
            self.post_judgment(self.make_judgment("QUARANTINE_TOOL", {"origin": dv["origin"], "name": dv["name"]}))
            self.log.ev("judge", kind="QUARANTINE_TOOL", v=v, h=h, i=i)
        if "status" in self.f:
            self.revoked_h.add(h)
        if "tuf" in self.f:
            self.tuf.change(remove=h, now=self.sched.now)
        if "pp_version" in self.f:
            self.crl.add("c2:" + h)
        if "ecrl" in self.f:                                    # P7-E015 (E12-01): cumulative revoked hashes
            self.ecrl_h.add(h)
        if "pp_server" in self.f:
            o = dv["origin"]
            pid = "d:%s:%d" % (o, self.gen[o])
            t_re = self.sched.now + rv["f"] + self.r
            if pid not in self.crl:
                self.crl.add(pid)
                self.pending[o] = t_re
            else:
                self.pending[o] = max(self.pending[o], t_re)
            self.sched.at(self.pending[o], S.REG, self._reissue_event, o)

    def _approve_event(self, v):
        """P_q (E006 C-03 rule): APPROVE_DEF(h) at pub + r iff the tool is quarantined and h not revoked."""
        x = self.script.versions[v]["tool"]
        if x in self.quarantined_tools and v not in self.revoked_v:
            h = self.cat.defs[v]["h"]
            self.post_judgment(self.make_judgment("APPROVE_DEF", h))
            self.log.ev("judge", kind="APPROVE_DEF", v=v, h=h)

    # ------------------------------------------------------------ Alg.1 epoch issue
    def _sign_event(self, k):
        if "certs" in self.f:
            dlog = [e for e in self.entries if e["seq"] > self.seq_signed]
            prev = GENESIS if k == 0 else cert_hash(self.certs[k - 1])
            body = {"k": k, "L": self.L, "d": self.d, "seq": len(self.entries), "dlog": dlog, "prev": prev}
            self.certs.append(crypto.sign_obj(self.sk, body))
            self.seq_signed = len(self.entries)
        if "tuf" in self.f:
            self.tuf.resign_timestamp(now=self.sched.now)
        if "ecrl" in self.f:
            # P7-E015 (E12-01; sim_e014 389-390): CRL_k = all revoked definition hashes, issued kL, expires kL + L + d
            body = {"k": k, "issued": k * self.L, "expires": k * self.L + self.L + self.d, "revoked": sorted(self.ecrl_h)}
            self.ecrls.append(crypto.sign_obj(self.sk, body))

    # ------------------------------------------------------------ passports (c2 / d)
    def _issue_version_pp(self, v):
        h = self.cat.defs[v]["h"]
        pid = "c2:" + h
        self.pp_issued.add(h)
        self.passports[pid] = crypto.sign_obj(self.sk, {"pid": pid, "h": h, "issued": self.sched.now})

    def _issue_server_pp(self, o):
        pid = "d:%s:%d" % (o, self.gen[o])
        self.passports[pid] = crypto.sign_obj(self.sk, {"pid": pid, "origin": o, "issued": self.sched.now})

    def _reissue_event(self, o):
        if self.pending.get(o) == self.sched.now:
            self.gen[o] += 1
            del self.pending[o]
            self._issue_server_pp(o)

    def presented_passport(self, v):
        """What the server presents with definition v at the current tick (c2: per-version; d: server)."""
        dv = self.cat.defs[v]
        if "pp_version" in self.f:
            pid = "c2:" + dv["h"]
            return self.passports[pid] if dv["h"] in self.pp_issued else None
        if "pp_server" in self.f:
            o = dv["origin"]
            return self.passports["d:%s:%d" % (o, self.gen[o])]
        return None

    def _tuf_register(self, v):
        if v not in self.revoked_v:
            self.tuf.change(add=self.cat.defs[v]["h"], now=self.sched.now)

    # ------------------------------------------------------------ request handlers
    def handle(self, path, params):
        """Return response bytes for a GET request (same bytes as the HTTP app)."""
        p = params or {}
        if path == "/epoch/latest":
            if not self.certs:
                raise RuntimeError("no certificate signed yet")
            return canon.cbytes(self.certs[-1])
        if path == "/ecrl/latest":                              # P7-E015: latest CRL_k at the send time
            if not self.ecrls:
                raise RuntimeError("no CRL signed yet")
            return canon.cbytes(self.ecrls[-1])
        if path == "/epoch/range":
            a, b = int(p["from"]), int(p["to"])
            return canon.cbytes({"certs": self.certs[a:b + 1]})
        if path == "/status":
            h = p["h"]
            return canon.cbytes(crypto.sign_obj(self.sk, {"h": h, "revoked": h in self.revoked_h,
                                                          "as_of": self.sched.now}))
        if path == "/crl":
            return canon.cbytes(crypto.sign_obj(self.sk, {"this_update": self.sched.now,
                                                          "revoked": sorted(self.crl)}))
        if path == "/passports":
            hs = [x for x in p.get("hs", "").split(",") if x]
            issued = sorted(h for h in hs if h in self.pp_issued)
            return canon.cbytes(crypto.sign_obj(self.sk, {"as_of": self.sched.now, "issued": issued,
                                                          "passports": [self.passports["c2:" + h] for h in issued]}))
        if path.startswith("/tuf/"):
            return self.tuf.get(path[len("/tuf/"):])
        raise KeyError(path)

    def is_revoked_version(self, v):
        return v in self.revoked_v


def make_app(registry):
    """K4 HTTP app (starlette). Used through httpx.ASGITransport in http mode (no socket)."""
    from starlette.applications import Starlette
    from starlette.responses import Response
    from starlette.routing import Route

    async def get_any(request):
        path = "/" + request.path_params["rest"]
        try:
            body = registry.handle(path, dict(request.query_params))
        except KeyError:
            return Response(status_code=404)
        ctype = "application/json"
        return Response(content=body, media_type=ctype)

    async def post_judgment(request):
        try:
            e = registry.post_judgment(json.loads(await request.body()))
        except ValueError as exc:
            return Response(content=str(exc), status_code=403)
        return Response(content=canon.cbytes(e), media_type="application/json")

    return Starlette(routes=[Route("/judgment", post_judgment, methods=["POST"]),
                             Route("/{rest:path}", get_any, methods=["GET"])])
