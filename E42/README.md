# E42 — Further gaps of the call-rate sweep (main paper, Section V-D)

Run E42 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml && python -B e042_analysis.py --run . --e017 ../E17 --manifest e042_manifest.json`.
- **Environment**: Python 3.10 with `numpy` (the same system Python as E17). Set `PYTHONIOENCODING=utf-8`.
- **Inputs**: `../E04b/` (nine csv files, sha256 in `config.yaml`, read by the built-in E17 regression of `run.py`) and `../E17/` (six csv files, sha256 in `e042_manifest.json`).
- **Seeds and settings**: `config.yaml` (the released E17 configuration with only `sweep.g` changed; see `config_vs_E017.diff`) and `e042_manifest.json` (run identity, seeds, input sha256).
- **Main output files**: `results.csv`, `results_extra.csv`, `summary.csv`, `ci.csv`, `compare.csv`, `e042_regression_R42.csv`, `e042_checks.json`, `e042_crossover_combined.csv`, `e042_indifference.csv`, `e042_indifference_band.csv`, `e042_n3_split.csv`, `e042_crossover_w.csv`, `fig_e042_n3_vs_g.csv`, `log.txt`, `e042_analysis_log.txt`, `재현.md`. The "FAIL" in `verdict.md`, `verdict.json`, and `regression.csv` belongs to the built-in E17 check and is not a result of this run (see the run notes).
- **Edits for release**: `run.py` is byte-identical to the released `E17/run.py`, and `config.yaml` is the released `E17/config.yaml` with the grid of this run. The sha256 values in the run notes, `e042_manifest.json`, `sha256_copy_check.csv`, and logs are records of the original files.
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B13_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E42 — 호출률 스윕 격자 보강 · 교차 구간 · 구별 안 됨 구간 · N3 질의/검증 분할

- **근거(이것만)**: `01_B13_사전등록.md` v1(커밋 c0bbdfc2) 0절 · 4-3절 · 5절 R-42-1 · 6절 · 8절. 요약은 `02_설계.md` "설계 v1.9". 저자 결정(E42 필수).
- **무엇을**: E17 `run.py`를 바이트 그대로 쓰고 `config.yaml`의 `sweep.g`만 바꿨다. g ∈ {120, 150, 180, 210, 240, 270, 300, 360, 420, 480, 540, 600}(새 점 9 + 회귀 점 120 · 300 · 600) × r {0, 300} × L 300 · d 60 · p_late 0 × 7방식 × 시드 1–200 = 33,600회. 논리 정수 틱만 쓴다.
- **분석**(결과 전 고정, 판정 없음): `e042_analysis.py`. 본 실행 전에 작성하고 시드 1–2 스모크로 코드 경로만 확인했다(스모크 출력은 임시 폴더, 폐기).
- **재현 명령**(이 폴더를 `<root>/E42/`로, E04b의 9개 파일을 `<root>/E04b/`로, E17의 6개 파일을 `<root>/E17/`로 두고):
  `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml && python -B e042_analysis.py --run . --e017 ../E17 --manifest e042_manifest.json`
- **예상 실행 시간**: 이 PC(i5-13400, workers 8)에서 run.py 약 20초(`log.txt` 11:38:49–11:39:06), 분석 약 1초(`e042_analysis_log.txt`). 등록 추정 5–10분 안.
- **실행 위치**: 동기화 폴더 밖 로컬 복사본 `<home>/p7_e042_local/`(등록서 0절). 결과만 이 폴더로 옮겼다. 대조표 = `sha256_copy_check.csv`.

## 입력과 sha256

| 파일 | sha256 | 비고 |
|---|---|---|
| `run.py` | `06e6c9ee2c73562fd8b66b5f97558bc934b2a9c0d0b9548e7d880776118d6176` | E17 `run.py`와 같음(등록서 4-3절 값과 일치) |
| `config.yaml` | `ff2d0027df427090aeb4360fd0fd5ed4eb61413865e1bb43e276db93e785c928` | E17 config(`7e1a9dd2…`)에서 `sweep.g`만 바꿈. 전체 diff = `config_vs_E017.diff` |
| E04b 9개 csv | `config.yaml` `regression.*_sha256` 값과 일치(`log.txt` 5–13행) | run.py 내장 E017용 회귀 입력. 복사만 했다 |
| E17 6개 csv | `e042_manifest.json` `e017_inputs_sha256`와 일치(`e042_analysis_log.txt`) | R-42-1 기준 · 합친 격자의 E17 점 |

`config.yaml` 안의 `run_id` · `design_version` · 주석은 E17 값 그대로다. 등록서가 "config의 g 격자만 바꾼다"고 정했기 때문이다. E042의 실행 정보(실행 ID · 등록 판 · 시드 · w 격자 · 입력 sha256)는 `e042_manifest.json`에 따로 적었다. 같은 이유로 `log.txt`의 시작 · 끝 줄은 "E17 start/end"로 찍힌다(run.py 하드코딩).

## 실행 전 점검 P0-42

- E17 `results.csv`에 `q_total` · `v_total` · `v_toolsig` 열이 따로 있다(머리행). N3_full = q_total + v_total, N3_core = N3_full − v_toolsig(run.py `analyse`, config `accountings`). → **분할 가능, P0-42 통과.** run.py는 바꾸지 않았다.

## 분석 규칙(본 실행 전 고정 — `e042_analysis.py`)

1. **R-42-1**: g 120 · 300 · 600의 `results.csv` · `results_extra.csv` 행이 E17 같은 키(g, r, 방식, sub, 시드) 행과 바이트가 같아야 한다. 칸 번호(S01…)는 config 격자 순서로 매겨지므로 E042와 E017이 다르다. 그래서 **칸 번호 열만 같은 (g, r)의 E17 번호로 바꿔 넣고** 행 전체를 바이트 대조했다. 그 밖의 열은 손대지 않았다. 행 수 · 머리행 · 빠진 행도 대조한다.
2. **교차 구간**: E17-05 규칙(이웃한 두 g에서 N3 순서가 바뀌면 (g_lo, g_hi], 순서 함수는 run.py `order`와 같음). 합친 격자 = E17 10점 ∪ E42 12점 = 19점. 겹치는 g(120 · 300 · 600)는 E42 값을 쓴다(R-42-1로 같음이 확인됨). 쌍 (P_fix, a) · (P_fix, a_cache), 셈법 full · core, r 0 · 300.
3. **구별 안 됨 구간**: g마다 compare.csv의 rel = N3_Y / N3_P_fix − 1과 그 95% 구간(run.py의 시드 부트스트랩, E017과 같은 `Random(20261111)` 10,000회 행렬)을 쓴다. "P_fix_lower" = rel 하한 > ε3(0.10) — compare.csv `claim_*_better`와 같다. "Y_lower" = rel 상한 < −ε3. 나머지는 "undecided". **구현 선택**: E17 compare 규칙은 P_fix 쪽 주장만 정의하므로 반대쪽은 같은 rel에 −ε3을 대칭으로 둔 것이다(결과 전 고정).
4. **N3 분할**: 원시 행 합으로 1,000호출당 q · v_full · v_toolsig · v_core(= v_full − v_toolsig)를 낸다(방식 P_fix · a · a_cache). N3_w = 1000·(q + w·v)/calls, w ∈ {0, 0.5, 1, 2}로 교차 구간을 다시 계산한다(셈법 full은 v = v_full, core는 v = v_core). 자체 점검: w = 1 값이 summary N3_full · N3_core와 같다 · w = 1 교차 구간이 2번 결과와 같다.
5. 부트스트랩을 새로 돌리지 않았다. 등록서 0절의 `Random(20261214)`는 이 실행에서 쓰이지 않는다(E042의 구간은 모두 run.py compare/ci 산출물이다).

## 결과 (수치 출처: 아래 파일 — 코드가 계산)

- **R-42-1: PASS** — 8,400/8,400행, results 바이트 동일 8,400 · extra 바이트 동일 8,400 · 빠진 행 0 · 머리행 같음(`e042_analysis_log.txt`, `e042_checks.json`, 행별 `e042_regression_R42.csv`).
- **run.py 내장 회귀(E17 대 E04b)는 FAIL로 찍힌다** — 이것은 E017용 점검이다. 칸 번호를 키로 E04b 20칸 격자와 대조하므로 격자가 다른 E042에서는 구조적으로 맞지 않는다. 그래서 `invariants.csv`의 위반 1건 · `regression.csv` · `regression_derived.csv` · `verdict.json`/`verdict.md`의 "FAIL"은 E42 판정이 아니다. E042의 회귀는 R-42-1뿐이다(등록서 5절). 불변식의 나머지 240개는 통과했다(`log.txt` "invariants: 241 checks, 1 fail").
- 시도 실패 0 · 결측 0(`log.txt` 마지막 회귀 줄). 모든 행 attempts = 1, status = ok.
- **교차 구간**(`e042_crossover_combined.csv`): (P_fix, a) **(300, 360]** · (P_fix, a′) **(270, 300]** — full · core, r 0 · 300 모두 같다.
- **구별 안 됨 구간**(`e042_indifference_band.csv`): (P_fix, a) undecided g = {300} · (P_fix, a′) undecided g = {270, 300} — full · core, r 0 · 300 모두 같다. g별 값은 `e042_indifference.csv`.
- **N3_w 교차 구간**(`e042_crossover_w.csv`): w ∈ {0, 0.5, 1, 2} 모두 (P_fix, a) (300, 360] · (P_fix, a′) (270, 300]. 분할 원값은 `e042_n3_split.csv`.
- 자체 점검: w = 1 = summary 값 114/114행 · w = 1 교차 = 합친 교차(`e042_checks.json`).

## 회계

계획 33,600 · 첫 시도 완료 33,600 · 첫 시도 실패 0 · 재시도 0 · 결측 0 · 제외 0 · 미실행 0 · invalid-timer 해당 없음(논리 시계).

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` · `config.yaml` · `config_vs_E017.diff` | 실행 코드(E017과 바이트 같음) · 설정 · E17 대비 diff |
| `e042_analysis.py` · `e042_manifest.json` | E42 분석(결과 전 고정) · 실행 정보와 입력 sha256 |
| `env.txt` | python 판 · pip freeze · OS · CPU · RAM · GPU 명령 출력 |
| `log.txt` · `stdout_full.txt` · `stderr_full.txt` · `run_rc.txt` · `wall_start.txt` · `wall_end.txt` | run.py 로그 · 표준 출력 · 표준 오류(0바이트) · 종료 코드 · 벽시계 기록 |
| `e042_analysis_log.txt` · `e042_analysis_stdout.txt` · `e042_analysis_stderr.txt` | 분석 로그 |
| `results.csv` · `results_extra.csv` | 행 = (칸, 방식, 시드) 1회, 33,600행 |
| `summary.csv` · `ci.csv` · `compare.csv` · `crossover.csv` · `fig_n3_vs_g.csv` · `pfix_cells.csv` · `h4.csv` · `h3.csv` · `invariants.csv` | run.py 산출(E42 격자만) |
| `regression.csv` · `regression_derived.csv` · `verdict.json` · `verdict.md` | run.py 내장 E17-대-E04b 점검 산출(E042에는 해당 없음, 위 설명) |
| `e042_regression_R42.csv` · `e042_checks.json` | R-42-1 |
| `e042_crossover_combined.csv` · `e042_indifference.csv` · `e042_indifference_band.csv` · `e042_n3_split.csv` · `e042_crossover_w.csv` | 4-3절 분석 |
| `fig_e042_n3_vs_g.csv` | 그림 데이터(합친 19점, P_fix · a · a′ N3 full/core와 CI) |
| `sha256_copy_check.csv` | 로컬 복사본 ↔ 이 폴더 sha256 대조 |

## 구현 선택(결과에 영향 없음)

- 병렬 workers 8(config 값, 등록서 10절 병렬 8). 결과는 정렬 뒤 기록되어 병렬도와 무관하다.
- 분석의 "Y_lower" 대칭 규칙(위 3번) · R-42-1의 칸 번호 대입(위 1번)은 등록서 문장을 코드로 옮길 때 정한 것이다. 본 실행 전에 고정했다.

## 한계

- 같은 PC · 같은 실행자다. 독립 재현 전이다(등록서 8절: 독립 재현자가 전체를 다시 돈다, 허용 오차 0).
- p_late 0 스윕이라 P_fix = P다(E17 README 한계와 같음).
