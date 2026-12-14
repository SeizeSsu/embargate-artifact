# E38 — Round trips with concurrent calls (main paper, Section V-E)

Run E38 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): after the E37 P0 phase has written `../E37/kappa_decision.json`: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml --calibrate`, then `--smoke`, then `python -B run.py --config config.yaml` (`--repro`, `--aggregate-only`).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E37/`.
- **Main output files**: `results.csv`, `summary.csv`, `hypotheses.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E38 — round trip of tools/call with C concurrent calls in one session, and the wall-clock gate with registry traffic

- **Basis (only this)**: `01_B11_사전등록.md` v1 (commit ac64f48a) — 0절 (common rules, code E38-1 · E38-2, P0) · 3-2절 · 4-2절 · 5-1절 (H21) · 5-2절 · 6절 (I-38-1 · I-38-2) · 7-1절 (table S11b). Decisions  ·  ·  (decision log rows ,).
- **What**: 4 conditions × C ∈ {1, 4, 16} × 5 rounds = 60 blocks; block = new process set → `initialize` → one `tools/list` → 200 warm-up calls (discarded) → 2,000 measured calls → exit; 120,000 measured calls.

| condition | path |
|---|---|
| D | client → one synthetic server, no proxy (as E35) |
| PT | client → `e035proxy --relay-only 1` (gate skipped, ALLOW) → 5 synthetic servers (as E35) |
| PG | client → `e035proxy --relay-only 0` (P_fix gate, logical clock advanced to 61 and then still; ALLOW path) (as E35) |
| PGR | client → `e037proxy` (wall-clock P_fix gate, κ 5 ms, G15, seed 1, host 0) → 5 synthetic servers; certificate queries → delay relay → shared registry (`e037net.py`) — epochs pass during the block |

- **Reproduce** (local copy `<home>/p7_b11_local/E38`, venv python, `PYTHONUTF8=1`): `python -B run.py --config config.yaml` (harness check: `--smoke` → `smoke/`; reproduction round: `--repro` → `repro/`; csv only: `--aggregate-only`).
- **Expected time** `[추정]`: smoke 4 blocks ≈ 1 min. Main: 60 × (5 s load sample + 2–6 s per block) + bootstrap ≈ 12–20 min. Resource stop 30 min (`config.yaml`), strict stop 23:50.
- **Statistics** (5-1절 H21, 5-2절): nearest-rank p50 · p95 · p99 of the pooled measured calls per (condition, C) (first attempts, 5 blocks); throughput per block = measured calls ÷ (last measured end − first measured start); PG − PT · PGR − PT · PT − D · PG − D with a block bootstrap 95% interval (blocks drawn with replacement within each group, 10,000 replicates, `random.Random(20261211)`, nearest rank 250 / 9,750). H21 is rejected if, at any C, the lower bound of PG − PT at p50 or p99 exceeds 0.10 × PT (same C, pooled). No test, no p-value. No outlier removal.

## Pre-run checks used here

- P0-1 (answered in `E37/README.md`): the mcp 2.3.0 low-level server handles the requests of one session concurrently (one task per request; only `initialize` inline). C > 1 is therefore concurrent handling in one session.
- P0-3 · P0-5 · P0-8: from the E37 `--phase p0` run (same machine, same evening); P0-5 freeze is also recorded in `env.txt` here.
- P0-6 PGR tool: seed 1 G15, tool x = 0 (`synthetic-0__probe_0`) keeps its initial version until tick 550; the revoked versions are 25 · 5 · 33 · 28 → the definition listed at tick 61 is never revoked → expected verdicts ALLOW or DEFER then ALLOW; a REJECT is counted as a result (separately from err).

## Code

- `code/freshgate/` = 20 byte copies of `E35/code/freshgate`; `code/e035proxy.py` = byte copy of E35's (678d155349cd…). sha256 in `config.yaml` `fixed_sha256`, checked before and after the run.
- `code/e037rt.py` · `code/e037net.py` · `code/e037proxy.py` = byte copies of `E37/code` (E38-2: no new code for PGR). Same sha256 as the E37 files (e037rt fa23701d118e… · e037net 5f1428512798… · e037proxy 1b53f6b14eb1…).
- `code/e038block.py` (E38-1; 41ad063474d6… at writing time) = `E35/code/block.py` (9460b55cf4be…) with: the call loop replaced by a closed loop of C tasks sharing one call counter (C = 1 gives the E35 order: one call after the other), throughput, and the PGR start-up (registry and relay processes, reset with t0, wait to tick 61). D / PT / PG start-up, list, argument rule and result check are the E35 lines.
- `run.py` (order, load sample, blocks, retries, aggregation), `config.yaml`, `env_capture.ps1` (byte copy of E35's).

## Implementation choices (decided before any run)

- K38-1 Order: `rng = random.Random(20261211)`; for each round `o = [(cond, C) for cond in D, PT, PG, PGR for C in 1, 4, 16]; rng.shuffle(o)` (`block_order.csv`).
- K38-2 Closed loop: C tasks; each takes the next call number, calls, records (perf_counter_ns right before and after `await session.call_tool`), and takes the next number until 2,200 numbers are taken; numbers 0–199 = warm-up.
- K38-3 PGR: registry and relay start inside the block client; t0 = now + 500 ms; `tools/list` and the first call at wall-clock tick 61 (= the E35 gate state d + 1); the clock then runs. reg_req_meas (PGR) = link requests after the pre-measurement log read (warm-up + measurement; as E35 K35-4); `reg_req_in_meas_interval` = requests sent inside the measured interval. defer_n = DEFER verdicts of measured calls; DEFER wait = final − submit (ms).
- K38-4 Execution error (client failure or err > 0) → one more attempt at the end of the same round; the first attempt is the main value.
- K38-5 I-38-1: a PG block with registry requests, query rows during the measurement, or a non-ALLOW verdict stops the run (harness defect, invalid). I-38-2: a PGR block with reg_req_meas = 0 is marked "no traffic" and left out of the PGR pooled values; the count is in `summary.csv`.
- K38-6 Smoke: 4 blocks (D, PT, PG, PGR) at C = 4, warm-up 20 + measured 200, into `smoke/`; harness check only.
- K38-7 Resource stop 30 min (registration estimate 15–20 min); strict stop 23:50.

- K38-8 These choices (K38-1–K38-7) were fixed before the run (decision log row  for the accepted choices); not changed after results are seen.
- Pre-run smoke (09:26, temporary folder, discarded): PGR block C 4, warm-up 10 + measured 60 → ok, 60/60 ALLOW, err 0, no registry request (block ended at tick 79). Details in `E37/README.md` "Pre-run code checks".

## Registration v1.1 (commit 8eac9195) — implementation, recorded before any measurement

Basis: `01_B11_사전등록.md` "v1.1 개정" V0–V12; author decision, . Where v1.1 and K38-1–K38-8 differ, v1.1 applies (V0).

**Reproduce (v1.1)** (local copy `<home>/p7_b11_local/E38`, venv python, `PYTHONUTF8=1`), after the E37 P0 phase has written `../E37/kappa_decision.json`:
`python -B run.py --config config.yaml --calibrate` (X1, `calibration/`) → `--smoke` (`smoke/`, discarded) → `python -B run.py --config config.yaml` (closed loop 60 blocks, then open loop 40 blocks) → (`--repro`). Main and repro stop without `kappa_decision.json`; the open loop stops without `calibration/x1.json`.

| item | implementation |
|---|---|
| Processes (V1-1, V4) | `code/pinrun.py` (byte copy of the E37 file): the block client, the proxy (`--module e035proxy` / `e037proxy`), the D server (`--module freshgate.synth_proc`), registry and relay of PGR start through it (mask, `timeBeginPeriod(1)`, power throttling off, JSON line on stderr). Masks from the P0-10 plan: client p1 `0x4`, proxy p2 `0x10`, servers p3 `0x40`, registry + relay p4 `0x100` (PGR), `run.py` E cores `0xf000` (self, `pinrun.setup`); empty p0, p5. The client's stderr is kept as `blocks/<tag>_client_stderr.txt`. |
| Child processes (P0-11) | PGR: path (a) through `e037proxy` (`FG_PIN_SERVER_MASK`). PT / PG: `proxy.py` and `e035proxy.py` are byte copies, so path (b): after `initialize`, every python descendant of the client at level ≥ 3 (client → venv launcher → proxy → launcher → server) gets the server mask with `OpenProcess` + `SetProcessAffinityMask`, read back, and power throttling off (`SetProcessInformation` on the handle); recorded in `repin`. No `timeBeginPeriod` can be set for them (no timed waits run there `[해석]`); the PT / PG `registry_proc` (idle, logical clock still) is moved with them. Smoke v1.1-1: all re-pinned python processes read back `0x40`. |
| V1-2 waits | `e037rt.wait_until` for the PGR tick-61 wait (`pgr_start_late_ns`), the gate scheduler (L_ev, from `counts.rt.stats`) and the relay (L_net, relay log); open-loop sends (L_open). Closed-loop D / PT / PG have no scheduled wait (unchanged). |
| V1-3 invalid-timer | `run.py` aggregation: PGR blocks (closed and open): L_ev / L_net with due time inside the measured interval, p99 > κ/2; open blocks (all conditions): L_open p99 > 1.0 ms; any pinrun line with `tbp_rc` ≠ 0. Summary, overhead and hypotheses rows come twice (`variant` = `valid` primary, `all`). H21 is unaffected unless a PG / PT block is marked (they have no scheduled waits). |
| κ | `../E37/kappa_decision.json` (V1-4) → `--kappa-ns` of every PGR block. `pgr.kappa_ns` in the config is the v1 default only. |
| V2-2 X1 | `--calibrate`: D, PT, PG closed loop C = 1, one block each (fresh processes, warm-up 200, measured 2,000); X1 = min thr rounded down to 10 calls/s; λ1 = ⌊0.5·X1⌋, λ2 = ⌊0.8·X1⌋ to 10 calls/s → `calibration/x1.json` (not a result; values reported). |
| V2-2 open loop | Block: fresh processes → `initialize` → `tools/list` → (PGR: tick 61) → B0 = now + 20 ms → Poisson offsets from `random.Random(20261211 + 1000·i + r)` while < 25 s → each call in its own task at `wait_until(B0 + offset)` → offsets < 5 s warm-up → after the last send at most 10 s drain → remaining calls cancelled (unanswered). `lat_open` = answer − intended; `lat_open_u` = answer − actual send; saturated = > 1,000 outstanding at any time (counted by the sender when a call is handed to its task) or any measured call unanswered; unanswered = +∞ in the percentiles. Real rate = measured calls actually sent inside [5 s, 25 s) ÷ 20 s. Order: a new `random.Random(20261211)`, per round 1–5 `shuffle([(cond, i) for cond in D, PT, PG, PGR for i in 1, 2])` (`open_order.csv`, block ids 60–99). Rounds 4 and 5 start only at or before 22:00; resource stop 35 min. I-38-1 for open PG: registry requests 0, query rows 0, only ALLOW verdicts. |
| V2-3 pairs | PT − D · PG − D · PG − PT · PGR − PT · PGR − D, closed per C and open per λ; p50 · p95 · p99 difference (µs), % of the base, interval. |
| V3-3 bootstrap | A fresh `random.Random(20261211)` per comparison (pair × C or λ × variant); per replicate n_a blocks of a, then n_b blocks of b, drawn with replacement; pooled nearest-rank percentile; 10,000 replicates; ranks 250 / 9,750. The pooled percentile is computed by counting over the sorted blocks (binary search), which gives the same value as sorting the pooled calls (checked on 300 random cases, 0 differences). **This replaces the v1 shared-stream rule (config `bootstrap.v1_rule`), following V3-3 "비교마다 새 random.Random(20261211)".** |
| V3-1 leftovers | As E37 (`pinrun.leftover`, markers = this run's `code` folder and `freshgate.`); a block with leftovers is an execution error (retry at the end of the round). |
| V3-2 / V3-4 | Per block: first-half vs second-half p50 difference and Spearman lag-1 ρ1 (closed: order of actual start; open: order of intended send; unanswered calls left out of ρ1) → `dependence.csv`, `dependence_summary.csv`. Not used in any verdict. |
| V5 tables | `table_S11d_open_loop.csv` (per variant × condition × λ: X1, target λ, real rate and ratio, lat_open p50 / p95 / p99, lat_open_u p50 / p99, saturated blocks, err_open = saturated blocks + unanswered, invalid-timer blocks); `lateness_blocks.csv`, `lateness_summary.csv` (p50 · p90 · p99 · p99.9 · max per component); `env_v11.jsonl`; timer resolution at block start / end in `blocks.csv`. |
| Smoke | `--smoke`: 4 closed blocks (C = 4, warm-up 20 + measured 200) and 4 open blocks (100 calls/s, 1 s + 2 s + 2 s drain), aggregated into `smoke/` (harness check, discarded). |

sha256 of the v1.1 files (before any run; also `config.yaml` `new_files_sha256`; the v1 values above are superseded): e038block.py 21cb30a5e41c… · e037rt.py 6962b680ecd1… · e037net.py b7e5427602dd… · e037proxy.py 1e4f72fc6700… · pinrun.py a4693f0cf428… (these four = the E37 files, byte for byte) · run.py 370e325aec65… · env_capture.ps1 f9095f8b8670… (unchanged) · config.yaml d2361a0cdf48…. `code/freshgate/` 20 files and `code/e035proxy.py` unchanged (`fixed_sha256`, I-38-1).

Pre-run code checks for v1.1: see `E37/README.md` (smoke v1.1-1 found and fixed the open-loop drain defect; smoke v1.1-2 open-loop D block ok: 185 sends, 0 unanswered, L_open p99 0.286 ms; smoke v1.1-1 open-loop PT block before the fix: L_open p99 2.84 ms, n 185). Harness checks only.

## Output files (after the run)

| file | content |
|---|---|
| `log.txt` · `env.txt` | progress (sha256 header, one line per block) · environment before / after |
| `block_order.csv` · `not_run.csv` | order · blocks not run |
| `blocks/` | raw block JSON (latencies in ns, errors, verdict mix, registry requests, DEFER waits, load) and child stderr |
| `results.csv` | one row per measured call |
| `blocks.csv` | one row per block attempt |
| `summary.csv` | one row per (condition, C): p50 · p95 · p99 · min · max · throughput · throughput ratio to C = 1 · err · registry requests · verdict mix · DEFER |
| `overhead.csv` · `hypotheses.csv` | pair differences with bootstrap intervals · H21, H21-open (v1.1: `mode`, `variant` columns) |
| `calibration/` · `open_order.csv` · `table_S11d_open_loop.csv` · `lateness_*.csv` · `dependence*.csv` · `env_v11.jsonl` · `topology.json` | v1.1 |

## Run record

- Attempt 2 (fresh local copy; attempt 1 stopped at 21:11 for background CPU load, results not read, kept locally as `E38_run1_env`).
- Calibration 21:19 (`calib_console.txt`, `calibration/x1.json`) · smoke 21:19:40–21:21:53 (`smoke/`, discarded) · main 21:21:59–22:05:11 (`log.txt`, `main_console.txt`): closed 60 blocks, open 40 blocks (round 5 began 21:59, before 22:00), not run 0. PGR κ = 10 ms from `../E37/kappa_decision.json`.
- Repro (closed round 1 + open round 1, 20 blocks): 00:00:11–00:09:14 (`repro/`, `repro_console.txt`), run with `--stop-at 01:30` (author decision; config `stop_at` 23:50 unchanged).
