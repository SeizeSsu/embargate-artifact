# E14 — Cache-age reading simulation, cumulative

Run E14 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E13/`.
- **Refers to development runs that are not released**: E02, E12. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `verdict.json`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E14 (B05) — C3 확정: MCPS CRL 캐시 나이 규칙의 읽기별 묵은 구간

- **근거**: 사전 등록 `01_B05_사전등록.md`(등록 커밋 14729e4c) · `02_설계.md` 8절 E14 행 · `../E13/`(코드 출발점, README E13-01–E13-07) · `../E12/README.md` E12-01 · E12-03 · E12-06 · E12-13 · 명세 추출본 (비공개 기록) 1357–1379 · 1449–1453행(사전 등록 3절이 인용한 행).
- **무엇을**: 이산 사건 시뮬레이션(논리 정수 틱만). 1단계 = E13 재생성 14,400회(18칸 × {P, P_fix, e, e_rx} × 시드 1–200). 2단계 = 48칸(늦은 칸 10 × late_max_mult {0.5, 1, 2, 4} + 동기 칸 8) × 8방식 {e, P_fix, e_rx, e_rx0, e_rq, e_rq0, e_ua, e_nc} × 시드 1–200 = 76,800회.
- **출발 코드**: `../E13/run.py`(sha256 1e617a22bbb9956b16a9af91f4df8bd2832ac9b1992e2d0ee0fee81bdcffbf4c) 복사. `config.yaml`은 E13 config 값(작업 부하·토폴로지·L·Δ·ρ·시드)을 옮기고 사전 등록 4절 격자를 더했다.
- **재현 명령**: `python run.py --config config.yaml`
- **예상 실행 시간**: 수 분(14 프로세스, E13 14,400회 약 28초 기준 `[추정]`). 상한 2시간(사전 등록 8절). 시작·끝 시각은 기록용이고 어떤 지표·판정에도 쓰지 않는다.

## 실행 전 고정 항목 (2026-11-17, 본 실행 전에 적음 — 결과를 본 뒤 바꾸지 않는다)

E12 README의 E12-01–E12-14, E13 README의 E13-01–E13-07은 그대로다. 아래는 E14에서 새로 정한 것이다. 모두 사전 등록 3절 표를 코드로 옮긴 것이다.

- **E14-01 R1-끔 `e_rx0`**: 나이 = now − 기준. 번호가 더 큰 CRL을 받으면 기준 = 그 수신 시각. 같은 번호 재수신은 기준을 바꾸지 않는다. (R1-켬 `e_rx`은 E12·E13 코드 그대로: 번호 ≥ 가진 번호면 수신 시각 갱신.)
- **E14-02 R2-켬 `e_rq`**: 기준 = 그 응답을 낳은 조회의 송신 시각(모형에서 응답 생성 시각과 같음, E12-01). 번호가 더 크면 기준 = 그 요청 시각. 같은 번호 재수신이면 기준 = max(가진 기준, 새 응답의 요청 시각). 응답 사건에 송신 시각 인자를 하나 더 실어 보낸다(새 방식만, 힙 순서는 seq로 정해져 영향 없음).
- **E14-03 R2-끔 `e_rq0`**: R2와 같되 번호가 더 클 때만 기준을 바꾼다.
- **E14-04 R3 `e_ua`**: CRL_k의 updated_at = 현재 철회 집합을 처음 담은 kL(CRL_k 집합 = CRL_{k−1} 집합이면 updated_at_{k−1}을 물려받음). 철회가 아직 없으면 0. 번호가 더 크면 기준 = updated_at_k. 재수신 갱신 없음(값이 같다).
- **E14-05 R0 `e_nc`(판정 미사용)**: kL 주기 조회, 번호가 더 클 때만 교체, 나이 검사 없음. 목록이 없을 때만 보류·조회.
- **E14-06 새 방식 공통 게이트·재조회**: 목록 없음 또는 (R0 제외) 나이 > L(300)이면 보류하고 조회(호스트·채널당 진행 중 1건). 보류 Δ(360) 초과 시 거부. 응답(주기·온디맨드 모두)을 받은 뒤에도 보류 호출이 나이 > L이면 now + ρ(30)에 다시 조회(`requery` 사건, 이미 예약됐으면 더 예약하지 않음). 호출 사건에서 보류에 들어갈 때는 기존 규칙대로 바로 조회한다. (e)·(e-rx)의 "응답 뒤에도 만료면 바로 다시 조회"는 바꾸지 않는다.
- **E14-07 late_hi (사전 등록 2절 (나))**: `late_hi = int(late_max_mult × L)`, 정수가 아니면 ValueError로 멈춘다. 배수 1·2에서는 같은 정수다(1단계 회귀로 확인).
- **E14-08 칸**: 이름 `<원 칸>m<배수>`(예 G02m0.5). 동기 칸 8개는 원 이름(G01 …, 배수 1). G계열은 set `grid`, D계열은 set `diag`. 실행 시작 때 각 칸의 (L, d, g, r, p_late, dist, T, warm, Δ, ρ)를 E13 config의 원 칸 값과 대조하고 다르면 멈춘다.
- **E14-09 지표(사전 등록 5절)**: summary는 E13 `summarise()` 그대로(N1 · 사건 p50/p95/평균 · N2 · N3_full · 보류 …) + 열 `runs_N1_gt_Delta`(N1_run > 360 실행 수) · `runs_N1_gt_L`(> 300) · `N1_max_seeds`(칸 최댓값을 낸 시드 전부) · `base_same_k_sum`(같은 번호 재수신으로 기준이 실제로 바뀐 횟수, 켬 방식 e_rx·e_rq에서만 의미). results.csv = E13 열 + `base_same_k`.
- **E14-10 같은 번호 기준 변경 셈**: e_rx는 `arr_ecrl`에서 기존 갱신 줄 앞에 "번호 = 가진 번호이고 erecv ≠ now이면 +1"(상태를 바꾸지 않는 기록 줄), e_rq는 새 분기 안에서 기준이 실제로 커질 때 +1. 기록 줄은 결과 열 밖(`_x_base_same_k`)에만 나간다 — 1단계 바이트 대조로 e_rx 출력 불변을 확인한다.
- **E14-11 부트스트랩**: E12-13 그대로 — `random.Random(20261111)`, 재표집 10,000 × 시드 200, 모든 칸·방식에 같은 행렬. 대 (e): N2 차 · N3_full 상대 차(방식/(e) − 1) 2.5·97.5 백분위. CI 규칙 = N2 차 하한 > ε2(0.01) 또는 N3 상대 차 하한 > ε3(0.10). N1은 CI 없음.
- **E14-12 판정 줄(사전 등록 7절) 코드**: 초과 칸 = 칸 N1 > 360. 실패 모양 = Δ초과형(초과 칸 ≥ 1) → 비용형(어느 칸이든 CI 규칙) → 동등형. 순서: ① 무효(1단계 회귀 실패 · 2단계 내부 대조 실패 · 불변식 위반: p_late 0 칸 (e)·P_fix N1 ≥ L + d · 결측) → ② 판정 대상 {e_rx0, e_rq, e_rq0, e_ua} 중 Δ초과형 ≥ 1이면 "C3 성립(강)", 그 Δ초과형 읽기들의 초과 칸 배수가 전부 4이면 "(강, 4L 꼬리 한정)" → ③ R1-켬만 Δ초과형이고 config `practice_evidence`(관행 근거 위치)가 있으면 "성립(조건부)" → ④ 그 밖 "보조 관찰로 낮춤". 실행 시점 `practice_evidence` = null((비공개 기록)에 RFC 9111 원문 없음, grep "9111" 확인). R0 결과는 판정에 쓰지 않는다.
- **E14-13 회귀(사전 등록 6절, 허용 오차 0)**: 1단계 — E13 config(sha256 dc9fc7d4…d81a 확인)로 14,400회를 돌려 E13 형식 results.csv·summary.csv 바이트를 메모리에서 만들고 파일 전체 sha256을 E13 값(d984c9f8…5632 · 14b0ce73…866e)과 대조, 키(칸, 방식, 시드)·summary 행 대조도 `regression.csv`에. 실패면 2단계를 돌리지 않고 verdict.md에 무효를 적고 멈춘다(exit 2). 2단계 — 원 18칸(G 늦은 칸 m1 · D06m2 · D16m2 · 동기 8칸)의 e · P_fix · e_rx 행을 칸 이름만 원 이름으로 바꿔 E13 형식으로 만들고 E13 results.csv 같은 키 행과 바이트 대조(10,800행).
- **E14-14 원인 추적**: 읽기 {e_rx, e_rx0, e_rq, e_rq0, e_ua, e_nc}마다 48칸 중 N1 최대 칸(동률이면 칸 순서 첫 칸)의 최소 시드 1개를 기록 하위 클래스 `TraceSim`(동작 변경 없음)으로 다시 돌린다. 최대 N1 사건의 허용 호스트에 대해 [τ − 2L, 허용 시각]의 조회 송신 · 응답 수신(기준 전후, 같은 번호 기준 변경 여부) · 재조회 · 그 정의의 허용과 서명(그 정의 포함 여부, updated_at) · 철회를 `trace_out.txt`에 적는다. 추적 N1_run이 results.csv와 같은지 로그에 적는다.
- **E14-15 하지 않는 것**: P(원 방식) 2단계 실행 · checked_at 읽기 · 서명마다 updated_at 새로 쓰는 읽기(사전 등록 3절 제외) · 불통(B부) · 관행 근거 탐색(네트워크 금지).

## 코드 변경 (E13 run.py 대비)

- 전체 diff: `run_py_vs_E013.diff`(`git diff --no-index`).
- 시뮬레이터: 머리 문서 문자열 · `NEW_E` 상수와 `ALL_METHODS` 끝에 추가 · `Host.ebase` 슬롯 · `Sim.__init__`의 late_hi(E14-07)·`ua`·`n_base_same_k` · `chan_of`·`ev_periodic`에 새 방식 → `ecrl` · `setup` 서명·kL 주기 조회에 새 방식 · `ev_sign` 새 분기(E14-04) · `send` ecrl 응답에 새 방식만 송신 시각 인자 · `arr_ecrl` 새 분기 + e_rx 기록 줄(E14-10) · `evaluate` 새 분기 · `trigger` 새 방식 재조회(E14-06) · `run`의 크기 지표·`n3min_count`에 새 방식 · 출력 `_x_base_same_k`.
- 드라이버: E13 `main`·`_main`·`write_report`를 E14 드라이버로 바꿨다. `build_cells_A`·`sort_results`·`results_line`·`summarise`·`run_task`·`csv_line`은 E13 코드 그대로다.
- sha256(본 실행 전): run.py 4c687601aa8f21a1ee08d248e86888e746abeadca4c530454c590d198a55ff22 · config.yaml dd930ad4e67679d9b2ee26c27d84cc55f26ee379b1c03a35b376237866a9c356.

## 구현 선택

- 결정적 시뮬레이션이므로 반복 = 시드. 난수는 E12·E13과 같이 시드별 `random.Random(seed)`(작업 부하)·`random.Random(1000·seed + h)`(지연)로만 쓴다. numpy(이미 설치 2.2.6)는 부트스트랩 행렬곱에만 쓴다.
- `--smoke`·`--seeds`·`--out`은 스모크 전용.
- 스모크(임시 폴더, 수치 폐기) 1회: 시드 58,161,179 — 1단계 키 행 216/216 동일(파일 전체는 시드 부분집합이라 다름, 예상), 2단계 내부 대조 162/162 동일, 추적 N1_run = results. 스모크 뒤 run.py·config.yaml 변경 없음.

## 실행 기록

- 본 실행 1회(2026-11-17 13:03:33–13:07:59, `log.txt`, 기록용). 14 프로세스. 1단계 14,400회 · 2단계 76,800회. 시도 실패 0 · 결측 0. 종료 코드 0. 자원 상한(2시간) 안.
- sha256(본 실행 `log.txt`와 같음): run.py 4c687601aa8f21a1ee08d248e86888e746abeadca4c530454c590d198a55ff22 · config.yaml dd930ad4e67679d9b2ee26c27d84cc55f26ee379b1c03a35b376237866a9c356. 결과: results.csv 1da88829bd6a73c413cd0e2bff71d03d3c71d22df0219aaea5d91cce2bab45f8 · summary.csv 6bd43cd3238b180bace789e27720ea1d2617012cfb431501ffc2b54eda71a501.
- 1단계 회귀: **PASS** — 재생성한 results.csv · summary.csv 파일 sha256이 E13 값과 같음, 키 행 14,400/14,400 · summary 72/72(`log.txt`, `regression.csv`). 2단계 내부 대조: **PASS** 10,800/10,800행.
- `stdout_console.txt` = 콘솔 출력(stdout·stderr 리디렉션). 내용은 log.txt와 같다(콘솔 코드 페이지 때문에 한글이 깨져 보일 수 있다).
- 추적 표기 주의: `trace_out.txt`에서 같은 틱의 `ALLOW_REVOKED`가 그 허용을 일으킨 `arr_ecrl`보다 먼저 적힌다(arr_ecrl 기록은 처리 뒤에 붙기 때문). 동작 순서는 수신 → 허용이다.

## 결과 (수치 출처: `verdict.json` · `verdict.md` · `exceed_cells.csv` · `summary.csv` · `compare_vs_e.csv`)

- 판정 줄(사전 등록 7절, `verdict.json` verdict_line): run.py가 계산한 값 = 2번 줄 "C3 성립(강)". 근거 = 판정 대상 4개 중 Δ초과형은 e_rx0 하나(초과 칸 배수 1·2·4).
- 읽기별 표 = `verdict.md` ②, 초과 칸·최대 N1 시드 = ③·`exceed_cells.csv`, 48칸 × 8방식 = ④, 대 (e) CI = ⑤, 불변식 = ⑥, 원인 추적 = ⑦·`trace_out.txt`.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` · `run_py_vs_E013.diff` | 시뮬레이터(E13 + E14 분기) · E14 드라이버 · E13 대비 diff |
| `config.yaml` | 시드 1–200 · 48칸 격자 · 방식 · 판정 설정 · E13 입력 sha256 (JSON 부분집합 YAML) |
| `env.txt` | `python --version` · `where python` · `pip freeze` · OS · CPU · RAM · GPU(미사용) 명령 출력 |
| `log.txt` · `stdout_console.txt` | 실행 로그(sha256, 회귀, 판정 요약) · 콘솔 출력 |
| `results.csv` | 행 = (칸, 방식, 시드) 1회, 76,800행. E13 열 + `base_same_k` |
| `summary.csv` | 48칸 × 8방식 = 384행. E13 summary 열 + `runs_N1_gt_Delta` · `runs_N1_gt_L` · `N1_max_seeds` · `base_same_k_sum` |
| `compare_vs_e.csv` | 칸 × 방식(e 제외) 대 (e): N1 · N2 차와 CI · N3 상대 차와 CI · CI 규칙 · 보류 |
| `exceed_cells.csv` | 칸 N1 > Δ인 (방식, 칸): N1 · N1>Δ 실행 수 · N1>L 실행 수 · 최대 N1 시드 |
| `regression.csv` | 1단계 results 14,400행 · summary 72행, 2단계 내부 10,800행 바이트 대조 |
| `verdict.json` · `verdict.md` | 판정 값 · run.py가 CSV 값으로 생성한 보고(손으로 적은 수치 없음) |
| `trace_out.txt` | 읽기별 N1 최대 실행 6개의 사건 순서 |

## 한계

- 같은 PC에서만 돌렸다. 재현 검증 전이다(대장 "미실시"). 재현 판정 전에는 피치·원고에 수치를 쓰지 않는다(사전 등록 10절).
- 줄 3(조건부)용 관행 근거(RFC 9111 등)는 확보하지 않았다(네트워크 금지). 줄 2가 먼저 맞아 판정에는 영향이 없다.
- 시뮬레이터는 E12·E13(= E03 계열) 그대로다.
