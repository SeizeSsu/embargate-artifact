# -*- coding: utf-8 -*-
"""E39 E39-2 (01_B12_사전등록.md v1, 0): observation-only wrappers of the (e) path. Same practice as E36i-4: subclasses
that record, then call the parent method unchanged. No decision, delay draw, query or event-scheduling code is redefined.

Per response the record holds: run key (by the driver), host, request kind, send tick, arrival tick, response list number
K, requester k_H at send (have), k_H before / after processing at arrival, and whether the response was applied.

  make_sim_trace(ObsSim36)  part S': simulator (sim_e018 ObsSim + E36 ObsSim36). send() records (h, c, t_send, K, have);
                            arr_ecrl() pairs the arrival with its request by (host, od, K) and records (t, pre, post).
  E039Link / EcrlGate39     part O': implementation (E036Link / EcrlGate36). The gate notes its k_H right before it sends;
                            the link appends (have, ...) to its E36 record and wraps the response callback to note the
                            arrival order and the gate's k_H before / after (the wrapped callback runs at the same event).
"""


def make_sim_trace(base):
    class Trace39(base):
        def __init__(self, *a, **k):
            base.__init__(self, *a, **k)
            self.t39_req = []          # [h, c, t_send, K, have, arr_index]
            self.t39_arr = []          # (req_index, t_arr, pre, post)
            self.t39_pend = {}
            self.t39_ambig = 0

        def send(self, h, chan, now, od):
            if chan == "ecrl":
                K = self.ecrl_latest
                key = (h, bool(od), K)
                lst = self.t39_pend.setdefault(key, [])
                if lst:
                    self.t39_ambig += 1
                lst.append(len(self.t39_req))
                self.t39_req.append([h, 5 if od else 4, now, K, self.H[h].ek, None])
            base.send(self, h, chan, now, od)

        def arr_ecrl(self, now, h, od, k, clist):
            lst = self.t39_pend.get((h, bool(od), k))
            idx = lst.pop(0) if lst else None
            pre = self.H[h].ek
            base.arr_ecrl(self, now, h, od, k, clist)
            post = self.H[h].ek
            if idx is None:
                self.t39_ambig += 1000000          # unmatched arrival (must not happen)
            else:
                self.t39_req[idx][5] = len(self.t39_arr)
            self.t39_arr.append((idx, now, pre, post))
    return Trace39


def make_impl_classes(e036h):
    """Part O': subclasses of e036h.E036Link and e036h.EcrlGate36 (the module objects are passed in; files unchanged)."""
    base_link = e036h.E036Link
    base_gate = e036h.EcrlGate36

    class E039Link(base_link):
        def __init__(self, *a, **k):
            base_link.__init__(self, *a, **k)
            self.t39_have = None           # set by the gate right before it sends
            self.t39_proc = None           # set by the gate while it processes a response
            self.t39_order = 0             # arrival counter of this host

        def send(self, path, params, cb):
            have = self.t39_have
            self.t39_have = None
            box = []

            def cb39(b):
                self.t39_proc = None
                r = cb(b)
                box.append((self.sched.now, self.t39_order, self.t39_proc))
                self.t39_order += 1
                return r
            delta = base_link.send(self, path, params, cb39)
            self.rec[-1].append(have)      # rec[7] = have (None for non-list requests)
            self.rec[-1].append(box)       # rec[8] = [(t_arr, order, (pre, post, deny) or None)] once delivered
            return delta

    class EcrlGate39(base_gate):
        def _send_ecrl(self, hold):
            self.link.base.t39_have = self.ek
            base_gate._send_ecrl(self, hold)

        def _on_ecrl(self, body, hold):
            pre = self.ek
            base_gate._on_ecrl(self, body, hold)
            self.link.base.t39_proc = (pre, self.ek, self.deny)

    def make_gate39(method, host, cell, consts, gs, view, log, pk, st, gen, omega, ckpt_path):
        if method != "e":
            raise ValueError("part O' runs the (e) conditions only")
        g = EcrlGate39(host, cell, consts, gs, view, log, pk, "e")
        g.obs_init(st, gen)
        return g

    return E039Link, EcrlGate39, make_gate39
