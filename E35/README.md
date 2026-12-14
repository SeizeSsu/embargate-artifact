# E35 — Round trip through the proxy (main paper, Section V-E)

Run E35 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (harness check only: `--smoke`; recompute csv files from `blocks/*.json`: `--aggregate-only`).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E35 — per-call wall-clock round trip of tools/call through the proxy (descriptive measurement)

- **Basis (only this)**: `01_B09_사전등록.md` v1 — 0절 (common rules, P0) · 4절 (E35) · 7절 (reproduction). Design summary `02_설계.md` "설계 v1.5". Decision  (mcp SDK `ClientSession`, stdio, environment recorded only — no core pinning, no clock fixing, no service stop, no reboot).
- **What**: three conditions, 10 rounds, one block per condition per round (30 blocks). Block = new process set (client, server side) → `initialize` → one `tools/list` → 200 warm-up calls (discarded) → 2,000 measured calls → exit. One call = `time.perf_counter_ns()` right before and right after `await session.call_tool(...)` in the client process. Sequential calls, no wait between calls. Per condition 20,000 measured calls.

| condition | path |
|---|---|
| D | client → one synthetic server (`freshgate.synth_proc --server 0`, stdio) — no proxy |
| PT | client → proxy, relay only (gate not called, call treated as ALLOW) → 5 synthetic servers |
| PG | client → proxy with the P_fix gate on the ALLOW path → 5 synthetic servers |

- **Reproduce** (in this folder): `PYTHONUTF8=1 <home>/p7_e019_local/venv/Scripts/python.exe -B run.py --config config.yaml` (harness check only: `--smoke`, writes to `smoke/`; recompute csv files from `blocks/*.json`: `--aggregate-only`).
- **Expected time** (record only): smoke blocks 3.5 s (D) and about 10 s (PT, PG) for 220 calls; full run about 10–15 min including the 5 s load sample before each block. Registration estimate 10–30 min; resource stop 30 min (`config.yaml` resource).
- **Environment**: `env.txt` (command output before and after the measurement). Python 3.10.11. No install, no network (local stdio pipes only), cost 0. Run from a local copy outside the synced folder.
- **Statistics** (4-4): nearest-rank p50 · p95 · p99 of the 20,000 pooled measured calls per condition, min, max, range of the 10 block p50s; overheads PG − D · PT − D · PG − PT of p50 · p95 · p99 with a block bootstrap 95% interval (10 blocks per condition drawn with replacement, 10,000 replicates, `random.Random(20261209)`, nearest-rank 2.5 / 97.5). No test, no p-value, no ranking statement. No outlier removal.

## Pre-run checks P0 (B09 0절)

| item | what was read | result |
|---|---|---|
| P0-6 | Argument rule: E19 `code/e009/drive_one.py` `_args` (string property → `"k<k>-v<version>"`), E19 README P0 ① (`synthetic_profile`: property `x`, required `["x"]`). Result body: `code/freshgate/synth_proc.py` 34–36 (`CallToolResult` with one `TextContent` `"ok <upstream name>"`). Measured in the smoke run (`smoke/blocks/*.json`). | Tool = first tool of synthetic-0 (`probe_0`; through the proxy `synthetic-0__probe_0`), definition at logical time 61 = initial version → argument `{"x": "k1-vinit"}` = **16 bytes** (compact JSON). Result body (`model_dump(mode="json", by_alias=True, exclude_none=True)`, compact JSON) = **89 bytes**, same in D, PT and PG. Fixed for all calls. |
| P0-7 | `python -m pip freeze` of the venv `<home>/p7_e019_local/venv` (the E08 venv recreated for the E19 local copy) vs `E08/env/pip_freeze_venv.txt` (copy in `inputs/`) | 72 lines each, sorted diff 0. No package installed. |

P0-1–P0-5 belong to E33 / E34.

## Gate state for PG (4-2)

`freshgate/reset` {method P_fix, cell G15 = L 300 · d 60 · g 60 · r 300 · p_late 0, consts T 6000 · Δ 360 · ρ 30, seed 1, host 0, workload = E19 values} → `freshgate/advance {t: 61, cls: 5, n_calls: 0}` (= d + 1; certificate 0 fetched at tick 0 and applied, k*(61) = 0) → the logical clock is not moved during the block. So every call is ALLOW without a registry request. PT gets the same reset and advance; only the gate call is skipped. D gets `freshgate/reset {seed 1, W, g 60}` on its single server (needed to build the tool catalogue) and the same `tools/list` time 61.

## Code (sha256 in `local_copy_sha256.txt` and in the `log.txt` header)

- `code/freshgate/` = 20 files: 19 byte copies of `E15/code/freshgate` and `proxy.py` = byte copy of `E19/code/freshgate/proxy.py` (13ebd82bf703…, includes `assign_call_idx`). Copied from the E33 local copy; each file checked equal to that copy and to the original sha256 recorded in the E33 copy table. No file changed.
- `code/e035proxy.py`: launcher of `freshgate.proxy.main()`. Allowed change E35-1 (one relay-only flag) is placed here so that `proxy.py` stays byte-identical: with `--relay-only 1` (PT) the gate object's `submit` is replaced after each reset by a function that reports ALLOW without evaluating; every other line of the call path is the same code as PG. `--relay-only 0` (PG) changes nothing.
- `code/block.py`: one block (client side, mcp `ClientSession` 2.3.0 over `stdio_client`).
- `run.py`: order, load samples, blocks, re-runs, environment record, aggregation. `env_capture.ps1`: environment commands.

## Implementation choices (not fixed by the registration; decided before the main run)

- K35-1 Relay-only flag in the launcher, not in `proxy.py` (see Code). Same effect as a flag in `proxy.py`: `gate.submit` is skipped and the call is ALLOW.
- K35-2 Argument `k` fixed to 1 so that the payload has one fixed size (P0-6); the version label is read from the listed description as in `drive_one.py`.
- K35-3 err = exception, `isError` true, or a result other than one text item `"ok probe_0"` (measured calls only). A call that raises is still timed and counted as err.
- K35-4 reg_req_meas = proxy `counts["registry_requests"]` after the block minus the value read just before the warm-up (`freshgate/log`), so it covers warm-up + measurement (a superset of the measurement interval). Cross-check: gate `query` log rows written after the first measured call row (`query_rows_meas`). verdict_mix = gate `verdict` rows with call index ≥ 200 (measured calls).
- K35-5 Order: `rng = random.Random(20261209)`; for each round `o = ["D", "PT", "PG"]; rng.shuffle(o)` (`block_order.csv`).
- K35-6 Load sample: `Get-Counter '\Processor(_Total)\% Processor Time' -SampleInterval 1 -MaxSamples 5` in a separate PowerShell process right before each block (not during the block). Values in `blocks.csv`.
- K35-7 Re-run rule (4-5): blocks with err > 0 or a failed client are run once more after all 30 blocks, in block order; the re-run is the main value (`primary = 1`), the first attempt stays in `results.csv` / `blocks.csv` with `primary = 0`. A PG block with reg_req_meas > 0, query rows in the measurement, or a non-ALLOW verdict stops the run as a harness defect (invalid; fix and re-run everything).
- K35-8 Bootstrap interval bounds: nearest rank 250 and 9,750 of the 10,000 sorted replicate differences.
- K35-9 Smoke (`smoke/`, 1 round, warm-up 20 + measured 200): harness check only; its numbers are not results. After the smoke, only the output decoding of the PowerShell calls in `run.py` was changed (before the smoke completed); no measurement code changed after the smoke.

## Output files

| file | content |
|---|---|
| `log.txt` | progress log with file sha256 header, one line per block, start and end time |
| `env.txt` | environment before and after (command output) |
| `block_order.csv` | block id, round, position, condition |
| `blocks/` | raw block JSON (latencies in ns, errors, proxy counts, verdict mix, load) and child stderr |
| `results.csv` | one row per measured call: block, round, position, condition, attempt, primary, call index, lat_ns, err |
| `blocks.csv` | one row per block attempt: p50 · p95 · p99 · min · max (µs), err, load, reg_req_meas, verdict mix |
| `summary.csv` | one row per condition: p50 · p95 · p99 · min · max, block p50 range, err, reg_req_meas, verdict mix, load |
| `overhead.csv` | PG − D · PT − D · PG − PT for p50 · p95 · p99 with bootstrap 95% interval |
| `local_copy_sha256.txt` | local sha256, original sha256 (E33 copy table), same/DIFF, path |
| `smoke/` | harness check (not results) |

## Run record

- 2026-12-10. Smoke 19:50:44–19:51:32 (`smoke/log.txt`). Main run 19:52:54–20:02:10, measurement loop 8.9 min (`log.txt`).
- Background before the main run (recorded, not a metric): the file-sync client was stopped at 19:52:45 (a normal close request at 19:52:26 was refused by its helper processes, so it was ended by `taskkill /F /T`) and started again at 20:02:18 after the run. Other user processes and scheduled tasks were left as they were; six `pythonw.exe` automation processes of another project were running (`env.txt` process list). Power plan, services and clocks were not changed (`env.txt`: power plan "최고의 성능" before and after).
- run.py sha256 6978a42cdd63…, config.yaml fab918c31eff…, block.py 9460b55cf4be…, e035proxy.py 678d155349cd… (full values in the `log.txt` header).
- Accounting: 30 blocks planned → 30 run, 0 failed, err 0 in every block, 0 re-runs, 0 not run, no resource stop. PG: reg_req_meas 0 and 2,000/2,000 ALLOW in every block → no harness defect (valid).
- Results: `summary.csv` · `overhead.csv` · `blocks.csv`.
