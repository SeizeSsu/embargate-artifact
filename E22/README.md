# E22 — Outage simulation T3

Run E22 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python run.py --config config.yaml`; part C: `python make_sim_e022c.py && python run_partC.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E13/`, `../E18/`.
- **Refers to development runs that are not released**: E02, E12. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E22 — 레지스트리 불통 · 간헐 연결, 누적형 · 사슬형 (B06 6절, T3 · 지적 13 · 18)

- **근거**: `01_B06_사전등록.md` v1.2(커밋 e04f33e1, sha256 c96c4348…c036) 6절 + 0절 공통 규칙. 설계서 `02_설계.md` v1.1 8절 E22 행(sha256 7718a80d…584ccd; 행은 A부만 적혀 있고 등록서 v1.2가 I · C부를 더한다 — 호출 지시대로 등록서를 따랐다). 불통 모형 = `E12/README.md` E12-09 · E12-10.
- **무엇을**: 이산 사건 시뮬레이션(논리 정수 틱만).
  - A부 단일 불통(누적형): E12 B부 10칸 B01–B10(g {10, 60} × W {0, 150, 300, 600, 1200}) × {P, P_fix, (e), (a), (a′)} × 시드 1–200 = 10,000회.
  - I부 간헐 연결(누적형): I01–I08(g {10, 60} × (P, w) ∈ {(300, 60), (600, 60), (600, 150), (300, 150)}, 구간 [t_o + i·P, t_o + i·P + w), i = 0..3, T에서 자름) × 같은 5방식 × 시드 1–200 = 8,000회.
  - C부 사슬형(`sim_e018` + 유실 분기): A 10칸 + I 8칸 × {P_fix, (e)} × 시드 1–200 = 7,200회. **상태는 아래 "C부 상태".**
  - 칸 공통: L 300 · d 60 · r 0 · p_late 0 · 균등 · Δ 360 · ρ 30 · T 6000 · 데우기 300 · t_o = `random.Random(7s + 12).randint(600, 4800)`.
- **재현 명령**: `python run.py --config config.yaml` (A · I부) · `python make_sim_e022c.py && python run_partC.py --config config.yaml` (C부, `sims/sim_e018.py` 필요)
- **예상 실행 시간**: A · I부 약 1.5분(8 프로세스, 이 PC) · C부 수 분 `[추정]`. 시작 · 끝 시각은 기록용이고 지표 · 판정에 쓰지 않는다.

## 실행 전 고정 항목 (본 실행 전에 적음 — 결과를 본 뒤 바꾸지 않았다)

등록서 6절 지표 문구("불통 중 · 회복 두 분모 구간별 N2(사유별) · 회복 · 보류 길이")를 코드로 옮길 때 정한 정의. 등록서 밖 지표를 더하지 않았다.

- **E22-01 구간**: 불통 구간 목록 iv(A부 [t_o, t_o + W), W = 0이면 빈 목록; I부 위 규칙). 호출은 **호출 시각 t**로 분류한다. *불통 중* = t가 어느 불통 구간 안. *회복* = t가 어느 [구간 끝, 구간 끝 + Δ) 안이고 불통 구간 밖. *합* = 둘의 합집합. 단일 구간에서 합 = E12-10의 N2-불통 구간 [t_o, t_o + W + Δ)이다(아래 내부 점검으로 확인).
- **E22-02 N2(구간별, 사유별)**: 정상 호출만. 오류 = E12-10 규칙(거부 · 차단 또는 Δ 초과 보류). 사유 = block(차단) · timeout(Δ 초과 거부) · late(Δ 초과 뒤 허용). 칸 값 = 시드 합산 비율. 데우기 필터 없음(E12-10과 같음, t_o ≥ 600).
- **E22-03 회복**: 마지막 불통 구간 끝 E_last 뒤, 호스트마다 판정 시각 ∈ [E_last, T]인 첫 허용까지 틱. 실행 값 = 호스트 최댓값(E12-10과 같은 집계). 그런 허용이 없는 호스트 = "T까지 미회복"(`rec_missing_hosts`, 그런 호스트가 있는 실행 수 `rec_runs_with_missing`). 칸 값 = 실행 값의 평균 · p50 · p95 · 최댓값(0절 최근순위법). W = 0 칸은 불통이 없어 정의 안 됨(빈칸).
- **E22-04 보류 길이**: 보류에 들어간 호출(t ≥ 데우기)의 (판정 시각 − t)를 호출 시각 구간(불통 중 · 회복 · 밖)별로 모아 건수 · p50 · p95 · 최댓값(0절 최근순위법).
- **E22-05 짝 비교(W = 0)**: 불통 칸 X의 방식 m 값 − 같은 g의 W = 0 칸(B01 또는 B06)에서 같은 방식 · 같은 시드 실행을 **X의 구간(같은 t_o)으로 잰 값**. 지표 N2 불통 중 · 회복 · 합. 0절 짝 부트스트랩 CI와 3단계(ε2 = 0.01).
- **E22-06 방식 비교**: P_fix 대 P · (a) · (a′), 칸마다 N2 불통 중 · 회복 · 합 · 실행 전체 N2(ε2), N3_full 상대 차(ε3 = 0.10), N1 차(값). C부: 사슬형 대 누적형(같은 방식, 같은 시드).
- **E22-07 E12 형식 열**: `results.csv` 앞 열은 E12 형식 그대로다(회귀 대상). I부 행의 E12 열 `W` · `out_normal` · `out_err` · `first_allow_max`는 **첫 구간만** 기준이다(E12 코드 경로가 t_o + W 하나만 안다). I부 지표는 뒤의 `w_*` · `rec_*` · `hold_*` 열을 쓴다.
- **E22-08 기대 성질(결과)**: W = 0 칸(B01 · B06) P · P_fix N1 < L + d(= 360), (e) 철회 기인 오차단(`wrongful_rev_blocks`) = 0. 그 밖 칸 · 방식은 참고 행(`expected.csv`의 `registered_expectation` = 0).

## 코드 변경

- **A · I부** `run.py` = `E13/run.py`(sha256 1e617a22…bffbf4c) 1–1017행 복사 + E22 드라이버. 시뮬레이터에서 바꾼 줄은 `Sim.lost()` 한 줄뿐이다(구간 목록 `self._iv`를 본다, 표시 "E22"). 나머지는 등록서가 허용한 것: 드라이버 · 설정 줄 · 관찰용 하위 클래스 `ObsSim`(구간 목록을 넣고, `Sim.run()`이 끝난 뒤 호출 기록에서 E22 지표를 계산 — 판정 경로 변경 없음). 머리 문서 문자열도 바뀌었다. 전체 diff = `run_py_vs_E013.diff`(`git diff --no-index`).
  - 등록서는 관찰 하위 클래스를 "`finalize` 덮어쓰기"로 예시했다. 이 실행은 `finalize`를 덮어쓰지 않고 실행 뒤 `self.calls`(호출별 dec · at · t · normal · entered_hold)에서 같은 값을 계산했다. 동작 변경이 없다는 점은 같다(구현 선택).
- **C부** `sims/sim_e018.py` = `E18/sims/sim_e018.py` 바이트 사본(sha256은 `log_partC.txt`). `make_sim_e022c.py`가 그 사본에 등록된 분기만 넣어 `sims/sim_e022c.py`를 만든다(줄마다 "E22" 표시, 앵커가 한 번씩만 있어야 진행). 줄 대응:
  1. `Sim.__init__`: `t_o` · 구간 목록 · 관찰 카운터(범위 요청 유실 수, catch-up 중 ev_lost 수).
  2. `lost()` 새 함수 — A · I부 `run.py`와 같은 식.
  3. `send` cert 채널 · 4. ecrl 채널: E12-09 그대로(N3에 세고, 지연 난수 없음, 보류용이면 송신 + ρ에 `lost`).
  5. `accept_cert` 범위 요청: 유실이면 송신 + ρ에 `lost_range`(catch-up은 그때까지 진행 중).
  6. `ev_lost` = E12 `ev_lost` 그대로 + 관찰 카운터 · `ev_lost_range` = 등록서 W4(cu = None, 진행 중 표시 지움, 보류 재평가, cbuf 유지).
  7. 처리기 표에 두 항목.
  - diff = `sims/sim_e022c_vs_sim_e018.diff`. 구현(`core.py`)에는 유실 타이머가 없다 — **사슬형 불통은 시뮬레이터 결과이고 구현 동작이 아니다**(캡션 고정 문구, 6절).
  - 관찰 사실(판정 아님): E12-09 `ev_lost`는 진행 중 표시를 지운다. 사슬형에서는 그 사이에 catch-up이 시작되었을 수 있다(진행 중 표시를 catch-up도 쓴다). 등록 규칙을 글자대로 옮겼고, 그런 사건 수를 `lost_during_catchup` 열로 센다.
  - `run_partC.py`의 관찰 하위 클래스 `CObs`는 E18의 `ObsSim`(범위 요청 [송신, 적용] 기록)을 상속하고 A · I부와 같은 함수로 E22 지표를 계산한다. 연쇄 = 같은 호스트에서 범위 응답 적용 틱과 같은 틱에 보낸 다음 범위 요청(구현 선택: 같은 틱의 새 주기 인증서가 부른 요청도 연쇄로 묶인다).

## 실행 기록

- P0(0절): 이 실행의 하네스(`E13/run.py` · `E12` 불통 경로 · `sim_e016/sim_e018`)는 "열지 못한 것" 목록의 파일에 기대지 않는다. 허용 변경이 그대로 들어갔다(위 줄 대응).
- 스모크(임시 폴더, 수치 폐기): A · I부 시드 {1,2,3,58} · {1,2,3,58,77,150} 2회, C부 시드 {1,2,3,58} 1회(그때의 E18 사본 ed655ae0…). 스모크 뒤 바꾼 것: `run_partC.py` 한 줄(`super().run()`), `make_sim_e022c.py` 앵커 1개(E18 `ObsSim.arr_range`와 겹쳐 2회 일치 → 멈춤 → 문서 문자열까지 넣어 1회 일치로). 지표 · 칸 · 시드는 바꾸지 않았다.
  - 주의: 첫 A · I 스모크 출력 폴더 이름(`임시 폴더/smoke1`)이 다른 작업의 스모크 폴더와 겹쳐 그 폴더의 같은 이름 파일(log.txt · results.csv · summary.csv · regression.csv · compare.csv · fig_outage_n2.csv · expected.csv · status.json)을 덮어썼다. 실행 폴더 밖 임시 폴더이고 스모크 수치는 버리는 규칙이지만, 그 폴더 주인에게 알릴 필요가 있다(보고에 적음).
- A · I부 본 실행 1회(2026-11-21 08:48:50–08:50:17, 기록용). 8 프로세스. 18,000회. 첫 시도 실패 0 · 재시도 0 · 결측 0. 종료 코드 0. sha256: run.py 15a02749…91238512 · config.yaml a865af9e…73464990(`log.txt`).
- **회귀(A부, 하네스 확인)**: **PASS** — P · (e) · (a) · (a′) 8,000행이 E12 `results.csv`(sha256 1124d3e7…9891b5c) B부 같은 키 행과 바이트 동일, 이어 붙인 바이트도 같음(`log.txt`, `regression.csv`). 단일 구간을 목록으로 바꾼 `lost()`가 기존과 같다는 회귀이기도 하다.
- 내부 점검(등록 회귀 아님): A부 W > 0 실행 8,000건 모두 E22-01 "합" 구간 셈 = E12 `out_normal` · `out_err`(`log.txt`).

## C부 상태

- 호출 지시: E18 실행자가 `sim_e018`을 만드는 중이므로, E18 폴더의 `sim_e018`이 생긴 뒤 C부를 돈다. 없으면 "대기".
- **C부 실행 기록**: 08:49–09:05 동안 E18 폴더를 지켜봤다. `E18/sims/sim_e018.py`는 08:51:17에 마지막으로 바뀐 뒤 sha256 ed655ae050f3acd310adff9ae832c8ff902be003019625a95bae2c8926806660으로 그대로였다. 09:05에는 E18 폴더에 log · README · 결과가 아직 없었다(E18의 V1 · V2 회귀 전). 이 사본으로 C부를 돌렸다(`sims/sim_e018.py` 바이트 사본, 실행 시작 때 원본 sha256도 같음 — `log_partC.txt`).
  - **조건**: E18이 나중에 `sim_e018.py`를 바꾸거나 E18 V2가 실패하면 이 C부는 그 판과 맞지 않는다. 그 경우 C부를 다시 돌려야 한다(새 시도 폴더). 저자 확인 사항이다.
- C부 본 실행 1회(2026-11-21 09:05:36–09:06:04, 기록용). 8 프로세스. 7,200회 + C-R1용 원본 sim_e018 800회. 첫 시도 실패 0 · 재시도 0 · 결측 0. 종료 코드 0.
- **C부 회귀(하네스 확인)**: C-R1 W = 0 칸(B01 · B06) × {P_fix, (e)} × 200 = 800행이 고치지 않은 `sim_e018` 실행과 행 바이트 동일 → **PASS**. C-R2 C부 (e) 3,600행 = A · I부 (e) 같은 키(RES_COLS 2–50열) → **PASS**(`log_partC.txt`, `regression_partC.csv`).
- 관찰 사실: 범위 요청 유실(`range_lost`)은 18칸 전부에서 0이다. 그래서 등록서 W4 범위 요청 유실 규칙은 **이 칸과 시드에서 실제로 쓰이지 않았다(미시험)**. catch-up 중 `ev_lost`가 진행 중 표시를 지운 사건(`lost_during_catchup`)은 B03 · B04 · B05 · B09에서 14건씩, B08 · B10에서 13건씩이다(`summary_partC.csv`).

## 결과 (수치 출처: `summary.csv` · `compare.csv` · `expected.csv` · `status.json`)

- 기대 성질(등록, W = 0 칸): 6 / 6 성립(`expected.csv` registered_expectation = 1 행, `log.txt`). P_fix N1 > Δ 칸 없음(`status.json` P_fix_N1_over_Delta).
- 칸별 표 전부 = `summary.csv`(칸 × 방식 90행). 비교 줄 전부 = `compare.csv`(564행; 개별 CI, 탐색적, 다중 비교 보정 없음 — 0절).
- 그림 데이터 = `fig_outage_n2.csv`.
- C부: 기대 성질(등록, W = 0 칸) 4 / 4 성립 · P_fix N1 > Δ 칸 없음(`status_partC.json`). 표 = `summary_partC.csv`, 비교 = `compare_partC.csv`(312행). 캡션 고정 문구: 사슬형 불통은 시뮬레이터 결과이고 구현 동작이 아니다.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` · `run_py_vs_E013.diff` | A · I부 시뮬레이터(E13 1–1017행 + `lost()` 한 줄) · E22 드라이버 · E13 대비 diff |
| `config.yaml` | 등록 고정값 · 시드 1–200 · A · I · C 칸 · 부트스트랩 · 회귀 입력 sha256 (JSON 부분집합 YAML) |
| `env.txt` | `python --version` · `where python` · `pip freeze` · OS · CPU · RAM · GPU 명령 출력 |
| `log.txt` · `stdout_console.txt` | A · I부 실행 로그 · 콘솔 출력 |
| `results.csv` | 행 = (칸, 방식, 시드) 1회, 18,000행. E12 형식 열 + E22 열(`e22_part` · 구간 · `w_<구간>_<den/err/block/timeout/late>` · `rec_max` · `rec_missing_hosts` · `hold_<구간>_n`) |
| `summary.csv` | 칸 × 방식: E13 summary 열 + E22 열(구간별 N2 · 사유 · 회복 · 보류 길이 · 회계) |
| `compare.csv` | P_fix 대 P · (a) · (a′) · W = 0 짝 비교(값 · 차 · CI · 3단계) |
| `expected.csv` | 기대 성질(등록) + 참고 행 |
| `regression.csv` | A부 8,000행 E12 대비 바이트 대조 |
| `fig_outage_n2.csv` | pgfplots용: 칸 · 방식 · 구간별 N2 · 회복 |
| `status.json` | 회귀 · 회계 · 기대 성질 · 경보 · C부 상태 |
| `make_sim_e022c.py` · `make_sim_e022c_log.txt` | C부 시뮬레이터 생성 스크립트 · 생성 로그(원본 · 결과 sha256) |
| `sims/sim_e018.py` · `sims/sim_e022c.py` · `sims/sim_e022c_vs_sim_e018.diff` | E18 사본 · 유실 분기를 넣은 C부 시뮬레이터 · diff |
| `run_partC.py` · `log_partC.txt` · `stdout_partC_console.txt` | C부 드라이버 · 로그 · 콘솔 |
| `results_partC.csv` · `summary_partC.csv` | C부 행 = (칸, 방식, 시드) 7,200행(E04b 형식 + catch-up · E22 열) · 칸 × 방식 집계(catch-up 빈도 · 범위 요청 길이 · 연쇄 · 유실 포함) |
| `compare_partC.csv` | 사슬형 대 누적형(같은 방식, 짝 시드) · 사슬형 대 W = 0 짝 비교 |
| `regression_partC.csv` · `expected_partC.csv` · `status_partC.json` | C-R1 · C-R2 행별 대조 · 기대 성질 · 상태 |
| `대장행.md` | 실험대장에 덧붙일 행(저자이 옮긴다) |

## 한계

- 같은 PC에서만 돌렸다. 재현 검증 전이다(대장 "미실시").
- 누적형(A · I)은 E03 계열 시뮬레이터라 P · P_fix에 catch-up이 없다(E12 README 한계).
- 간헐 패턴 4종 · w · P 값은 등록서가 정한 사전 고정값이고 실제 네트워크를 대표한다고 쓰지 않는다.
