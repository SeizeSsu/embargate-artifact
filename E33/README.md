# E33 — Periodic re-fetch of tool lists behind host frameworks (main paper, Section V-I)

Run E33 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (continue: `--resume`; aggregation only: `--aggregate-only`).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E08/`, `../E14/`, `../E15/`, `../E19/`.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `checks.json`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E33 — cache-host mitigation 1: periodic upstream tools/list re-fetch by the CallGate (P_fix) proxy

- **Basis (only this)**: `01_B09_사전등록.md` v1 — 0절 (common rules, P0) · 2절 (E33) · 5–8절. Design summary `02_설계.md` "설계 v1.5". Decisions  (: π_L ∈ {600, 300, 150, 60} × 4 cells × seeds 1–30 + control + off regression = 1,640 runs) ·  (: decision hash = most recent definition known to the proxy, at every evaluation).
- **What**: E19 harness copy. The proxy sends `tools/list` to each of the 5 upstream servers at logical ticks j·π_L (j ≥ 1, t < T, class SEND) and decides every evaluation of a call on the later-recorded of {definition last delivered to the host, definition last re-fetched}. Gate rule (`EpochFixGate.evaluate`) unchanged. Nothing is sent to the host.
- **Reproduce** (in this folder, local copy outside the synced folder with the sibling folders listed below): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (continue: `--resume`; aggregation only: `--aggregate-only`).
- **Expected time** (record only, not a metric): smoke 18–24 s per run while another process used the CPU; B09 8절 estimate 5.5–7.7 h for 1,640 runs. Resource stop 462 min (`config.yaml` resource).
- **Environment**: `env.txt` (command output). Python 3.10.11. No install, no network (loopback only), no LLM call, cost 0.

## Parts and order (B09 2-4, fixed before the run)

| part | π_L | settings | cells | seeds | runs |
|---|---|---|---|---|---|
| main | 300 · 150 · 60 | openai-agents cache_on · langchain · pydantic-ai | G15 · G16 · D06m2 · D16m2 | 1–30 | 1,080 |
| period (reported only) | 600 | same 3 | 4 | 1–30 | 360 |
| control | 300 | openai-agents default | 4 | 1–30 | 120 |
| regress R-33 | off | 4 settings | 4 | 1–5 | 80 |

Order: π_L 300 → 150 → 60 → 600, inside each: seed → cell → setting; then control; then regress. Parallelism 1. Cells, constants, workload and drive hosts are the E19 values (`config.yaml`; drive hosts recomputed by the E19 rule and checked equal to `E19/drive_hosts.csv` at every start).

## Pre-run checks P0 (B09 0절) — done before the first run

| item | source lines read | result |
|---|---|---|
| P0-1 | `E15/code/freshgate/synth_proc.py` 28–32: `on_list_tools` reads `_meta[NOW_META]` and returns `Catalog.served_tools(j, t)` (= `script.version_at(x, t)` per tool, `catalog.py` 123–130). The only state it changes is the counter `STATE["lists"]` (29), which only `freshgate/reset` returns (42) and the proxy ignores (`proxy.py` on_reset). | Definition at the forwarded logical time; read-only for definitions. Repeated lists do not change server state. |
| P0-2 | `E19/run.py` 526–533 (`n1_with`): over calls with final verdict ALLOW, v = version, if v is revoked (`tau[v]` from registry judge rows) and `tau[v] <= at`, take max(at − tau[v]); `N1_calltime` uses v = `sc.version_at(x, t)` (version served at the call tick, line 516). | Same formula as B09 2-5 aux_call. Kept as column `aux_gate_N1_run`. aux_dec uses the same formula with v = `version_at(x, at)` (decision tick). |
| P0-3 | `code/e009/shim.py` 85–86 starts the proxy as `python -B -m freshgate.proxy --servers 5`; `drive_one.py` 116 sends `freshgate/advance {t: t_k, cls: 5, n_calls: k−1}` before call k and 125 `{t: 10^12, cls: 99}` at the end. E19 `ProxyState.advance` (proxy 118–126) ran `fn(*args)` without awaiting. | Re-fetch handler fixed at `ProxyState.refetch` (async) scheduled in `ProxyState.reset` as class SEND events; `advance` awaits a handler's awaitable result before `flush` (allowed change, `proxy.py` only). Runs before the CALL class of the same tick. |
| P0-7 | `python -m pip freeze` of `../E08/_env/venv` and `venv_lc` (junctions to the E19 local venvs made under ) vs `E08/env/pip_freeze_venv.txt` · `pip_freeze_venv_lc.txt` | 72 and 54 lines, sorted diff 0 and 0. No package installed for this run. |

P0-4–P0-6 are for E34 / E35 and are not part of this run.

## Implementation choices (not fixed by the registration; decided before the run)

- K33-1 Off = the E19 code path: the `freshgate/reset` payload has no `refetch_period`, no evaluation wrapper is installed and the `freshgate/log` payload has no extra keys. R-33 checks this.
- K33-2 Decision hash per call for h_override (I-33-1) = the hash of the call's last evaluation (the proxy logs `[idx, t, h, source]` per evaluation in the `freshgate/log` payload key `dech`, not in the K8 rows). For timeout rejections no evaluation happens at the timeout; the last evaluation hash is used (it does not change a timeout verdict). Off: the call row h (= E19 `v_sent`).
- K33-3 The evaluation wrapper is an instance attribute on the gate object set in `proxy.py` (`gate.evaluate = wrapper(original bound method)`); `core.py` and `e015.py` are byte copies.
- K33-4 Re-fetch does not trigger a re-evaluation of held calls; it only changes the hash used at later evaluations (gate rule unchanged, B09 2-3).
- K33-5 refetch_bytes = length in UTF-8 bytes of `json.dumps(ListToolsResult.model_dump(mode="json", by_alias=True, exclude_none=True), separators=(",", ":"))` per upstream response, summed.
- K33-6 refetch_changed = per re-fetch tick and tool name, 1 if the re-fetched hash differs from the decision hash the proxy would have used for that name just before the update; names with no earlier hash are not counted.
- K33-7 N2 (gate side, B02 5절 definition): calls with t ≥ warm (300); normal = decision-hash version not revoked at the call tick; error = verdict ≠ ALLOW or decided later than t + Δ. The simulator's `normal_err / normal` of the main-criterion sub-run is kept beside it (`ref_N2_*`).
- K33-8 I-33-2 expected value = 5 × ⌊(T − 1)/π_L⌋ = number of ticks j·π_L with j ≥ 1 and j·π_L < T (E33-1 rule): 45 (600) · 95 (300) · 195 (150) · 495 (60). The registration writes the form "5 × ⌈(T − 1)/π_L⌉" with `[확인 필요: j ≥ 1, t < T 경계]`; that form gives 50 · 100 · 200 · 500, i.e. it also counts j = 0. The check follows the E33-1 rule; this note was written before the run.
- K33-9 I-33-3 reference for every seed 1–30 = E19 `results_recount.csv` registry_requests_host of the same (seed, cell, setting), rep 1, first attempt.
- K33-10 Smoke (temporary folder, D16m2 seed 1, π_L 300 and off, openai-agents cache_on and default, framework check skipped): code path only, numbers discarded. No code change after the smoke.

## Files copied (local copy `<home>\p7_e033_local\실험\`)

`E33/code/` = `E19/code/` (e009 3 files, freshgate 20 files); only `code/freshgate/proxy.py` changed (E19 13ebd82bf703… → c76465eb7c99…, diff `proxy_py_vs_E019.diff`). `sims/sim_e019.py` = E19 (40cf8e0c9734…). Inputs: `E15/code/freshgate` (source check), `E14/config.yaml`, `E19/{results_recount.csv, drive_hosts.csv, code/freshgate/proxy.py}`, `E08/env/pip_freeze_venv*.txt`. sha256 list `local_copy_sha256.txt`. `[withheld run]/` was not copied, opened or listed.

## Run record (2026-12-10)

- Started 11:14:17 (framework check pre), main loop 11:17:00–18:03:12 (406.2 min, record only), aggregation 18:05:04 (`log.txt`). A separate reproduction process (8 workers) used the CPU during the first part of the run; this is recorded for information only, because the run uses only the logical clock.
- run.py sha256 c2a8d814cd98…, config.yaml b534e30485b6… (`log.txt` header). No code change after the smoke.
- Accounting: 1,640 planned → 1,640 first attempts ok, 0 failed, 0 retries, 0 not run, no resource stop (`verdict.md`).
- Harness: R-33 80/80 equal, I-33-1 1,640/1,640, I-33-2 1,640/1,640 → VALID. Framework code change 0/0 (`checks.json`).
- Verdict: `h12.csv` (valid, H12, X), `met.csv`, `verdict.md`. Table E33 = `summary.csv`.

## Output files

| file | content |
|---|---|
| `log.txt` · `stdout_run.txt` · `stderr_run.txt` | progress log (one line per run) and raw stdout/stderr |
| `results.csv` | one row per (π_L, seed, cell, setting, attempt) |
| `summary.csv` | Table E33: one row per (part, π_L, setting, cell) |
| `met.csv` · `h12.csv` · `verdict.md` | MET(π_L), H12, X (generated) |
| `r33_check.csv` · `invariants.csv` · `i333_check.csv` · `checks.json` · `framework_pre.json` · `framework_post.json` | R-33, I-33-1/2, I-33-3, framework code check |
| `parts/<run>/` · `logs_sha256.txt` | per-run spec, driver output, traffic (gzip), result, detail (decision hashes, re-fetch records), projection |
| `proxy_py_vs_E019.diff` · `local_copy_sha256.txt` (columns: local sha256, original sha256, same/DIFF, path) | changed lines and copy check |
