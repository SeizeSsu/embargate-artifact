# EmbarGate artifact: code and data

Code, configurations, seeds, environment records, and result files for the paper

> **EmbarGate: Propagating MCP Tool Revocations to Connected AI Agents** (submitted to IEEE Access).

Status: prepared for release, not yet published. The repository name and DOI are still open (see "Open items" below).

## What the paper is about

A Model Context Protocol (MCP) server can change a tool definition after a user has approved it. When a third party later judges a definition malicious, the agents that are already connected can keep calling it. The paper defines definition-level third-party revocation with three metrics:

- the stale-allow window (`N_stale`, in logical ticks),
- the false-block rate of legitimate calls (`N_block`),
- registry queries plus signature verifications per 1,000 calls (`N_cost`).

EmbarGate is a per-call gate. It checks definition hashes against a signed, expiring denylist and uses chained epoch certificates with catch-up. The paper compares it with baselines adapted from the MCPS Internet-Draft and The Update Framework (TUF). The evaluation uses discrete-event simulations with a logical clock, a logical-clock implementation (`freshgate`), and a transparent proxy in front of three unmodified MCP host frameworks. All windows and costs are logical ticks and counts. None of the released runs measures wall-clock time of the proxy.

## Layout

One folder per run, named by its run identifier. The folder names are the identifiers in Table `p7:tab:accounting` (appendix "Run accounting") of the paper.

```
embargate-artifact/
  README.md        this file
  LICENSE          MIT license (code)
  LICENSE-DATA     CC BY 4.0 notice (data)
  MANIFEST.csv     path, size, sha256 of every released file
  P7-E003/ ... P7-E032/   one folder per run
```

Each run folder usually has:

| File | Content |
|---|---|
| `README.md` | run description, rerun command, implementation choices (most run READMEs are in Korean) |
| `run.py` (+ `code/`, `sims/`) | run code; `sims/` holds the simulator copy used by the run |
| `config.yaml` | all settings, cells, methods, seeds |
| `env.txt`, `env/`, `requirements*.txt` | the recorded environment (`python --version`, `pip freeze`, OS, CPU) |
| `results.csv`, `summary.csv`, other `*.csv` | per-run results and aggregated values |
| `verdict.md`, `log.txt`, `stdout_*.txt` | run verdict and run log |
| `재현.md` | independent reproduction report (Korean) |
| `*.diff` | diff of the run code against the run it was copied from |

The folders keep their sibling layout. Many run scripts read a sibling run with a relative path such as `../P7-E008/...`, so do not move the run folders.

## Runs and where the paper uses them

Labels are the LaTeX labels of the manuscript. "Comment-level" means that the manuscript source cites the run as the provenance of a value or a design statement, but the run is not listed in the run accounting table.

| Run | What it is | Where in the paper |
|---|---|---|
| P7-E003 | Baseline simulation on the 16-cell grid, two counting rules, baselines (a)–(d) | Sec. `p7:sec:eval:grid`, Table `p7:tab:grid`, Table `p7:tab:accounting` |
| P7-E004b | Call-interval sweep with the epoch-certificate model and catch-up (Alg. 2) | Sec. `p7:sec:design:registry` (comment-level) |
| P7-E006 | Evasion simulation with the quarantine variant P_q | Sec. `p7:sec:eval:neardup`, Sec. `p7:sec:discussion:threat`, Table `p7:tab:accounting` |
| P7-E008 | Implementation fidelity (`freshgate`, K1–K8) and end-to-end runs with real MCP servers, logical clock | Sec. `p7:sec:eval:impl`, App. `p7:app:canon`, App. `p7:app:protocol` (comment-level) |
| P7-E008d | Fault-injection diagnostic cells D06 and D16 | Sec. `p7:sec:eval:setup` (comment-level) |
| P7-E008e | Timestamp-expiry correction of the (b+) simulator | Sec. `p7:sec:eval:grid` (comment-level) |
| P7-E009b | Variant-P framework integration through the proxy | Sec. `p7:sec:eval:variantp`, Table `p7:tab:frameworks`, Table `p7:tab:accounting` |
| P7-E011b | Simulation of baseline (b+) with the TUF reuse rule and expiry correction | Sec. `p7:sec:eval:grid`, Table `p7:tab:grid`, Table `p7:tab:accounting` |
| P7-E013 | Cumulative grid simulation, EmbarGate (P_fix) | Sec. `p7:sec:eval:grid`, Sec. `p7:sec:eval:variantp`, Table `p7:tab:grid`, Table `p7:tab:accounting` |
| P7-E014 | Cache-age reading simulation, cumulative | App. `p7:app:reading`, Sec. `p7:sec:eval:reading`, Table `p7:tab:readings`, Table `p7:tab:accounting` |
| P7-E015 | First agreement check, implementation vs. simulator | Sec. `p7:sec:eval:impl`, Table `p7:tab:security`, Table `p7:tab:accounting` |
| P7-E016 | Second agreement check (catch-up reference model) | Sec. `p7:sec:eval:impl`, Table `p7:tab:accounting` |
| P7-E017 | Call-rate sweep for EmbarGate (P_fix) | Sec. `p7:sec:eval:rate`, Figure `p7:fig:rate`, Table `p7:tab:accounting` |
| P7-E018 | Chained simulation: main evaluation and implementation runs | App. `p7:app:chain`, Sec. `p7:sec:eval:grid`, Table `p7:tab:grid`, Sec. `p7:sec:eval:impl`, Table `p7:tab:accounting` |
| P7-E019 | EmbarGate framework integration (preliminary), 3 frameworks / 4 configurations | Sec. `p7:sec:eval:frameworks`, Sec. `p7:sec:eval:cache`, App. `p7:app:frameworks`, App. `p7:app:accounting` |
| P7-E020 | Workload and scale sweep | App. `p7:app:load`, Table `p7:tab:load`, Table `p7:tab:accounting` |
| P7-E021 | Adversarial tests T1 and T2: replay, restart, reordering | App. `p7:app:adversarial`, Table `p7:tab:adversarial`, Table `p7:tab:accounting` |
| P7-E022 | Adversarial test T3: registry outage | App. `p7:app:adversarial`, Table `p7:tab:adversarial`, Table `p7:tab:accounting` |
| P7-E023-r2 | Adversarial test T5: definition variants | App. `p7:app:canon`, Table `p7:tab:variants`, Table `p7:tab:adversarial`, Table `p7:tab:accounting` |
| P7-E024 | Adversarial test T6: concurrent calls | App. `p7:app:adversarial`, Table `p7:tab:adversarial`, Table `p7:tab:accounting` |
| P7-E025 | Statistics recount (no new runs; reads P7-E013, E014, E016, E018) | App. `p7:app:stats`, Table `p7:tab:n1dist`, Table `p7:tab:accounting` |
| P7-E026 | Adversarial test T4: fixed clock offset | App. `p7:app:adversarial`, App. `p7:app:residual`, Table `p7:tab:adversarial`, Table `p7:tab:accounting` |
| P7-E027 | Microbenchmark of single operations: computation time of one gate operation, one process on one machine | Sec. `p7:sec:eval:opcost`, App. `p7:app:accounting`, Table `p7:tab:accounting` |
| P7-E028 | Recount of requests per 1,000 calls (no new runs; reads P7-E020 part C and P7-E018 parts S, C, I) | Figure `p7:fig:opcost`, App. `p7:app:accounting`, Table `p7:tab:accounting` |
| P7-E029 | Near-duplicate republication simulation (+ rerun of P7-E006) | Sec. `p7:sec:eval:neardup`, Tables `p7:tab:neardup`, `p7:tab:neardupall`, `p7:tab:neardupextra`, `p7:tab:neardupaux`, `p7:tab:neardupauxhold`, App. `p7:app:neardupall` |
| P7-E030 | Pre-hash normalization test (M1) | App. `p7:app:canon`, Table `p7:tab:normalization`, Sec. `p7:sec:eval:neardup` |
| P7-E032 | Post hoc sensitivity analysis of P7-E029 (not pre-registered) | App. `p7:app:posthoc`, Table `p7:tab:posthoc` |

## Reproduction status

Each run was rerun independently and compared with the released values. The verdicts below come from the authors' run ledger.

- **P7-E003 to P7-E026 (except E027 and E028), P7-E029, P7-E030, P7-E032:** reproduced. The rerun matched the reported values within the registered tolerance (tolerance 0 for simulations and logical-clock runs).
- **P7-E027: partial reproduction.** 20 of 556 timing statistics fell outside the registered tolerance; all 19 shape checks and all 18 byte-size checks matched. The ledger records the verdict as a mismatch, with these deviations from the design: the restore step of operation (e4) (implementation choice E27-07; the registered text restores only `ek`, the implementation also restores the denylist and expiry), the `deny.discard` step of operation (f), and the out-of-tolerance statistics, for example the p50 of (d) ALLOW at |R| = 10 (942.7 ns on rerun against 1149.7 ns originally). Following the registration (section 3-10 of the B07 registration), the paper uses only the statistics within tolerance and reports the shape, not the absolute time, of (d) and (d-log). The first rerun was invalid (control-block ratio K-T4 1.1105 above 1.10); the second rerun was valid. Timing values depend on the machine; see `P7-E027/env.txt` (its list of running processes is removed for privacy; the process counts are kept). The raw timing samples of the released attempt are included (`attempt1/samples/*.csv.gz`, 142 files), so `analyze.py --out attempt1` re-analyzes the released attempt without a new measurement.
- **P7-E028: outputs byte-identical on rerun (error 0).** The ledger verdict is still a mismatch, because of a deviation from the registered formula: the registered value `excess_req` is NA for the five methods of P7-E020, for baseline (e) of P7-E018, and in the first-attempt accounting. The run computes `excess_req` only for the chained-certificate methods (implementation choice E28-01 to E28-07 in its README). After seeing the results, the authors changed one registered check (relative difference ≤ 1e-9 replaced by a match of the original output format); App. `p7:app:accounting` of the paper reports this change.

## Environment

- Python 3.10 (all runs used CPython 3.10.11 on Windows 11, x86-64).
- Simulation-only runs (E003, E004b, E006, E013, E014, E017, E022, E025, E026, E028, E029, E032 and the `sims/` parts of other runs) use the standard library plus `numpy==2.2.6` for bootstraps. Several `env.txt` files also list `scipy==1.15.3` and `pandas==2.3.3`.
- Implementation and framework runs (E008, E008d, E008e, E009b, E011b, E015, E016, E018 impl part, E019, E021, E023-r2, E024, E027, E030) use a fixed virtual environment that the run scripts expect at `P7-E008/_env/venv` (and `P7-E008/_env/venv_lc` for the LangChain configuration). The virtual environments are not included. Recreate them from the pinned files in `P7-E008/env/`:

```
cd P7-E008
py -3.10 -m venv _env/venv
_env/venv/Scripts/python -m pip install -r env/requirements.txt
py -3.10 -m venv _env/venv_lc
_env/venv_lc/Scripts/python -m pip install -r env/requirements_lc.txt
```

`env/requirements.txt` pins `mcp==2.3.0`, `cryptography==50.0.2`, `starlette==1.7.0`, `uvicorn==0.54.0`, `httpx==0.28.1`, `anyio==4.16.0`, `pydantic==2.14.3`, `tuf==7.0.1`, `mcp-server-git==2026.10.28`, `mcp-server-time==2026.10.28`, `openai-agents==0.24.0`, `pydantic-ai-slim[mcp]==2.54.0`. `env/requirements_lc.txt` pins `langchain-mcp-adapters==0.3.1` and `mcp==1.30.0`. The full frozen lists are `env/pip_freeze_venv.txt` and `env/pip_freeze_venv_lc.txt`.

- The reference MCP servers for P7-E008 are Node packages (`@modelcontextprotocol/server-filesystem` 2.1.0, `server-memory` 2.0.1, `server-everything` 2.1.0; Node v24). Install them with `npm ci` from `P7-E008/env/package.json` and `package-lock.json` into `P7-E008/_env/node`.
- No run uses external services or the network (loopback only). No run needs a GPU.

The scripts were run on Windows. Commands below use the paths that the run READMEs give; on Linux or macOS replace `Scripts/python.exe` with `bin/python`. Set `PYTHONUTF8=1` (or `PYTHONIOENCODING=utf-8`), because some outputs contain Korean text.

## How to rerun each run

Run each command inside the run folder. The commands are taken from each run's `README.md`. `VENV` means `../P7-E008/_env/venv/Scripts/python.exe`.

| Run | Command (from the run folder) |
|---|---|
| P7-E003 | `python run.py --config config.yaml` |
| P7-E004b | `PYTHONIOENCODING=utf-8 python run.py --config config.yaml` |
| P7-E006 | `PYTHONIOENCODING=utf-8 python run.py --config config.yaml` |
| P7-E008 | `PYTHONUTF8=1 _env/venv/Scripts/python.exe run.py --config config.yaml` (per mode: `--modes direct` etc.; aggregate only: `--aggregate-only`) |
| P7-E008d | `python -B precheck.py`, then `python -B run.py ...` with the E008 venv; aggregate only: `python -B run.py --aggregate-only` (see run README) |
| P7-E008e | `PYTHONUTF8=1 VENV -B run.py --config config.yaml` |
| P7-E009b | `PYTHONUTF8=1 VENV -B unit_test_f1.py`, then `PYTHONUTF8=1 VENV -B run.py --config config.yaml` (`--resume`, `--aggregate-only`) |
| P7-E011b | `PYTHONUTF8=1 VENV -B run.py --config config.yaml` |
| P7-E013 | `python run.py --config config.yaml` |
| P7-E014 | `python run.py --config config.yaml` |
| P7-E015 | `python -B run.py ...` with the E008 venv (see run README); aggregate only: `python -B run.py --aggregate-only` |
| P7-E016 | `python -B run.py --config config.yaml` |
| P7-E017 | `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml` |
| P7-E018 | `python -B run.py --config config.yaml` |
| P7-E019 | `PYTHONUTF8=1 VENV -B run.py --config config.yaml` (`--resume`, `--aggregate-only`, `--pre-only`) |
| P7-E020 | `python -B make_sims.py`, then `python -B run.py --config config.yaml` |
| P7-E021 | `VENV -B run.py --config config.yaml` |
| P7-E022 | `python run.py --config config.yaml`; part C: `python make_sim_e022c.py && python run_partC.py --config config.yaml` |
| P7-E023-r2 | `VENV -B run.py --config config.yaml --out rerun`, then `VENV -B run.py --compare . rerun` |
| P7-E024 | `PYTHONUTF8=1 VENV -B run.py --config config.yaml` (P0 check only: `--p0-only`) |
| P7-E025 | `python -B run.py --config config.yaml` |
| P7-E026 | `python run.py --config config.yaml` |
| P7-E027 | `VENV run.py --config config.yaml --out attemptN`, then `VENV analyze.py --out attemptN` (released results: `attempt1/`) |
| P7-E028 | `python -I run.py --config config.yaml` (reads `../P7-E020/` and `../P7-E018/`) |
| P7-E029 | `python run.py --config config.yaml` |
| P7-E030 | `VENV -B run.py --config config.yaml --out rerun`, then `VENV -B run.py --compare . rerun` |
| P7-E032 | `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml` (reads `../P7-E029/`) |

Seeds are fixed in each `config.yaml` (most grids use seeds 1–200; implementation and framework runs use script seeds 1–30). A rerun overwrites the result files in the run folder; copy the folder first if you want to compare outputs with the released files.

## Known limitations of this package

1. **Raw per-run logs are not in this repository.** Raw logs are archived separately on Zenodo (DOI to be added). The archive `embargate-rawlogs-v1.zip` holds the `parts/` folders (compressed per-run event logs, `*.jsonl.gz`, and per-run records) of P7-E008, P7-E008d, P7-E009b, P7-E015, P7-E018 (`impl/parts/`), P7-E019, and P7-E021, with the same relative paths as here, and a file list `rawlogs_MANIFEST.csv` (path, size, sha256). Unzip it into the root of this repository. With it, `--aggregate-only` of these runs works, and P7-E016 can read the P7-E015 implementation logs. P7-E008e also needs the logs of P7-E008b, an unreleased development run, so its P7-E008b part cannot run from the released files. Not archived: the reproducers' `repro/` folders, the pickled work caches of P7-E011b (`work/*.pkl`), interrupted or aborted attempts, and the virtual environments. A full rerun regenerates all logs.
2. **Some regression checks read runs that are not released.** These are earlier development runs (not reproduced or superseded): `P7-E003` and `P7-E006` read `../P7-E002/`; `P7-E004b` reads `../P7-E004/`; `P7-E008d`, `P7-E008e`, `P7-E011b`, and `P7-E020` reference `../P7-E011/` (and `P7-E008e` also `../P7-E008b/`); `P7-E009b` references `../P7-E009/`; `P7-E013` and `P7-E022` reference `../P7-E012/`; `P7-E020` and `P7-E026` reference `../P7-E005/`. These checks compare a new run with its predecessor. They will report missing inputs in this package. The released results files do not change.
3. **Path and host-name redaction.** In copied text files, absolute local paths were replaced by relative paths (`../`) or by the placeholders `<home>` and `<workspace>`, and the machine host name by `<hostname>`. These edits touch logs, `env.txt` files, one diff header, and two `config.yaml` entries that record the interpreter path (`P7-E011b/config.yaml`, `P7-E011b/e011_copy/config.yaml`). sha256 values that a run's README or log records for such a file can therefore differ from the released copy. Code files (`*.py`) were not changed, except as noted next. Docstrings in evlog.py were edited after the runs; code sha256 values recorded in run notes may differ for that file only. In the reproduction notes (`재현.md`), temporary working-folder paths were replaced by `<scratch>`.
4. **Internal notes.** Many run READMEs, `재현.md` (reproduction report), `대장행.md` (ledger row), and log lines are in Korean and refer to design documents and decision IDs (for example `02_설계.md`, `P7-34 = A`, `D-P7M-12`) that are not part of this package. References to one withheld development run were replaced by `[withheld run]`.
5. Timing values in logs are records of the run, not results. The paper reports no wall-clock results from these runs.

## License

- **Code:** MIT License, see `LICENSE`. This covers the source code (`*.py` and other scripts), configuration files, and documentation.
- **Data:** Creative Commons Attribution 4.0 International (CC BY 4.0), see `LICENSE-DATA` and https://creativecommons.org/licenses/by/4.0/legalcode. This covers all result data files: every `.csv`, `.json`, and `.jsonl` file and every run log (`log*.txt`, `stdout*.txt`, `stderr*.txt`), and the separate raw-log archive.

## Citation

To be added after publication (paper DOI and Zenodo DOI).

## Open items before publication

- Choose the repository name and create the Zenodo records (this repository and the raw-log archive `embargate-rawlogs-v1.zip`).
- Review the Korean internal notes.
