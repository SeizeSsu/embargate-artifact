# EmbarGate artifact: code and data

Code, configurations, seeds, environment records, and result files for the paper

> **EmbarGate: Definition-Level Revocation of MCP Tools for AI Agents** (submitted to IEEE Access).

Archive DOI (all versions): [10.5281/zenodo.25173840](https://doi.org/10.5281/zenodo.25173840)

## What the paper is about

A Model Context Protocol (MCP) server can change a tool definition after a user has approved it. When a third party later judges a definition malicious, the agents that are already connected can keep calling it. The paper defines definition-level third-party revocation with three metrics:

- the stale-allow window (`N_stale`, in logical ticks),
- the false-block rate of legitimate calls (`N_block`),
- registry queries plus signature verifications per 1,000 calls (`N_cost`).

EmbarGate is a per-call gate. It checks definition hashes against a signed, expiring denylist and uses chained epoch certificates with catch-up. The paper compares it with baselines adapted from the MCPS Internet-Draft and The Update Framework (TUF). The evaluation uses discrete-event simulations with a logical clock, a logical-clock implementation (`freshgate`), a transparent proxy in front of three unmodified MCP host frameworks, and a small set of wall-clock measurements on one machine (E27, E35, E37, E38, E40, E44).

## Layout

One folder per run. The folder names are the run identifiers of the run-accounting table (Table "Run Accounting" in the supplementary material of the paper).

```
embargate-artifact/
  README.md        this file
  LICENSE          MIT license (code)
  LICENSE-DATA     CC BY 4.0 notice (data)
  MANIFEST.csv     path, size, sha256 of every released file
  E03/ ... E44/    one folder per run in the accounting table
  E04b/ E08/ E08d/ E08e/   input runs that listed runs read (see below)
```

Each run folder has a `README.md` (run name, rerun command, inputs, outputs, then the original run notes), the run code (`run.py`, often with `code/` and `sims/`), `config.yaml` (all settings and seeds), the environment record (`env.txt`), the result files (`results.csv`, `summary.csv`, other `*.csv`, `verdict.md`), the run log (`log.txt`, `stdout_*.txt`), and usually `재현.md`, the record of an independent rerun (in Korean). `*.diff` files show the run code against the run it was copied from.

Many scripts read a sibling run through a relative path such as `../E18/`, so keep the run folders side by side.

## Runs

Names follow the run-accounting table of the paper.

| Run | Name in the paper | Rerun command (from the run folder) |
|---|---|---|
| E03 | Baseline simulation (main paper, Section V-B) | `python run.py --config config.yaml` |
| E07 | Bounded exhaustive check of a small model (supplementary material) | `python run.py --config config.yaml` (standard library only, no randomness) |
| E06 | Earlier evasion simulation; rerun byte for byte within E29 (main paper, Section V-J) | `PYTHONIOENCODING=utf-8 python run.py --config config.yaml` |
| E09b | Variant-P framework integration | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B unit_test_f1.py`, then `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (`--resume`, `--aggregate-only`) |
| E11b | Simulation of (b+) (main paper, Section V-B) | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` |
| E13 | Cumulative grid simulation (main paper, Section V-B) | `python run.py --config config.yaml` |
| E14 | Cache-age reading simulation, cumulative | `python run.py --config config.yaml` |
| E15 | First agreement check (main paper, Section V-F) | `python -B run.py --config config.yaml` with the E08 venv; aggregate only: `python -B run.py --aggregate-only` |
| E16 | Second agreement check (main paper, Section V-F) | `python -B run.py --config config.yaml` |
| E17 | Call-rate sweep (main paper, Section V-D) | `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml` |
| E18 | Chained simulation: main evaluation and implementation runs | implementation part first: `cd impl && PYTHONUTF8=1 ../../E08/_env/venv/Scripts/python.exe -B jobs.py --workers 10`, then `python -B run.py --config config.yaml` |
| E19 | EmbarGate framework integration, preliminary (main paper, Section V-H) | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (`--resume`, `--aggregate-only`, `--pre-only`); recount that treats the interrupted first attempt as a failed first attempt: `python recount_d14.py .` (writes the `*_recount.*` files) |
| E20 | Workload and scale sweep | `python -B make_sims.py`, then `python -B run.py --config config.yaml` |
| E21 | Replay tests T1 and T2: replay, restart, reordering | `../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` |
| E22 | Outage simulation T3 | `python run.py --config config.yaml`; part C: `python make_sim_e022c.py && python run_partC.py --config config.yaml` |
| E23 | Definition-variant test T5 | `../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml --out rerun`, then `../E08/_env/venv/Scripts/python.exe -B run.py --compare . rerun` |
| E24 | Concurrent-call test T6 | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (P0 check only: `--p0-only`) |
| E25 | Statistics recount (no new runs; inputs from E13, E14, E16, and E18) | `python -B run.py --config config.yaml` |
| E26 | Clock-offset simulation T4 | `python run.py --config config.yaml` |
| E27 | Microbenchmark of single operations (main paper, Section V-E) | `../E08/_env/venv/Scripts/python.exe run.py --config config.yaml --out attemptN`, then `../E08/_env/venv/Scripts/python.exe analyze.py --out attemptN` (released results: `attempt1/`; re-analysis only: `analyze.py --out attempt1`) |
| E28 | Recount of requests per 1,000 calls (main paper, Fig. 5; no new runs) | `python -I run.py --config config.yaml` (reads `../E20/` and `../E18/`) |
| E29 | Near-duplicate republication simulation (main paper, Section V-J) | `python run.py --config config.yaml` |
| E30 | Normalization test | `../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml --out rerun`, then `../E08/_env/venv/Scripts/python.exe -B run.py --compare . rerun` |
| E32 | Post hoc sensitivity analysis, added after the results of E29 were seen | `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml` (reads `../E29/`) |
| E33 | Periodic re-fetch of tool lists behind host frameworks (main paper, Section V-I) | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (continue: `--resume`; aggregation only: `--aggregate-only`) |
| E34 | Lost range responses and gate-state restarts (main paper, Section V-G) | `../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` |
| E35 | Round trip through the proxy (main paper, Section V-E) | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (harness check only: `--smoke`; recompute csv files from `blocks/*.json`: `--aggregate-only`) |
| E36 | Large initial denylists (main paper, Section V-K) | scripts are in `code/`; in order: `p0_checks.py`, `run_l.py --config config.yaml --out out/L`, `run_s.py ... --out out/S`, `run_o.py ... --out out/O`, `run_v.py ... --mode vs|vo|cmp --out out/V` (E08 venv for L, O and V-S/V-O; system Python with numpy for S and the V comparison). They read byte copies of E14/E18/E34 files from `../ref/` (paths in `config.yaml`); see "Run notes" |
| E37 | Wall-clock runs with a shared registry (main paper, Section V-E) | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml --phase p0`, then `--phase main`, `--phase aggregate` (reproduction sample: `--phase repro --out repro`) |
| E38 | Round trips with concurrent calls (main paper, Section V-E) | after the E37 P0 phase has written `../E37/kappa_decision.json`: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml --calibrate`, then `--smoke`, then `python -B run.py --config config.yaml` (`--repro`, `--aggregate-only`) |
| E39 | Delta lists and TUF-style metadata (main paper, Section V-L) | `p0_39.py`, `run_l39.py`, `run_s39.py`, `run_o39.py`, `run_v39.py --mode vs|vo|vl`, `run_w39.py`, `analyse39.py`, each with `--config config.yaml --out out/<part>` (full command line in "Run notes"). They read byte copies of E14/E18/E26/E34/E36 files from `../ref/` and `../e036/` (paths in `config.yaml`) |
| E40 | Round trips with registry queries and held calls (main paper, Section V-E) | Windows only: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py check`, then `run.py smoke`, then `run.py main`; recompute the csv files from `main/blocks/*.json`: `python -B analyze.py --out main` |
| E41 | Adopted recovery rules and proxy-process restarts (main paper, Section V-G) | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (parts K and F; reads `../E18/impl/` and `../E34/`, see the run README); process restarts: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B code/e041proc.py run --config P/config.yaml` |
| E42 | Further gaps of the call-rate sweep (main paper, Section V-D) | `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml && python -B e042_analysis.py --run . --e017 ../E17 --manifest e042_manifest.json` (reads `../E04b/` and `../E17/`) |
| E43 | Host timeouts (main paper, Section VI-C) | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (regression only: `--regress-only`; reads `../E18/` and `../E14/config.yaml`) |
| E44 | Signing and verification times (main paper, Section V-L) | `powershell -NoProfile -ExecutionPolicy Bypass -File go.ps1 main` (set the interpreter path in `go.ps1`, see the run README); re-analysis only: `python -B analyze.py --out main` |

Input runs that are not in the accounting table but are read by listed runs:

| Run | What it is | Rerun command (from the run folder) |
|---|---|---|
| E04b | Call-interval sweep with the epoch-certificate model and catch-up (input of E06, E11b, E17; not in the accounting table) | `PYTHONIOENCODING=utf-8 python run.py --config config.yaml` |
| E08 | Implementation fidelity (`freshgate`) and end-to-end runs with real MCP servers, logical clock; holds the pinned environment files used by the implementation runs (not in the accounting table) | `PYTHONUTF8=1 _env/venv/Scripts/python.exe run.py --config config.yaml` (per mode: `--modes direct` etc.; aggregate only: `--aggregate-only`). Create `_env/` first, see the top-level README |
| E08d | Fault-injection diagnostic cells D06 and D16 (input of E15; not in the accounting table) | `python -B precheck.py`, then `python -B run.py --config config.yaml` with the E08 venv; aggregate only: `python -B run.py --aggregate-only` |
| E08e | Timestamp-expiry correction of the (b+) simulator (input of E11b; not in the accounting table) | `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` |

- `E04b` is read by E06 (regression inputs), E08, E11b (simulation tasks), and E17 (configuration source and regression inputs).
- `E08` holds the pinned environment (`env/requirements*.txt`, `env/package*.json`, `env/pip_freeze_*.txt`) and the `freshgate` implementation that the implementation and framework runs copy; most of them call the interpreter `../E08/_env/venv/Scripts/python.exe`.
- `E08d` is read by E15 (regression inputs and simulator copies) and E08e; `E08e` is read by E11b (corrected simulator).

`VENV` in the commands above stands for `../E08/_env/venv/Scripts/python.exe`. Seeds are fixed in each `config.yaml`. A rerun overwrites the result files in the run folder; copy the folder first if you want to compare outputs with the released files.

## Run identifiers inside files

The runs were made under internal identifiers of the form `P7-E0NN`. The public identifier drops the prefix `P7-` and the leading zero (`P7-E003` is E03, `P7-E004b` is E04b); `P7-E023-r2` is E23. Folder paths, code comments, configuration paths, and documentation use the public identifiers. Logs, data files, and labels that the programs write keep the internal form, so that a rerun reproduces the released files byte for byte. Other identifiers that appear (E01, E02, E04, E05, E08b, E08c, E09, E11, E12, E23-attempt1) are development runs that are not released. References to one withheld development run are replaced by `[withheld run]`.

## Environment

- Python 3.10 (all runs used CPython 3.10.11 on Windows 11, x86-64).
- Simulation-only runs use the standard library plus `numpy==2.2.6` for bootstraps. Several `env.txt` files also list `scipy==1.15.3` and `pandas==2.3.3`.
- Implementation, framework, and timing runs use a fixed virtual environment at `E08/_env/venv` (and `E08/_env/venv_lc` for the LangChain configuration). The virtual environments are not included. Recreate them from the pinned files in `E08/env/`:

```
cd E08
py -3.10 -m venv _env/venv
_env/venv/Scripts/python -m pip install -r env/requirements.txt
py -3.10 -m venv _env/venv_lc
_env/venv_lc/Scripts/python -m pip install -r env/requirements_lc.txt
```

`env/requirements.txt` pins `mcp==2.3.0`, `cryptography==50.0.2`, `starlette==1.7.0`, `uvicorn==0.54.0`, `httpx==0.28.1`, `anyio==4.16.0`, `pydantic==2.14.3`, `tuf==7.0.1`, `mcp-server-git==2026.10.28`, `mcp-server-time==2026.10.28`, `openai-agents==0.24.0`, `pydantic-ai-slim[mcp]==2.54.0`. `env/requirements_lc.txt` pins `langchain-mcp-adapters==0.3.1` and `mcp==1.30.0`. The full frozen lists are `env/pip_freeze_venv.txt` and `env/pip_freeze_venv_lc.txt`.

- The reference MCP servers for E08 are Node packages (`@modelcontextprotocol/server-filesystem` 2.1.0, `server-memory` 2.0.1, `server-everything` 2.1.0; Node v24). Install them with `npm ci` from `E08/env/package.json` and `package-lock.json` into `E08/_env/node`.
- No run uses external services or the network (loopback only). No run needs a GPU.
- Several later runs (E33 to E44) were run from a local copy of the run folders, with the venv recreated from the E08 records; their run notes give the local paths as `<home>/...`. E36 and E39 read byte copies of files of earlier runs from `../ref/` and `../e036/` (paths in their `config.yaml`); create these folders from the released run folders before a rerun. E41 also reads the E18 implementation results `../E18/impl/parts/direct__<cell>/results.csv` from the raw-log archive (see below).

The scripts were run on Windows. On Linux or macOS replace `Scripts/python.exe` with `bin/python`. Set `PYTHONUTF8=1` (or `PYTHONIOENCODING=utf-8`), because some outputs contain Korean text.

## Reproduction records

Each run was rerun independently and compared with the released values; `재현.md` in the run folder is the record (in Korean). For two runs the record notes a deviation that the paper reports:

- **E27 (microbenchmark): partial reproduction.** 20 of 556 timing statistics fell outside the registered tolerance; all 19 shape checks and all 18 byte-size checks matched. The paper uses only the statistics within tolerance and reports the shape, not the absolute time, of operations (d) and (d-log). Timing values depend on the machine; see `E27/env.txt` (its list of running processes is removed for privacy; the process counts are kept). The raw timing samples of the released attempt are included (`attempt1/samples/*.csv.gz`), so `analyze.py --out attempt1` re-analyzes the released attempt without a new measurement.
- **E28 (recount): outputs byte-identical on rerun.** The registered value `excess_req` is not defined for the five methods of E20, for baseline (e) of E18, and in the first-attempt accounting; the run computes it only for the chained-certificate methods (implementation choices in its README). After seeing the results, the authors changed one registered check (relative difference at most 1e-9 replaced by a match of the original output format); the supplementary material reports this change.

## Raw logs

Raw per-run logs are not in this repository. They are in the separate archive `embargate-rawlogs-v1.zip` (DOI to be added). It holds the `parts/` folders (compressed per-run event logs, `*.jsonl.gz`, and per-run records) of E08, E08d, E09b, E15, E18 (`impl/parts/`), E19, and E21, and a file list `rawlogs_MANIFEST.csv` (path, size, sha256). The archive was built before the folders were renamed and uses the internal folder names: after unzipping, move `P7-E008/parts` to `E08/parts`, `P7-E008d/parts` to `E08d/parts`, `P7-E009b/parts` to `E09b/parts`, `P7-E015/parts` to `E15/parts`, `P7-E018/impl/parts` to `E18/impl/parts`, `P7-E019/parts` to `E19/parts`, and `P7-E021/parts` to `E21/parts`. With these, `--aggregate-only` of these runs works, E16 can read the E15 implementation logs, and E41 can read its E18 inputs.

Not released: the per-run `parts/` folders of E33 and E37; the folders of the independent reruns (`repro/`, `repro_indep/`), including the reproduction samples of E37 and E38 (the `repro/` folders of E40 and E44 are included); the pickled work caches of E11b (`work/*.pkl`); the per-run folders of part P of E41 (`E41/P/parts/`); interrupted or aborted attempts (the failed first attempt of E07 is included as `E07/failed_attempt1/`); and the virtual environments. A full rerun regenerates all logs. E34 includes its per-run records without event logs (`parts_no_logs.zip`).

## Edits made for release

1. **Paths, user and host names.** Absolute local paths were replaced by relative paths (`../`) or by the placeholders `<home>`, `<workspace>`, and `<scratch>`; the machine host name by `<hostname>`; lists of running processes in environment records by `[process list removed for privacy]` or `[other]` (the counts are kept).
2. **Identifiers.** Run identifiers were changed to the public form in documentation, code comments and docstrings, and configuration paths, as described above. File names of E19 that carried an internal label were changed (`*_recount.*`, `framework_pre_synced_venv.json`) together with the paths that refer to them.
3. **Internal notes.** Run notes and reproduction records cite internal design and registration documents and internal decision labels. The documents are not released; references to internal records and decision labels were removed.
4. **Hash values.** These edits change the bytes of some code, configuration, and documentation files. Where a configuration file or a script checks the sha256 of such a file before a run, the expected value was updated to the released file. sha256 values written in logs, run notes, and hash lists (`local_copy_sha256*`, `manifest_sha256.csv`, `logs_sha256.txt`) are records of the original run and can differ from the released copies of edited files. Result data files were not changed, except the path, host-name, and label edits above.

## License

- **Code:** MIT License, see `LICENSE`. This covers the source code (`*.py` and other scripts), configuration files, and documentation.
- **Data:** Creative Commons Attribution 4.0 International (CC BY 4.0), see `LICENSE-DATA` and https://creativecommons.org/licenses/by/4.0/legalcode. This covers all result data files: every `.csv`, `.json`, and `.jsonl` file and every run log (`log*.txt`, `stdout*.txt`, `stderr*.txt`), and the separate raw-log archive.

## Citation

Archive: Cho, M., Merlec, M. M., and In, H. P. EmbarGate artifact: code and data. Zenodo. https://doi.org/10.5281/zenodo.25173840. The paper citation will be added after publication.
