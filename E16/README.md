# E16 — Second agreement check (main paper, Section V-F)

Run E16 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python -B run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E13/`, `../E15/`.
- **Refers to development runs that are not released**: E02, E12. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E16 — P_fix 참조 모형: catch-up 시뮬레이터로 E15 구현 대조

- **근거(이것만)**: `02_설계.md` 8절 E16 행(커밋 c995ff65, 저자 결정) · 7절(시드 1–30, 허용 오차 0, 시드 부트스트랩 10,000회·시드 20261111) · `../E15/`(README 불일치 분석, `sims/`, `agreement.csv`, `results.csv`, `parts/` 구현 로그 — 읽기만) · `../E13/README.md` E13-01(P_fix) · `../E12/README.md` E12-01((e)) · `../E04b/`(catch-up 시뮬레이터 원본 계열).
- **무엇을**: E15가 기존 방식 대조에 쓴 catch-up 시뮬레이터 `sim_e004b.py`(E04b + E11 R-TUF 패치 + E08d late_max_mult)를 복사해 방식 P_fix와 (e)를 더한다(`sims/sim_e016.py`). 구현은 다시 돌리지 않는다. E15 구현의 K8 이벤트 로그(`parts/*/logs/*.jsonl.gz`)를 읽어 같은 대본·시드로 돌린 시뮬레이터와 호출 단위로 대조한다.
- **재현 명령**: `python -B run.py --config config.yaml` (Python 3.10.11, numpy 2.2.6 — 이미 설치된 것. 병렬도는 config `workers`).
- **예상 실행 시간**(기록용): 수 분 `[추정]`. 설계서 행 자원 추정 "수 시간" 안.
- **환경**: 시스템 Python 3.10.11. 설치 0 · 네트워크 0 · LLM 0. 명령 출력은 `env.txt`.

## 복사한 것과 바꾼 줄 (실행 전)

| 파일 | 출처 | 바꾼 줄 | sha256 (출처 → 이 폴더) |
|---|---|---|---|
| `sims/sim_e004b.py` | `E15/sims/sim_e004b.py` | 없음(바이트 복사). 회귀 R1의 기준 | `7cc07716dda2…` (같음) |
| `sims/sim_e014.py` | `E15/sims/sim_e014.py` | 없음(바이트 복사). (e) 교차 점검(E16-07)에만 | `4c687601aa8f…` (같음) |
| `sims/sim_e016.py` | `E15/sims/sim_e004b.py` | 아래 목록. 모든 바꾼 줄에 `E16` 표시. 전체 diff = `sims/sim_e016_vs_e004b.diff` | `7cc07716dda2…` → `d8c18dc6abf1…` |
| `code/evlog.py` | `E15/code/freshgate/evlog.py` | 없음(바이트 복사). 구현 로그에서 판정·지표 읽기(E15와 같은 함수) | `6b9125d7acfe…` (같음) |

`sim_e016.py`에서 바꾼 곳(diff 줄 번호는 새 파일 기준):
1. 1행 머리 주석 1줄.
2. `Host.__slots__`에 `ek`·`eclist`, `Host.__init__`에 `ek = -1`·`eclist = frozenset()` — (e)가 가진 CRL_k.
3. `Sim.__init__`에 `ecrls = {}`·`ecrl_latest = -1` · `chan_of`에 `P_fix → cert`, `e → ecrl`.
4. `setup`: 서명 집합과 kL 주기 조회 집합(위상 0)에 `P_fix`·`e` 추가. 위상 난수(`drng[h].randrange(L)`)를 쓰는 집합에는 넣지 않는다(E12-01 "위상 0").
5. `ev_sign`: 에폭 인증서 분기(Δlog_k + 이전 인증서 해시 = E04b 모형)에 `P_fix` 추가 · 새 분기 `e`: CRL_k = 누적 철회 정의 집합(E12-01).
6. `send`: 새 채널 `ecrl` — `q_crl` 1회, 송신 시각의 최신 CRL 1건을 지연 난수 1개로 보냄(E12-01).
7. 새 함수 `arr_ecrl`: `v_crl` 1회, 번호가 클 때만 교체, on-demand면 진행 중 해제, `process_holds(answered = "ecrl" if od else None)`.
8. `evaluate`: P 계열 분기에 `P_fix` 추가, 성숙 에폭 기준 시각 `t = now if m == "P_fix" else c["t"]`(E13-01 한 줄) · 새 분기 `e`: CRL 없음 → 보류, `now ≥ ek·L + L + d` → 보류, h ∈ CRL → 차단, 아니면 허용(E12-01).
9. `ev_periodic` 채널 표에 `P_fix → cert`, `e → ecrl` · `run` 디스패치에 `arr_ecrl` · `n3min_count` P 분기에 `P_fix`·`e`.

P_fix는 P와 같은 Alg.2 catch-up 경로(`arr_cert`·`accept_cert`·`arr_range`·`cbuf`)를 그대로 쓴다. 이 함수들은 방식 이름을 보지 않으므로 바꾸지 않았다. 기존 방식의 코드 경로에 닿는 줄은 없다(모두 새 방식 이름 조건이거나 새 채널) — R1 회귀로 확인한다.

## 실행 전 고정 항목 E16-01… (2026-11-17, 실행 전에 적음 — 결과를 본 뒤 바꾸지 않는다)

- **E16-01 대상(고정)**: E15 구현 실행 중 방식 P_fix와 (e)가 돈 것 전부 — direct 7칸(D06m1·D06m2·D06m4·D16m1·D16m2·D16m4·G15) × 시드 1–30 · trace {D16m4 시드 32, D06m2 시드 58} · proxy 7칸 × 시드 1–30 · sdk_ref D16m2 × 시드 1–30. 방식당 452실행, 합계 904실행. e_rx0는 이 행에 없다(대조하지 않는다). 칸·상수·작업 부하는 E15 config와 같다.
- **E16-02 시뮬레이터 추가**: 위 "바꾼 곳" 1–9. P_fix = E13-01(판정 시각 기준 k*(now)) + E04b 인증서 모형(Δlog 사슬, 끊기면 범위 요청 1건 + 누락 인증서 검증, 응답 대기 중 받은 인증서는 버퍼). (e) = E12-01.
- **E16-03 구현 쪽 값**: E15 `parts/<모드>__<칸>[__<방식>]/logs/<칸>_<방식>.jsonl.gz`의 실행별 로그(머리줄 `{"ev": "run", …, "log_sha256"}` 뒤 행들)만 읽는다. 묶음 파일 sha256을 E15 `logs_sha256.txt`와, 실행별 로그 바이트 sha256을 머리줄 값과 대조한 뒤 쓴다. 판정·지표는 `code/evlog.py`의 `metrics`(E15와 같은 함수)로 센다. 같은 값이 E15 `results.csv` 행과 같은지 `impl_eq_e015` 열로 확인한다(읽기 확인, 판정 아님).
- **E16-04 대조 단위(E15 E15-04 = E8-19 그대로)**: 호출마다 (첫 판정, 최종 판정, 사유, 판정 틱) · 카운트 17개(q 7 + v 8 + catchup_queries + catchup_certs, 데우기 뒤) · 실행 값 N1_run · calls · normal · normal_err · held · wrongful_rev_blocks · revoked_allowed. 대조 함수 `compare`는 E15 run.py `compare`를 옮긴 것이다(로그 투영 열만 뺌). 대본 확인 `script_equal` = 구현 로그의 호출 사건 (host, idx, call_t, x, v)와 REVOKE_DEF 사건 (t, v)가 시뮬레이터 작업 부하와 같음. 추가 열: catch-up 범위 요청 수(모든 틱) 구현 `catchup_events_all`·시뮬레이터 `sim_catchup_events_all`(시뮬레이터 쪽은 `accept_cert`가 범위 요청을 보낸 횟수를 세는 관찰용 하위 클래스로 센다 — 동작 변경 없음).
- **E16-05 성공 기준(설계서 행, 허용 오차 0)**: **S1** P_fix 452실행 전부 판정 일치 100 % · 카운트 차 0 · N1_run 차 0 · 위 실행 값 차 0 · script_equal · 결측 0. **회귀** R1 ∧ R2(E16-06). SUCCESS = S1 ∧ R1 ∧ R2. 회귀 실패 = INVALID. S1 실패 = NOT MET(코드는 고치지 않고 불일치 호출의 사건 순서로 원인 보고, 설계서 행: C로).
- **E16-06 회귀**: **R1** `sim_e016.py`와 `sim_e004b.py`(E15 바이트 복사)의 기존 방식 P · P_od · (a) · (b⁺) · (c2) · (d) 출력이 7칸 × 시드 1–30에서 같음 — `run()` 출력 사전 전체(`_hold_hist` 포함, 정렬 JSON)와 호출별 (t, x, v, dec, reason, at, entered_hold). P_q(sim_e006)는 바꾸지 않은 별도 파일이라 대상 아님. **R2** E15 direct 방식 P 210실행의 구현 로그를 `sim_e016` P와 대조해 다시 만든 agreement 행이 E15 `agreement.csv`의 같은 행과 열 단위로 같음(대상 열: E15 E8 agreement 열 중 `log_equal_direct` 제외 전부 + `impl/sim/d_reject_timeout_all` · `sim/d_hold_len_max_all` · `sim_held` · `sim_N1_events`). = "시뮬레이터의 기존 P 출력이 E15 대조값과 같음".
- **E16-07 (e) 교차 점검(판정 아님)**: 같은 대본에서 `sim_e016`의 (e)와 E14 시뮬레이터(`sim_e014.py`)의 (e)가 호출별 판정과 카운트·실행 값에서 같은지 `e14_equal` 열로 남긴다. (e) 구현 대조(판정 일치율 등)도 같은 열 구성으로 남기되 성공 기준에는 넣지 않는다(설계서 행의 성공 기준은 P_fix).
- **E16-08 추가 보고(판정 아님)**: catch-up 시뮬레이터 값으로 칸별(7칸, direct 대본 시드 1–30) P_fix − (e): N1(시드 최댓값, 7절) 차 · N2(30회 합산 normal_err/normal) 차 · N3-full(1000호출당 (q+v)/calls) 상대 차(P_fix/(e) − 1) · N3-full 절대 차. 시드 부트스트랩: E14 run.py와 같은 방식 — `random.Random(20261111)`로 10,000 × 30 재표집 횟수 행렬을 만들고(행마다 `randrange(30)` 30회), 두 방식에 같은 행렬을 쓴다. N2·N3는 재표집 합으로, N1은 재표집에 한 번 이상 뽑힌 시드의 N1_run 최댓값으로 계산하고 차의 2.5·97.5 백분위(numpy `percentile` 기본 선형 보간)를 낸다. 참고 열: 7절 비교 규칙 표시(N2 CI 하한 > ε2 0.01, N3 상대 CI 하한 > ε3 0.10 — 방향 표시만, 판정 아님). trace 시드는 부트스트랩에 넣지 않는다.
- **E16-09 출력**: `results.csv`(행 = (모드, 칸, 방식, 시드) 1실행: 구현 값·시뮬레이터 값) · `agreement.csv`(같은 행 단위 구현 − 시뮬레이터) · `agreement_detail.csv`(불일치 호출만) · `regression.csv`(R1 칸×방식 행 + R2 칸 행) · `summary.csv`((모드, 칸, 방식) 집계) · `compare_Pfix_vs_e.csv`(E16-08) · `verdict.md`(코드 생성) · `log.txt`.
- **E16-10 논리 시계만**: 벽시계 값은 어떤 지표·판정에도 들어가지 않는다. 시작·끝 시각은 로그 기록용. 결과는 병렬도와 무관(작업마다 독립, 출력은 정렬).
- **E16-11 오류**: 작업 오류는 같은 입력으로 1회 재실행, 다시 실패하면 결측으로 남긴다(7절). 결측이 있으면 S1 실패.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `sims/` · `code/evlog.py` | 위 표 |
| `run.py` · `config.yaml` | 실행·집계 · 설정 |
| `env.txt` | 명령 출력 그대로 |
| `log.txt` | 실행 로그(표준 출력·오류) |
| `results.csv` · `agreement.csv` · `agreement_detail.csv` | E16-09 |
| `regression.csv` | E16-06 |
| `summary.csv` | (모드, 칸, 방식) 집계 |
| `compare_Pfix_vs_e.csv` | E16-08 |
| `verdict.md` | 성공 기준 판정(코드 생성) |

## 구현 선택(결과에 영향 없는 것)

- 설정은 JSON 부분집합 YAML(E15와 같음). 바이트코드 쓰기 끔(`-B`, `sys.dont_write_bytecode`).
- 시뮬레이터 모듈은 sha256 대조 뒤 `importlib`로 적재하고 `RTUF = True`·`RTUF_CLAUSE2 = True`를 건다(E15 `simref.py`와 같음; 이 깃발은 (b⁺) 경로만 바꾼다).
- 병렬: `multiprocessing.Pool`(작업 = 로그 묶음 1개 또는 R1의 (칸, 방식) 1개). 저자 지시 "병렬도 자유".
- 부트스트랩은 이미 설치된 numpy 2.2.6(시스템 Python)을 쓴다(E14와 같은 계산).

## 실행 기록

- 위 E16-01–E16-11과 `config.yaml`·`sims/sim_e016.py`(`d8c18dc6abf1…`)를 먼저 쓰고 실행했다. 실행 뒤 코드·설정 변경 없음. `run.py` sha256 `c7c9b8191ce0…` · `config.yaml` `73cd729f9b52…`.
- 스모크: 이 폴더 사본을 임시 폴더(`e016smoke`, E15 경로만 절대 경로로 바꾼 config)에서 같은 명령으로 1회 돌렸다. 코드 수정 없음. 스모크 출력은 이 폴더에 두지 않았다. 본 실행의 results·agreement·summary·regression·compare·verdict 6개 파일은 스모크 출력과 바이트가 같다(결정적).
- 본 실행: `python -B run.py --config config.yaml`(PYTHONIOENCODING=utf-8, 표준 출력은 `log.txt`와 같은 내용이라 버림, 표준 오류는 `stderr_run.txt` — 0바이트), rc 0, 2026-11-17 16:48:26–16:48:37(기록용). 결측 0. `__pycache__` 없음.
- E15 폴더: 읽기만 했다. `results.csv`·`agreement.csv`·`logs_sha256.txt` sha256을 config 값과 실행 시작 때 대조했고 실행 뒤에도 같다. 로그 묶음 41개는 E15 `logs_sha256.txt`와, 실행별 로그는 머리줄 sha256과 대조했다.

## 결과 (수치 출처: `verdict.md` · `summary.csv` · `regression.csv` · `compare_Pfix_vs_e.csv` — `run.py`가 계산)

- **`verdict.md`: SUCCESS** (S1 True · R1 True · R2 True).
- **S1**: P_fix 452실행(결측 0), 대조 호출 451,879 중 451,879 일치(1.000000), 카운트 차 절댓값 합 0, N1 차 0, 실행 값 차 0, script_equal 아님 0, 차이 있는 실행 0. 모드·칸 17개 행 모두 일치율 1.000000. catch-up 범위 요청 수도 구현 = 시뮬레이터(예 direct D16m4 163/163, `summary.csv` `impl/sim_catchup_events_all`). catch-up이 있는 P_fix 실행 = 280(`runs_with_catchup_impl` 합) — E15가 E14 시뮬레이터와 어긋났다고 보고한 280실행과 수가 같다.
- **회귀**: R1 42/42(칸 × 방식) 작업에서 sim_e016 = sim_e004b(시드 30개 모두). R2 E15 direct P 210/210실행의 agreement 행 재구성이 E15 행과 열 단위로 같음.
- **(e) 기록(판정 아님)**: 452실행·451,879호출 일치, 카운트 차 0, N1 차 0, E14 시뮬레이터 (e)와 같음 452/452(`e14_equal`).
- **추가 보고(판정 아님, catch-up 시뮬레이터, direct 대본 시드 1–30, `compare_Pfix_vs_e.csv`)**: N1 P_fix = (e) 모든 7칸(D06 285 · D16 319 · G15 313), 차 0 [0, 0]. N2 차(P_fix − e): D06m1 0.000000 [0.000000, 0.000000] · D06m2 0.001595 [0.000537, 0.002895] · D06m4 0.009995 [0.005692, 0.014511] · D16m1 0.000000 [0, 0] · D16m2 0.002304 [0.001132, 0.003609] · D16m4 0.010704 [0.006631, 0.015017] · G15 0 [0, 0]. N3-full 상대 차: D06m1 0.000301 · D06m2 0.011378 · D06m4 0.024624 · D16m1 0.001667 · D16m2 0.013504 · D16m4 0.027934 · G15 0(CI는 파일). 7절 규칙 표시: N2 CI 하한 > ε2 0.01인 칸 0 · N3 상대 CI 하한 > ε3 0.10인 칸 0.
- [해석] E15의 P_fix 불일치는 참조 모형(E14 누적 인증서, catch-up 없음) 차였다. catch-up 모형에 E13-01 한 줄을 넣은 시뮬레이터와는 구현이 호출 단위로 같다.
