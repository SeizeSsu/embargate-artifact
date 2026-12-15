# -*- coding: utf-8 -*-
"""E43 observer-only wrapper around the unmodified E18 sims/sim_e018.py (class ObsSim).

finalize() is called exactly once per call, at its final decision. The wrapper calls the original first and then
records the hold time of each legitimate call that the base false-block rate counts (call tick >= warm-up).
It draws no random numbers, schedules no events and changes no simulator state.
Hold time = decision tick - call tick for a call that entered the hold queue, 0 for a call decided on arrival.
"""


def make_observer(base):
    class HoldObs(base):
        def __init__(self, *a, **k):
            base.__init__(self, *a, **k)
            self.y_hold = []          # (hold ticks, counted as an error by the base metric)

        def finalize(self, h, ci, now, dec, reason):
            before = self.m_err
            base.finalize(self, h, ci, now, dec, reason)
            c = self.calls[h][ci]
            if c["t"] >= self.warm and c["normal"]:
                self.y_hold.append((now - c["t"] if c.get("entered_hold") else 0, self.m_err - before))
    return HoldObs


def hold_counts(y_hold, taus):
    """Per tau: gt = legitimate calls with hold > tau; both = those that the base metric already counts as errors."""
    out = {}
    for tau in taus:
        out["hold_gt_%d" % tau] = sum(1 for hl, _e in y_hold if hl > tau)
        out["hold_gt_and_err_%d" % tau] = sum(1 for hl, e in y_hold if hl > tau and e)
    return out
