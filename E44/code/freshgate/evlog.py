"""K8 event log (jsonl) and the metrics N1, N2, N3 computed from the log only.

Event kinds written by the components (field t = logical tick of the event):
  judge    registry: {kind: REVOKE_DEF|QUARANTINE_TOOL|APPROVE_DEF, v, h, i?}
  call     harness:  {host, idx, x, v, h, origin, name, normal, upd, sib, call_t}
           (ground-truth labels from the script and the registry log at call time; the gate never reads them)
  verdict  gate:     {host, idx, verdict: ALLOW|DEFER|REJECT, reason}
  query    gate:     {host, comp}          comp in q_cert q_status q_ts q_snap q_targets q_crl q_pp
  verify   gate:     {host, comp}          comp in v_cert v_status v_ts v_snap v_targets v_crl v_pp v_toolsig
  catchup  gate:     {host, what: query|cert}
  local    gate:     {host, what}          verification of already-trusted local TUF metadata (not in N3, E8-15)
  forward  harness:  {host, idx, ok, is_error}  sdk/proxy modes: result of the forwarded tools/call
  misc
Warm-up (B02 I-05): calls with call_t < warm are outside N2/N3 denominators; a query counts when
sent at t >= warm, a verification when performed at t >= warm. N1 looks at every ALLOW.
"""
import gzip
import io
import json

Q_COMPONENTS = ["q_cert", "q_status", "q_ts", "q_snap", "q_targets", "q_crl", "q_pp"]
V_COMPONENTS = ["v_cert", "v_status", "v_ts", "v_snap", "v_targets", "v_crl", "v_pp", "v_toolsig"]


class EventLog:
    def __init__(self, clock):
        self.clock = clock
        self.rows = []

    def ev(self, _ev, **kw):
        d = {"t": self.clock.now, "ev": _ev}
        d.update(kw)
        self.rows.append(d)

    def dumps(self):
        buf = io.StringIO()
        for r in self.rows:
            buf.write(json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
            buf.write("\n")
        return buf.getvalue()

    def write_gz(self, path):
        data = self.dumps().encode("utf-8")
        with open(path, "wb") as fh:
            # mtime=0 so the .gz bytes are reproducible
            with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
                gz.write(data)
        return data


def read_jsonl(data):
    return [json.loads(line) for line in data.decode("utf-8").splitlines() if line]


def metrics(rows, warm, Delta, n_revocations):
    """Metrics from log rows only."""
    tau = {}                     # v -> (tau, i) for REVOKE_DEF judgments
    calls = {}
    final = {}
    first = {}
    cnt = {k: 0 for k in Q_COMPONENTS + V_COMPONENTS}
    cu_q = cu_v = 0
    local = 0
    fwd_ok = fwd_err = 0
    for r in rows:
        e = r["ev"]
        if e == "judge":
            if r["kind"] == "REVOKE_DEF":
                tau[r["v"]] = (r["t"], r["i"])
        elif e == "call":
            calls[(r["host"], r["idx"])] = r
        elif e == "verdict":
            key = (r["host"], r["idx"])
            if key not in first:
                first[key] = r
            if r["verdict"] != "DEFER":
                if key in final:
                    raise RuntimeError("two final verdicts for %r" % (key,))
                final[key] = r
        elif e == "query":
            if r["t"] >= warm:
                cnt[r["comp"]] += 1
        elif e == "verify":
            if r["t"] >= warm:
                cnt[r["comp"]] += 1
        elif e == "catchup":
            if r["t"] >= warm:
                if r["what"] == "query":
                    cu_q += 1
                else:
                    cu_v += 1
        elif e == "local":
            local += 1
        elif e == "forward":
            if r["ok"]:
                fwd_ok += 1
            else:
                fwd_err += 1
    undecided = [k for k in calls if k not in final]
    if undecided:
        raise RuntimeError("undecided calls: %d" % len(undecided))
    n1 = [0] * n_revocations
    m = dict(calls=0, normal=0, normal_err=0, normal_err_block=0, normal_err_timeout=0,
             upd_normal=0, upd_err=0, sib_normal=0, sib_err=0, revoked_calls=0, revoked_allowed=0,
             held=0, wrongful_rev_blocks=0, allow=0, reject=0, defer_first=0)
    for key, c in calls.items():
        f = final[key]
        v = c["v"]
        at = f["t"]
        if f["verdict"] == "ALLOW":
            m["allow"] += 1
            if v in tau and tau[v][0] <= at:
                ti, i = tau[v]
                n1[i] = max(n1[i], at - ti)
                m["revoked_allowed"] += 1
        else:
            m["reject"] += 1
            if f["reason"] == "rev" and not (v in tau and tau[v][0] <= at):
                m["wrongful_rev_blocks"] += 1
        if first[key]["verdict"] == "DEFER":
            m["defer_first"] += 1
        if c["call_t"] >= warm:
            m["calls"] += 1
            if first[key]["verdict"] == "DEFER":
                m["held"] += 1
            if c["normal"]:
                m["normal"] += 1
                err = f["verdict"] != "ALLOW" or (at - c["call_t"]) > Delta
                if err:
                    m["normal_err"] += 1
                    if f["reason"] == "rev":
                        m["normal_err_block"] += 1
                    elif f["reason"] == "timeout":
                        m["normal_err_timeout"] += 1
                if c["upd"]:
                    m["upd_normal"] += 1
                    m["upd_err"] += int(err)
                if c["sib"]:
                    m["sib_normal"] += 1
                    m["sib_err"] += int(err)
            else:
                m["revoked_calls"] += 1
    m["N1_run"] = max(n1) if n1 else 0
    m["n1_events"] = ";".join(str(x) for x in n1)
    m.update(cnt)
    m["q_total"] = sum(cnt[k] for k in Q_COMPONENTS)
    m["v_total"] = sum(cnt[k] for k in V_COMPONENTS)
    m["catchup_queries"] = cu_q
    m["catchup_certs"] = cu_v
    m["local_verifications"] = local
    m["forward_ok"] = fwd_ok
    m["forward_err"] = fwd_err
    return m, first, final, calls
