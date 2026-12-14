# E08e — Timestamp-expiry correction of the (b+) simulator (input of E11b; not in the accounting table)

Run E08e of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E04b/`, `../E08/`, `../E08d/`.
- **Refers to development runs that are not released**: E08b, E11. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E08e — (b⁺) 시뮬레이터 timestamp 만료 모형 보정

- **설계서**: `02_설계.md` 8절 E08e 행(282행) · 6절 (b⁺) 행 R-TUF(216행) · 7절 허용 오차 0. 변경로그 2026-11-16 행(563행).
- **무엇을**: E08d `sims/` 복사본(`sim_e004b.py`·`sim_e006.py`)과 `code/`(freshgate 19개 + simref.py)를 이 폴더로 복사했다. `sims/sim_e004b.py`의 (b⁺) timestamp 도착 처리에만 python-tuf 7.0.1과 같은 만료 검사를 넣었다. **구현은 다시 돌리지 않는다.** 구현 쪽 값은 E08d·E08b의 K8 로그(`parts/*/logs/*.jsonl.gz`)를 읽어 E08d `run.py`와 같은 `compare()`·`extras()`로 다시 만든다. 그 값을 보정 시뮬레이터 출력과 대조한다.
  - 부분 D: E08d 진단 칸 D06·D16 · 시드 1–30 · 모드 direct(7방식)·proxy(P·P_od·P_q)·sdk_ref(D16, 7방식).
  - 부분 G(추가 점검): E08b 일반 칸 G05·G07·G13·G15·G06·G16 · 시드 1–30 · E08b 모드 구성 그대로.
- **재현 명령**: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml`
- **예상 실행 시간**: 시뮬레이터 약 2,500회 + 로그 읽기 → 단일 프로세스 10–30분 `[추정]`. 기록용이다.
- **환경**: E08 `_env/venv`(Python 3.10.11, tuf 7.0.1)를 실행만 한다. 설치 0 · 네트워크 0. 명령 출력은 `env.txt`.
- 다른 실험 폴더(E08d·E08b·E11·E08)는 읽기만 한다. 바이트코드를 쓰지 않는다(`-B`, `sys.dont_write_bytecode`).

## 바꾼 파일·줄 (복사본 기준, 실행 전)

| 파일 | 원본 | 바꾼 줄(이 폴더 기준) | sha256 (원본 → 이 폴더) |
|---|---|---|---|
| `sims/sim_e004b.py` | `E08d/sims/sim_e004b.py` | 65행 추가 `TS_EXPIRY = True` · 188행 추가 클래스 카운터 `_ts_expired_all = 0` · 379행 `send()`의 `arr_ts` 이벤트 인자에 송신 틱 `now` 추가 · 449행 `def arr_ts(self, now, h, od, content, t_send=None)` · 457–465행 추가: (b⁺)이고 `ts_ver > host.ts_ver`일 때 `t_send >= ts_sign + L + d`이면 카운터 +1, 채널 해제(od일 때), `process_holds(h, now, "tuf" if od else None)`, return | `7cc07716dda2fc6c62706a809821777dd11aa2cc7e1ebdbe24b879bab2790a00` → `53ee4ab9d9b254451f7e3e18477094fa627af16618ee80babda6e495c37d9d34` |
| `sims/sim_e006.py` | `E08d/sims/sim_e006.py` | 바꾸지 않음(P_q 전용. (b⁺)는 config `use`에서 늘 e004b) | `da763a09ec36…` → 같음 |
| `code/freshgate/*` · `code/simref.py` | `E08d/code/` | 바꾸지 않음. `evlog.metrics`·`Script`·`host_projection`만 쓴다. `simref.py`는 쓰지 않는다(run.py가 같은 읽기를 직접 한다, E8e-04) | 같음 |

- `delay()`·난수 소비 순서는 그대로다. 379행은 `now + self.delay(h)`를 먼저 계산하고 인자 하나를 더할 뿐이다. 힙 항목 `(t, pri, seq, kind, args)`은 `seq`가 유일해서 `args`를 비교하지 않는다.
- 만료 사건 카운터는 결과 사전 `out`에 넣지 않고 `Sim` 객체 속성으로 둔다. 그래서 `out`의 키·값은 만료가 없는 실행에서 원본과 같다.

## 해석 항목 E8e-01… (실행 전에 고정. 결과를 본 뒤 바꾸지 않는다)

E08 README E8-01–E8-21, E11 README E11-01–E11-12, E08b README E8b-01–E8b-09, E08c E8c-01–E8c-06, E08d E8d-01–E8d-08은 그대로 따른다. 아래가 이 실행에서 더한 것이다.

- **E8e-01 만료 규칙(구현 소스에서 읽은 그대로)**
  - 만료 시각: timestamp `expires = 서명 틱 + L + d`(`E08d/code/freshgate/tufrepo.py` 79행 `_new_timestamp`).
  - 내용 시각: 레지스트리는 송신 시각의 상태로 답한다(`link.py` 3–4·41–43행). 그래서 받은 timestamp의 서명 틱 = 송신 시각의 레지스트리 `ts_sign`. 시뮬레이터 `content[1]`과 같다.
  - 판정 시각: 갱신 주기 시작 시각 = timestamp 요청 송신 틱(`baselines.py` 214행 `t_start = self.sched.now`, 225행 `tms.reference_time = tuf_time(t_start)`). 도착 시각이 아니다.
  - 경계: `is_expired(ref)`는 `ref >= expires`(`tuf/api/_payload.py` 251–264행). **경계 포함**: `t_send >= ts_sign + L + d`이면 만료.
  - 검사 순서: `TrustedMetadataSet.update_timestamp`(`tuf/ngclient/_internal/trusted_metadata_set.py` 216–280행)는 서명 → 판 비교(238–260행: 작으면 `BadVersionNumberError`, 같으면 `EqualVersionNumberError`) → 적재 → `_check_final_timestamp()`(278·282–286행) 순이다. 그래서 판이 같거나 작은 timestamp는 만료여도 "판 같음" 경로로 끝나고 만료 사건이 아니다(`baselines.py` 236–239행). 시뮬레이터도 `ts_ver > host.ts_ver` 분기 안에서만 만료를 본다.
  - 만료 뒤 처리: `v_ts`는 센다(구현 241행, 시뮬레이터 `arr_ts` 첫 줄 `ver("v_ts")`). `misc` 사건 `tuf_ts_expired_on_arrival`을 남기고(242행) 주기를 끝낸다(`_end_cycle(hold)`, 243행 = 217–220행: hold면 채널 해제, `_recheck_holds("tuf" if hold else None)`). snapshot을 요청하지 않고, 확정(commit)하지 않는다. 시뮬레이터는 판 같음 분기와 같은 처리(od면 채널 해제, `process_holds(h, now, "tuf" if od else None)`)를 한다.
  - R-TUF와의 순서: 구현은 만료 검사(240행)를 R-TUF 첫째 조항(245–255행) 앞에서 한다. 시뮬레이터 보정도 만료 검사를 첫째 조항(`RTUF and tg_ver == host.targets_ver`) 앞에 둔다.
  - snapshot·targets 단계: `update_snapshot`도 `_check_final_timestamp()`를 부르지만(326행) 기준 시각이 같은 `t_start`라서 timestamp 단계를 통과한 주기는 거기서도 통과한다. 그래서 다른 단계에는 검사를 넣지 않는다.
  - 확정된 사본의 만료(호출 평가 때 `now >= ts_sign + L + d`, 구현 `evaluate` 198행)는 원래 시뮬레이터에 이미 있다. 바꾸지 않는다.
- **E8e-02 만료 사건 수**: 시뮬레이터 = `Sim._ts_expired_all`(전 구간), 구현 = K8 로그 `ev == "misc"`이고 `what == "tuf_ts_expired_on_arrival"`인 행 수(전 구간). (b⁺) 실행만. 진단용 대조 열이다(N3에 넣지 않음, 설계서 8절 행 "지표" 칸의 "만료 사건 수").
- **E8e-03 패치 범위**: `sim_e004b.py`만 바꾼다. 모듈 스위치 `RTUF`·`RTUF_CLAUSE2`·`TS_EXPIRY`를 모두 켠 채로 불러오고 run.py가 확인한다. `sim_e006.py`는 바꾸지 않는다(P_q 전용).
- **E8e-04 구현 쪽 값**: 구현을 다시 돌리지 않는다. E08d·E08b `parts/<작업>/logs/<칸>_<방식>.jsonl.gz` 묶음을 읽는다. 묶음 sha256을 각 폴더 `logs_sha256.txt`와, 실행별 로그 sha256을 묶음 머리 행(`ev = run`)과 각 폴더 `results.csv` `log_sha256` 열과 대조한다. 하나라도 다르면 멈춘다. 로그 행으로 E08d `run.py`의 `compare()`·`extras()`(이 폴더 run.py에 글자 그대로 옮김)를 부른다. 시뮬레이터 실행도 E08d `code/simref.py`의 `SimRef.run`과 같은 방식(같은 `cp`, `gen_workload`, `Sim.calls` 읽기)이다. `script_equal`은 `Script(seed, W, g).same_as_sim(wl)`로 다시 계산한다. proxy·sdk_ref의 `log_equal_direct`는 같은 폴더 direct 모드 로그와 비교한다(E08d·E08b에서 direct 로그는 같은 `run_direct` 결과다).
- **E8e-05 회귀(부분 D)**: (b⁺)가 아닌 모든 실행에서 (i) 보정 시뮬레이터 출력(결과 사전 + 호출별 `Sim.calls` 전체, 정렬 JSON의 sha256)이 E08d 시뮬레이터 복사본(`E08d/sims/`, 패치 전) 출력과 같고 (ii) 다시 만든 agreement 행을 E08d `AGR_COLS`로 쓴 줄이 E08d `agreement.csv`의 같은 키 줄과 바이트 단위로 같아야 한다. (b⁺) 실행은 출력이 바뀌었는지와 만료 사건 수를 함께 적는다(바뀐 실행은 시뮬레이터 만료 사건 > 0인 실행이어야 한다).
- **E8e-06 부분 G(추가 점검)**: 칸 정의는 E08b `config.yaml` 그대로에 `late_max_mult: 1`만 더한다. E08d 복사본 시뮬레이터가 이 키를 기본값 없이 읽기 때문이다(E8d-01). 1이면 `randint(1, 1·L)` = 원래 `randint(1, L)`이고 난수 호출도 같다. 기준 시뮬레이터 = E08b가 쓴 `E11/sims/`(sha256 대조, 읽기만). 점검: (i) 보정 시뮬레이터 만료 사건 수 = 0, 구현 로그 만료 사건 수 = 0 (ii) 모든 방식에서 보정 시뮬레이터 출력 = E11 시뮬레이터 출력 (iii) 다시 만든 agreement 행을 E08b `agreement.csv` 열로 쓴 줄이 그 파일의 같은 키 줄과 바이트 단위로 같음(모든 모드) (iv) (b⁺) direct G05·G07·G13·G15는 E11 `agreement.csv` `rtuf` 행과 E08b `regression()`의 비교 열이 같음. 하나라도 다르면 실패가 아니라 "E11 재판정 필요"로 따로 적는다.
- **E8e-07 성공 판정(설계서 8절 행, 모두)**: 부분 D에서 (b⁺) N3 카운트 차(`count_diff_abs` 합) 0 · R-TUF 재사용 차(|d_reuse_ts| + |d_reuse_snap| 합) 0 · 모든 방식·모드 판정 일치 100 % · (b⁺) 밖 회귀(E8e-05) 전부 같음 · 부분 G 점검(E8e-06) 전부 성립. 부분 G가 다르면 판정은 "부분 D 성공 + E11 재판정 필요"로 나눠 적는다.
- **E8e-08 병렬도**: 단일 프로세스(작업자 1, 상한 4 안). 결과는 병렬도와 무관하다(논리 시계).
- **E8e-09 바꾸지 않는 것**: 지표·칸·시드·방식·허용 오차는 E08d·E08b 그대로다. 새 지표는 없다. 만료 사건 수는 진단 대조 열이다.

## 추가 항목 E8e-04a (1차 실행 뒤, 2차 실행 전에 씀 — 사후 추가임을 밝힌다)

- **무엇이 틀렸나**: E8e-04는 "proxy·sdk_ref의 `log_equal_direct`를 같은 폴더 direct 모드 로그와 비교한다(direct 로그는 같은 `run_direct` 결과)"라고 적었다. sdk_ref에서는 틀렸다. E08d `run.py` 303–307행(E08b도 같음)에서 sdk_ref 작업의 비교용 direct 실행은 sdk_ref 카탈로그(`Catalog(state["profiles"], sc)`, 공식 서버 정의)로 만들어진다. direct 모드 로그는 합성 카탈로그로 만들어진다. 그 비교용 direct 실행의 로그는 어디에도 저장되지 않았다. 구현을 다시 돌리지 않고는 다시 만들 수 없다.
- **1차 실행에서 생긴 일**: sdk_ref 행의 `log_equal_direct`가 모두 False로 나왔다(기준 파일은 True). 그래서 "agreement 줄 바이트 같음" 점검이 sdk_ref 모든 행(D 210 · G 210)에서 실패했고 `verdict.md`가 NOT MET이 됐다. 다른 열은 이 점검과 무관하다. 1차 출력은 `run1_2026-11-16T1632/`에 그대로 두었다(파일 sha256은 아래 실행 기록).
- **고친 규칙(2차 실행부터)**: sdk_ref 행에서 `log_equal_direct` 열 하나만 기준 `agreement.csv`의 값을 옮긴다. 다시 계산한 값(합성 카탈로그 direct 로그와 비교)은 `log_equal_direct_synth` 열에 따로 남긴다. `results.csv`에 `log_equal_direct_source`(recomputed/base) 열을 둔다. 줄의 나머지 열(판정 일치, 카운트 차, 시뮬레이터 쪽 값 전부)은 다시 계산한 값이다. 성공 기준(E8e-07)과 지표는 바꾸지 않는다. 바뀐 것은 이 실행이 스스로 더한 회귀 점검의 입력 하나다.
- **설계서 기준과의 관계**: 설계서 8절 행의 회귀 기준은 "(b⁺) 밖 방식 결과가 E08d 시뮬레이터와 바이트 같음"이다. 이것은 시뮬레이터 출력 digest(`sim_equal_ref`)로 따로 본다. 1차 실행에서도 (b⁺) 밖 모든 실행이 같았다(1차 `log.txt`).
- **digest 범위(설명 보탬)**: `sim_digest`는 `Sim.run()` 결과 사전과 호출별 `Sim.calls` 전체다. 호스트 내부 상태(신뢰한 timestamp 판 등)는 넣지 않는다. 그래서 (b⁺) 실행에서 만료 사건이 있어도 관측 출력이 같으면 digest가 같을 수 있다. 1차 실행 뒤 D06 시드 29를 따로 추적해 확인했다(임시 폴더 진단, 수치 폐기): 만료로 끊긴 주기 대신 T 전에 보낸 주기 요청의 늦은 응답(6525틱)이 R-TUF 첫째 조항으로 같은 판을 확정해서 셈이 같아졌다.

## 실행 기록

- 실행 전 고정: README(E8e-01–E8e-09) sha256 `29b6a0f2e2e0…` · config.yaml `034de69243b1…` · run.py `1bc3da831269…` · sims/sim_e004b.py `53ee4ab9d9b2…`.
- **1차 실행**: 2026-11-16 16:32:35–16:35:27(기록용), rc 0, 단일 프로세스. `verdict.md` NOT MET — 원인은 E8e-04a(sdk_ref `log_equal_direct` 재계산 불가)뿐이었다. 출력은 `run1_2026-11-16T1632/`(log.txt `0d1a9a68373e…` · results.csv `2b605a153656…` · summary.csv `f8bdb6d518cf…` · verdict.md `87897f18a31f…` · 그때의 run.py 사본 `run_run1.py`).
- 1차 뒤 진단(임시 폴더, 수치 폐기): ① sdk_ref 줄 차이 = `log_equal_direct` 열 하나(E08d agreement.csv 602행 대 1차 362행 대조). ② (b⁺) D06 시드 29의 만료 사건 14건에도 시뮬레이터 출력이 같은 이유(E8e-04a 마지막 줄).
- E8e-04a를 README에 쓴 뒤 run.py를 고쳤다(sha256 `1bc3da831269…` → `3b5ea2b6082…`; 바뀐 곳: sdk_ref `log_equal_direct` 출처 규칙, 열 `log_equal_direct_synth`·`log_equal_direct_source`, verdict 주석). 시뮬레이터·config는 그대로다. README sha256(2차 직전) `20a474bd95ac…`.
- **2차 실행(본 결과)**: 2026-11-16 16:41:13–16:43:47(기록용), rc 0, stderr 0바이트, 단일 프로세스(작업자 1). 입력 파일(E08d·E08b config·agreement·results·logs_sha256) sha256은 실행 끝에도 같았다(`log.txt`).
- 다른 폴더: `E08d/sims/`·`E11/sims/` sha256 실행 뒤에도 원래 값. E08d·E08b·E11·E08e 아래 `__pycache__` 없음. E08d 폴더에는 쓰지 않았다.
- 저자의 CPU 제약 메시지: 받지 않음.

## 결과 (수치 출처: `verdict.md` · `summary.csv` — run.py가 계산)

- **`verdict.md`: MET.** 부분 D 기준 모두 True, 부분 G 점검 "SAME as E08b / E11".
- 부분 D (b⁺): N3 카운트 차 direct D06 0 · direct D16 0 · sdk_ref D16 0(`count_diff_abs_sum`) · R-TUF 재사용 차 0 · 0 · 0(`rtuf_reuse_diff_abs_sum`) · 만료 사건 구현/시뮬레이터 D06 26/26 · D16 14/14(direct·sdk_ref 같음)(`impl_ts_expired_sum`/`sim_ts_expired_sum`, 차 `ts_expired_diff_abs_sum` 0).
- 부분 D 판정 일치: 27개 (모드, 칸, 방식) 묶음 모두 `verdict_agreement` 1.000000, 불일치 호출 0(`agreement_detail.csv` 0행).
- 부분 D 회귀: (b⁺) 밖 24묶음 모두 `runs_sim_equal_ref` 30/30 · `runs_agr_line_equal_base` 30/30. (b⁺)는 시뮬레이터 출력이 바뀐 실행이 D06 2 · D16 6(`runs_sim_equal_ref` 28 · 24)이고, 이것이 E08d에서 카운트 차가 났던 실행 수와 같다(E08d README: D06 시드 6·11, D16 시드 5·8·16·28·29·30). 만료 사건이 있었지만 관측 출력이 같은 실행도 있다(D06 시드 9·15·29, D16 시드 21; `results.csv` `sim_ts_expired_all` > 0이고 `sim_equal_ref` True). verdict.md 46행 주석의 "exactly where"는 이 경우를 빠뜨린 문구다(판정 기준 아님).
- 부분 G: 만료 사건 시뮬레이터 0 · 구현 0(6칸 (b⁺) 전부) · 55묶음 모두 시뮬레이터 출력 = E11 시뮬레이터 30/30 · agreement 줄 = E08b 30/30 · (b⁺) G05·G07·G13·G15 direct = E11 `rtuf` 행 30/30. 그래서 E11 재판정 요청 없음(이 점검 범위 안에서).
- 구현 로그 다시 읽기 = 기준 results.csv: 82묶음 모두 30/30(`runs_impl_reread_equal_base`).
- 회계: 계획 실행 2,460(부분 D 810 · 부분 G 1,650) → 대조 완료 2,460 · 실패 0 · 제외 0 · 미실행 0. 시뮬레이터 실행은 (칸, 방식, 시드)마다 보정판 1회 + 기준판 1회(D 420 × 2 · G 1,260 × 2).

## 범위 밖 (보고만)

- 이 실행은 E08b 일반 칸 6개만 본다. E11이 재판정한 E03 격자 16칸 · E04b 스윕 20칸 · E06 회피 칸의 (b⁺) 실행에 만료 사건이 있는지는 보지 않았다. 그 칸들도 T 6000 뒤 꼬리에서 같은 조건(송신 틱 ≥ 마지막 서명 + L + d)이 생길 수 있다 `[추정]`. 확인하려면 같은 보정 시뮬레이터로 E11 (b⁺) 실행을 다시 돌려 만료 사건 수를 세는 별도 실행이 필요하다(설계 변경 요청 후보).

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` · `config.yaml` | 실행·집계 · 설정 |
| `sims/` · `code/` | 위 표 |
| `env.txt` | 명령 출력 그대로 |
| `log.txt` | 실행 로그 전체 |
| `results.csv` | 행 = (부분, 모드, 칸, 방식, 시드) 1회. 구현 쪽 주요 셈(로그에서) · 보정 시뮬레이터 셈 · 만료 사건 수 양쪽 · 회귀 비교 결과 |
| `agreement.csv` | 행 = 같은 단위. E08d `AGR_COLS` + 만료 사건 열 3개 |
| `agreement_detail.csv` | 판정 불일치 호출 행(없으면 머리 행만) |
| `summary.csv` | (부분, 모드, 칸, 방식) 집계 |
| `verdict.md` | 성공 기준 판정(코드가 생성) |
| `stdout_run.txt` · `stderr_run.txt` | 2차 실행 표준 출력·오류 |
| `run1_2026-11-16T1632/` | 1차 실행 출력 그대로 + 그때의 run.py(`run_run1.py`). E8e-04a 참고 |
