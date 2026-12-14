# E20 — Workload and scale sweep

Run E20 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python -B make_sims.py`, then `python -B run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E11b/`, `../E13/`, `../E18/`.
- **Refers to development runs that are not released**: E02, E05, E11, E12. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E20 — 부하 현실성: 비지수 간격 · 동시 철회 · 규모 · 율 (B06 4절, 지적 13)

- **근거(이것만)**: `01_B06_사전등록.md` v1.2(커밋 e04f33e1, sha256 c96c4348…c036) 0절 공통 규칙 + 4절(4-A · 4-B · 4-C) 전부. 설계 계획표 `02_설계.md` 8절 E20 행(293행, 작업 트리 sha256 8037a8a4…7494543). 행에는 A · B부만 적혀 있고(자원 20–30분 `[추정]`), 등록서 v1.2가 C부를 더한다 — 호출 지시대로 등록서를 따랐다.
- **무엇을**: 이산 사건 시뮬레이션(논리 정수 틱만).
  - **A부 누적형**: `sims/sim_e020a.py`(E13 run.py + 부하 변형 + (b⁺) R-TUF 이식). 방식 P_fix · (e) · (a) · (a′) · (b⁺) R-TUF 이식판 · (c1) · (c2) · (d) × E13 18칸(G01–G16 + D06 · D16) × 시드 1–200 × W0–W3 = 115,200회.
  - **B부 사슬형 거울**: `sims/sim_e020b.py`(E18 `sim_e018` + A와 글자 단위로 같은 생성기 분기). P_fix · (e) × 18칸 × W1–W3 × 시드 1–200 = 21,600회 + 회귀 R3용 W0 7,200회.
  - **C부 규모 · 율 한 변수 스윕(사슬형)**: `sims/sim_e020c.py`(E05 run.py + P_fix + 칸별 갱신 수). 방식 P_fix · P(E05) · (a′) · (b⁺) spec variant · (c1) · (c2) · (d) × 11칸 × 시드 1–100 = 7,700회(아래 "등록서 불일치" 참조).
  - 변형: **W0** 지수(기존) · **W1** 파레토(α 1.5, x_m = g/3) · **W2** 켬-끔(등록 의사코드 그대로) · **W3** 동시 철회(W0 간격, 철회 시각 4개를 첫 값으로).
- **재현 명령(두 줄, 순서대로)**: `python -B make_sims.py` (이미 있으면 같은 바이트인지만 확인) → `python -B run.py --config config.yaml`
- **예상 실행 시간**: 이 PC(16 논리 CPU, 작업자 14)에서 약 30분 `[추정]`(스모크 시드 3개 = 2,391회가 약 30초). 등록서 12절 추정 1–2시간 안. 시작 · 끝 시각은 기록용이고 지표 · 판정에 쓰지 않는다.
- **환경**: `env.txt`(명령 출력 그대로). 시스템 Python 3.10.11 + numpy 2.2.6(이미 설치). 설치 0 · 네트워크 0 · LLM 0 · 비용 0.

## 실행 전 점검 P0 (등록서 0절 · 머리말 "열지 못한 것" 중 이 실행에 해당하는 것)

- **R-TUF 패치 목록**: `E11/run.py` `PATCH`(5항목)와 `E11/README.md` E11-01–E11-06을 열었다. `E11/sims/sim_e003.py`(426c2299…)는 `E03/run.py` + 이 5항목과 같다(`diff` 확인).
- **만료 검사 5곳**: `E11b/README.md` E11b-03이 적은 다섯 곳(모듈 스위치 `TS_EXPIRY` · 클래스 카운터 `_ts_expired_all` · `send()`의 `arr_ts` 사건에 송신 틱 · `arr_ts(..., t_send=None)` · (b⁺)이고 `ts_ver > host.ts_ver`일 때 R-TUF 첫째 조항 앞의 만료 검사)을 `E11b/sims/sim_e004b.py`(53ee4ab9…, E08e 판)에서 글자 그대로 읽었다.
- **E05 run.py 본문**을 열었다(규모 매개변수 · 버스트 · 시계 오차 θ · `run_task` · `result_row_e5`). 갱신 수는 `gen_workload`의 `W["n_updates"]` 한 곳에서만 쓰인다 → 칸 값 `cp["n_updates"]`로 바꾸는 한 줄로 들어간다.
- 결론: 허용 변경 (1)–(4)(4-A) · 생성기 분기(4-B) · P_fix 줄 + 갱신 수 축 줄(4-C)이 모두 판정 코드 밖이거나 등록된 줄 그대로 들어간다. 등록 변경 요청 없음. (아래 "등록서 불일치"는 칸 수 셈의 문제이고 코드 변경이 아니다.)

## 복사한 것과 바꾼 줄 (`make_sims.py`가 만든다. 앵커가 한 번씩만 있어야 진행, 줄마다 표시)

| 파일 | 출처 (sha256) | 바꾼 것 | 이 폴더 sha256 |
|---|---|---|---|
| `sims/orig_E013_run.py` | `E13/run.py` | 없음(바이트 사본) | 1e617a22bbb9… |
| `sims/sim_e020a.py` | 위 사본 | (1) `gen_workload` 생성기 분기 W0–W3(신호 `wv` · `L` 인자, 기본 W0) · (2) W3 철회 시각 동시화 · (3) R-TUF 이식 = E11 `PATCH` 5항목(글자 그대로; 5번째 앵커만 E13에 맞춰 `_x_n1_list` 줄 뒤) + E08e 만료 검사 5곳(글자 그대로, R-TUF 첫째 조항 앞). diff `sims/sim_e020a_vs_E013_run.diff` | c147a828e006… |
| `sims/sim_e018.py` | `E18/sims/sim_e018.py` | 없음(바이트 사본, ed655ae050f3… — 호출 지시 sha256과 같음, 원본도 실행 시작 때 대조) | ed655ae050f3… |
| `sims/sim_e020b.py` | 위 사본 | A와 같은 생성기 분기(`gen_workload` 함수 글자 전체가 A와 같음을 `make_sims.py`가 확인 — `make_sims_log.txt`). diff `sims/sim_e020b_vs_sim_e018.diff` | 1cf696b5a625… |
| `sims/orig_E005_run.py` | `E05/run.py` | 없음(바이트 사본) | 436997a13c86… |
| `sims/sim_e020c.py` | 위 사본 | P_fix(E17 `run_py_vs_E004b.diff`와 같은 줄: METHODS · chan_of · 서명 집합 · 주기 조회 집합 · ev_sign · evaluate · ev_periodic · n3min_count) · `gen_workload`의 갱신 수를 칸 값으로. diff `sims/sim_e020c_vs_E005_run.diff` | dcf7ad2a84eb… |
| `make_sims.py` · `run.py` · `config.yaml` | 새로 | 시뮬레이터 생성 · 세 부 실행 · 회귀 · 집계 · 부트스트랩 · 보고 | `log.txt` 머리줄 |

- 판정 코드는 바꾸지 않았다. `sim_e020a`의 (b⁺) 밖 방식, `sim_e020b`의 W0, `sim_e020c`의 기존 방식은 원래 경로 그대로이고 아래 회귀로 확인한다.

## 구현 선택 (등록서가 정하지 않은 세부 — 본 실행 전에 정했다, 결과를 본 뒤 바꾸지 않는다)

- **E20-01 R-TUF 스위치**: 이식한 E11 글자대로 모듈 기본값은 `RTUF = False`이고, E11처럼 드라이버가 (b⁺) R-TUF 이식판 실행 때 `RTUF = True` · `TS_EXPIRY = True`로 켠다. 두 스위치는 (b⁺) 경로에만 닿는다(다른 방식은 R1으로 확인). R2가 실패하면 등록대로 (b⁺)를 두 스위치를 끈 E13 명세 문장판으로 다시 돌리고 "(b⁺) spec variant — R-TUF 이식 회귀 실패"를 붙인다.
- **E20-02 R2 비교 열**: E11b `results.csv`(E03 원천 · rtuf 변형 · b_plus)의 `calls`…`ev_windows` 열 + `ts_expired_all` · `rtuf_reuse_ts` · `rtuf_reuse_snap` · `rtuf_reuse_ts_all` · `rtuf_reuse_snap_all`과 문자열로 같아야 한다.
- **E20-03 실현 호출 수**(등록 지표 "호스트 · 에폭당 평균과 범위"): 작업 부하의 호출 전부(데우기 포함, [0, T))를 호스트 × 에폭 [kL, (k+1)L)(k = 0…19)로 세어, 칸 값 = 평균(모든 실행 · 호스트 · 에폭) · 최솟값 · 최댓값. 비교용으로 명목 값 L/g를 함께 둔다(`calls_per_host_epoch_nominal`). 작업 부하 속성이라 방식과 무관하다.
- **E20-04 지표 셈**: N1 = 칸 최댓값 + 실행 단위 p50 · p95 + 사건 단위 p50 · p95(0절 최근순위법). N2 = 시드 합산(분자 · 분모) + 사유 열(차단 · 시간 초과 · Δ 넘긴 뒤 허용). N3-full = 1000 × (조회 + 검증) ÷ 데우기 뒤 호출, N3-core = N3-full − 도구 서명 검증. 보류 수 = 데우기 뒤 보류에 들어간 호출. B부 catch-up 빈도 · 회복 길이 · 연쇄 · catch-up 중 보류는 E18 `run.py`의 `catchup_stats` 그대로(K-2–K-4, 함수를 `run.py`에 복사).
- **E20-05 비교 줄(0절 3단계, 짝 시드 부트스트랩)**: 차 = X − Y(N2, ε2 = 0.01) · 상대 차 = X/Y − 1(N3-full · N3-core, ε3 = 0.10) · N1 차 = 값. 행렬 `random.Random(20261111)` 10,000 × 시드 수(A · B 200, C 100), 행마다 `randrange(n)`을 n번, 비교하는 두 쪽이 같은 행렬을 쓴다(짝 재표집). numpy `percentile` 선형 보간 2.5 · 97.5. 한쪽이 결과 없는 시드는 두 쪽에서 함께 뺀다(`n_pairs`). 기준값 0이면 상대 차 대신 "기준 0"과 절대 차.
  - A부: (가) Wk − W0(같은 방식, k = 1–3) (나) 기준선 대 P_fix: X = 기준선 B ∈ {(a), (a′), (b⁺), (c1), (c2), (d), (e)}, Y = P_fix(같은 변형) — B02 6절 S_B와 같은 방향(B − P, B/P − 1). (e)도 기준선 열로 넣었다(E12 이래 "정의 해시 CRL 기준선").
  - B부 "비교 줄": (가) 사슬형 − 누적형(같은 방식 · 변형, A부 값) (나) A부 기준선 대 사슬형 P_fix(같은 변형; (e)는 B부 자기 값) (다) 사슬형 Wk − W0(W0 = R3 실행).
  - C부: 기준선(P(E05) · (a′) · (b⁺) spec · (c1) · (c2) · (d)) 대 P_fix, 칸마다.
  - (c) 선택 규칙(등록): 칸 × 변형마다 N3-full이 작은 쪽, 같으면 N2가 작은 쪽, 그래도 같으면 (c2). `summary.csv` `c_choice` · `compare.csv` `c_chosen`에 표시하고 두 행을 모두 남긴다.
- **E20-06 기대 성질(결과)**: p_late 0 칸 P_fix N1 < L + d · (c1) · (d) 밖 방식의 `wrongful_rev_blocks` = 0. 모든 부 · 변형 · 칸에서 `expected.csv`에 적는다. P_fix N1 > Δ = 360은 경보(보고 첫 줄).
- **E20-07 회귀 범위**: R1 = W0 P_fix · (e) 18칸 × 200 = 7,200행을 E13 `results_line` 형식으로 E13 `results.csv`와, W0 (a) · (a′) · (c1) · (c2) · (d) G01–G16 × 200 = 16,000행을 E03 50열 `result_row` 형식으로 E03 `results.csv`와 행 · 이어 붙인 바이트 모두 대조. R2 = 3,200실행. R3 = B부 W0 P_fix · (e) 7,200실행을 E18 부 S(chain, seq) 같은 키의 32열(`calls`…`epochs` + `wl_sha256`; 바이트 열은 E20 지표가 아니라 계산하지 않음)과 문자열 대조. B 입력 확인 = B부 모든 실행의 `gen_workload` sha256(0절 W8 직렬화) = A부 같은 (변형, 칸, 시드) + B부 (e) 값 묶음(N1_run, n1_events, calls, normal, normal_err, held, q_total, v_total) = A부 (e). C 회귀 = E05 σ 0 칸 C00–C08 × 기존 6방식 × 시드 1–100 = 5,400행을 `result_row_e5` 형식으로 E05 `results.csv`와 바이트 대조.
- **E20-08 실행 순서와 멈춤**: A W0 → R1(실패면 전체 멈춤, A부 무효) · R2 → A W1–W3 → B W0 → R3(실패면 B부 무효, W1–W3 안 돎) → B W1–W3 → B 입력 확인 → C → C 회귀. 시도 규칙(0절): 첫 시도 결과가 보고 값, 오류면 같은 입력으로 1회 재시도해 `first_fail_retry_ok/fail`로 따로 두고 주 값에서 뺀다.
- **E20-09 C부 칸 이름**: E05와 겹치는 칸은 E05 이름(C00 기준점 · C01–C02 서버 20 · 100 · C03 도구/서버 20 · C04 호스트 100 · C05–C07 철회 1 · 16 · 64 · C08 버스트), 새 칸은 C11(갱신 5) · C12(갱신 80). E05의 C09 · C10(σ)은 E26 몫이라 돌리지 않는다. C부 P_fix의 판정 시각 줄은 E05 θ 항을 남겨 `t = (now if P_fix else t_call) + θ_h`로 썼다(이 실행은 σ = 0이라 θ = 0, E17 줄과 같은 값).
- **E20-10 병렬**: `multiprocessing.Pool` 작업자 14. 결과는 시드로만 정해지고 키로 정렬해 쓰므로 병렬도 · 순서와 무관하다.
- **E20-11 스모크**: 임시 폴더 `e020smoke/`에서 시드 {1, 2, 58} 1회(수치 폐기). 코드 경로와 회귀 대조 경로만 확인했다(R1 · R2 · R3 · B 입력 · C 회귀 모두 키 단위 일치). 스모크 뒤 `run.py` · `make_sims.py` · `sims/` · `config.yaml`을 바꾸지 않았다.

## 등록서 불일치 (보고 — 실행은 칸 목록대로)

- 4-C는 "기준점 중복을 빼면 12칸 · 12 × 7 × 100 = 8,400회"라고 적는다. 같은 줄의 칸 목록(서버 {5, 20, 100} · 도구/서버 {4, 20} · 호스트 {10, 100} · 철회/실행 {1, 4, 16, 64} · 같은 서버 버스트 {없음, 4건/에폭} · 정상 갱신/실행 {5, 20, 80})은 기준점 1 + 비기준 값 2 + 1 + 1 + 3 + 1 + 2 = **11칸**이다. 이 실행은 칸 목록을 그대로 따랐다(11 × 7 × 100 = 7,700회). 12번째 칸을 지어내지 않았다. 저자 확인 사항이다(등록서 12절 합계 145,200도 같은 셈에 기댄다 → 칸 목록 기준 144,500 + 회귀 W0 7,200).

## 실행 기록

- 본 실행 1회, 2026-11-21 15:12–15:40:58(`log.txt`, 기록용). run.py sha256 ed965a34e6b1… · config.yaml f61047d5416f…(`log.txt` 머리줄 — 스모크와 같은 파일). 작업자 14. 종료 코드 0, `stderr_console.txt` 0바이트.
- 실행 수: A 115,200 · B 28,800(W0 회귀 7,200 + W1–W3 21,600) · C 7,700. 첫 시도 실패 0 · 재시도 0 · 결측 0 · 제외 0(`status.json`).
- `env.txt`: PowerShell CIM 명령 묶음이 2분 안에 끝나지 않아 배경으로 넘어갔다. 그동안 Git Bash 명령으로 임시본을 만들었으나, 배경 작업이 2026-11-23 10:18에 끝나며 `env.txt`를 자기 출력으로 덮어썼다. 현재 `env.txt`는 그 PowerShell 출력 그대로다(`python --version` · `where python` · `pip freeze` · OS Windows 11 Enterprise LTSC 10.0.26100 · CPU i5-13400 10코어/16 논리 · RAM 34,130,485,248바이트 · GPU 3종 목록). 본 실행 중 패키지를 설치하거나 바꾸지 않았으므로 내용은 실행 때 환경과 같다 `[해석]`. 이 실행은 GPU를 쓰지 않는다.

## 결과 (수치 출처: `summary.csv` · `compare.csv` · `expected.csv` · `regression.csv` · `status.json` · `report.md` — 모두 run.py 계산)

- **하네스 확인(`log.txt`, `regression.csv`, `status.json`)**: R1 PASS — E13 P_fix · (e) 7,200/7,200행 · E03 형식 16,000/16,000행 바이트 동일(이어 붙인 바이트도 같음). R2 PASS — (b⁺) R-TUF 이식판 3,200/3,200실행이 E11b rtuf와 같음 → A부 (b⁺) 열 이름은 "(b⁺) R-TUF 이식판". R3 PASS — B부 W0 7,200/7,200실행이 E18 부 S와 같음. B 입력 확인 PASS — `gen_workload` sha256 28,800/28,800 · (e) 값 14,400/14,400이 A부와 같음. C 회귀 PASS — 5,400/5,400행 바이트 동일. A부 안 8방식 작업 부하 동일.
- **경보**: P_fix N1 > Δ 360 칸 없음(모든 부 · 변형). P_fix 칸 N1 최댓값(`summary.csv` N1): A W0 348(G10) · W1 339(G10) · W2 347(G09) · W3 348(D16); B는 각 변형에서 A와 같은 값 · 칸; C 342(C07, 철회 64).
- **기대 성질(결과)**: `expected.csv` 706행 모두 성립(p_late 0 칸 P_fix N1 < L + d, (c1) · (d) 밖 방식 `wrongful_rev_blocks` = 0).
- **비교 줄(0절 3단계, 개별 CI · 탐색적)**: 집계는 `report.md` ⑤, 행 전부는 `compare.csv`(1,758행). A부 Wk − W0에서 P_fix는 N2 · N3-full 모두 54/54행(18칸 × W1–W3) "작다". 같은 비교에서 "작다"가 아닌 행: (d) W3 N2 미결정 9 · (a′) W2 N3-full 다르다 8 · (c2) W2 N3-full 다르다 2 · 미결정 2 · (b⁺) W2 · W3 N3-full 다르다 각 1 · 미결정 각 1. B부 사슬형 − 누적형은 N2 · N3-full · N3-core 144/144행 "작다".
- **실현 호출 수**: 호스트 · 에폭당 평균은 W1 · W2에서 명목 L/g와 다르다(예: G01(g 10) P_fix W0 28.52 · W1 29.30 · W2 26.98, 명목 30; `summary.csv` calls_per_host_epoch_mean). 등록서대로 보고만 한다.
- 표 전부: `summary.csv`(797행), 보고 생성본 `report.md`.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `make_sims.py` · `make_sims_log.txt` | 시뮬레이터 생성 스크립트 · 로그(원본 · 결과 sha256, 적용 항목, 생성기 글자 동일 확인) |
| `sims/` | 원본 바이트 사본 3개 · 생성 시뮬레이터 3개 · diff 3개 |
| `run.py` · `config.yaml` | 드라이버 · 설정(시드 · 칸 · 방식 · 부트스트랩 · 입력 sha256, JSON 부분집합 YAML) |
| `env.txt` | `python --version` · `where python` · `pip freeze` · OS · CPU · RAM · GPU 명령 출력 |
| `log.txt` | 실행 로그(sha256 · 회귀 · 진행 · 기대 성질 · 경보; 시각은 기록용) |
| `results.csv` | A부 행 = (변형, 칸, 방식, 시드) 1회, 115,200행 |
| `results_partB.csv` | B부 행 = 1회, W0(R3) 7,200 + W1–W3 21,600행. catch-up 열 포함 |
| `results_partC.csv` | C부 행 = 1회, 7,700행 |
| `summary.csv` | (부, 변형, 칸, 방식) 집계: N1(+분위수) · N2(+사유) · N3-full · N3-core · 보류 · 실현 호출 · catch-up · 회복 |
| `compare.csv` | 비교 줄 전부(값 · 차 · CI · 3단계; 개별 CI, 탐색적, 다중 비교 보정 없음) |
| `expected.csv` | 기대 성질(결과) |
| `regression.csv` | R1 · R2 · R3 · B 입력 · C 회귀 행별 대조 |
| `fig_load.csv` · `fig_scale.csv` | pgfplots용(A · B 변형 표 · C 축 표) |
| `status.json` · `report.md` | 회귀 · 회계 · 경보 상태 · 보고 생성본 |
| `대장행.md` | 실험대장에 덧붙일 행(저자이 옮긴다) |

## 한계

- 같은 PC에서만 돌렸다. 재현 검증 전이다(대장 "미실시"). 재현 판정 전에는 원고에 수치를 쓰지 않는다(0절).
- W1 · W2의 매개변수(α 1.5, 켬 비율 0.5, 구간 평균 L)는 사전에 고정한 스트레스 값이고 외부 근거가 없다(등록서 13절 공백). 실제 트래픽을 대표한다고 쓰지 않는다.
- A부는 누적형(E03 계열, catch-up 없음), B · C부는 사슬형 시뮬레이터 결과다. 구현은 돌리지 않았다(등록 범위).
