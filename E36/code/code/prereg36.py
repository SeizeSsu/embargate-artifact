# -*- coding: utf-8 -*-
"""E36 allowed change E36-2 (01_B10_사전등록.md v1, 4-2): registry whose log starts with |Rev_0| pre-loaded
REVOKE_DEF entries (seq 1..|Rev_0|, target = pre-loaded hash, t_judged 0, 0절). The (e) CRL set starts with the same
hashes. Subclass of the freshgate registry.Registry that is on sys.path (E34 copy for parts O / V-O, E18 implementation
copy for V-S); registry.py itself is not edited. rev0 = 0 -> registry.Registry unchanged."""
from freshgate.registry import Registry


def make_pre_registry(rev0, pre_entries):
    if rev0 == 0:
        return Registry

    class PreRegistry(Registry):
        def __init__(self, *a, **k):
            Registry.__init__(self, *a, **k)
            self.entries = [dict(e) for e in pre_entries]
            if "ecrl" in self.f:
                self.ecrl_h = set(e["target"] for e in pre_entries)
    PreRegistry.REV0 = rev0
    return PreRegistry
