# E24 — Concurrent-call test T6

Run E24 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (P0 check only: `--p0-only`).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E08/`, `../E11b/`, `../E15/`.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E24 — 갱신 대기 중 동시 묵은 호출 (B06 8절, T6)

- **근거(이것만)**: `01_B06_사전등록.md` **v1.3**(커밋 8f421564) 0절 공통 규칙 · 8절 전부(허용 변경 5 `ACacheGate` · 전제 점검 F-A24 · 자원·순서). 설계 계획표 `02_설계.md` 8절 E24 행. 출발 코드 `E15/code/freshgate`(읽기만, 복사해 씀) · 규칙 출처 `E11b/sims/sim_e004b.py`(sha256 53ee4ab9d9b2…, 바이트 복사 `sims/sim_e004b.py`).
- **경과**: 첫 시도(v1.2)는 P0에서 멈췄다. (a′) 게이트가 없었다(`p0_check.txt`, 아래 "v1.2 기록"). 저자 결정 로 등록서가 v1.3이 되었다. v1.3의 순서는 P0 → 회귀 30 → F-A24(구현 60 + 시뮬레이터 60, 1회) → 본 실행이다.
- **재현 명령**: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml`. P0만 보려면 `... --p0-only`(→ `p0_check_v13.txt`).
- **예상 실행 시간**: 1분 안팎 `[추정]`. 임시 폴더 스모크(60회 + 회귀 30 + F-A24 2회)가 약 5초 걸렸다. 등록서 추정은 10–30분이다. 벽시계 값은 기록용이고 어떤 지표에도 쓰지 않는다.
- **환경**: E08 `_env/venv`(Python 3.10.11, cryptography 포함)를 실행만 한다. 설치 0 · 네트워크 0 · LLM 0. 명령 출력은 `env.txt`.

## 실행 전 점검 P0 (v1.3)

| 점검 | 결과 | 근거 |
|---|---|---|
| 등록 방식 P_fix · (a) · (e)의 구현 게이트 | 있음 | `e015.py` `EpochFixGate` · `EcrlGate` · `baselines.py` `StatusGate` · `harness.make_gate` |
| (a′)의 구현 게이트 | 있음(허용 변경 5) | 새 `code/freshgate/acache.py` `ACacheGate` + `run.py` `make_run`의 선택 줄 |
| **(a′)가 쓰는 상태 조회 경로(v1.3 `[확인 필요]`)** | **`StatusGate`의 경로를 그대로 쓴다 — 확인함** | 요청: `baselines.py` 38–39행 `self.q("q_status")` · `self.link.send("/status", {"h": call.h}, …)`. 응답 서명 검증: `baselines.py` 48행 `verify_signed(…, "v_status")`(ACacheGate도 같은 `GateBase.verify_signed`, `core.py` 71–73행). 링크: `link.py` 69행 `registry.handle`을 **송신 시각**에 부른다. 레지스트리: `registry.py` 214–217행 `/status` → 서명된 `{h, revoked: h in revoked_h, as_of: now}`. `revoked_h`는 판정 때 채운다(`registry.py` 125–126행, `"status" in self.f`). 요청 종류는 c = 6(`link.py` `_kind`). 그래서 철회 표지는 송신 시각의 레지스트리 상태다. 시뮬레이터의 `v in self.R_revoked`(송신 시각, sim 752행)와 같은 시점이다 |
| (a′)의 레지스트리 기능 | `"a"`의 기능 `{status}`로 만든다 | `registry.py` 24행 FEATURES에 `a_cache` 키가 없다. registry.py는 바꾸지 않는다. 그래서 `run.py` `make_run`이 `Registry("a", …)` + `ACacheGate`를 고른다. 나머지 설정은 `harness.Run.__init__`(harness.py 55–70행)과 같다 |
| 8절 허용 변경이 코드에 그대로 들어가는가 | 들어간다 | `link.py`(v1.2 허용 변경, diff `link_py_vs_E015.diff`) · `acache.py`(새 파일) · `run.py` |
| 바꾸지 않은 파일 | E15와 같다 | `code/freshgate/` 20개 중 link.py 밖 19개가 `E15/code/freshgate/`와 cmp 동일하다(core · e015 · baselines · registry · harness 포함) |
| 철회 0건 대본 처리 | 처리된다 | `Registry.schedule`은 kL 서명만 한다. `evlog.metrics(n_revocations=0)`은 N1_run 0을 내므로 쓰지 않는다. N1 열 = "undefined (0 revocations)" |

## 복사한 것과 바꾼 줄 (바꾼 줄마다 `E24` 표시)

| 파일 | 출처 (sha256) | 바꾼 것 | 이 폴더 sha256 |
|---|---|---|---|
| `code/freshgate/link.py` | E15 (65f02d9061…) | ① 지연 일정표 `delay_schedule = (lo, hi, δ_p)`: 송신 틱이 [lo, hi] 안이면 δ_p, 밖이면 0이고 난수를 뽑지 않는다. 끄면 기존 `draw_delay` 경로다 ② 꼴 B `drop_tick`: 그 틱에 보낸 주기 인증서 요청 1건의 응답을 버린다 ③ 관찰 기록 `obs` · `sent` · `outstanding` · `dropped`. 도착 사건 `_arrive`는 셈만 고치고 원래 콜백을 부른다(같은 틱 · 같은 등급 · 같은 FIFO 순서) | e729366e48dc656e88683395c4ef5c4ff494ef436079d10a2ee16bb21859889f |
| `code/freshgate/acache.py` | 새로(v1.3 허용 변경 5) | `ACacheGate`. 규칙은 sim_e004b `a_cache`에서 옮겼다: 상태 180–181 · 호출 738–753 · 응답 558–571 · 시간 초과 769–773(`GateBase._defer`/`_timeout`) · 주기 없음 287–316 · 셈 278–284(evlog의 데우기 규칙). 줄마다 sim 행 번호를 달았다 | 39cbe043f8e21a0f4ef3ae39f571b6ec2a3a903cb6464489f39c8abe63ca4aa2 |
| `code/freshgate/` 나머지 19개 | E15 | 없음(cmp 동일) | 같음 |
| `sims/sim_e004b.py` | `E11b/sims/sim_e004b.py` | 없음(바이트 복사). F-A24의 시뮬레이터 쪽 | 53ee4ab9d9b254451f7e3e18477094fa627af16618ee80babda6e495c37d9d34 |
| `run.py` | 새로 | 시나리오 생성기 `Scenario` · P0 · 회귀 · F-A24 · (a′) 선택 `make_run`/`run_direct_any` · 실행 · 관찰 · 집계 | 최종 sha256은 `log.txt` 첫 줄 |
| `config.yaml` | 새로 | 8절 상수 · 방식 · 꼴 · δ_p · N · 시드 · 회귀 · F-A24 입력 sha256 | `log.txt` 첫 줄 |

- v1.2 판 run.py(sha256 095541ede654…)는 따로 보관하지 않았다. 그 판에 더한 것은 넷이다: (a′) 선택 줄, F-A24 함수와 그 순서, P0 출력 파일 이름 `p0_check_v13.txt`(v1.2 증거 `p0_check.txt`를 덮어쓰지 않으려고), 스모크 전용 `--fa-seeds`. 시나리오 · 지표 · 집계 코드는 그대로다.
- 판정 코드(`core.py` · `e015.py` · `baselines.py` · `registry.py` · `harness.py`)는 바꾸지 않았다.

## 실행 범위 (등록서 8절 그대로)

- 시나리오: 호스트 0 · 도구 20 · L 300 · d 60 · Δ 360 · ρ 30 · T 6000. 철회 · 갱신 · 배경 호출 없음. k0 10 · t_s 3060. 지연 일정표 창 [3000, 3420] · δ_p ∈ {120, 480} · N ∈ {10, 100, 1000}. 배치는 같은 틱(1회)과 분산(시드 1–10)이다.
- 방식 · 꼴: P_fix 꼴 A · P_fix 꼴 B · (a) 꼴 A · (a′) 꼴 A · (e) 꼴 A. 5 × 2 × 3 × 11 = **330회**. F-A24가 실패하면 (a′)를 빼고 264회다.
- 회귀: 지연 일정표를 끈 하네스로 E15 direct G15 P_fix 시드 1–30을 다시 돌린다. 로그 sha256 · 로그 줄 수 · 지표 28열을 E15 `results.csv`(7da1905f…)와 대조한다. 하나라도 다르면 하네스 무효다. **30회**.
- F-A24: 지연 일정표 · 꼴 B 폐기를 끄고 순차 지연으로 돌린다. 대상은 E03 G05 · G15 × 시드 1–30이고, `ACacheGate` 60회와 `sim_e004b` `a_cache` 60회를 짝지어 돌린다. 시뮬레이터 행은 E03 `results.csv`(c61134f3…) 같은 키 행과 줄 단위로 같아야 한다. 다르면 F-A24 하네스 무효다. 대본은 `Script.same_as_sim`으로 같은지 본다. 통과 조건은 둘이다: 호출마다 (최종 판정, 사유, 최종 판정 틱)이 일치(100 %)하고, 실행마다 q_status · v_status · held · calls · normal · normal_err · N1_run의 차가 0이다(evlog 데우기 규칙 = sim `q`/`ver`). 1회만 돈다. 결과는 `fa24.csv`이고, E24 지표가 아니다.

## 구현 선택 (등록서가 정하지 않은 세부 — 실행 전에 정했다)

- I-1 같은 틱 배치에는 난수가 없다. `seed` 열은 0이고, 레지스트리 서명 키 시드도 0이다(판정과 무관하고 서명 길이도 같다). 분산 배치의 키 시드는 배치 시드다.
- I-2 분산 배치: `Random(seed)`로 `randrange(t_s, t_s + 300)`을 N번 뽑고, 이어서 `randrange(20)`을 N번 뽑는다. 호출 ID는 뽑은 순서다. 호출은 ID 순서로 일정에 넣으므로 같은 틱의 호출은 ID 순서(FIFO)로 처리된다.
- I-3 요청 수: 송신 틱이 집계 창 [t_s, t_s + Δ + δ_p + ρ](양 끝 포함) 안인 요청만 센다. 종류는 c = 1 주기 인증서 · 2 보류 인증서 · 3 범위 · 4 주기 CRL · 5 보류 CRL · 6 상태 조회다. 게이트 `query` 사건 수와 같은지 `req_eq_query` 열로 확인한다.
- I-4 서명 검증 수: 같은 창 안의 `verify` 사건 수(v_cert · v_crl · v_status)와 그 합.
- I-5 병합된 호출: `gate.submit` 직후 보류 표에 있는 호출 중, 그 `submit` 동안 링크 송신이 0건이고 `submit` 직전에 미도착 요청이 1건 이상 있던 호출. 폐기된 응답의 요청은 진행 중으로 세지 않는다.
- I-6 보류 표 최대 크기: 각 `submit` 직후 `len(gate.held)`의 최댓값.
- I-7 판정 분포: 최종 ALLOW · REJECT rev · REJECT timeout · 그 밖, 그리고 첫 판정 DEFER 수. 실행 끝 미완료는 최종 판정이 없는 호출이다.
- I-8 호출별 논리 대기 틱 = 최종 판정 틱 − 호출 틱. p50 · p95 · p99 · 최댓값을 낸다(0절 최근순위법). 실행 단위는 `results.csv`, 칸 단위 호출 합산(사건 단위)은 `summary.csv` `wait_*_calls`에 둔다. 실행별 p95의 최솟값 · 최댓값도 함께 적는다.
- I-9 `summary.csv`는 (방식, 꼴, δ_p, 배치, N)마다 합 · 최솟값 · 최댓값만 낸다. CI는 내지 않는다(8절에 비교 통계가 없다).
- I-10 재시도: 첫 시도가 오류면 1회 재시도한다. 재시도로 성공한 행은 `first_attempt_failed_retry_ok`로 두고 집계에서 뺀다(0절 W7).
- I-11 F-A24 호출 대응은 (호스트, 호출 순번)으로 한다. 시뮬레이터 판정은 allow → (ALLOW, 없음) · block → (REJECT, rev) · reject → (REJECT, timeout)으로 옮긴다. 시뮬레이터 칸 매개변수에는 `late_max_mult` 1을 넣는다(E11b 판이 이 키를 요구한다. p_late 0이라 쓰이지 않는다).

## 실행 기록

- **v1.2 기록(첫 시도)**: 2026-11-21 P0 검사 → `p0_check.txt`(sha256 46282185…) FAIL. (a′) 게이트가 없어서 실행 0회였다. 이 파일은 그대로 둔다.
- **v1.2 금지 범위 접촉 1건**: (a′) 구현을 찾던 첫 검색 `grep -rl`(`실험/`에서)이 [withheld run] 폴더(`sealed/` 포함 가능)와 `_env`를 훑었다. 출력에서 `./[withheld run]/` 경로를 걸러 [withheld run]의 파일 이름과 내용은 보지 않았다. v1.3 작업에서는 [withheld run]을 열거나 검색하지 않았다.
- v1.3 스모크: 임시 폴더 `e024smoke/s2` · `s3`에서만 했다. 방식 4개 × 시드 1(60회) + 회귀 30회 + F-A24 경로를 **등록 밖 시드 31**(G05 · G15, 2쌍)로 돌렸다. 수치는 버렸다. s2에서 F-A24 하네스 대조가 무효로 나왔다. 원인은 E03 `results.csv`의 CRLF 줄 끝이었다(머리 열 `ev_windows\r`). `run.py` F-A24의 줄 나누기를 `splitlines()`로 고쳤다(F-A24 비교 코드만 고침, `ACacheGate`는 그대로). s3에서는 경로가 rc 0으로 돌았다. 본 F-A24(시드 1–30)는 스모크에서 돌리지 않았다.
- 다른 실행 폴더는 읽기만 했다. (비공개 기록)와 [withheld run]은 열지 않았다. `__pycache__` 없음.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `code/freshgate/` · `sims/` | 위 표 |
| `link_py_vs_E015.diff` | link.py 출발 파일 대비 diff |
| `run.py` · `config.yaml` | 실행 코드 · 설정 |
| `p0_check.txt` | v1.2 P0 출력(FAIL, 첫 시도 기록) |
| `p0_check_v13.txt` | v1.3 P0 출력 |
| `log.txt` | 실행 로그(시작 · 끝 시각, P0, 회귀, F-A24, 집계 줄) |
| `regression.csv` | 회귀 30행 |
| `fa24.csv` | F-A24 60행(구현 · 시뮬레이터 짝) |
| `results.csv` | 본 실행 행 = 1회 |
| `summary.csv` | (방식, 꼴, δ_p, 배치, N) 집계 |
| `env.txt` | 명령 출력 그대로 |
| `대장행.md` | 실험대장에 덧붙일 행(저자이 옮긴다) |

## 본 실행 기록 (v1.3)

- 2026-11-21 16:36:01–16:36:35(기록용). 실행 명령은 위 재현 명령 그대로다. 종료 코드 0, `stderr_run.txt` 0바이트. 표준 출력은 `stdout_run.txt`(= log.txt)에 있다.
- 실행 때의 sha256(`log.txt` 첫 줄): run.py d4d83c360bd0… · config.yaml 7f311da524a8… · link.py e729366e48dc…. 실행 뒤 코드와 설정은 바꾸지 않았다.
- 순서는 P0(PASS, `p0_check_v13.txt`) → 회귀 → F-A24 → 본 실행 330회였다. 첫 시도 실패 0 · 재시도 0 · 결측 0 · 제외 0.

## 결과 (수치 출처: `log.txt` · `regression.csv` · `fa24.csv` · `summary.csv` — 모두 run.py 계산)

- 회귀: 30/30행이 같다(로그 sha256 · 줄 수 · 지표 28열, `regression.csv` `row_equal`). → 하네스 유효.
- **F-A24: PASS.** 60실행 모두 대본이 같다(`script_equal`). 시뮬레이터 행 60/60이 E03 행과 같다. 호출 59,992/59,992가 일치한다. 카운트 차가 난 실행은 0이다(`log.txt` F-A24 줄 · `fa24.csv`). 그래서 (a′) 66회를 등록대로 돌렸다.
- 요청 수(창 안, `summary.csv` `req_total_min`/`_max`, 같은 틱 · 분산 모두):
  - P_fix 꼴 A: δ_p 120에서 2, δ_p 480에서 5. N 10 · 100 · 1000에서 같다.
  - P_fix 꼴 B: δ_p 120에서 3, δ_p 480에서 6. N에 따라 변하지 않는다.
  - (e): δ_p 120에서 2, δ_p 480에서 같은 틱 4 · 분산 5. N에 따라 변하지 않는다.
  - (a): 실행마다 N과 같다(10 · 100 · 1000).
  - (a′): N 10에서 10(같은 틱) · 6–9(분산). N 100 · 1000에서 18–20(분산) · 20(같은 틱). 상한은 도구 수 20이다 `[해석]`: 정의마다 진행 중 조회가 1건으로 병합된다.
- 보류 표 최대 크기: 같은 틱 배치에서는 모든 방식 · 꼴 · δ_p에서 N과 같다(`held_max_min` = `held_max_max` = N).
- 판정: 실행 끝 미완료 0(모든 칸). REJECT rev 0(철회 없음). δ_p 480 같은 틱에서는 모든 방식이 N건 전부 REJECT timeout이다(대기 360). 분산 배치의 시간 초과 건수는 `summary.csv` `reject_timeout_sum`에 있다.
- 병합된 호출: (a)는 모든 칸에서 0이다. P_fix · (e) 같은 틱에서는 N − 1이다.
- `req_eq_query_all` = 1(모든 칸).
- 등록 "기대" `[해석]` 대비: (a)가 N에 비례하는 것은 관찰과 맞다. 보류 표 최대 크기가 같은 틱에서 N인 것도 맞다. P_fix · (e)의 요청 수는 N과 무관했다. (a′)는 N 10 → 100에서 늘었다(10 → 20, 같은 틱). 그 위로는 도구 수 20에서 멈췄다. 그래서 (a′)의 "N에 거의 무관"은 N ≥ 20인 범위에서만 관찰과 맞는다.
- 미시험(0절 · 8절): 자원 고갈 · 벽시계 지연.

## env.txt 기록 주의

- 지금의 `env.txt`는 2026-11-23 10:18에 쓰였다. 2026-11-21에 시작한 PowerShell 배경 작업(같은 명령: venv `--version` · 시스템 `--version` · `pip freeze` · Get-CimInstance OS/CPU/RAM/GPU)이 늦게 끝나면서, 그 전에 bash로 만든 같은 종류의 파일을 덮어썼다. 내용은 명령 출력 그대로다. 다만 본 실행(2026-11-21 16:36) 뒤에 쓰였다. 그 사이 venv에 설치 작업은 하지 않았다(이 실행 기준).
