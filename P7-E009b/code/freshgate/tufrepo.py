"""TUF repository side of the (b+) baseline, built with python-tuf 7.0.1 `tuf.api.metadata`
(design 6절 (b)/(b+) rows; tuf_spec 5.4-5.6; README E8-14).

Mapping of the B02 (b) model (P7-E002 README I-09) to TUF metadata:
  targets  = allow-list: one TargetFile per registered definition hash (path 'defs/<h>',
             sha256 = h). A revocation removes the path; a registration at pub + r adds it.
  snapshot = {targets.json: version}; re-signed whenever targets changes.
  timestamp= {snapshot.json: version, length, sha256}; re-signed at every epoch kL and whenever
             targets changes; expires = signing tick + L + d.
  Every change bumps the versions of the files it touches. Consistent snapshots
  (root.consistent_snapshot = true): <N>.snapshot.json, <M>.targets.json are kept forever.
Logical tick t is mapped to TUF time TUF_BASE + t seconds (TUF needs datetimes). Keys: one
Ed25519 key per top-level role, threshold 1, derived from the seed (deterministic bytes).
"""
import datetime

from securesystemslib.signer import CryptoSigner, SSlibKey
from tuf.api.metadata import Metadata, MetaFile, Root, Snapshot, TargetFile, Targets, Timestamp

from . import canon, crypto

TUF_BASE = datetime.datetime(2030, 1, 1, tzinfo=datetime.timezone.utc)
FAR = 10 ** 8


def tuf_time(t):
    return TUF_BASE + datetime.timedelta(seconds=t)


class TufRepo:
    def __init__(self, script, catalog, L, d, seed):
        self.L = L; self.d = d
        self.cat = catalog
        self.signers = {}
        root = Root(version=1, expires=tuf_time(FAR), consistent_snapshot=True)
        for role in ("root", "targets", "snapshot", "timestamp"):
            sk = crypto.derive_key("tuf-" + role, seed)
            signer = CryptoSigner(sk)
            self.signers[role] = signer
            root.add_key(SSlibKey.from_crypto(sk.public_key()), role)
        md = Metadata(root)
        md.sign(self.signers["root"])
        self.root_bytes = md.to_bytes()
        self.allowed = set(catalog.defs[v]["h"] for v in range(script.n_tools))
        self.tv = 0; self.sv = 0; self.tsv = 0
        self.targets_files = {}
        self.snapshot_files = {}
        self.timestamp_bytes = None
        self.ts_sign = None
        self._new_targets()
        self._new_snapshot()
        self._new_timestamp(0)

    def _new_targets(self):
        self.tv += 1
        tg = Targets(version=self.tv, expires=tuf_time(FAR))
        for h in sorted(self.allowed):
            v = self.cat.by_hash[h]
            n = len(canon.cbytes(canon.restrict(self.cat.defs[v]["tool"])))
            path = "defs/" + h
            tg.targets[path] = TargetFile(length=n, hashes={"sha256": h}, path=path)
        md = Metadata(tg)
        md.sign(self.signers["targets"])
        self.targets_files[self.tv] = md.to_bytes()

    def _new_snapshot(self):
        self.sv += 1
        b = self.targets_files[self.tv]
        sn = Snapshot(version=self.sv, expires=tuf_time(FAR),
                      meta={"targets.json": MetaFile(version=self.tv, length=len(b),
                                                     hashes={"sha256": canon.sha256_hex(b)})})
        md = Metadata(sn)
        md.sign(self.signers["snapshot"])
        self.snapshot_files[self.sv] = md.to_bytes()

    def _new_timestamp(self, now):
        self.tsv += 1
        b = self.snapshot_files[self.sv]
        ts = Timestamp(version=self.tsv, expires=tuf_time(now + self.L + self.d),
                       snapshot_meta=MetaFile(version=self.sv, length=len(b),
                                              hashes={"sha256": canon.sha256_hex(b)}))
        md = Metadata(ts)
        md.sign(self.signers["timestamp"])
        self.timestamp_bytes = md.to_bytes()
        self.ts_sign = now

    def change(self, now, add=None, remove=None):
        if add is not None:
            self.allowed.add(add)
        if remove is not None:
            self.allowed.discard(remove)
        self._new_targets()
        self._new_snapshot()
        self._new_timestamp(now)

    def resign_timestamp(self, now):
        self._new_timestamp(now)

    def get(self, name):
        if name == "timestamp.json":
            return self.timestamp_bytes
        if name == "root.json":
            return self.root_bytes
        num, role, _ext = name.split(".")
        if role == "snapshot":
            return self.snapshot_files[int(num)]
        if role == "targets":
            return self.targets_files[int(num)]
        raise KeyError(name)
