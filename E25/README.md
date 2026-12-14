# E25 — Statistics recount (no new runs; inputs from E13, E14, E16, and E18)

Run E25 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python -B run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E25 — 기존 결과 재집계 (B06 지적 15 · 18 · T2)

- **근거(이것만)**: `01_B06_사전등록.md` v1.2(커밋 e04f33e1) 0절 공통 규칙 · 9절(A · B · C · D · 하네스 확인). 계획표 `02_설계.md` 8절 E25 행. 실행 시점: E18 재현 판정 "재현"(`../E18/재현.md`) 뒤 1회(9절 W6).
- **무엇을**: 새 시뮬레이션 · 새 실행 없음. 기존 csv만 읽어 다시 집계한다.
  - A. N1 분포: (칸, 방식)마다 실행 단위 · 사건 단위 중앙값 · 평균 · P95 · P99 · 최댓값. 사건 단위 P95 · P99는 시드 군집 부트스트랩 95% 구간. 대상 E13 18칸 × 4방식 · E14 48칸 × 8방식 · E18 부 S(114 묶음) · 부 I(96 묶음).
  - B. 시드 수 민감도: n ∈ {30, 50, 100, 200}. (i) 시드 1–n, (ii) `Random(20261121)` 비복원 부분집합 200개. E13 · E18 부 S 18칸 × {P_fix, (e)}의 N1 최댓값 · N2 · N3 점값. (ii)는 2.5 · 50 · 97.5 백분위. (i)의 CI 폭은 n마다 `Random(20261111)` 새 행렬.
  - C. N2 원인 분할: E13 열 합산과 범주 대응.
  - D. 옛 번호 도착 · 단조(T2): 기존 로그에 인증서 번호가 없다 → "not available". catch-up 수만 센다.
  - 하네스 확인: 입력 sha256 · 재집계 값 = 원 `summary.csv`.
- **재현 명령(한 줄)**: `python -B run.py --config config.yaml` (이 폴더에서, 시스템 Python 3.10.11 + numpy 2.2.6)
- **예상 실행 시간**: 약 3–4분(스모크 기준, 기록용). 등록서 9절 추정 10–20분 안. 벽시계 값은 어떤 지표 · 판정에도 쓰지 않는다.
- **환경**: `env.txt`(Bash 명령 출력 그대로). 설치 0 · 네트워크 0 · LLM 0 · 비용 0.

## 입력 (읽기만, 경로는 `실험/` 기준)

| 입력 | 경로 | 기대 sha256(앞자리) | 기대값 출처 |
|---|---|---|---|
| E13 results | `E13/results.csv` | d984c9f825fe | 등록서 9절(등록값) |
| E13 summary | `E13/summary.csv` | 14b0ce73790191df | `E13/재현.md` 42행 |
| E14 results | `E14/results.csv` | 1da88829bd6a73c4 | 등록서 9절(등록값) |
| E14 summary | `E14/summary.csv` | 6bd43cd3238b180b | `E14/재현.md` 54행 |
| E16 results | `E16/results.csv` | fcae2292…(전체) | `E18/config.yaml` inputs |
| E16 summary | `E16/summary.csv` | c60b8a05366dbaa2 | `E16/재현.md` 48행 |
| E18 results(부 S · I 사용) | `E18/results.csv` | cbbd8dff400f6fd1 | `E18/재현.md` |
| E18 summary | `E18/summary.csv` | 479b4b021b2605b0 | `E18/재현.md` |

실행 시작 때 전체 sha256을 계산해 `input_sha256.csv` · `log.txt`에 적는다. 하나라도 다르면 계산하지 않고 멈춘다(0절 55행 하네스 무효).

## 실행 전 점검 P0

- 등록서 머리말 "열지 못한 것"(registry.py · servers.py · harness.py · crypto.py · E05 run.py · E11 README)은 이 재집계에 쓰지 않는다. 코드 변경도 없다(새 집계 코드만). 등록 변경 요청 없음.
- C에 필요한 `E02/README.md`를 열었다: I-14(47행)가 N2-갱신(정상 갱신 · 수정판으로 가는 정상 호출)과 N2-형제(τ_i 이후 같은 서버 다른 도구로 가는 정상 호출)를 각각 정의한다. 둘이 서로 겹치지 않는다는 문장은 없다 → 겹침 확인 안 됨 → 9절 규칙대로 **열 그대로** 낸다. (참고 관찰: E13 `run.py` 697–700행은 `if c["upd"]`와 `if c["sib"]`를 따로 센다 — 한 호출이 둘 다에 들어갈 수 있는 구조. 근거 등급은 코드 관찰이고, 겹침 수는 결과 열에 없어 세지 않았다.)
- D에 필요한 K8 로그 사건 정의를 열었다: `E18/code/evlog.py`(= E15 `code/freshgate/evlog.py` 바이트 같음) 10행 `catchup gate: {host, what: query|cert}`. 인증서 번호 필드가 없다 → 등록서 9절 D 문장과 같다.

## 구현 선택 (등록서가 정하지 않은 세부 — 실행 전에 정했다)

- K-1 주 값 = status ok · 첫 시도(attempts/attempt = 1) 행만(0절 58–59행). 재시도 뒤 ok 행은 주 값에서 빼고 `row_accounting.csv`에 센다.
- K-2 분위수 = 0절 52행 최근순위법 max(0, ⌈q·n⌉ − 1). 중앙값도 같은 식(q = 0.5; 원 `N1_event_p50`의 (n−1)//2와 같은 값). 평균 = 산술 평균.
- K-3 A 사건 단위 = 실행마다 `n1_events`(철회 4건의 사건 N1, ';' 구분)를 모두 모은 것. 실행 단위 = `N1_run`. 두 분포를 다른 양으로 따로 적는다.
- K-4 A 시드 군집 부트스트랩: 0절 43행 행렬 = `Random(20261111)`, 10,000 × n_seed, 행마다 `randrange(n_seed)` n_seed번(뽑힌 횟수 행렬). 재표집마다 뽑힌 시드의 사건을 횟수만큼 모아 같은 최근순위 P95 · P99를 다시 잰다. 구간 = numpy `percentile` 선형 보간 2.5 · 97.5. n_seed = 200 묶음(E13 · E14 · E18 S)은 같은 200열 행렬, E18 I(시드 1–30)는 30열 행렬. 실행 단위 분위수에는 구간을 내지 않는다(등록에 없음).
- K-5 B (ii) 부분집합: `random.Random(20261121)` 한 개를 n = 30 → 50 → 100 → 200 순서로 쓰고, n마다 `rng.sample(range(1, 201), n)` 200번. 같은 부분집합을 모든 자료 · 칸 · 방식에 쓴다(짝). n = 200이면 200개가 모두 시드 1–200 전체다(그대로 낸다). 백분위 2.5 · 50 · 97.5 = numpy `percentile` 선형 보간.
- K-6 B 지표: N1 = 시드 최댓값(CI 없음, 0절 42행) · N2 = Σnormal_err ÷ Σnormal · N3 = N3-full = 1000 · Σ(q_total + v_total) ÷ Σcalls(E13 `N3_full` · E18 `N3_full_per1000`와 같은 식). (i) CI는 N2 · N3만, n마다 `Random(20261111)` 10,000 × n 새 행렬, 분자 · 분모를 다시 합산해 비율 재계산, CI 폭 = 상한 − 하한.
- K-7 B 칸 대응: E13 18칸 → E18 칸 이름은 `E18/config.yaml` `cells18`(G02 → G02m1 등, D06 → D06m2, D16 → D16m2).
- K-8 C: E13 (칸, 방식)마다 200시드 합산. 행 확인 "block + timeout = normal_err"는 행마다 보고 어긋난 행 수 · 시드를 적고, 합산 나머지(normal_err − block − timeout)도 적는다(확인의 잔차이지 새 지표가 아니다. E13 `run.py` 690–696행 정의상 이 잔차는 Δ보다 오래 보류된 뒤 허용된 정상 호출이다). 범주 대응은 `n2_categories.csv`에 등록서 문장 그대로 적는다.
- K-9 D: catch-up 셈의 출처 = E16 `results.csv`(모든 모드: direct · proxy · sdk_ref · trace, 열 `impl_catchup_queries` · `impl_catchup_events_all` · `sim_catchup_queries` · `sim_catchup_events_all`) · E18 부 S · I(`catchup_queries` · `range_all` · `range_hosts`). 열마다 합과 0보다 큰 실행 수. 누적형(E13 · E14)은 catch-up 경로가 없다(0절 "누적형 ... catch-up 없음") → "not applicable".
- K-10 하네스 "재집계 값 = 원 summary.csv": 원 코드와 같은 식 · 같은 문자열 꼴로 다시 계산해 칸 단위 문자열 비교(허용 오차 0). 비교 열 — E13 · E14: seeds_ok · seeds_missing · N1 · N1_event_p50/p95/mean · N2(+num · den · upd · upd_den · sib · sib_den · block · timeout) · N3_full · N3_core · calls · held · wrongful_rev_blocks · revoked_calls · revoked_allowed (E14는 + runs_N1_gt_Delta · runs_N1_gt_L). E16: runs · runs_ok · runs_missing · impl/sim_N1_max · impl/sim_N2 · sim_N3_full_per1000 · impl/sim_catchup_events_all · impl/sim_held · runs_with_catchup_impl. E18 S · I: runs_ok · N1 · N1_run_p50/p95 · N1_event_p50/p95 · runs_N1_gt_Delta · N2(+num · den · block · timeout · late_allow) · N3_full_per1000 · calls · held · wrongful_rev_blocks · range_total · runs_with_range · run_hosts_with_range. 그리고 A · B의 재집계 값 자체(A 최댓값 · 중앙값 · P95 · 평균, B n = 200 점값)를 원 summary 열과 비교한다. results.csv에서 만들 수 없는 원 열(보류 분포 hold_*, 대조 열 agreement 계열, 바이트 · 요청 수)은 비교하지 않는다.
- K-11 새 출력 파일의 소수 = 소수 6자리 고정.
- K-12 난수: 쓰는 난수는 `random.Random(20261111)`(행렬) · `random.Random(20261121)`(부분집합)뿐이다. `random.seed` · `numpy.random.seed`도 20261111로 걸지만 계산에 쓰이지 않는다. 프레임워크 없음.
- K-13 스모크: 임시 폴더 `e025smoke/`에서 이 run.py · config.yaml(바이트 같음)로 한 번 돌려 코드 경로만 확인했다. 출력은 지웠고 수치는 버렸다. 스모크 뒤 run.py · config.yaml을 바꾸지 않았다(sha256 run.py 9412fb79bd30… · config c49f246a96f1…).

## 출력 파일

| 파일 | 내용 |
|---|---|
| `n1_dist.csv` | A — (자료, 부, 칸, 방식)별 실행 · 사건 단위 다섯 값 + 사건 P95 · P99 부트스트랩 구간 (666행) |
| `results.csv` | B 원값 — 행 = (자료, 칸, 방식, n, 방식 prefix/subset, 부분집합 번호) 1개의 N1 · N2(분자 · 분모) · N3(분자 · 호출) |
| `summary.csv` | B 집계 — (자료, 칸, 방식, n)별 (i) 점값 + N2 · N3 CI · CI 폭, (ii) 2.5 · 50 · 97.5 백분위 |
| `n2_causes.csv` · `n2_categories.csv` | C — E13 원인 열 합산 · 행 확인 · 범주 대응 |
| `catchup_counts.csv` | D — catch-up 셈, 옛 번호 도착 · 단조 "not available" |
| `harness_check.csv` · `input_sha256.csv` · `row_accounting.csv` | 하네스 확인(칸 단위 비교) · 입력 sha256 · 행 회계 |
| `log.txt` · `stdout_run.txt` · `stderr_run.txt` | 실행 로그(run.py가 쓴 것) · 표준 출력 · 표준 오류 |
| `env.txt` | 환경(명령 출력 그대로) |
| `대장행.md` | 실험대장에 덧붙일 행 1개(저자이 옮긴다) |

## 한계

- 기존 결과의 재집계다. 새 측정이 아니다. 모든 칸별 구간은 개별 구간이고 탐색적이다(0절 51행, 다중 비교 보정 없음).
- E18 부 I는 시드 1–30뿐이다("implementation runs: 48 cells × seeds 1–30; simulator: seeds 1–200").
- 옛 번호 도착 · 단조(T2)는 이 재집계로 답하지 않는다. 근거는 E21이다(등록서 9절 D).
- 같은 PC에서만 돌렸다. 재현 검증 전이다. 재현 판정 전에는 원고에 수치를 쓰지 않는다(0절 64행).
