# E41 — Adopted recovery rules and proxy-process restarts (main paper, Section V-G)

Run E41 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): parts K, K-ref, F and F-ref: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml`; part P (process restarts): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B code/e041proc.py run --config P/config.yaml` (notes in `P/README.md`). `--analyse-only` needs the per-job `parts/` folder, which is not released.
- **Environment**: Python 3.10; implementation and timing runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Inputs** (relative paths, sha256 checked at start against `config.yaml`): `../E18/impl/config.yaml`, `../E34/results.csv`, `../E34/config.yaml`, and the 48 files `../E18/impl/parts/direct__<cell>/results.csv`. The last 48 files are in the separate raw-log archive (see "Raw logs" in the top-level README); move `P7-E018/impl/parts` of the archive to `E18/impl/parts` first.
- **Seeds and settings**: `config.yaml`, `P/config.yaml`.
- **Main output files**: `K/` and `F/` (`results.csv`, `results_ref.csv`, `hosts.csv`, `summary.csv`, `checks.csv`, `verdicts.csv`, `K/pair_ci.csv`), `checks.csv`, `verdicts.csv`, `status.json`, `log.txt`; part P: `P/` (`results.csv`, `results_retry.csv`, `hosts.csv`, `summary.csv`, `checks.csv`, `verdicts.csv`, `timing.csv`, `log.txt`); `parts_no_logs.zip` (per-job results and hosts files of parts K and F, without event logs); `재현.md`, `P/재현.md` (records of the independent reruns, in Korean).
- **Not released**: the per-run folders of part P (`P/parts/`: event logs, connection-error lists, proxy stderr and observation files) and the event logs of parts K and F.
- **Edits for release**: the expected sha256 values in `config.yaml` and `P/config.yaml` were updated to the released bytes of the reused code; `manifest_sha256.csv`, `local_copy_sha256.csv`, and the sha256 values in logs are records of the original run. `status.json` of the top folder still marks part P as not run, because part P ran separately after it was written.
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B13_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E41 — 채택 복구 구성 RC300w의 정상 운영(부 K)과 범위 응답 장애(부 F)

- **무엇을**: 채택 복구 구성 RC300w(RC-1 ω = 300 · RC-2 · RC-3 체크포인트 파일)를 한 구현(E34 하네스, direct 모드, 논리 시계)에서 돌린다. 부 K = 장애 없음, E18 구현 격자 48칸 × 시드 1–30. 부 F = E34 정의 그대로의 범위 응답 장애 F1a · F1b · F1c · F2 × G15 · D06m2 · D16m2 × 시드 1–200. 회귀 부 K-ref(NR, 48칸 × 시드 1–5)와 F-ref(F3a RC300w D16m2 시드 1–10).
- **이번 실행 범위**: 부 K · K-ref · F · F-ref만. **부 P(실제 프록시 프로세스 재시작, 120회)는 이 실행에 없다**(다음 호출). 그래서 H30은 부 F 한정 판정이고, H29는 부 K · F 한정이다.
- **등록**: `01_B13_사전등록.md` v1(등록 커밋 c0bbdfc2) — 0절 공통 규칙 · 4-2절 E41 · 5절 R-41-1 · R-41-2 · I-41-1 · 6절 · 8절. 설계 요약 `02_설계.md` "설계 v1.9". 저자 결정(RC300w) · 저자 결정(부 P 포함, u = 30틱 — 이 실행 밖).
- **재현 명령 한 줄**(이 폴더에서, E08 기록과 같은 freeze의 venv, `PYTHONUTF8=1`): `python -B run.py --config config.yaml`
  - 입력 경로는 config의 상대 경로(`../E18/impl/parts/direct__<칸>/results.csv` · `../E34/results.csv` · 두 config)다. 시작 때 sha256을 대조하고 다르면 멈춘다.
  - 실제 실행: 동기화 폴더 밖 로컬 복사본 `<home>\p7_e041_local\실험\E41`, 파이썬 `<home>\p7_e019_local\venv\Scripts\python.exe`(E19 로컬 venv, freeze = E08 기록 72줄, 차이 0 — `env.txt`).
  - 분석만 다시: `python -B run.py --config config.yaml --analyse-only`(로컬 `parts/`가 있어야 한다).
  - 시험 실행(값은 버림): `... --out <다른 폴더> --seeds 1,2`
- **환경**: `env.txt`(명령 출력 그대로). Python 3.10.11. 설치 0 · 네트워크 0 · 비용 0 · GPU 미사용.

## 실행 전 점검 P0-41

- **P0-41-1**: `E34/results.csv`의 (조건, 방식) 쌍은 21개다(K0 · F1a · F1b · F1c · F2 × {NR, RC60, RC300} + F3a · F3b × {NR, RC300, RC300w}). RC300w × F1a/F1b/F1c/F2 행은 없다. 그래서 부 F 12(조건 × 칸) 전부를 새로 돌렸다. 재사용한 E34 값은 없다(F-ref 회귀 대조만).
- **P0-41-2**: E34 하네스 바이트 그대로 — `run_e034.py` = `E34/run.py`(sha256 046fd48e…), `code/e034h.py`(0338bf45…), `code/e021h.py`(907bd32c…), `code/freshgate/` 20파일(E34 config의 sha256). **다만 E34 `main()`은 (조건, 방식) 21쌍과 3칸을 코드에 고정해 두어 config만으로는 부 K(K0 × RC300w, 48칸)와 부 F(F1–F2 × RC300w)를 돌릴 수 없다.** 그래서 새 구동기 `run.py`가 `run_e034.run_one`(그리고 `stale_intervals` · `first_after` · `pct` · 열 목록)을 import해 부르기만 한다. 하네스 파일은 한 바이트도 바꾸지 않았다(시작 때 sha256 대조, `log.txt`). 아래 E41-01.
- **P0-41-4**: RC-3 체크포인트는 `e034h.RecoveringGate._write_ckpt`가 프로세스 밖 디스크 파일(`<out>/parts/_ckpt/<작업>/h<호스트>.json`, `.tmp` → `os.replace`)로 쓴다. 새 게이트는 `load_ckpt`로 같은 경로를 읽는다(e034h.py 84–117행). 부 K · F에는 재시작이 없어 읽기는 일어나지 않는다(F-ref F3a에서만 읽음). 새 OS 프로세스가 같은 파일을 읽는지는 부 P의 몫이다.
- P0-41-3(부 P 재연결 경로)은 이 실행의 대상이 아니다.

## 구현 선택 (등록에 없는 결정, 본 실행 전에 코드로 고정)

- **E41-01 구동기.** P0-41-2 대로 E34 `main()`을 쓸 수 없어 새 `run.py`가 `run_one(cfg, cond, method, cell, seed, ckpt_dir)`을 직접 부른다. 작업 단위 · 재시도 · 사건 로그 gz · `random.seed(20261209)` 가드는 E34 `job()`과 같은 절차다. E034의 H1–H3 · H5-34 확인은 E41 등록 회귀가 아니므로 돌리지 않았다(E41 회귀는 5절 R-41-1 · R-41-2 · I-41-1). 두 번 돌려 비교하는 H5-34식 결정성 확인은 등록 8절에 따라 독립 재현자가 한다.
- **E41-02 칸.** 48칸 값 = `E18/impl/config.yaml` `cells`(시작 때 같음을 대조). 부 F 세 칸 = E34 config 값(같음 대조). N1 경계 `n1_bound`는 `run_one`이 쓰는 식 L + d − 2(d = 10 칸 308, d = 60 칸 358)다. G15 · D16m2 358 · D06m2 308은 원고 값과 같다.
- **E41-03 지표 열.** `run_one`의 `calls`는 데우기 전 호출까지 센다. 그래서 같은 사건 로그를 하네스의 `evlog.metrics`(바꾸지 않음)에 다시 넣어 데우기 뒤 호출 수 · normal · normal_err · q_total · v_total · v_toolsig · held를 얻는다(열 `m_*`). N2 = Σnormal_err / Σnormal. N3_full = 1000 × Σ(q_total + v_total) / Σ데우기 뒤 호출(E18 `run.py` 615행). N3_core = N3_full에서 v_toolsig를 뺀 것(E18 `run.py` 1004행). req_per1000 = 1000 × Σq_total / Σ데우기 뒤 호출(E018에서 req_total = q_total 확인됨). **bytes_per1000은 내지 않았다.** E34 하네스에는 `/epoch/latest` 응답 바이트 관찰이 없다. 대신 E34-09 정의의 `range_bytes_all`(실행 전체 범위 응답 바이트)을 낸다.
- **E41-04 자체 점검(판정 아님).** K-ref에서 다시 계산한 열(데우기 뒤 호출 · normal · normal_err · q_total · v_total · v_toolsig · N1_run · held)이 E18 부 I `P_fix` 행의 같은 열과 같은지 센다(`K/checks.csv`). H28의 NR 쪽 값을 E18 결과 파일에서 읽어도 되는지 보는 점검이다.
- **E41-05 H28 짝 부트스트랩.** 칸마다 RC300w(이 실행)와 NR(E18 부 I `P_fix`, 같은 칸 · 시드) 둘 다 완료된 시드를 짝으로 쓴다. 재표집 1회 = 시드 30개 위치를 복원 추출한다. 난수는 `random.Random(20261214)` 하나를 config 칸 순서(G01 … D16m4)로 이어 쓴다. N2와 N3_full은 같은 추출을 쓴다. 통계량은 합의 비다: N2 차 = N2(RC300w) − N2(NR), N3 상대 차 = N3_full(RC300w) / N3_full(NR) − 1. 10,000회, 구간 = 정렬한 값의 250번째 · 9,750번째(E35 K35-8). "높다" = N2 차 하한 > ε2 = 0.01, N3 상대 차 하한 > ε3 = 0.10. H28 = 48칸 가운데 "높다"가 하나라도 있으면 기각.
- **E41-06 H29 분모.** 등록 문구 "모든 완료 실행"대로 부 K · F의 모든 완료 RC300w 실행(주입 불성립 실행 포함)을 주 판정으로 쓴다. E034식(성립 호스트 ≥ 1 실행) 값도 `F/summary.csv` `safety_ok`에 둔다. 회귀 부(K-ref · F-ref)는 H29에 넣지 않는다.
- **E41-07 H30.** 부 F에서 주입이 성립한 호스트의 stuck(E34 3-8절 · E34-05 정의, 끝 잘림 포함) 합. 부 P가 없으므로 결과 문구는 "부 F 한정"이다. 주입 불성립 (실행, 호스트)는 0절대로 분모에서 빼고 조건별로 센다(`F/summary.csv` `hosts_planned` · `hosts_established` · `not_established_rate`).
- **E41-08 NR 기준.** H28 · I-41-1의 NR 값은 E18 부 I 결과 파일(시드 1–30)이다. R-41-1(시드 1–5 로그 바이트 일치)과 E41-04가 그 결과를 이 하네스가 다시 만든다는 근거다.
- **E41-09 내지 않은 E34 지표.** Δstale · extra_req · extra_bytes(E34 K0 짝 필요)는 4-2절 지표 목록에 없어 내지 않았다. fail_visible · R_proc는 부 P 지표다.
- **E41-10 병렬 · 묶음.** 병렬 14 프로세스, 작업 = (부, 조건, 칸, 시드 10개 묶음; K-ref는 5개). 논리 시계라 결과는 병렬도와 무관하다.
- **E41-11 재시도 행.** 첫 시도 행만 집계에 쓴다. 재시도 행은 `*/results_retry.csv`(있을 때만).
- 시험 실행: 임시 폴더 `e041smoke/`, 시드 1–2(수치 폐기).

## 출력 파일

| 파일 | 내용 |
|---|---|
| `K/results.csv` | 부 K RC300w 실행마다 1행(48칸 × 시드 1–30) |
| `K/results_ref.csv` | 부 K-ref NR 실행마다 1행(48칸 × 시드 1–5) |
| `K/hosts.csv` | 부 K (실행, 호스트)마다 1행(체크포인트 쓰기 · 바이트 등) |
| `K/summary.csv` | 칸마다 RC300w 값과 같은 시드의 NR(E18) 값 |
| `K/pair_ci.csv` | H28: 칸마다 N2 차 · N3_full 상대 차의 점 · 95% 구간 · "높다" |
| `K/checks.csv` · `K/verdicts.csv` | R-41-1 · E41-04 · I-41-1 / 무효 여부 · H28 · H29(부 K) |
| `F/results.csv` · `F/results_ref.csv` · `F/hosts.csv` | 부 F 실행 · F-ref 실행 · 부 F (실행, 호스트) |
| `F/summary.csv` | (조건, 칸)마다 E34 `summary.csv`와 같은 식의 열 + N3 · req · 체크포인트 바이트 |
| `F/checks.csv` · `F/verdicts.csv` | R-41-2 · E34 H4-34 · E21-03 / 무효 여부 · H29(부 F) · H30(부 F 한정) · 주입 불성립 5% 초과 |
| `checks.csv` · `verdicts.csv` · `status.json` | 위 두 부를 모은 것 · 회계 |
| `log.txt` · `console_stdout.txt` · `console_stderr.txt` | 실행 기록(시작 · 끝 시각, 입력 sha256 대조, 작업별 완료, 점검, 판정) · 표준 출력 · 오류 |
| `local_copy_sha256.csv` | 원본 대 로컬 복사본 sha256 |
| `manifest_sha256.csv` | 이 폴더 파일의 sha256 · 바이트 |
| `run.py` · `run_e034.py` · `code/` · `config.yaml` · `env.txt` | 구동기 · E34 하네스 바이트 사본 · 설정 · 환경 |
| `parts_no_logs.zip` | `parts/`(작업별 results · hosts) 압축본. 사건 로그 `logs.jsonl.gz`는 로컬 복사본 `<home>\p7_e041_local\실험\E41\parts\`에만 있다(실행별 sha256 = `results*.csv` `log_sha256`) |

## 실행 시간 (실행 관리 기록, 지표 아님)

- 본 실행: `log.txt` 첫 줄 · 끝 줄(2026-12-14 11:47:44–11:56:02 KST, 약 8분). 등록 자원 추정(부 K 약 26분 + 부 F 약 43분) 안이다. E34 README가 적은 체크포인트 쓰기 약 70 ms/회보다 이번 로컬 디스크 쓰기가 빨랐다(측정하지 않음, 관찰만).
- 시험 실행(시드 1–2, 109작업)은 약 20초였다.

## 판정 결과가 나온 곳

- 무효 여부: `K/verdicts.csv` 1행 · `F/verdicts.csv` 1행(근거 `K/checks.csv` · `F/checks.csv`).
- H28: `K/verdicts.csv` 2행, 칸별 값 `K/pair_ci.csv`.
- H29: `K/verdicts.csv` 3행(부 K) · `F/verdicts.csv` 2행(부 F). 부 P 미실행.
- H30(부 F 한정): `F/verdicts.csv` 3행, 조건 · 칸별 `F/summary.csv` `stuck`, 호스트 행 `F/hosts.csv`(`stuck` = 1). 등록 판정 줄대로 기각이면 (칸, 시드, 호스트) · 값 · 원인 관찰을 대장 비고에 적는다. 관찰(판정 아님): stuck 호스트 행은 `F/hosts.csv`에서 `stuck` = 1인 행 하나이고, 같은 (조건, 칸, 시드, 호스트)는 E34 README "판정 결과가 나온 곳"이 RC300으로 적은 F1b D06m2 시드 191 호스트 1과 같다. 재시작이 없는 부 F에서 RC300w와 RC300은 체크포인트 쓰기만 다르다.
- 주입 불성립 5% 초과: `F/verdicts.csv` 4행.
- 회계: `status.json`.
