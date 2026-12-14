# E39 — Delta lists and TUF-style metadata (main paper, Section V-L)

Run E39 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `p0_39.py`, `run_l39.py`, `run_s39.py`, `run_o39.py`, `run_v39.py --mode vs|vo|vl`, `run_w39.py`, `analyse39.py`, each with `--config config.yaml --out out/<part>` (full command line in "Run notes"). They read byte copies of E14/E18/E26/E34/E36 files from `../ref/` and `../e036/` (paths in `config.yaml`).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E39 — delta CRL and TUF-style baselines at the same freshness bound, attainment witness

Pre-registration: `01_B12_사전등록.md` v1 (fixed by commit fda0bc25 before this run; decisions  to ).
Parts in registration order: P0 checks, L' (history), S' (simulator re-encoding), O' (implementation re-encoding), V (real-object validation), W (witness), analysis.

## What

- Chained epoch certificates (chain, E36 values) compared with (e) full signed list, (f) delta CRL (RFC 5280 5.2.4, 12 configurations: traditional w = 1, M in {1, 4, 16, 64, 256, 1024, inf}; sliding window M = 1, w in {4, 16, 64, 256, 1024}) and (g) TUF-style timestamp + snapshot + list, all at the same freshness bound.
- Hypotheses H22 to H25 (registration section 4), epsilon_3 = 0.10. Verdicts in `out/hypotheses.csv`.
- Invariants I-39-1 to I-39-4, regressions R-39-L, R-39-S1, R-39-S2, R-39-O, validation V-1' to V-3', determinism determinism check: `out/checks.csv`.
- Witness of the attainment of the Proposition 1 bound (expected N1 = L + d - theta - 2): `out/W/witness.csv`.

## Reproduce

Environment: Python 3.10.11; the simulator parts use the E08 frozen venv (`env.txt`), analysis uses the system Python (standard library only). Set `PYTHONUTF8=1`. The reference copies of E14/E18/E26/E34/E36 files are read from `../ref` and `../e036` (paths in `config.yaml`, sha256 checked by `p0_39.py`).

```
python -B p0_39.py --config config.yaml --out out/P0 && python -B run_l39.py --config config.yaml --out out/L && python -B run_s39.py --config config.yaml --out out/S && python -B run_o39.py --config config.yaml --out out/O && python -B run_v39.py --config config.yaml --mode vs --out out/V && python -B run_v39.py --config config.yaml --mode vo --out out/V && python -B run_v39.py --config config.yaml --mode vl --out out/V && python -B run_w39.py --config config.yaml --out out/W && python -B analyse39.py --config config.yaml --out out
```

Second passes for determinism check: `run_l39.py --out out/L_pass2_d39`, `run_s39.py --out out/S_pass2_d39 --seeds_to 20`, `run_o39.py --out out/O_pass2_d39 --seeds_to 20` (determinism check compares seeds 1-20 of the first pass with these).

Expected run time on a 16-thread desktop CPU: P0 under 1 min, L' about 5 min, S' about 2 min, O' about 1 min, V about 30 min (V-L about 26 min), W under 1 min, analysis under 1 min.

## Files

- `p0_39.py`, `run_l39.py`, `run_s39.py`, `run_o39.py`, `run_v39.py`, `run_w39.py`, `analyse39.py`, `config.yaml`
- `code/e039enc.py` (object encoder), `code/e039trace.py` (response-trace wrapper), `code/e039re.py` (per-|Rev_0| tables and shadow states), `code/e039witness.py` (witness schedule), `code/common39.py` (helpers)
- `env.txt`, `log.txt` (all part logs concatenated), `sha256.txt`
- `out/P0/p0_checks.txt`
- `out/L/`: `L39_table.csv`, `L39_catchup.csv`, `R39_L.csv`, `L39_checks.csv`, `log.txt`; `out/L_pass2_d39/`
- `out/S/`: `rerun_e_rev0.csv`, `results.csv` (one row per run and |Rev_0|), `summary.csv`, `log.txt`; `out/S_pass2_d39/`
- `out/O/`: `rerun_e_results.csv`, `rerun_e_hosts.csv`, `hosts_reenc.csv`, `runs_reenc.csv`, `summary_peak.csv`, `log.txt`; `out/O_pass2_d39/`
- `out/V/`: `vl_results.csv`, `vs_results.csv`, `vo_results.csv`, `checks_*.csv`, `log_*.txt`
- `out/W/`: `witness.csv`, `log.txt`
- `out/`: `hypotheses.csv`, `checks.csv`, `accounting.csv`, `S12a_L.csv`, `S12b_S.csv`, `S12c_O.csv`, `summary.csv`, `fig_L_cum.csv`, `fig_S_ratio.csv`, `analysis_log.txt`
- `results.csv`, `summary.csv` at the top level are copies of `out/S/results.csv` and `out/summary.csv`.

## 구현 선택 (implementation choices, no effect on the registered metrics unless stated)

- E39i-1 base of a delta: b(k) = largest base epoch <= max(0, k - w) for k >= 1; Delta_k is issued for every k >= 1; epoch 0 has the base list only. I-39-3 is checked as b <= max(0, k - w), b < k, b a base epoch. The literal text "b(k) <= k - w" cannot hold for k < w together with the registration's note that w >= 20 means base 0 fixed; this reading follows the note.
- (f1) response: Delta_K if K >= 1 and the held number >= b(K); otherwise B_K if K is a base epoch; otherwise [B_b(K), Delta_K]. (f2) counts 1 request, or 2 when a base is needed (K = 0 counts as 2).
- (g) versions start at 1; snapshot and list are re-signed only when the list changes; (g1) attaches snapshot and list when v(K) > v(held) with v(-1) = 0; (g3) counts 1 + 2 x attach requests.
- sign = sum of signed object lengths issued; state: (f) = locally constructed list body length, (g) = held timestamp + snapshot + list signed, (e) = held signed list.
- peak_reg_bytes counts responses with send tick >= warm-up end.
- V-S uses synthetic definition hashes sha256("p7e039-def-%d").
- O' wraps the E36 link and gate classes by subclassing at load time (no byte of the reused files is changed).
- W: twelve cases = ten (d, theta) cases on the E26 simulator with P_fix plus d = 60, theta = 0 on the implementation with the chained gate and (e); the implementation has no clock offset parameter. Only the workload script (one revocation at tau = (k - 1)L + 1, one call at t* = kL + d - 1 - theta, k = 3) and the response delays (0, or d when the latest number at the send tick is >= k) are set.
- T-2 code facts (from `out/P0/p0_checks.txt`, P0-6): same-tick order `PRI_REVOKE, PRI_REG, PRI_SIGN, PRI_ARRIVE, PRI_SEND, PRI_CALL, PRI_TIMEOUT = 0..6` (E26 `run.py` line 49; freshgate `sched.py` line 11); periodic query at registry tick kL - theta_h (`run.py` lines 307, 827); P_fix freshness read at host time now + theta_h (`run.py` line 559); (e) expiry at host time (`run.py` line 578); the response is the latest object signed at the send tick (`run.py` `send`, `link.py` docstring lines 3-13).
