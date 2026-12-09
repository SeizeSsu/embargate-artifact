"""Replay script (K7): the B02 workload generator re-written from the pre-registration text
(01_B02_사전등록.md 4절 · P7-E002 README I-01, I-04), same seeds (design 7절 '대본 시드 1-30').

Draw order from random.Random(seed): 20 updates (time, tool) -> 4 revocation times -> 4 fix delays f
-> revocation targets in chronological order (uniform over tools whose current version is not
revoked) -> calls of host 0..9 (interval max(1, ceil(Exp(mean g))), tool uniform).
Chronological processing: revocations before publications at the same tick; publications at the
same tick in scheduling order (README E8-02). run.py checks that this script equals the
simulator's gen_workload output for every (seed, g) used (column script_equal).
"""
import bisect
import heapq
import math
import random


class Script:
    def __init__(self, seed, W, g, n_servers=5, tools_per_server=4, n_hosts=10):
        self.seed = seed
        self.g = g
        self.T = W["T"]
        self.n_servers = n_servers
        self.tps = tools_per_server
        self.n_tools = n_servers * tools_per_server
        self.n_hosts = n_hosts
        rng = random.Random(seed)
        nt = self.n_tools
        ups = []
        for _ in range(W["n_updates"]):
            u = rng.randint(W["upd_lo"], W["upd_hi"])
            x = rng.randrange(nt)
            ups.append((u, x))
        taus = [rng.randint(W["rev_lo"], W["rev_hi"]) for _ in range(W["n_revocations"])]
        fs = [rng.randint(W["f_lo"], W["f_hi"]) for _ in range(W["n_revocations"])]

        self.versions = [{"tool": x, "kind": "initial", "pub": 0, "rev": None} for x in range(nt)]
        self.timeline = [[(0, x)] for x in range(nt)]      # per tool: (pub time, version id), chronological
        current = list(range(nt))
        revoked = set()
        self.revocations = [None] * len(taus)
        pq = []
        n = 0
        for (u, x) in ups:
            pq.append((u, 1, n, "pub", x, None)); n += 1
        for i, tau in enumerate(taus):
            pq.append((tau, 0, n, "revoke", i, None)); n += 1
        heapq.heapify(pq)
        while pq:
            t, _p, _n, kind, a, b = heapq.heappop(pq)
            if kind == "revoke":
                cand = [x for x in range(nt) if current[x] not in revoked]
                x = rng.choice(cand)
                v = current[x]
                revoked.add(v)
                self.revocations[a] = {"i": a, "tau": t, "tool": x, "v": v, "f": fs[a], "fix_v": None}
                heapq.heappush(pq, (t + fs[a], 1, n, "fix", x, a)); n += 1
            else:
                v = len(self.versions)
                self.versions.append({"tool": a, "kind": "update" if kind == "pub" else "fix", "pub": t, "rev": b})
                self.timeline[a].append((t, v))
                current[a] = v
                if kind == "fix":
                    self.revocations[b]["fix_v"] = v
        self._tl_times = [[tt for (tt, _v) in tl] for tl in self.timeline]
        self.calls = []
        for _h in range(n_hosts):
            t = 0
            lst = []
            while True:
                t += max(1, math.ceil(rng.expovariate(1.0 / g)))
                if t >= self.T:
                    break
                lst.append((t, rng.randrange(nt)))
            self.calls.append(lst)

    def version_at(self, x, t):
        i = bisect.bisect_right(self._tl_times[x], t) - 1
        return self.timeline[x][i][1]

    def server_of(self, x):
        return x // self.tps

    def same_as_sim(self, wl):
        """Compare with the simulator's gen_workload dict (vers, timeline, revs, calls)."""
        if len(wl["vers"]) != len(self.versions):
            return False
        for a, b in zip(wl["vers"], self.versions):
            if (a["tool"], a["kind"], a["pub"], a["rev"]) != (b["tool"], b["kind"], b["pub"], b["rev"]):
                return False
        for a, b in zip(wl["revs"], self.revocations):
            if (a["tau"], a["tool"], a["v"], a["f"], a["fix_v"]) != (b["tau"], b["tool"], b["v"], b["f"], b["fix_v"]):
                return False
        for tl_a, tl_b in zip(wl["timeline"], self.timeline):
            if [(t, v) for (t, _s, v) in tl_a] != tl_b:
                return False
        return [list(map(tuple, c)) for c in wl["calls"]] == [list(map(tuple, c)) for c in self.calls]
