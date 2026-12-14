# E15 — First agreement check (main paper, Section V-F)

Run E15 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python -B run.py --config config.yaml` with the E08 venv; aggregate only: `python -B run.py --aggregate-only`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E04b/`, `../E08/`, `../E08d/`, `../E13/`, `../E14/`.
- **Refers to development runs that are not released**: E02, E12. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E15 — 구현 대조: P_fix · (e) · e_rx0(R1-끔)을 구현 게이트에

- **근거(이것만)**: `02_설계.md` 8절 E15 행(커밋 3c6dd751) · 7절(지표·시드 1–30·허용 오차 0) · 8-1절(Δ 360 · ρ 30) · `../E08d/`(code/freshgate, run.py, jobs.py, README, config.yaml — 구현 대 시뮬레이터 대조 선례) · `../E13/README.md` E13-01(P_fix) · `../E12/README.md` E12-01((e)) · `../E14/`(README E14-01·E14-06, run.py 461–464행 e_rx0, 재현.md 사건 순서, exceed_cells.csv 추적 시드 N1).
- **무엇을**: E08d 구현(`code/freshgate`, 논리 시계 주입)을 복사하고 방식 P_fix · (e) · e_rx0를 E14 시뮬레이터와 같은 규칙으로 더했다(새 모듈 `code/freshgate/e015.py` + 기존 파일 3개에 배선 줄). 기존 방식 P · P_od · P_q · (a) · (b⁺) · (c2) · (d)의 코드 경로는 바꾸지 않았다. 같은 대본을 구현과 시뮬레이터에 넣어 호출 단위 판정과 카운트를 대조한다.
- **재현 명령**: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B jobs.py --workers 8` (작업 26개 → 집계 → `log.txt`). 집계만: `python -B run.py --aggregate-only`.
- **예상 실행 시간**(기록용, 판정에 쓰지 않음): direct 칸당 1–2분 · proxy 작업당 5–15분 · sdk_ref 작업당 약 8분 → 병렬도 8에서 1시간 안팎 `[추정]`. 설계서 행 자원 추정 "수 시간"을 넘으면 멈춘다.
- **환경**: E08 `_env/venv`(Python 3.10.11, mcp 2.3.0, tuf 7.0.1 …)와 node(PATH)를 실행만 한다. 설치 0 · 네트워크 0 · LLM 0. 명령 출력은 `env.txt`.

## 복사한 것과 바꾼 줄 (실행 전)

| 파일 | 출처 | 바꾼 줄 | sha256 (출처 → 이 폴더) |
|---|---|---|---|
| `sims/sim_e004b.py` · `sims/sim_e006.py` | `E08d/sims/` | 없음(바이트 복사) | `7cc07716dda2…` · `da763a09ec36…` (같음) |
| `sims/sim_e014.py` | `E14/run.py` | 없음(바이트 복사). `gen_workload`·`Sim`만 쓰고 E14 드라이버(`main`)는 돌지 않는다 | `4c687601aa8f…` (같음) |
| `code/simref.py` | `E08d/code/simref.py` | 없음 | `45bdde30065f…` (같음) |
| `code/simref14.py` | 새 파일 | E14 시뮬레이터 적재(sha256 대조 뒤)·호출별 판정 읽기. 읽기 방식은 `simref.py`와 같다 | — → `ce49886dd821…` |
| `code/freshgate/e015.py` | 새 파일 | P_fix · (e) · e_rx0 게이트(아래 대응표) | — → `8edd1301d847…` |
| `code/freshgate/registry.py` | E08d | 25행 FEATURES에 P_fix `{certs}` · e·e_rx0 `{ecrl}` · 64–66행 `ecrl_h`·`ecrls` · 93행 서명 일정 조건에 `ecrl` · 131–132행 철회 때 해시 누적 · 162–165행 kL 서명 CRL_k(k, issued kL, expires kL + L + d, revoked 정렬) · 207–210행 `GET /ecrl/latest` | `6615695a2db8…` → `5e12dd080086…` |
| `code/freshgate/harness.py` | E08d | 16행 import · 26–27행 `make_gate` 첫머리에 새 방식 분기 · 214행 `run_proxy` assert에 새 방식 | `389c9cf1ff25…` → `dd7cc1fec12a…` |
| `code/freshgate/proxy.py` | E08d | 34행 import · 79–83행 새 방식이면 `make_gate_e015`, 아니면 원래 두 줄 그대로 | `39210c0688ae…` → `7b01433f42e1…` |
| 나머지 `code/freshgate/*.py` 16개 | E08d | 없음(cmp 대조 동일) | 같음 |
| `run.py` | `E08d/run.py` (`832194fcb76f…`) | 머리말 · `SimRef14` 적재와 방식별 참조 시뮬레이터 선택(E15-06) · trace 모드 시드(E15-03) · direct P 진단 대조(E15-07) · agreement 열 추가 · summary 열 추가(E15-09) · `regression`·`write_verdict` 교체(E15-08·E15-11) · 샌드박스 접두사 `p7e015_` · 로그 문자열. `compare`·`extras`·`result_row`·구현 실행·시뮬레이터 호출 방식은 그대로 | → `d81afd0a6d26…` |
| `jobs.py` | `E08d/jobs.py` (`b3a5bb25aa45…`) | 작업 목록(E15-03) · 사전 점검 단계 삭제(이 행에 없음) · 병렬도 1–12 · log.txt 머리줄 | → `ccd1739a2c2d…` |
| `config.yaml` | 새로(E08d 형식) | — | `f236cda24a70…` |

- 기존 7방식은 `e015.py`를 쓰지 않는다. `registry.py`의 바뀐 줄은 모두 `"ecrl" in self.f` 조건이거나 FEATURES 새 키라서 기존 방식의 레지스트리 상태·서명·응답 바이트에 닿지 않는다. 이것은 E15-08 회귀로 확인한다.
- 줄바꿈: freshgate 원본은 CRLF다. 바꾼 세 파일도 CRLF로 둔다(diff가 바꾼 줄만 보이게).

## 판정 술어 대응표 (구현 `code/freshgate/e015.py` ↔ 시뮬레이터 `sims/sim_e014.py` = E14 run.py)

| 단계 | 구현(파일:행) | 시뮬레이터(행) | 규칙 |
|---|---|---|---|
| P_fix 성숙 에폭 | e015.py 30–31 `t = self.sched.now` · `kstar = (t − d) // L if t ≥ d else 0` | 615–616 `t = now if m == "P_fix" else c["t"]` · `kreq = …` | E13-01: 판정 시각 기준 |
| P_fix 보류 | e015.py 32–33 `k < kstar → DEFER fresh` | 617–618 `host.k < kreq → hold {fresh}` | |
| P_fix 차단 | e015.py 34–35 `h ∈ deny → REJECT rev` | 628–629 `v ∈ clist → block rev` | deny = 적용한 REVOKE_DEF 해시(누적) |
| P_fix 허용 | e015.py 38 | 630 | |
| P_fix 동기화 | core.py `EpochGate`(P와 같은 코드: kL 주기 조회, 진행 중 1건, 번호가 클 때 적용, **Alg.2 catch-up**) | 443–450 `arr_cert`(누적 목록, 번호가 클 때 교체, **catch-up 없음**) | E15-06 참조 |
| (e)·e_rx0 목록 없음 | e015.py 65–66 | 633–634 · 645–646 | `ek < 0 → 보류` |
| e_rx0 나이 | e015.py 67–69 `now − base > L → DEFER` | 647–648 | E14-01 |
| (e) 만료 | e015.py 70–71 `now ≥ expires`(서명된 kL + L + d) | 638–639 `now ≥ ek·L + L + d` | E12-01 |
| 차단 / 허용 | e015.py 72–74 | 640–642 · 649–651 | |
| 응답 적용 | e015.py 95–101 `k > ek`이면 교체, e_rx0만 `base = now` | 458–464 · 483–484 | 같은 번호 재수신은 기준 불변(E14-01) |
| 진행 중 해제 | e015.py 102–103 (hold 조회 응답만) | 474–475 · 485–486 (`od`만) | |
| 응답 뒤 재평가 | e015.py 104–107 e_rx0 `"ecrl"` 항상 · (e) hold 응답만 `"ecrl"` | 476 · 487 | |
| 조회 트리거 | e015.py 78 진행 중이면 없음 · 80–84 e_rx0이고 answered = ecrl이면 now + ρ 재조회 1건 · 85 그 밖 즉시 조회 | 694 · 697–702 · 703 | E14-06 / E12-01 "응답 뒤에도 만료면 바로 다시 조회" |
| 재조회 사건 | baselines.py `_requery_fire`(requery 끔 → `_recheck_holds(None)`) | 856–858 `ev_requery` | |
| 주기 조회 | e015.py 57–61 kL마다 SEND | 325–330 | 위상 0 |
| 레지스트리 CRL_k | registry.py 162–165 kL SIGN · 131–132 철회(JUDGE) 때 해시 누적 · 207–210 송신 시각 최신 1건 | 387–390 · 414–425 | 같은 틱 순서 철회 → 서명 → 송신 |
| 보류·거부 | core.py `submit`·`_defer`(call.t + Δ TIMEOUT)·`_recheck_holds` | 834–841 · 838 · 843–847 · 713–725 | 기존 공용 코드 |
| 지연 | link.py(E08d) `d + randint(1, late_max_mult·L)` / `randint(0, d)` | 290–297 (`late_hi = int(배수·L)`) | 배수 1·2·4는 정수 |

## 실행 전 고정 항목 E15-01… (2026-11-17, 본 실행 전에 적음 — 결과를 본 뒤 바꾸지 않는다)

E08d README E8d-01–E8d-08(과 그것이 이어받은 E8-·E8b-·E8c- 항목)은 아래가 바꾸지 않는 한 그대로다.

- **E15-01 칸(고정)**: E14 늦은 칸 D06 = {d 10, g 60, r 0, p_late 0.2} · D16 = {d 60, g 60, r 300, p_late 0.2}에 late_max_mult {1, 2, 4} → `D06m1 · D06m2 · D06m4 · D16m1 · D16m2 · D16m4`. 동기 칸 `G15` = {d 60, g 60, r 300, p_late 0, 배수 1}. 모두 L 300 · uniform · T 6000 · 데우기 300 · Δ 360 · ρ 30 · 서버 5 × 도구 4 · 호스트 10 · 철회 4 · 갱신 20(E08d·E14와 같음). D06m2·D16m2는 E08d D06·D16과 같은 칸이다.
- **E15-02 구현 추가**: 위 표의 `e015.py`와 배선 줄. 레지스트리 CRL_k는 kL마다 서명(철회된 정의 해시 전체, issued kL, expires kL + L + d)하고 `GET /ecrl/latest`는 송신 시각의 최신 1건을 준다(E12-01). N3 셈은 E12-04와 같다(조회 1 = `q_crl`, 응답 서명 검증 1 = `v_crl`).
- **E15-03 실행 범위(작업 26개)**: direct 7칸 × 10방식 × 시드 1–30 = 2,100회 · trace(= direct 구현) {D16m4 시드 32, D06m2 시드 58} × {P_fix, e, e_rx0} = 6회 · proxy 7칸 × {P_fix, e} × 30 = 420회 · sdk_ref 1칸 = **D16m2**(E08d sdk_ref D16과 같은 칸·같은 공식 서버 구성) × {P_fix, e, e_rx0} × 30 = 90회. 합계 2,616회.
- **E15-04 대조 단위(E8-19 그대로)**: 호출마다 (첫 판정, 최종 판정, 사유, 판정 틱) · 카운트(q·v 성분 15개 + catch-up 2개) · 실행 값 N1_run · calls · normal · normal_err · held · wrongful_rev_blocks · revoked_allowed. 구현 쪽은 K8 로그에서만 센다.
- **E15-05 성공 기준(설계서 행, 모두, 허용 오차 0)**: **S1** 새 방식 P_fix · e · e_rx0가 돈 모든 모드·칸에서 판정 일치 100 % · N3 카운트 차 0 · N1_run·N2 분자(normal_err)·분모(normal)·held·calls·오차단·철회 허용 차 0 · 결측 0. **S2** P_fix proxy 늦은 칸 6개 모두 N1_max ≤ Δ 360. **S3** e_rx0 trace 두 실행에서 구현 N1_run = 이 실행의 E14 시뮬레이터 N1_run = E14 `exceed_cells.csv` 값(D16m4 시드 32 → 564 · D06m2 시드 58 → 468). 종합 SUCCESS = S1 ∧ S2 ∧ S3 ∧ 회귀(E15-08) ∧ 결측 0.
- **E15-06 참조 시뮬레이터**: 새 방식 → `sims/sim_e014.py`(E14 run.py 바이트 복사, sha256 대조 뒤 적재, 대본은 `gen_workload` 결과 = 구현 `Script`인지 실행마다 `script_equal`로 확인). 기존 7방식 → E08d 참조 그대로(`sim_e004b` · P_q는 `sim_e006`, R-TUF 켬). **예상되는 모형 차(실행 전 기록)**: E14 시뮬레이터의 P·P_fix는 E03 계열 누적 인증서 모형이라 catch-up이 없다. 구현 P_fix는 구현 P와 같은 Alg.2 HostSync(사슬 끊김이면 범위 요청 1건 + 누락 인증서 검증)를 쓴다. 늦은 응답으로 사슬이 끊기는 실행에서는 q_cert·v_cert·catch-up 카운트 차가 생길 수 있고, 범위 응답을 기다리는 동안 판정 틱이 달라질 수 있다. 이 경우에도 S1을 완화하지 않는다(불일치로 판정하고 원인을 사건 순서로 보고한다). 시뮬레이터 쪽 catch-up 카운터는 구조상 0으로 채운다.
- **E15-07 진단(판정 미사용)**: direct 모드의 구현 P를 E14 시뮬레이터의 P와도 대조한다(같은 대본). P_fix 불일치가 인증서 모형 차(catch-up)에서 오는지, P_fix 고유 규칙에서 오는지를 가르는 데만 쓴다. 결과 열 `x14_*`.
- **E15-08 회귀(유효성)**: direct D06m2·D16m2의 기존 7방식 행이 E08d direct D06·D16 행과 바이트가 같아야 한다 — `results.csv` 행(칸 이름만 D06·D16으로 바꿔, 로그 sha256 포함)과 `agreement.csv` 행(E08d 열로 투영, 칸 이름 바꿔). 입력 sha256: E08d results `d20210f78ba8…` · agreement `d12aa7704f25…`. 하나라도 다르면 결과 = INVALID(기존 경로가 바뀐 것).
- **E15-09 집계 열**: E08d summary 열 + `late_max_mult` · `sim_ref` · `sim_N1_max` · `n1_diff_abs_sum` · `runs_n1_events_differ` · `sim_held` · `held_diff_abs_sum` · `sim_normal_err` · `normal_diff_abs_sum` · `normal_err_diff_abs_sum` · `other_diff_abs_sum`(E15-04 실행 값 차 절댓값 합) · `runs_any_diff` · 진단 `x14_*`. 판정 일치율 = 일치 호출 ÷ 대조 호출. N2 = normal_err ÷ normal(구현 쪽, E08d 정의).
- **E15-10 기존 방식의 새 칸 값은 기록만**: 기존 7방식의 D06m1·D06m4·D16m1·D16m4·G15 대조와 N1은 표로 남기되 판정에 넣지 않는다. 이 행의 성공 기준은 새 세 방식에 관한 것이다. (b⁺)는 E08d 설계 변경 요청 1(꼬리 구간 timestamp 만료 모형 차)이 열려 있어 늦은 꼬리 칸에서 카운트 차가 날 수 있다.
- **E15-11 verdict.md**: `run.py`가 summary·agreement·results 행으로 생성한다(손으로 적은 수치 없음). 결과 줄 = INVALID(회귀 실패·결측) → SUCCESS(S1 ∧ S2 ∧ S3) → NOT MET(실패 항목 이름).
- **E15-12 논리 시계만**: 벽시계 값은 어떤 지표·판정에도 들어가지 않는다. 시작·끝 시각은 로그 기록용이다. 결과는 병렬도와 무관하다(실행마다 독립, 논리 시계).
- **E15-13 스모크**: 본 실행 전에 `--out <scratch>` · `--seeds 1`로 direct·trace·proxy·sdk_ref 코드 경로만 확인한다. 스모크 출력은 결과로 쓰지 않고 이 폴더에 남기지 않는다. 스모크에서 결함이 나와 코드를 고치면 바꾼 줄과 sha256을 아래 "실행 기록"에 적는다.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `code/` · `sims/` | 위 표 |
| `run.py` · `jobs.py` · `config.yaml` | 실행·집계 · 작업 실행기 · 설정 |
| `env.txt` | 명령 출력 그대로 |
| `log.txt` | 작업 실행기 로그 + 작업별 로그(+ 비어 있지 않은 stderr) + 집계 로그 |
| `results.csv` | 행 = (모드, 칸, 방식, 시드) 1회, 구현 값 |
| `agreement.csv` · `agreement_detail.csv` | 같은 행 단위 구현 − 시뮬레이터 대조 · 불일치 호출 행 |
| `summary.csv` | (모드, 칸, 방식) 집계 |
| `regression.csv` | E15-08 |
| `verdict.md` | 성공 기준 판정(코드 생성) |
| `logs_sha256.txt` | `parts/*/logs/*.jsonl.gz` sha256 |
| `parts/` | 작업별 결과·로그(jsonl.gz)·stdout·stderr |

## 구현 선택(결과에 영향 없는 것)

- E08d와 같다: JSON 부분집합 YAML, 바이트코드 쓰기 끔, sdk_ref 샌드박스는 OS 임시 폴더(접두사 `p7e015_`).
- 새 게이트는 기존 파일에 섞지 않고 새 모듈 `e015.py`에 두었다. (e)·e_rx0는 기존 `_ChannelGate`(진행 중·재조회 플래그)를 상속하고 `request`만 새로 쓴다. P_fix는 `EpochGate`를 상속하고 `evaluate`만 덮어쓴다.
- (e)의 만료는 서명된 CRL의 `expires` 필드로 판정한다(값 = kL + L + d, 시뮬레이터 식과 같은 정수).
- 병렬도 8(16 논리 코어). 저자 지시 "병렬도 자유".

## 실행 기록

- 위 E15-01–E15-13과 `config.yaml`(sha256 `f236cda24a70…`)·코드(run.py `d81afd0a6d26…` · e015.py `8edd1301d847…`)를 먼저 쓰고 실행했다. 실행 뒤 코드·설정 변경 없음(sha256 같음).
- 스모크(E15-13): 임시 폴더 `e015/smoke`, direct D06m2·D16m4 시드 1 · trace · proxy D16m4 시드 1 · sdk_ref D16m2 e_rx0 시드 1 · 집계. 코드 경로 모두 rc 0. 코드 수정 없음. 출력은 이 폴더에 남기지 않았다.
- 본 실행: `jobs.py --workers 8`, 2026-11-17 14:49:02–15:11:24(기록용). 작업 26개 모두 rc 0, 집계 rc 0. 결측 0. 드라이버 출력 `driver_stdout.txt`·`driver_stderr.txt`, 작업 로그는 `log.txt`로 합쳤다.
- 다른 실행 폴더: 읽기만 했다. `E14/run.py`·`E08d/sims/*`·`E08d/results.csv` sha256 실행 뒤에도 같음. `__pycache__` 없음.
- 원인 분석 도구(결과 아님): 임시 폴더 `e015/trace_pfix.py`·`find_n1.py`(이 폴더 코드를 읽기만 하는 기록용 하위 클래스, 동작 변경 없음).

## 결과 (수치 출처: `verdict.md` · `summary.csv` · `agreement.csv` — `run.py`가 계산)

- **`verdict.md`: NOT MET (S1 실패).** S2 True · S3 True · 회귀 True(14/14행 바이트 동일) · 결측 0.
- S1 방식별(`verdict.md` S1 절): **(e) 451,879/451,879호출 일치(1.000000) · 카운트 차 0 · N1 차 0 · 452실행 중 차이 0 · e_rx0 241,907/241,907(1.000000) · 차 0 · 242실행 중 0.** P_fix 441,434/451,879(0.976885) · 카운트 차 합 4,594 · N1 차 합 1,491 · 452실행 중 280실행에 차이. 실패 칸은 P_fix의 늦은 칸 전부(모든 모드). G15(동기 칸) P_fix는 direct·proxy 모두 일치 100 %·차 0.
- S2: P_fix proxy N1_max D06m1·m2·m4 285 · D16m1·m2·m4 319 ≤ Δ 360(시뮬레이터 값과 같음).
- S3: e_rx0 trace D16m4 시드 32 구현 N1_run 564 = E14 시뮬레이터 564 = E14 값 564 · D06m2 시드 58 468 = 468 = 468. 두 실행 모두 호출 불일치 0·카운트 차 0.
- 모드 간: proxy·sdk_ref 모든 실행의 호스트 로그 투영이 direct와 같다(`runs_log_equal_direct` 30/30), forward_err 0, hash_mismatch 0.
- 기존 7방식(기록만, E15-10): (b⁺)만 D06m2·D06m4·D16m2·D16m4에서 카운트 차(8 · 42 · 30 · 30), 판정 불일치 0. 나머지 방식·칸 차 0.

## 불일치 분석 (P_fix만; 코드는 고치지 않았다)

- **사실 1(실행 단위 대응)**: P_fix 452실행 중 차이가 난 280실행은 구현 로그에 catch-up 범위 요청이 1건 이상 있는 280실행과 정확히 같다(차이 있고 catch-up 없음 0 · catch-up 있고 차이 없음 0; `results.csv` `catchup_events_all` × `agreement.csv`). catch-up이 없는 G15는 전부 일치.
- **사실 2(진단 E15-07)**: 같은 구현 P는 E04b 시뮬레이터(Alg.2 catch-up 모형)와 모든 칸에서 100 % 일치하지만, E14 시뮬레이터의 P와는 같은 꼴로 어긋난다(예 D16m4 불일치 1,670호출 · 카운트 차 710; P_fix 1,681 · 712). direct D06m1·D16m1에서는 P_fix 차가 P 진단 차와 실행마다 같다.
- **사건 순서 1(판정 틱·보류 차)** D06m2 시드 1 호스트 0(P_fix): 2400 주기 조회(지연 510 → 2910 도착) · 2479 보류 조회(지연 436) · 2700 주기 조회가 2703에 cert_9를 가져옴(호스트 k = 7). 구현은 cert_9.prev ≠ H(cert_7)라 2703에 범위 요청 {8, 9}를 보내고(지연 559 → 3262), 그 사이 보류 호출 2479·2516·2614·2663·2782 …는 Δ 초과로 REJECT timeout, 3262에 사슬 적용 뒤 나머지를 허용. E14 시뮬레이터는 누적 인증서라 2703에 k = 9로 바로 올라가 같은 호출들을 2703에 허용.
- **사건 순서 2(N1 차)** D16m2 시드 21 호스트 9(P_fix): 3911 범위 요청이 그 호스트 지연 난수를 1개 더 쓴다(지연 19). 그 뒤 두 쪽 난수열이 한 칸 어긋난다 — 시뮬레이터 4200 조회 지연 19(= 구현 범위 요청 값), 4500 조회 지연 41(= 구현 4200 값). 그래서 cert_15(철회 τ 4270을 처음 담음)가 구현에는 4506, 시뮬레이터에는 4541에 도착하고, 4521 호출이 구현은 REJECT rev, 시뮬레이터는 허용(지연 251). N1 차가 난 direct 5실행 모두 구현 N1 < 시뮬레이터 N1이다(D06m4 시드 25 55/134 · D16m2 시드 17 31/35 · 시드 21 0/251 · D16m4 시드 17 31/64 · 시드 21 0/251).
- **판정 `[해석]`**: 설계상 동작 차이(인증서 모형 차)이고 P_fix 구현 결함은 아니다. E14 시뮬레이터의 P·P_fix는 E03 계열 누적 인증서 모형(catch-up 없음)이고, 구현은 설계서 4-2·Alg.2(Δlog 인증서 + 사슬 끊김 시 범위 요청)를 따른다. 근거: 차이가 catch-up 실행에만 있고 전부 catch-up 실행에서 나며, 같은 구현 P가 catch-up 모형 시뮬레이터(E04b)와는 100 % 일치한다. P_fix 고유 판정 줄(판정 시각 기준 k*)이 원인이라는 증거는 찾지 못했다. 다만 catch-up 모형 시뮬레이터에 P_fix를 넣어 100 % 일치를 직접 보인 것은 아니다(설계서에 없는 시뮬레이터 변형이라 하지 않음).
- 결과 해석상 주의: 이 차이 때문에 C3 표의 P_fix 구현 열 값은 E14 시뮬레이터 P_fix 값과 같지 않다(늦은 칸 N2 오차 수가 구현 쪽이 크다, 예 D16m4 464 대 162). N1_max는 늦은 칸 6개 모두 같다.

## 설계 변경 요청 (실행은 설계서대로 했다)

1. **P_fix 참조 모형**: 선택지 예 — (A) E04b(catch-up) 시뮬레이터 복사본에 E13-01 한 줄을 넣은 P_fix 참조로 새 실행 ID에서 다시 대조, (B) E14 계열 시뮬레이터에 Alg.2를 넣어 C3 수치를 다시 냄, (C) "구현 = 시뮬레이터"를 (e)·e_rx0에만 주장하고 P_fix는 모형 차를 한계로 적음. C3·C4 문장 조정은 저자 결정.
