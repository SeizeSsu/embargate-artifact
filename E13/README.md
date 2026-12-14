# E13 — Cumulative grid simulation (main paper, Section V-B)

Run E13 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`.
- **Refers to development runs that are not released**: E02, E12. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `verdict.json`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E13 — D06 결함 수정 확인: P_fix(보류 호출을 판정 시각 k*(now)로 재판정)

- **근거**: `02_설계.md` 8절 E13 행(커밋 ec2deae9, 저자 결정) · `../E12/`(README E12-01–E12-14, run.py, `재현.md` "D06 · P · 시드 58 N1 468 — 사건 순서") · `01_B04_사전등록.md`.
- **무엇을**: 이산 사건 시뮬레이션(논리 정수 틱만). A부 18칸(G01–G16 + D06·D16) × 시드 1–200 × {P, P_fix, (e), (e-rx)} = 14,400회. B부(레지스트리 불통)는 하지 않는다(호출 지시).
- **출발 코드**: `../E12/run.py`(sha256 3201222f4aac63a932658d6fb7bc2c2d65a1c50414bbe12604e4799a2fcda712) 복사 + P_fix 분기. `config.yaml`은 `../E12/config.yaml`(sha256 5f4afb0c…6bda53c86) 복사 후 A부 전용으로 줄임.
- **재현 명령**: `python run.py --config config.yaml`
- **예상 실행 시간**: 수 분(14 프로세스, E12 1·2단계 48,000회 약 9분 기준 `[추정]`). 시작·끝 시각은 기록용이고 어떤 지표·판정에도 쓰지 않는다.

## 실행 전 고정 항목 (2026-11-17, 본 실행 전에 적음 — 결과를 본 뒤 바꾸지 않는다)

E12 README의 E12-01–E12-06·E12-14와 그 앞의 E03 고정 항목(I-01–I-19, E-01–E-11)은 그대로다. 아래는 E13에서 새로 정한 것이다.

- **E13-01 P_fix 정의**: P와 같되 게이트의 성숙 에폭을 판정 시각으로 잰다: kreq = k*(now) = (now − d) // L (now ≥ d일 때, 아니면 0). 보류 호출이 Δ 안에서 다시 평가될 때(인증서 도착·재조회 사건의 `process_holds`) now > t_call이므로 이 값이 P의 k*(t_call)보다 클 수 있다. 호출 사건 자체에서는 now = t_call이라 P와 같다. 그 밖의 P 규칙 — 에폭 인증서(kL 서명, 누적 거부 목록), kL 주기 조회, 호스트·채널당 진행 중 조회 1건, 번호가 더 클 때만 인증서 교체, 보류 Δ 초과 거부(fail-closed), ρ 재조회 — 은 E12 P 코드 경로 그대로다. 코드상 바뀐 판정 줄은 `evaluate`의 `t = now if m == "P_fix" else c["t"]` 한 줄이다.
- **E13-02 바꾼 곳(시뮬레이터)**: 모두 `"P_fix"`를 방식 집합에 더한 것이며 P·(e)·(e-rx)의 경로를 바꾸지 않는다 — `ALL_METHODS` 끝에 P_fix(정렬 순서: E12 방식 순서 유지) · `chan_of`(P_fix → `cert`) · `setup` 서명·주기 조회 · `ev_sign` 인증서 · `evaluate`(E13-01) · `ev_periodic` 채널 · `run` 크기 지표 · `n3min_count`. 전체 diff = `run_py_vs_E012.diff`(`git diff --no-index`).
- **E13-03 회귀(허용 오차 0)**: 1단계로 P·(e)·(e-rx) × 18칸 × 시드 1–200 = 10,800회를 돌리고, (가) `results.csv` 행(E12 형식, 같은 정렬)을 E12 `results.csv`의 A부 같은 방식 행과 키(칸, 방식, 시드)별로 바이트 대조하고 이어 붙인 바이트도 대조, (나) 같은 방식의 `summary.csv` 54행을 E12 `summary.csv` 같은 행과 바이트 대조한다. E12 입력 파일은 실행 시작 때 sha256을 확인한다(results 1124d3e7…9891b5c · summary 8f2d466b…6401b3e66). 하나라도 다르면 P_fix(2단계)를 돌리지 않고 멈춘다. 행별 결과 = `regression.csv`.
- **E13-04 성공 기준(설계서 행 그대로)**: C1 P_fix 18칸 모두 N1 ≤ Δ(360) · C2 G01–G16 각 칸에서 P_fix와 P의 N1(최댓값)·N2(비율, 분자·분모도)·N3(N3_full) 같음 · C3 D06 시드 58의 P_fix N1_run < Δ. 종합 성공 = C1 ∧ C2 ∧ C3 ∧ 회귀 PASS ∧ 결측 0. 참고(판정 아님): G칸에서 실행 단위로 (N1_run, n1_events, normal_err, normal, q_total, v_total, calls, held) 중 하나라도 다른 실행 수.
- **E13-05 P_fix 대 (e)**: 칸별 N1 차(P_fix − (e)), N2 차, N3_full 차와 상대 차(P_fix/(e) − 1), 보류 호출 수 차를 `compare_Pfix_vs_e.csv`로 보고한다. 판정하지 않는다. 부트스트랩 CI는 내지 않는다(설계서 행의 성공 기준이 점값 동일·상한이므로).
- **E13-06 하지 않는 것**: B부(불통), (e-ph), E03 전체 회귀(E12에서 PASS, 시뮬레이터 P 경로 변경 없음 — E13-03으로 대신), 판정 S_e(E12 사전 등록 6절 판정은 E12의 것).
- **E13-07 셈법**: N1·N2·N3·보류 정의와 집계 코드는 E12 `analyse()`의 summary 계산을 그대로 옮겼다(`summarise()`). N3 = N3_full(P·P_fix는 도구 서명 검증이 없어 = core).

## 구현 선택

- E12 드라이버(`main`·`_main`·`analyse`·`write_report`)를 E13 드라이버로 바꿨다. `run_task`·`cell_params`·`result_row`·`csv_line`·`RES_COLS`·`X_COLS`·`pct`와 시뮬레이터는 E12 코드다. `build_cells`는 남아 있으나 호출하지 않고, A부만 만드는 `build_cells_A`(같은 칸 번호·값)를 쓴다.
- 결정적 시뮬레이션이므로 반복 = 시드. 난수는 E12와 같이 시드별 `random.Random(seed)`(작업 부하)·`random.Random(1000·seed + h)`(지연)로만 쓴다. numpy는 쓰지 않는다.
- `--smoke`·`--seeds`·`--out`은 스모크 전용(회귀의 파일 전체 대조는 시드 부분집합에서 의미가 없다).
- 사실 메모: 호출 지시는 P의 다른 규칙에 "따라잡기"를 적었다. E12 README 한계 절에 따르면 E03 계열 P에는 Alg.2 누락 에폭 따라잡기가 없다. E13은 E12 P 경로를 그대로 두었다(P_fix도 같음). 바꾸지 않았다.

## 실행 기록

- 스모크(임시 폴더, 수치 폐기) 2회: ① 시드 1,2,3,58,153 `--smoke` — 결과 행 키 대조 270/270 동일, summary는 시드 부분집합이라 다름(예상). ② verdict.md 머리의 "시드 1–200" 고정 문구를 config 시드에서 만들도록 고친 뒤 시드 58,59로 다시 확인. 그 뒤 run.py 변경 없음.
- 본 실행 1회(2026-11-17 12:18:33–12:18:59, 기록용). 14 프로세스. 1단계 10,800회 · 2단계 3,600회. 시도 실패 0 · 결측 0. 종료 코드 0.
- sha256: run.py 1e617a22bbb9956b16a9af91f4df8bd2832ac9b1992e2d0ee0fee81bdcffbf4c · config.yaml dc9fc7d4de089105e3ee7082a58db22cd76c228dbb79651ea57c5080d172d81a(`log.txt`와 같음).
- 회귀(E13-03): **PASS** — results 10,800/10,800행 · summary 54/54행 E12와 바이트 동일(`log.txt`, `regression.csv`).
- `stdout_console.txt`는 콘솔 출력(stdout·stderr 리디렉션)이다. 내용은 log.txt와 같다.

## 결과 (수치 출처: `verdict.json` · `criteria.csv` · `summary.csv` · `compare_Pfix_vs_e.csv` · `verdict.md`)

- 종합(`verdict.json` success): true. C1 18/18칸 · C2 16/16칸(실행 단위 차이 0건) · C3 D06 시드 58 P_fix N1_run 215(P 468).
- 칸별 표 = `verdict.md` ②–④.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` · `run_py_vs_E012.diff` | 시뮬레이터(E12 복사 + P_fix) · E13 드라이버 · E12 대비 diff |
| `config.yaml` | 시드 1–200 · 격자 · D06·D16 · Δ · 회귀 입력 sha256 (JSON 부분집합 YAML) |
| `env.txt` | `python --version` · `where python` · `pip freeze` · OS · CPU · RAM · GPU(미사용) 명령 출력 |
| `log.txt` · `stdout_console.txt` | 실행 로그(sha256, 회귀, 기준 요약) · 콘솔 출력 |
| `results.csv` | 행 = (칸, 방식, 시드) 1회. 14,400행(18칸 × 4방식 × 200). E12 열 그대로 |
| `summary.csv` | 칸 × 방식 72행, E12 summary 열 그대로 |
| `regression.csv` | E12 대비 results 10,800행 · summary 54행 바이트 대조 |
| `criteria.csv` | 성공 기준 C1–C3 · 회귀 행별 값·한계·통과 |
| `compare_Pfix_vs_e.csv` | 칸별 P_fix − (e): N1 · N2 · N3_full(차·상대 차) · 보류, P 값 참고 |
| `verdict.json` · `verdict.md` | 판정 값 · run.py가 CSV 값으로 생성한 보고(손으로 적은 수치 없음) |

## 한계

- 같은 PC에서만 돌렸다. 재현 검증 전이다(대장 "미실시").
- 시뮬레이터는 E12(= E03 계열) 그대로다. P·P_fix에 Alg.2 누락 에폭 따라잡기가 없다(E12 README 한계 절).
