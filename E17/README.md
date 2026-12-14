# E17 — Call-rate sweep (main paper, Section V-D)

Run E17 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E04b/`.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `verdict.json`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E17 — CallGate(P_fix) 호출 간격 스윕 (서론 C5 교차점 보충)

- **근거(이것만)**: `02_설계.md` 8절 E17 행(2026-11-18 신설, 저자 결정) · 7절(시드 1–200, 허용 오차 0, 시드 부트스트랩 10,000회 · 시드 20261111, 아웃라이어 제외 없음). 설계서 작업본 sha256 `d4d971c95d78…`(마지막 커밋 ab180a54 + 미커밋 변경).
- **P_fix 규칙 출처**: `../E13/README.md` E13-01(sha256 `89a6d20f08c9…`) · `../E16/README.md`(sha256 `e99030bc03cd…`) "바꾼 곳" 4·5·8·9항 · `../E16/sims/sim_e016.py`(sha256 `d8c18dc6abf1…`)의 P_fix 줄.
- **무엇을**: E04b 스윕 그대로. g ∈ {1, 5, 10, 30, 60, 120, 300, 600, 1200, 3000} × r ∈ {0, 300} × L 300 · d 60 · p_late 0 = 20칸(S01–S20) × 방식 7개(P · P_od · (a) · (a′)=`a_cache` · (b⁺)=`b_plus` · (c2) · **P_fix**) × 시드 1–200 = 28,000회. 논리 정수 틱만 쓴다. 벽시계 값은 `log.txt`의 시작·끝·진행 기록뿐이고 어떤 지표에도 들어가지 않는다.
- **재현 명령**: `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml` (Python 3.10.11, numpy 2.2.6 — 이미 설치된 것. 설치 0 · 네트워크 0).
- **예상 실행 시간**(기록용): 이 PC(i5-13400, 병렬 8)에서 약 3–4분(`log.txt` 17:55:20–17:58:30). 설계서 자원 추정 "CPU 1시간 이내" 안으로 본다 `[추정]` — CPU 시간은 재지 않았다. 단일 프로세스였던 E04b는 24,000회에 약 1시간이 걸렸다(E04b `log.txt`).

## 복사 원본

| 파일 | 출처 | sha256 (출처) | 이 폴더 sha256 |
|---|---|---|---|
| `run.py` | `../E04b/run.py` | `f1e8572ea90c947d63cbc24f45dcfe520eeb71124985fa374d1a706dfe3bc32a` | `06e6c9ee2c73562fd8b66b5f97558bc934b2a9c0d0b9548e7d880776118d6176` |
| `config.yaml` | `../E04b/config.yaml` | `be221b5185ef85e830a0bd1dea8d1447e175f619c60a0daf14eb0e069cb5bdad` | `7e1a9dd2014e02e323fb756cd3c278af64c8b0adf996e2e4389a286da0558b06` |

전체 diff = `run_py_vs_E004b.diff`(`git diff --no-index`).

## 바꾼 곳

**시뮬레이터(모든 줄에 `E17` 표시, E16 `sim_e016.py`의 P_fix 줄과 같은 내용)**
1. `METHODS` 끝에 `P_fix`(기존 순서 유지). `OLD_METHODS` = 회귀 대상 6방식.
2. `chan_of`: `P_fix → cert`.
3. `setup`: 서명 집합과 kL 주기 조회 집합(위상 0)에 `P_fix`. 위상 난수를 쓰는 집합에는 넣지 않았다(E16 4항과 같음).
4. `ev_sign`: 에폭 인증서 분기(Δlog_k + 이전 인증서 해시, E04b 모형)에 `P_fix`.
5. `evaluate`: P 계열 분기에 `P_fix`. 판정 기준 시각 `t = now if m == "P_fix" else c["t"]`(E13-01 한 줄). 그래서 kreq = k*(now) = (now − d)//L(now < d면 0).
6. `ev_periodic` 채널 표에 `P_fix → cert`. `n3min_count` P 분기에 `P_fix`.
P_fix는 P와 같은 Alg.2 catch-up 경로(`arr_cert`·`accept_cert`·`arr_range`)를 쓴다. 이 함수들은 방식 이름을 보지 않아 바꾸지 않았다. 다른 방식의 코드 경로는 바꾸지 않았다.

**구동·집계(시뮬레이터 밖)**
7. `build_tasks`: E03 회귀용 1단계를 없애고 한 묶음으로. 방식은 `config.yaml` `methods`에서 읽고 `METHODS`와 다르면 멈춘다.
8. `_main`: `multiprocessing.Pool(workers=8)`. 결과는 끝난 뒤 (칸, 방식 순서, 시드)로 정렬한다. 작업마다 독립이고 난수는 시드에서만 나오므로 결과는 병렬도와 무관하다.
9. 회귀: E04b의 E03·E04 대조(`regression`·`regression_e004`)를 `regression_e004b`로 바꿨다(아래). 정보용 `regression_derived` 추가.
10. `analyse`: `compare.csv`에 P_fix 쌍(P_fix 대 P·(a)·(a′)·(b⁺)·(c2))을 끝에 덧붙임 · `crossover.csv`에 (P_fix, a)·(P_fix, a_cache) 쌍 추가 · `fig_n3_vs_g.csv` 끝에 P_fix 열 6개 · 불변식의 회귀 줄을 E04b 대조로 바꿈 · E04 비교(`compare_E004.csv`)·E04 탐침 대조 삭제(입력이 E04라 이 행과 무관) · 새 `pfix_cells.csv` · `verdict.json`·`verdict.md`를 E17용으로 다시 씀. H4·H3 계산 코드는 그대로 두었다(`h4.csv`·`h3.csv`는 E04b 재계산이고 E17 판정이 아니다).

## 실행 전 고정 항목 (E17-01…, 결과를 본 뒤 바꾸지 않음)

- **E17-01 P_fix**: E13-01 그대로(위 5항). 그 밖은 E04b P와 같다(에폭 인증서 kL 서명, kL 주기 조회 위상 0, 호스트·채널당 진행 중 조회 1건, Alg.2 catch-up, 보류 Δ 초과 거부, ρ 재조회).
- **E17-02 회귀(성공 기준, 허용 오차 0)**: 기존 6방식 × 20칸 × 시드 1–200 = 24,000행. 키 (칸, 방식, sub, 시드)마다 `results.csv` 행 전체(E04b 52열)와 `results_extra.csv` 행이 E04b와 바이트 같아야 한다. 머리행 같음, E04b 행 집합 = 이 실행 행 집합. 입력 파일 sha256은 실행 시작 때 `config.yaml` 값과 대조한다. 행별 결과 = `regression.csv`.
- **E17-03 파생 파일 대조(정보, 판정 아님)**: `summary.csv`·`ci.csv`(P_fix 행 제외) · `compare.csv`(versus = P_fix 행 제외) · `crossover.csv`(X = P_fix 행 제외) · `fig_n3_vs_g.csv`(앞 24열) · `h4.csv`·`h3.csv`(전체)를 E04b 파일과 줄 단위 바이트 대조. 결과 = `regression_derived.csv`.
- **E17-04 보고(판정 아님)**: P_fix 칸별 N1(시드 최댓값) · N1 사건 p50·p95 · N2(200회 합산)와 CI · N3-full·N3-core와 CI · 보류 수(데우기 뒤 보류에 들어간 호출) · 보류 길이 p50·p95·max · catch-up 수 → `pfix_cells.csv`. CI = E04b와 같은 시드 부트스트랩(`random.Random(20261111)`로 10,000 × 200 재표집 횟수 행렬, 모든 방식에 같은 행렬, numpy `percentile` 2.5·97.5).
- **E17-05 교차 구간**: E04b `crossover.csv`와 같은 규칙(격자 g 이웃 두 점에서 N3 순서가 바뀌면 그 (g_lo, g_hi] 구간), 셈법 full·core, r 두 값. 쌍 = (P_fix, a) · (P_fix, a_cache).
- **E17-06 그림 데이터**: `fig_n3_vs_g.csv` = E04b의 24열 그대로 + `N3_Pfix`·`N3_Pfix_lo`·`N3_Pfix_hi`·`N3core_Pfix`·`N3core_Pfix_lo`·`N3core_Pfix_hi`.
- **E17-07 오류**: 같은 시드로 1회 재실행, 다시 실패하면 결측(7절).

## 실행 기록

- 스모크: 시드 1–5, 출력은 임시 폴더(`e017/smoke1`·`smoke2`), 수치 폐기. 두 번 돌려 출력 15개 파일(log 제외)이 바이트 같았다(결정적). 스모크의 회귀 줄은 시드 부분집합이라 FAIL로 찍히는 것이 정상이고, 만든 600행은 600/600 같았다.
- 본 실행 1회: rc 0, `stderr_full.txt` 0바이트, `stdout_full.txt` = 표준 출력(=`log.txt` 내용). 실행 뒤 `run.py`·`config.yaml` 변경 없음.
- 실행 뒤 정보 점검 1개를 더 돌렸다: `check_pfix_eq_P.py`(P_fix 행이 같은 (칸, 시드)의 P 행과 방식 열 밖 모든 열에서 같은가) → `check_pfix_eq_P.txt`. 새 지표가 아니라 기존 열의 동일성 확인이다.

## 결과 (수치 출처: `verdict.md` · `regression.csv` · `regression_derived.csv` · `pfix_cells.csv` · `crossover.csv` · `check_pfix_eq_P.txt` — 코드가 계산)

- **회귀: PASS** — 24,000/24,000행. results.csv 바이트 동일 24,000 · results_extra.csv 바이트 동일 24,000 · 빠진 행 0 · 방식별 4,000/4,000(`log.txt` "regression check", `verdict.md` ①). 파생 파일 7개도 모두 E04b와 같았다(`regression_derived.csv`). 불변식 위반 0 · 시도 실패 0 · 결측 0.
- **P_fix = P**: P_fix 4,000행이 같은 (칸, 시드)의 P 행과 방식 열 밖 모든 열에서 같다(results 4,000/4,000 · extra 4,000/4,000, `check_pfix_eq_P.txt`). 모든 20칸에서 P_fix 보류 수 = 0이다(`pfix_cells.csv` held). [해석] p_late 0 동기 칸에서 P는 보류가 생기지 않는다(E04b `summary.csv` P held 0). 그래서 판정 시각 규칙(E13-01)이 작동할 보류 재판정이 없다.
- **P_fix 칸별**(r 0과 r 300 값이 같음, `pfix_cells.csv`): N2 = 0 전 칸. N1 / N3-full [95% CI]: g 1 348 / 10.547 [10.542, 10.552] · g 5 343 / 36.801 · g 10 332 / 70.116 · g 30 312 / 203.542 · g 60 315 / 403.496 · g 120 295 / 803.816 [798.571, 809.182] · g 300 289 / 1997.949 [1977.107, 2018.217] · g 600 284 / 3969.498 · g 1200 301 / 7948.959 · g 3000 301 / 20121.790 [19497.178, 20776.381]. N3-core = N3-full(도구 서명 검증 없음).
- **교차 구간**(`crossover.csv`, full·core 같음, r 두 값 같음): (P_fix, a) **(300, 600]** P_fix<a → P_fix>a · (P_fix, a′) **(120, 300]** P_fix<a′ → P_fix>a′. g 300에서 (a)/P_fix − 1 = 0.0037 [−0.0063, 0.0141](CI가 0을 포함 — 7절 규칙상 "구별되지 않음") · (a′)/P_fix − 1 = −0.0488 [−0.0582, −0.0391](`compare.csv`, `verdict.md` ④).

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` · `config.yaml` · `run_py_vs_E004b.diff` | 실행 코드 · 설정 · E04b 대비 diff |
| `env.txt` | `python --version` · `pip freeze` · OS · CPU · RAM · GPU 명령 출력 |
| `log.txt` · `stdout_full.txt` · `stderr_full.txt` | 실행 로그 · 표준 출력 · 표준 오류(0바이트) |
| `results.csv` · `results_extra.csv` | 행 = (칸, 방식, 시드) 1회, E04b 형식. 28,000행 |
| `summary.csv` · `ci.csv` · `compare.csv` | E04b 형식 + P_fix 행 |
| `crossover.csv` · `fig_n3_vs_g.csv` | E04b 형식 + P_fix 행·열 |
| `h4.csv` · `h3.csv` · `invariants.csv` | E04b 계산 재현(H4·H3은 E04b의 것) · 불변식 |
| `regression.csv` · `regression_derived.csv` | E17-02 · E17-03 |
| `pfix_cells.csv` | E17-04 |
| `verdict.json` · `verdict.md` | 회귀 판정 + P_fix 보고(코드 생성) |
| `check_pfix_eq_P.py` · `check_pfix_eq_P.txt` | 실행 뒤 정보 점검(P_fix 행 = P 행) |

## 구현 선택(결과에 영향 없는 것)

- 설정은 JSON 부분집합 YAML(E04b와 같음). 바이트코드 쓰기 끔(`-B`).
- 병렬 `multiprocessing.Pool`(workers 8, `imap_unordered` chunksize 20), 결과 정렬 뒤 기록.

## 한계

- 같은 PC에서만 돌렸다. 재현 검증 전이다(대장 "대기").
- 이 스윕은 p_late 0이라 P에 보류가 없고, 따라서 P_fix와 P가 같다. 판정 시각 규칙의 효과는 늦은 칸(E13·E14·E16)에서만 보인다. 이 실행은 그 효과를 재지 않는다.
