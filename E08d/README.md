# E08d — Fault-injection diagnostic cells D06 and D16 (input of E15; not in the accounting table)

Run E08d of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python -B precheck.py`, then `python -B run.py --config config.yaml` with the E08 venv; aggregate only: `python -B run.py --aggregate-only`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E04b/`, `../E08/`.
- **Refers to development runs that are not released**: E11. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E08d — 고장 주입 진단 칸 (늦은 응답 δ = d + U[1, 2L])

- **설계서**: `02_설계.md` 8절 E08d 행(281행) · E08c 행(280행) · 2절 H1 v1.3 주석(59행) · 7절 허용 오차 0 · 8-1절 Δ = 360. 변경로그 2026-11-16 행(561행).
- **무엇을**: E08c의 `code/`(freshgate 19개 + simref.py)·`run.py`·`jobs.py`·`config.yaml`·`precheck.py`·`report_precheck.py`를 이 폴더로 복사했다. 시뮬레이터 `E11/sims/sim_e004b.py`·`sim_e006.py`도 이 폴더 `sims/`로 복사했다. 원본 폴더(E08b·E08c·E11)는 읽기만 한다. 진단 칸 D06·D16에서 늦은 응답의 지연만 δ = d + U[1, 2L]로 바꾼다. 같은 규칙을 구현(`link.py`)과 시뮬레이터 복사본에 넣는다. 먼저 시뮬레이터로 방식 P의 따라잡기·REJECT_TIMEOUT을 보고, 둘 다 있을 때만 구현을 돌려 시뮬레이터와 대조한다.
- **성공 기준(8절 행, 모두)**: 판정 일치 100 % · 카운트 차 0 · P의 N1_max ≤ Δ 360 · P 따라잡기 ≥ 1 · P REJECT_TIMEOUT ≥ 1 · P 보류 길이 최댓값 ≤ Δ. P_od N1은 기록만 한다.
- **재현 명령**: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B jobs.py --workers 1` (사전 점검 → 작업 15개 → 집계 → `log.txt`). 사전 점검만: `python -B precheck.py`. 집계만: `python -B run.py --aggregate-only`.
- **예상 실행 시간**(기록용): 사전 점검 수 분 · direct 칸당 수 분 · proxy·sdk_ref 작업당 약 5분 → 병렬도 1에서 1–2시간 `[추정]`. 지표·판정에 쓰지 않는다.
- **환경**: E08 `_env/venv`(Python 3.10.11, mcp 2.3.0, tuf 7.0.1 …)와 node(PATH)를 실행만 했다. 설치 0 · 네트워크 0. 명령 출력은 `env.txt`.

## 바꾼 파일·줄 (복사본 기준, 실행 전)

| 파일 | 원본 | 바꾼 줄 | sha256 (원본 → 이 폴더) |
|---|---|---|---|
| `sims/sim_e004b.py` | `E11/sims/sim_e004b.py` | 191행 추가 `self.late_hi = cp["late_max_mult"] * cp["L"]` · 271행 `rng.randint(1, self.L)` → `rng.randint(1, self.late_hi)` | `e3d2bcdb0357…` → `7cc07716dda2…` |
| `sims/sim_e006.py` | `E11/sims/sim_e006.py` | 210행 추가(같은 줄) · 297행(같은 바꿈) | `4ea5fcab8f10…` → `da763a09ec36…` |
| `code/freshgate/link.py` | `E08c/code/freshgate/link.py` | 25행 추가 `self.late_hi = cell["late_max_mult"] * cell["L"]` · 34행 `self.rng.randint(1, self.L)` → `self.rng.randint(1, self.late_hi)` · 5–6행 문서 문자열 1줄 보탬 | `cb8e3c496bb7…` → `65f02d906116…` |
| `code/simref.py` | `E08c/code/simref.py` | 시뮬레이터 인자 `cp`에 `"late_max_mult": cell["late_max_mult"]` 추가(55–56행) · 머리 문서 문자열 3줄 | `65f038364671…` → `45bdde30065f…` |

- 나머지 `code/freshgate/*.py` 18개는 E08c와 바이트가 같다(cmp 대조).
- 지연 함수 밖의 L 사용(성숙 조건, 주기 조회, 캐시 나이)은 프로토콜 정의라서 바꾸지 않았다.
- `late_max_mult`를 기본값 없이 읽는다. 칸 정의에 빠지면 KeyError로 멈춘다(조용히 L로 돌아가지 않게).
- 두 쪽 모두 같은 난수열·같은 호출 순서(`random()` 한 번, 늦으면 `randint(1, late_hi)` 한 번)라서 E08c와 같은 방식으로 대본이 맞물린다.

## 해석 항목 E8d-01… (실행 전에 고정. 결과를 본 뒤 바꾸지 않는다)

E08 README E8-01–E8-21, E11 README E11-01–E11-09, E08b README E8b-01–E8b-09, E08c README E8c-01–E8c-06은 그대로 따른다. 아래가 이 실행에서 바꾸거나 더한 것이다.

- **E8d-01 칸 정의(고정)**: `D06` = {L 300, d 10, g 60, r 0, p_late 0.2, dist uniform, late_max_mult 2} · `D16` = {L 300, d 60, g 60, r 300, p_late 0.2, dist uniform, late_max_mult 2}. E08b G06·G16과 L·d·g·r이 같고 p_late 0.2(E08c와 같음)다. 지연: 호스트별 난수열 `random.Random(seed × 1000 + host)`에서 u < p_late이면 δ = d + randint(1, 2L), 아니면 δ = randint(0, d). 늦은 응답 최대 = d + 2L = 610(D06) · 660(D16) > Δ 360. 작업량·상수(T 6000 · 철회 4 · 갱신 20 · 서버 5 · 도구/서버 4 · 호스트 10 · Δ 360 · ρ 30 · 데우기 300)는 E08c와 같다. 이름 `D`는 진단(diagnostic) 칸이라는 표시다. 원고에서는 일반 성능 칸과 구분한다(8절 행 "원고 절" 칸).
- **E8d-02 시뮬레이터 = 이 폴더 복사본**: `config.yaml`의 `simulators`가 `sims/` 복사본과 새 sha256을 가리킨다. `simref.py`가 sha256을 대조한 뒤 불러온다. R-TUF 두 조항 켬(E08c와 같음). 원본 `E11/sims/` sha256은 config의 `*_origin_sha256`에 적었고, 실행 전·후에 같은지 본다.
- **E8d-03 사전 점검(설계서 행 고정 절차 ①②)**: E8c-02와 같은 규칙. `precheck.py`가 시뮬레이터 복사본만으로 방식 P · D06·D16 · 시드 1–30을 돌린다. 따라잡기 = `catchup_queries`(**t ≥ 데우기에서 보낸 범위 요청만 센다** — 시뮬레이터에는 데우기 전 따라잡기 카운터가 없다. 데우기 뒤 값만 보는 것은 보수적이다), REJECT_TIMEOUT = 최종 판정 REJECT · 사유 timeout인 호출 수(전 구간). 두 칸·30시드 합이 **둘 다 ≥ 1**이면 구현을 돌린다. 하나라도 0이면 구현을 돌리지 않고 "시험 불성립"으로 끝낸다(칸을 바꾸지 않음). `jobs.py`가 이 순서를 강제한다(rc 3이면 멈춤).
- **E8d-04 구현 실행 범위**: direct(D06·D16, 7방식) 420회 · proxy(D06·D16, P·P_od·P_q) 180회 · sdk_ref(D16, 7방식) 210회 = 810회. 시드 1–30.
- **E8d-05 회귀 없음**: 칸이 모두 새 칸이라 바이트 대조할 앞 실행 행이 없다(E8c-03과 같음).
- **E8d-06 성공 판정**: 판정 일치 100 % · N3 카운트 차 0 · (b⁺) R-TUF 재사용 차 0 · 결측 0 · 방식 P의 N1_max ≤ Δ(모든 모드) · 방식 P의 보류 길이 최댓값 `hold_len_max` ≤ Δ(모든 모드) · direct 모드 방식 P의 따라잡기(`catchup` 행 `what = query`, 전 구간) ≥ 1 · REJECT_TIMEOUT(전 구간) ≥ 1. 보류 길이 정의는 E8c-04와 같다(첫 판정 DEFER인 호출의 최종 판정 시각 − 호출 시각). P_od·P_q의 N1과 보류 길이는 기록만 한다. REJECT_TIMEOUT 차와 보류 길이 차는 진단으로 함께 낸다(판정 일치 100 %가 이미 이들을 포함한다).
- **E8d-07 병렬도**: 저자 제약대로 작업자 프로세스 1(`jobs.py`가 1 말고는 거부). 다른 작업의이 벽시계를 재는 중이라 전체 CPU 50 % 아래를 지킨다. 16 논리 코어에서 직렬 작업 1개다. proxy·sdk_ref 작업은 자식 프로세스(프록시·서버·레지스트리)를 띄우지만 요청-응답으로 번갈아 돌아 동시에 한 코어 안팎을 쓴다 `[추정]`. 결과는 병렬도와 무관하다(논리 시계).
- **E8d-08 스모크**: E08c `run.py` 수정분(보류 길이 열·회귀 생략·verdict)은 한 번도 실행되지 않았다(E08c README). 그래서 구현 실행 전에 `--out <임시 폴더> --seeds 1`로 direct 1칸 스모크를 돌려 코드 경로만 확인한다. 스모크 출력은 결과로 쓰지 않고 이 폴더에 남기지 않는다(임시 폴더). 스모크에서 결함이 나오면 고친 줄을 아래 "실행 기록"에 적는다. 사전 점검이 실패하면 스모크도 하지 않는다.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `code/freshgate/` · `code/simref.py` | E08c 복사본, 바꾼 줄은 위 표 |
| `sims/sim_e004b.py` · `sims/sim_e006.py` | E11 시뮬레이터 복사본, 바꾼 줄은 위 표 |
| `precheck.py` · `precheck.csv` · `log_precheck.txt` | 사전 점검 코드 · (칸, 시드)별 시뮬레이터 값 · 로그 |
| `report_precheck.py` | 사전 점검이 멈췄을 때만 `summary.csv`·`verdict.md`를 `precheck.csv`에서 만든다 |
| `run.py` · `jobs.py` · `config.yaml` | 실행·집계 · 작업 실행기 · 설정 |
| `env.txt` | 명령 출력 그대로 |
| `log.txt` | 사전 점검 로그 + 작업 실행기 로그 + 작업별 로그 + 집계 로그 |
| `results.csv` | 행 = (모드, 칸, 방식, 시드) 1회 |
| `agreement.csv` · `agreement_detail.csv` | 같은 행 단위 대조 · 불일치 호출 행 |
| `summary.csv` | (모드, 칸, 방식) 집계 |
| `verdict.md` | 성공 기준 판정(코드가 생성) |
| `logs_sha256.txt` | `parts/*/logs/*.jsonl.gz` 전부의 sha256 |
| `parts/` | 작업별 결과·로그(jsonl.gz)·stdout·stderr |
| `aborted_2026-11-16T1533/` | 병렬도 변경 때 멈춘 proxy__D06__P_od 부분 출력(결과 없음, 집계 밖) |
| `driver1_*.txt` · `driver2_*.txt` · `log_precheck_run1.txt` · `log_aggregate.txt` | 드라이버 표준 출력 · 1차 사전 점검 로그 사본 · 집계 로그 |

## 구현 선택(결과에 영향 없는 것)

- E08c와 같다: JSON 부분집합 YAML, sdk_ref 샌드박스는 OS 임시 폴더(접두사 `p7e008d_`), 바이트코드 쓰기 끔.
- `run.py`에서 바뀐 것: 머리말 · 로그 문자열 · 샌드박스 접두사 · `write_verdict`(보류 길이 기준 추가, config `hold_criterion_methods`). 계산 경로(`compare`, `extras`, 구현 실행, 시뮬레이터 호출)는 그대로다.
- `jobs.py`: 칸 이름 D06·D16, 작업자 1 고정.

## 실행 기록

- 해석 항목 E8d-01–E8d-08과 `config.yaml`(sha256 `beba6a19a471…`)·README(sha256 `5cdaf84940e4…`, 이 절을 쓰기 전)를 먼저 쓰고 나서 실행했다.
- 1차 사전 점검: `python -B precheck.py` 직접 실행, 2026-11-16 15:22:13(기록용), rc 0. 로그 사본 `log_precheck_run1.txt`. `precheck.csv` sha256 `eec1f00eff7b…`. 재현 명령(jobs.py)이 사전 점검을 두 번 더 돌렸고(15:23:22 · 15:33:47) `precheck.csv` sha256이 세 번 모두 같다(결정적).
- 스모크(E8d-08): `run.py --modes direct --cells D06 --seeds 1 --out <scratch>/e008d_smoke` + `--aggregate-only`, 15:22:24–15:22:25. rc 0, 7방식 판정 불일치 0. 코드 수정 없음. 출력은 이 폴더에 남기지 않았다.
- 구현 실행 1(병렬도 1): `jobs.py --workers 1`, 우선순위 BelowNormal, 15:23:22 시작. direct__D06 · direct__D16 · proxy__D06__P 완료(rc 0).
- **병렬도 변경**: 저자 메시지(다른 작업의 측정 15:31 끝, 병렬도 최대 4 허용)를 받아 2026-11-16 15:33:23에 이 실행의 프로세스 나무(jobs.py 드라이버 pid 33904와 그 자식만, 다른 작업 프로세스는 건드리지 않음)를 멈췄다. 그때 돌던 proxy__D06__P_od(15:30:03 시작, results.csv 없음)는 버리고 그 부분 폴더·로그를 `aborted_2026-11-16T1533/`로 옮겼다(집계·logs_sha256에 들어가지 않음). `jobs.py` 작업자 상한을 `== 1` → `1..4`로 바꿨다(sha256 `6876c68b284a…` → `b3a5bb25aa45…`, 계산 경로 무관).
- 구현 실행 2(병렬도 4): `jobs.py --workers 4`, BelowNormal, 15:33:46–16:08:21. 완료된 3개 작업은 건너뛰고(results.csv 있음) 남은 12개를 돌렸다. 15개 작업 모두 rc 0, 집계 rc 0. 드라이버 표준 출력은 `driver1_*.txt`·`driver2_*.txt`.
- CPU 표본(1분 간격, `\Processor(_Total)\% Processor Time`, 다른 작업 포함 전체): 병렬도 1 구간(15:25–15:34) 42.8–56.7 % — 다른 작업 부하가 이미 35–50 %였고 이 실행은 직렬 1개. 병렬도 4 구간(15:35–16:08) 29.5–99.8 %(제약 해제 뒤).
- 다른 실험 폴더: `E11/sims/` sha256 두 파일 모두 원본 값 그대로(`e3d2bcdb0357…` · `4ea5fcab8f10…`), `__pycache__` 없음. E08b·E08c 폴더에는 쓰지 않았다(E08b jsonl.gz 1개를 읽기만 함 — 아래 불일치 분석).
- 구현 결함 수정: 없음. 코드는 위 표의 지연 함수 변경만 들어간 상태로 돌았다.

## 결과 (수치 출처: `verdict.md` · `summary.csv` — `run.py`가 계산)

- **`verdict.md`: NOT MET.** 실패 항목은 (b⁺)의 N3 카운트 차·R-TUF 재사용 차뿐이다. 방식 P 관련 기준은 모두 충족했다.
- 판정 일치: direct 419,944/419,944 · proxy 179,976/179,976 · sdk_ref 209,972/209,972 호출, 불일치 행 0(`agreement_detail.csv` 0행).
- N3 카운트 차(`count_diff_abs_sum`): (b⁺)만 0이 아님 — direct D06 8 · direct D16 30 · sdk_ref D16 30. 나머지 방식·모드 0. R-TUF 재사용 차(`rtuf_reuse_diff_abs_sum`): direct D06 1 · direct D16 5 · sdk_ref D16 5.
- 방식 P(세 모드 같은 값): N1_max D06 285 · D16 319 ≤ Δ 360(`N1_max`) · 따라잡기 D06 66 · D16 92(`catchup_events_all`) · REJECT_TIMEOUT D06 36 · D16 70(`reject_timeout_all`, 시뮬레이터 `sim_reject_timeout_all` 같음) · 보류 길이 최댓값 360 = Δ(`hold_len_max`, 시뮬레이터 360).
- 기록만: P_od N1_max D06 513 · D16 585 > Δ 360(세 모드, 시뮬레이터와 판정 일치). P_q N1_max 285 · 319.

## 불일치 분석 (판정 일치, (b⁺) 카운트만 다름)

- 카운트 차가 난 (b⁺) 실행: direct D06 시드 6·11 · direct D16 시드 5·8·16·28·29·30 · sdk_ref D16 같은 6시드(`agreement.csv`). 차의 꼴은 구현 쪽 q_ts·v_ts +1 또는 +2, q_snap·v_snap −1(일부 q_targets·v_targets −1), 또는 R-TUF 재사용 −1이다.
- 구현 K8 로그에서 `misc` 사건 `tuf_ts_expired_on_arrival`을 셌다(읽기만, 지표 아님): D06 시드 6·9·11·15·29, D16 시드 5·8·16·21·28·29·30. 카운트 차가 난 시드는 모두 이 목록 안에 있다. 이 사건은 모두 t ≥ 6042, 곧 작업량 끝 T 6000 뒤 꼬리 구간이다. 같은 사건은 E08b G16 (b⁺) 로그에 0건이다.
- [해석] 구현의 (b⁺)는 python-tuf `TrustedMetadataSet.update_timestamp`로 받은 timestamp의 만료(서명 틱 + L + d, `tufrepo.py` 79행)를 요청 시각 기준으로 검사하고, 만료면 갱신 주기를 끊는다(`baselines.py` `_on_ts` ExpiredMetadataError 분기). 시뮬레이터 `arr_ts`(이 폴더 sims/sim_e004b.py 447행부터)는 도착한 timestamp의 만료를 보지 않고 다음 단계(snapshot 요청 또는 R-TUF 재사용)로 간다. T 뒤에는 레지스트리가 더 서명하지 않으므로, 늦은 응답(δ ≤ d + 2L)으로 보류·재조회가 T 뒤까지 이어지면 만료된 timestamp를 받는 일이 생긴다. 그때 구현은 timestamp를 다시 요청하고(q_ts +1) 시뮬레이터는 snapshot을 요청한다(q_snap +1). δ ≤ d + L인 E08b·E08c 칸에서는 꼬리가 짧아 이 경우가 없었다 `[추정]`.
- 이 차이는 시뮬레이터와 구현의 모형 차이(시뮬레이터에 TUF 5.4 만료 검사 없음)이고, 이번 실행이 만든 지연 함수 바꿈과는 무관하다 `[해석]`. 방식 P·P_od·P_q·(a)·(c2)·(d)에는 해당하지 않는다(카운트 차 0).
- 고치지 않았다. 어느 쪽을 고칠지(시뮬레이터에 만료 검사 추가 / 꼬리 구간 카운트 규칙 / 그대로 한계로 기록)는 결과를 본 뒤의 결정이라 설계 변경 요청으로 올린다. 이 분석은 로그 읽기이고 고친 코드로 다시 돌려 확인하지 않았다.

## 설계 변경 요청 (실행은 설계서대로 했다)

1. **(b⁺) 꼬리 구간 timestamp 만료 모형 차**: 위 분석. 선택지 예: (A) 시뮬레이터 복사본 `arr_ts`에 구현과 같은 만료 검사(요청 시각 기준 ts_sign + L + d)를 넣고 새 실행 ID로 다시 대조, (B) 카운트를 T 이하 사건으로만 세는 규칙을 사전 등록, (C) 진단 칸의 (b⁺) 카운트 차를 원인과 함께 한계로 적고 P 경로 결과만 쓴다. 저자 결정 필요.
2. **P_od N1 D06 513 · D16 585 > Δ**: 대로 기록만 했다. E08b(382)보다 크다. 원고 한계 문장의 값을 이 진단 칸에서 따올지 결정이 필요하다.
