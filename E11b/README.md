# E11b — Simulation of (b+) (main paper, Section V-B)

Run E11b of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E04b/`, `../E06/`, `../E08/`, `../E08e/`.
- **Refers to development runs that are not released**: E02, E11. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E11b — E11 (b⁺) 만료 보정 재집계

- **설계서**: `02_설계.md` 8절 E11b 행(283행) · E11 행(278행) · 6절 (b⁺) 행 R-TUF(216행) · 7절 허용 오차 0 · 변경로그 565행.
- **무엇을**: E11과 같은 칸·시드·셈법(E03 판정 격자 16칸 · E04b g 스윕 20칸 · E06 회피 3칸, 시드 1–200)에서 (b⁺) 실행만 E08e 만료 보정 시뮬레이터로 다시 돈다. 다른 방식은 E11 결과(`E11/work/*.pkl`)를 그대로 쓴다. 원 실험 analyse() 코드로 다시 집계해 칸별 만료 사건 수 · N3-full · N3-core · rtuf/spec 비 · 판정 줄을 E11과 비교한다.
- **재현 명령**: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml`
  (단계 두 개를 차례로 띄운다: `--stage sims`(venv, 표준 라이브러리만) · `--stage analyse`(numpy 있는 Python 3.10.11, `config.yaml` `interpreters.analysis` 또는 환경 변수 `P7E011B_ANALYSIS_PYTHON`). E11과 같은 분리다(E11-09).)
- **예상 실행 시간**: 약 36,000회 시뮬레이션, 작업자 4 → 10–25분 `[추정]`(E11: 66,200회 작업자 6에 약 9분, `../E11/README.md`). 기록용이다.
- **환경**: `env.txt`(명령 출력 그대로). 설치 0 · 네트워크 0 · 커밋 0.
- 다른 실험 폴더(E11 · E08e · E03 · E04b · E06 · E08)는 읽기만 한다. 바이트코드를 쓰지 않는다(`-B`, `sys.dont_write_bytecode`).

## 복사한 파일 (실행 전)

| 이 폴더 | 원본 | sha256 | 바꾼 것 |
|---|---|---|---|
| `e011_copy/run.py` · `config.yaml` · `report.py` | `E11/` 같은 이름 | `3f6a2f7453dc…` · `f0e22615770…` · `6abf9547ea11…` | 없음(참고용 사본. 실행하지 않는다). 이 폴더 `run.py`는 E11 `run.py`의 `task_lists()` · `run_source_analysis()` · 결과 열 정의를 옮겨 새로 썼다 |
| `sims/sim_e004b.py` | `E08e/sims/sim_e004b.py` | `53ee4ab9d9b2…` (같음) | 없음 |
| `sims/sim_e003.py` | `E11/sims/sim_e003.py` | `426c22994eda…` (같음) | 없음. E03 칸의 작업 목록(build_tasks)과 analyse() 코드에만 쓴다. (b⁺) 시뮬레이션에는 쓰지 않는다(E11b-02) |
| `sims/sim_e006.py` | `E11/sims/sim_e006.py` (`4ea5fcab8f10…`) | 실행 때 run.py가 만들고 대조. 값은 `log.txt` | E08e가 `sim_e004b.py`에 넣은 만료 검사 다섯 줄 묶음과 같은 글자(run.py `PATCH6`). 아래 E11b-03 |

## E06 칸의 (b⁺) 경로 확인 (호출 지시 1)

- E11 `run.py`는 원 실험마다 그 실험의 시뮬레이터 사본으로 모든 실행을 돌린다(`stage_sims`: `cfg["sources"][src]["module"]`, E06 = `sim_e006`). 그래서 E11의 E06 (b⁺)는 **`sim_e006` 경로**다. E08e README의 "(b⁺)는 config `use`에서 늘 e004b"는 E08 구현 대조(E08d 하네스) 이야기이고 E11 E06 칸에는 해당하지 않는다.
- `E11/sims/sim_e006.py`에는 (b⁺) `arr_ts`가 따로 있다(500행대). 내용은 E11 `sim_e004b.py`의 `arr_ts`와 같고 만료 검사가 없다(`diff` 확인). 그래서 같은 만료 검사가 필요하다.
- E06 (b⁺)를 E08e `sim_e004b.py`로 돌리면 안 되는 이유: E06 결과 열 `q_normal`·`q_err`·`nq_normal`·`nq_err`(N2 격리 분할, E06 README C-06)는 `sim_e006`의 `Sim`만 만든다. E06 analyse()가 이 값을 읽는다.
- 그래서 E06 (b⁺)는 E11 `sim_e006.py` 복사본에 E08e와 같은 만료 검사를 넣어 돌린다(E11b-03). 같음의 근거로 같은 E06 (b⁺) 작업을 E08e `sim_e004b.py`(+`add_evasion`)로도 돌려 만료 사건 수와 공통 키 값을 대조한다(E11b-05 ③).

## 해석 항목 E11b-01… (실행 전에 고정. 결과를 본 뒤 바꾸지 않는다)

E11 README E11-01–E11-12, E08e README E8e-01–E8e-09(특히 E8e-01 만료 규칙 · E8e-06 `late_max_mult` 1)은 그대로 따른다. 아래가 이 실행에서 더한 것이다.

- **E11b-01 범위**: 칸·시드는 각 원 실험 `config.yaml` 그대로다(E11과 같음). (b⁺) 작업 = E03 3,200 · E04b 4,000 · E06 600(본 실행만. E06 회귀 전용 무회피 실행은 아래 E11b-06). 변형 두 개를 모두 보정 시뮬레이터로 다시 돈다: spec(R-TUF 끔, 명세 문장대로·부록) · rtuf(R-TUF 켬, 본 규칙). 만료 검사는 TUF timestamp 규칙이라 R-TUF와 무관하게 두 변형에 다 걸린다(E08e 코드도 `RTUF` 스위치와 따로 `TS_EXPIRY` 하나다). rtuf/spec 비는 보정값끼리 낸다.
- **E11b-02 시뮬레이터 배정**: E03·E04b 칸 (b⁺) → `sims/sim_e004b.py`(E08e 그대로). E06 칸 (b⁺) → `sims/sim_e006.py`(E11b-03). E03 칸을 `sim_e004b`로 돌리는 근거: `sim_e004b`는 E03 `run.py`에서 파생되었고 (b⁺) 경로는 바꾸지 않았다(E04b `run.py` 머리말 "Simulator code paths of all E03 methods are unchanged"; E04b 회귀가 E03 (b⁺) 행 바이트 동일을 이미 확인). 이 실행에서도 E11b-05 ①로 다시 확인한다. E03 작업 튜플의 회피 표지(7번째 값)는 모두 False여야 한다(아니면 멈춤). `sim_e004b`의 결과 사전에는 E03 사전에 없는 키 `catchup_queries`·`catchup_certs`(P 계열 전용 셈)가 더 있다. 이 두 키는 값이 0이어야 하고(아니면 멈춤), E03 analyse()에 넘기기 전에 빼서 E03 키 집합·순서로 맞춘다. `sim_e004b`는 `cp["late_max_mult"]`를 기본값 없이 읽으므로 작업 cp 사본에 `late_max_mult = 1`을 더한다(E8e-06: 원래 `randint(1, L)`과 같은 호출).
- **E11b-03 sim_e006 패치**: E11 `sims/sim_e006.py`에 E08e가 `sim_e004b.py`에 넣은 다섯 군데를 같은 글자로 넣는다: 모듈 스위치 `TS_EXPIRY = True` · 클래스 카운터 `_ts_expired_all = 0` · `send()`의 `arr_ts` 이벤트에 송신 틱 `now` 추가 · `arr_ts(..., t_send=None)` · (b⁺)이고 `ts_ver > host.ts_ver`일 때 R-TUF 첫째 조항 앞에서 `t_send >= ts_sign + L + d`면 카운터 +1, od면 채널 해제, `process_holds(h, now, "tuf" if od else None)`, return. E08d의 `late_max_mult` 변경은 넣지 않는다(E11 사본에 없음). run.py `PATCH6`가 항목마다 원문이 정확히 한 번 나오는지 확인하고 적용한다. 만든 파일이 이미 있으면 같은 바이트여야 한다.
- **E11b-04 만료 사건 수**: 실행마다 `Sim._ts_expired_all`(전 구간, E8e-02와 같음). (b⁺) 실행만. 칸별 합과 만료가 1건 이상인 실행 수를 `summary.csv`에 둔다. 진단 열이다(N3에 넣지 않음). 이 값을 읽으려고 run.py `run_one()`이 원 `run_task()`와 같은 순서(같은 시도 2회 규칙 · `gen_workload` · 회피면 `add_evasion` · `Sim(...).run()`)로 돌리고 `Sim` 객체를 남긴다.
- **E11b-05 점검(허용 오차 0)**
  - ① 동치: 모든 (b⁺) 작업 × 두 변형을 `TS_EXPIRY = False`로도 돌린다. 결과 사전이 E11 `work/*.pkl`의 같은 실행과 키마다 같은 형·같은 값이어야 한다(E03은 E11b-02의 두 키를 뺀 뒤). 보정 시뮬레이터가 만료 검사 밖에서는 E11 시뮬레이터와 같다는 확인이다.
  - ② (b⁺) 밖 회귀: 보정 `sim_e004b`로 E04b S01·S10·S20 × P·P_od·a·a_cache·c2 × 시드 1–200, 보정 `sim_e006`으로 E06 E-r60 × P·P_q·c1·c2·d × 시드 1–200을 돌려 E11 실행과 키마다 같아야 한다.
  - ③ E06 교차: E06 (b⁺) 600작업 × 두 변형을 E08e `sim_e004b`(+`add_evasion`)로도 돌린다. 만료 사건 수와 공통 키 값이 `sim_e006` 보정본과 같아야 한다(`sim_e006`에만 있는 키는 목록으로 남긴다).
  - ④ 재분석 출력: (b⁺) 밖 방식의 `results.csv`·`results_extra.csv` 행은 E11 `reanalysis/`의 같은 키 행과 바이트 같아야 한다. 출력 파일 전체는 그 변형·원 실험에서 만료 사건 합이 0이면 E11 파일과 sha256이 같아야 하고, 1 이상이면 정보로만 적는다.
  - 결과 사전 비교는 키마다 "같은 형 그리고 ==" 다. 피클 바이트는 쓰지 않는다(문자열 집합의 피클 순서는 프로세스마다 다를 수 있다). `regression.csv`의 `byte_identical` 열은 sims 점검 행에서는 이 비교의 일치 수다. CSV 행·파일 점검은 바이트 비교다.
- **E11b-06 재분석**: E11 `run_source_analysis()`를 그대로 쓴다(E11-08). 입력 spec′ = E11 spec 실행에서 (b⁺)만 보정 spec 실행으로 바꾼 것, rtuf′ = E11 spec의 (b⁺) 밖 실행 + 보정 rtuf (b⁺) 실행. E04b `regression()`·`regression_e004()`와 E06 `regression()`에는 E11과 같이 E11 spec 실행(보정 전)과 E11 회귀 전용 실행을 넘긴다. 이것은 원 실험 코드 회귀 점검이고 판정 입력이 아니다(E11도 rtuf 판정에 spec 결과를 넘겼다). 부트스트랩 시드·횟수는 원 config 그대로다.
- **E11b-07 판정 줄**: E11-11의 필드 그대로(E03: S_B full·core · worse_N1 · worse_N2 · worse_N3 full·core · claim_N2_better · claim_N3full_better · claim_N3core_better / E04b: pass_full · pass_core · pass_H3 · ci_claim_full · ci_claim_core · claim_N2_better). "판정이 바뀐 칸"(이 실행의 주 질문) = 같은 변형에서 E11 → E11b로 필드가 하나라도 다른 칸(rtuf · spec 각각). E11과 같은 줄(spec′ → rtuf′)도 다시 낸다. verdict.json의 (b⁺) 항목과 `plan_row_verdict` · `success_N3core_a_acache_b_bplus_all_cells_notS` · `H4_verdict` · `H5_verdict`를 E11과 비교한다. E04b `h4.csv`가 E11과 바이트 같은지 본다. 결과는 `judgements.csv`.
- **E11b-08 결론 줄(verdict.md)**: 회귀·동치 실패 0 · 만료 사건 합 0 · 재분석 출력 파일 전부 E11과 바이트 같음 → "E11 확정". 만료 사건 ≥ 1이면 그 칸 목록, 바뀐 N3·비, 판정이 바뀐 칸 수를 적고, 판정 변화가 있으면 "저자 결정 요청". 점검 실패가 있으면 "실행 무효".
- **E11b-09 병렬도**: `multiprocessing.Pool` 작업자 4(호출 지시 상한). 결과는 시드로만 정해지고 키로 정렬하므로 병렬도·순서와 무관하다.
- **E11b-10 지표**: 새 지표 없음. N1·N2·N3-full·N3-core는 원 analyse() 출력 `summary.csv`에서 옮긴다. 만료 사건 수는 설계서 8절 행 "지표" 칸의 진단 값이다.
- **E11b-11 중간 파일**: `work/<원 실험>.pkl`(보정 (b⁺) 실행 원값) · `work/checks.json`은 sha256만 `work_sha256.txt`에 적는다.
- **E11b-12 개발 스모크**: 시드 1–2로 임시 폴더에 출력(수치 폐기). 본 실행 전에 이 README·config·run.py의 sha256을 아래 실행 기록에 적는다.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` | 실행·집계·verdict.md 작성 |
| `config.yaml` | 입력 경로·sha256, 시뮬레이터 배정, 회귀 칸, 작업자 수, 해석기 |
| `sims/` | 위 표 |
| `e011_copy/` | E11 run.py·config.yaml·report.py 사본(참고, 실행 안 함) |
| `env.txt` | 명령 출력 그대로(두 해석기) |
| `log.txt` | 두 단계 로그 전체(원 analyse() 로그 줄은 `[원 실험 변형]` 접두) |
| `results.csv` | 행 = 보정 (b⁺) 1회 실행(원 실험 × 변형 × 칸 × 시드). 만료 사건 수 · E11과 같음 여부 · 원값 · N3 셈(보정·E11) |
| `summary.csv` | 행 = (원 실험, 칸). 만료 사건 합 · 만료 실행 수 · E11과 다른 실행 수 · N1·N2·N3-full·N3-core(spec·rtuf, E11b·E11) · rtuf/spec 비(E11b·E11) · 판정 변화 표지 |
| `judgements.csv` | 행 = (원 실험, 칸). 판정 필드 값 네 묶음과 바뀜 표지(E11b-07) |
| `regression.csv` | E11b-05 점검 전부 |
| `verdict.md` | 결론(코드가 생성) |
| `reanalysis/<원 실험>/{spec,rtuf}/` | 원 analyse() 출력 그대로 |
| `work/` · `work_sha256.txt` | 중간 파일과 sha256 |

## 구현 선택(결과에 영향 없는 것)

- config는 JSON 부분집합 YAML(`#` 줄 주석). E11과 같다.
- `imap_unordered` 뒤 키 정렬. 시드로만 정해지는 실행이라 순서·병렬도와 무관하다.

## 실행 기록

- 개발 스모크 2회(시드 1–2 · 1–3, 출력 임시 폴더, 수치 폐기). 1회째 뒤 고친 것: 스모크에서는 E11(전 시드) 파일과 파일 단위 비교가 성립하지 않으므로 `expect`를 "n/a (smoke)"로 두는 줄(본 실행에는 영향 없음).
- 실행 전 고정: config.yaml `e5b5d6ff4940` · run.py `4aad16527147` · sims/sim_e006.py(run.py가 만듦) `c4960c449d6f`. README sha256은 본 실행 `log.txt` 첫 줄들에 있다(이 줄을 쓴 뒤의 값).
- **본 실행**: 2026-11-16 17:20:56–17:26:31(`log.txt` 1·296행, 기록용). sims 17:20:56–17:25:49 · analyse 17:25:49–17:26:31. rc 0 · `stderr_run.txt` 0바이트. 작업자 4. 이 아래 줄은 실행 뒤에 덧붙였다(README sha256이 `log.txt`의 `1bba606b24ea…`와 달라지는 이유).
- 실행 수: 36,400회(`log.txt` 22행) = (b⁺) 7,800작업 × 변형 2 × TS_EXPIRY 켬·끔 2 = 31,200 + (b⁺) 밖 회귀 4,000 + E06 교차 1,200. 시도 실패 0 · 결측 0.
- 다른 폴더: E11 `sims/`·`run.py`·`summary.csv`·`work/*.pkl`, E08e `sims/` sha256 실행 뒤에도 원래 값. E11b·E11·E08e·E03·E04b·E06 아래 `__pycache__` 없음.
- 저자의 CPU 제약 메시지: 받지 않음.

## 결과 (수치 출처: `verdict.md` · `summary.csv` · `regression.csv` · `results.csv` — run.py가 계산)

- **결론(`verdict.md` 종합): "만료 사건 있음 · 판정 변화 없음".** "E11 확정" 조건(만료 0 · 출력 바이트 같음)은 성립하지 않는다.
- 점검: `regression.csv` 실패 행 0. 동치(TS_EXPIRY 끔 = E11) 78묶음 전부 같음 · (b⁺) 밖 회귀 20묶음 전부 같음 · E06 교차(sim_e004b 대 sim_e006) 만료 수 1,200/1,200 · 공통 키 1,200/1,200 같음(`sim_e006`에만 있는 키 `q_normal`·`q_err`·`nq_normal`·`nq_err`) · 재분석 (b⁺) 밖 행 E11과 바이트 같음 · E04b·E06 재분석 출력 파일 전부(14+14+7+7) E11과 바이트 같음.
- 만료 사건(`summary.csv` `ts_expired_sum_*`): 합계 43. 칸 3/39에서만 생겼다 — E03 G04(spec 9 · rtuf 23) · G10(spec 3 · rtuf 0) · G12(spec 7 · rtuf 1). E04b 20칸 · E06 3칸 · 나머지 E03 13칸은 0. 만료가 있는 실행 = E03 spec 4 · rtuf 3, 이 7실행만 E11과 결과가 다르다(`results.csv` `equal_E011` = 0).
- 바뀐 N3(`summary.csv`): E03 G04 rtuf N3-full = N3-core 551.9932 → 551.9895 · G12 spec 510.1792 → 510.1774 · G12 rtuf 430.6790 → 430.6753. G10은 실행 1개의 단계별 셈만 바뀌고 합(q_total·v_total)은 같아 N3가 그대로다. N1·N2는 39칸 모두 E11과 같다.
- rtuf/spec 비(`N3_full_rtuf_over_spec` 대 `_E011`): G04 0.8613128493630668 → 0.8613070911255483 · G12 0.8441719078326347 → 0.8441677275620624. 원 실험별 범위(소수 넷째 자리): E03 0.7951–0.8613 · E04b 0.7951–0.8507 · E06 0.7962–0.8173으로 E11과 같다.
- 판정(`judgements.csv`, `verdict.md` ④): E11 → E11b로 바뀐 칸 E03 0/16 · E04b 0/20(rtuf · spec 모두). E11b spec → rtuf 줄도 E03 0/16 · E04b 0/20으로 E11과 같다. verdict.json (b⁺) 항목 · `plan_row_verdict` · `success_N3core_a_acache_b_bplus_all_cells_notS` · `H4_verdict` · `H5_verdict` 차이 0. E04b h4.csv는 E11과 바이트 같음.
- 관찰 `[해석]`: 만료 사건이 난 세 칸은 모두 p_late 0.05 칸이다(G04 · G10 · G12). 늦은 응답(δ = d + U[1, L])이 timestamp 만료 경계를 넘는 경우로 보인다. p_late 0인 E04b 스윕에서는 0이었다. 원인 추적은 이 실행 범위 밖이다.
- 저자 결정 요청: 없음(판정 변화 0).
