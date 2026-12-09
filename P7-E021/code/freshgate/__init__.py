"""freshgate -- P7-E008 implementation of the definition-level revocation call gate.

Design: 연구/P7_MCP도구신선도/02_설계.md v1.1, 4-2 (protocol), 4-3 (Alg.1-4), 4-6 (K1-K8).
Modules:
  canon      JCS-style canonical JSON and the definition hash h (Alg.4, README E8-03/E8-04)
  sched      logical clock + discrete-event scheduler (K7 clock injection, README E8-06)
  link       delay-injecting transport wrapper R -> H (K7, README E8-07)
  crypto     Ed25519 helpers (K4)
  script     B02 workload / script generator (K7, same seeds as B02)
  registry   K4 registry prototype (log, epoch certificates, status, CRL, passports, TUF repo, HTTP app)
  core       K1 decision core: HostSync (Alg.2) + CallGate (Alg.3) for P / P_od / P_q
  baselines  K5 baselines (a) (b+) (c2) (d)
  evlog      K8 jsonl event log and metrics computed from the log only
  servers    K6 synthetic mutating server + definition shim in front of official reference servers
  session    K2 GatedClientSession (wraps mcp.ClientSession)
  proxy      K3 transparent stdio proxy
  harness    K7 replay harness (direct / sdk / proxy modes)
No wall-clock value is used by any decision or metric.
"""
__version__ = "0.1.0"
