# -*- coding: utf-8 -*-
"""E39 E39-4 (01_B12_사전등록.md v1, 0, 3-5, 7-3): witness schedule for the attainment of the Proposition 1 bound.

Only the workload script and the response delays are set; gate, registry, link timing and simulator decision code are
the existing bytes. Schedule (7-3): one definition v of a tool x0 is revoked at tau = (k - 1)L + 1; host 0 calls x0 once,
at registry tick t* = kL + d - 1 - theta (host clock kL + d - 1); every response gets delay 0 except responses whose
latest number at the send tick is >= k, which get delay d (on time, delta <= d). No random number is drawn."""


def witness_times(L, d, theta, k):
    tau = (k - 1) * L + 1
    t_star = k * L + d - 1 - theta
    return tau, t_star, L + d - theta - 2


def pick_tool(n_tools, version_at, tau, t_star):
    """First tool whose version is the same at tau and at t* (the revoked definition is the one the call uses)."""
    for x in range(n_tools):
        if version_at(x, tau) == version_at(x, t_star):
            return x, version_at(x, tau)
    raise RuntimeError("no tool with a stable version over [tau, t*]")


def sim_class(SimBase, k):
    """E26 simulator subclass: delay override only (send() notes the latest number at the send tick)."""

    class WitnessSim(SimBase):
        def send(self, h, chan, now, od):
            self.w_latest = self.cert_latest if chan == "cert" else self.ecrl_latest
            SimBase.send(self, h, chan, now, od)

        def delay(self, h, *a):
            return self.d if getattr(self, "w_latest", -1) >= k else 0
    return WitnessSim


def sim_workload(wl, n_tools, n_hosts, L, d, theta, k):
    tau, t_star, _b = witness_times(L, d, theta, k)

    def version_at(x, t):
        v = None
        for (tt, _s, vv) in wl["timeline"][x]:
            if tt <= t:
                v = vv
        return v
    x0, v0 = pick_tool(n_tools, version_at, tau, t_star)
    w = dict(wl)
    w["revs"] = [{"tau": tau, "tool": x0, "v": v0, "f": 1, "fix_v": None}]
    w["calls"] = [[(t_star, x0)]] + [[] for _ in range(n_hosts - 1)]
    return w, x0, v0


def impl_script(sc, L, d, theta, k):
    tau, t_star, _b = witness_times(L, d, theta, k)
    x0, v0 = pick_tool(sc.n_tools, sc.version_at, tau, t_star)
    sc.revocations = [{"i": 0, "tau": tau, "tool": x0, "v": v0, "f": 1, "fix_v": None}]
    sc.calls = [[(t_star, x0)]] + [[] for _ in range(sc.n_hosts - 1)]
    return sc, x0, v0


def link_class(LinkBase, k):
    """Implementation link subclass: draw_delay override only (no random draw)."""

    class WitnessLink(LinkBase):
        def draw_delay(self):
            reg = self.registry
            latest = max(len(reg.certs), len(reg.ecrls)) - 1
            return self.d if latest >= k else 0
    return WitnessLink
