# E43 — Host timeouts (main paper, Section VI-C)

Run E43 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (regression check only: `--regress-only`).
- **Environment**: Python 3.10; implementation and timing runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Inputs** (relative paths, sha256 checked at start against `inputs_sha256` in `config.yaml`): `../E18/run.py`, `../E18/config.yaml`, `../E18/results.csv`, `../E18/sims/sim_e018.py`, `../E18/sims/cum_e018.py`, `../E18/code/canon.py`, `../E18/code/evlog.py`, `../E14/config.yaml`.
- **Seeds and settings**: `config.yaml`.
- **Main output files**: `results.csv`, `summary.csv`, `fig_n2host.csv`, `regression_R43.csv`, `log.txt`, `log_regress.txt`, `재현.md`.
- **Edits for release**: the expected sha256 values in `config.yaml` were updated to the released E18 and E14 files; `manifest_sha256.txt` and the sha256 values in logs are records of the original run.
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B13_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E43 — host timeout별 사용자 실패율 (완료)

- 근거: `01_B13_사전등록.md` 4-4절 · 0절 · 5절(R-43-1 · I-43-1) · 8절. 저자 결정. 판정 없음(기술).
- **상태: 본 실행 완료(2026-12-14 21:13:24–21:14:35, `log.txt`).** 그 전에 한 번 멈췄다(아래 "중단과 재개"). 독립 재현 전이다.

## 결과 (`summary.csv` · `fig_n2host.csv`, 시드 1–200 합산, 합집합 셈)

| 방식 | τ(틱) | 값이 0인 칸 | 최대 N2_host | 최대 칸 | 그 칸의 기존 N2 |
|---|---|---|---|---|---|
| P_fix | 30 | 8/48 | 0.062309 | D16m4 | 0.014279 |
| P_fix | 60 | 8/48 | 0.041995 | D16m4 | 0.014279 |
| P_fix | 120 | 10/48 | 0.034352 | D06m4 | 0.015272 |
| P_fix | 180 | 18/48 | 0.027915 | D06m4 | 0.015272 |
| P_fix | 300 | 22/48 | 0.017042 | D06m4 | 0.015272 |
| e | 30 | 8/48 | 0.051329 | D16m4 | 0.005133 |
| e | 60 | 8/48 | 0.032367 | D06m4 | 0.005466 |
| e | 120 | 10/48 | 0.024530 | D06m4 | 0.005466 |
| e | 180 | 18/48 | 0.017723 | D06m4 | 0.005466 |
| e | 300 | 26/48 | 0.006303 | D06m4 | 0.005466 |

- R-43-1 PASS(19,200/19,200행 바이트 동일) · I-43-1 PASS(N2_host(360) ≠ N2인 실행 0) (`log.txt`).
- 회계: 계획 19,200 · 첫 시도 완료 19,200 · 첫 시도 실패 0 · 재시도 0 · 결측 0 · 제외 0 · 미실행 0.
- 비교의 한계(등록 문장): "(a) waits for each query as well; we did not count that wait against host timeouts."
- τ 값의 현실 근거(프레임워크 기본 timeout)는 미확인 과제이며 확인하지 않았다.

## 중단과 재개

- 19:50–19:51 사전 점검(`log_regress.txt`)에서 R-43-1을 확인한 뒤 본 실행 전에 멈췄다. 이유는 아래와 같다. 사전 점검 중 실행별 보류 건수를 메모리에서 셌지만 파일이나 화면에 내지 않았다.
- 저자 결정(합집합 · `run.py` 추가)이 나왔다. 등록 문서 정정 표 6 · 7행, 커밋 1310c448(본 실행 전).
- 재개 때 코드는 바꾸지 않았다(run.py 56282aa4a303 · e043obs.py ef2622e4636a). `config.yaml`의 `n2_host_rule`만 null → "union"으로 바꿨다. `log_regress.txt` · `log_guard_no_main_run.txt`의 config sha256은 바꾸기 전 값이다.

### 멈춘 이유(당시 기록)

등록식은 "(보류 시간 > τ인 정상 호출 + 기존 오차단) ÷ 정상 호출"이다. 기한 거부된 호출은 보류 시간이 360틱이다. 그래서 τ < 360이면 두 항에 모두 든다. 보류 뒤 철회로 막힌 호출도 겹칠 수 있다. 등록서는 겹친 호출을 한 번 셀지 두 번 셀지 적지 않았다. I-43-1은 두 방식에서 모두 성립하므로 구별해 주지 않는다.

- `union`: 겹친 호출을 한 번 센다. 값은 "실패한 정상 호출의 비율"이다.
- `sum`: 식의 + 를 글자대로 더한다. 겹친 호출을 두 번 센다. 값은 비율이 아닐 수 있다.
- 두 방식의 차는 E018의 기존 값으로 정해진다: `rule_gap_from_E018.txt`.

`config.yaml`의 `n2_host_rule`이 null이면 `run.py`는 본 실행을 거부한다(`log_guard_no_main_run.txt`).

## 명령

폴더 배치: `<root>/E43/`(이 폴더) · `<root>/E18/`(run.py · config.yaml · results.csv · sims/*.py · code/*.py) · `<root>/E14/config.yaml`. 작업본은 `<home>/p7_e043_local/`.

- 회귀만: `<home>/p7_e019_local/venv/Scripts/python.exe -B run.py --config config.yaml --regress-only` (이 PC에서 약 67초, 병렬 8)
- **본 실행(재현 명령)**: `<home>/p7_e019_local/venv/Scripts/python.exe -B run.py --config config.yaml` (이 PC에서 71.3초, 병렬 8). 같은 19,200회를 돌고 R-43-1을 다시 확인한다.

## 구현 선택

- `code/e043obs.py`는 `finalize`를 원래 함수 호출 뒤 기록만 하도록 감싼다. 난수 · 사건 예약 · 상태를 바꾸지 않는다.
- 보류 시간 = 최종 판정 틱 − 호출 틱(보류에 들어간 호출). 도착 즉시 판정된 호출은 0이다. 대상은 기존 N2 분모와 같다(데우기 300틱 이후 정상 호출).
- 등록서가 이름을 댄 새 파일은 `code/e043obs.py`뿐이었다. 구동기 `run.py`를 더했다(저자 결정). E18 `run.py`의 함수를 import하며 고치지 않았다.
- 칸 값은 기존 N2처럼 시드 합산 비율로 낸다. 신뢰구간은 등록에 없어 내지 않는다.

## 파일

`run.py` · `code/e043obs.py` · `config.yaml` · `env.txt` · `log_regress.txt` · `stderr_regress.txt`(0바이트) · `regression_R43.csv`(19,200행) · `log_guard_no_main_run.txt` · `rule_gap_from_E018.txt` · `manifest_sha256.txt`.
본 실행 파일: `results.csv`(실행별 원값 19,200행 = E18 열 + τ별 보류 건수) · `summary.csv`(칸 × 방식 × τ 480행) · `fig_n2host.csv`(96행) · `log.txt` · `stderr_main.txt`(0바이트).
