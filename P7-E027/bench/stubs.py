"""P7-E027 stubs (01_B07_사전등록.md v1, 3-2절): NullLog, StubLink, fixed-time Scheduler.

RecLog is used only by the K-C1 functional checks (never inside a timed block).
"""
from freshgate import sched as S


class NullLog:
    """Event log whose ev() does nothing (3-2절)."""

    def ev(self, _ev, **kw):
        pass


class RecLog:
    """K-C1 only: records events so verdicts can be checked."""

    def __init__(self):
        self.rows = []

    def ev(self, _ev, **kw):
        d = {"ev": _ev}
        d.update(kw)
        self.rows.append(d)


class StubLink:
    """send() takes the arguments and schedules no response (3-2절)."""

    def send(self, path, params, cb):
        return 0


def fixed_scheduler(now):
    """sched.Scheduler with clock.now set (3-4절: now = 3000)."""
    s = S.Scheduler()
    s.clock.now = now
    return s
