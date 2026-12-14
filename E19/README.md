# E19 — EmbarGate framework integration, preliminary (main paper, Section V-H)

Run E19 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (`--resume`, `--aggregate-only`, `--pre-only`); recount that treats the interrupted first attempt as a failed first attempt: `python recount_d14.py .` (writes the `*_recount.*` files).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E08/`, `../E09b/`, `../E14/`, `../E15/`, `../E18/`.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `checks.json`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E19 — 최종 CallGate(P_fix) 프록시를 프레임워크 3종(4설정) 앞에, 늦은 응답 칸까지

- **근거(이것만)**: `01_B06_사전등록.md` v1.4(커밋 aedaedde) 0절 공통 규칙 · 3절 E19 전부. 출발 코드 `E09b/`(code/e009) · `E15/code/freshgate` · `E18/sims/sim_e018.py`. 원 폴더는 읽기만 했다. `[withheld run]/`은 열지 않았다.
- **무엇을**: 칸 4개(G15 · G16 · D06m2 · D16m2) × 설정 4개(openai-agents cache_on · 기본 · langchain · pydantic-ai) × (시드 1–30 + 시드 1–5 2회째) = 560회. 프록시 있음만. 방식 P_fix. 실행마다 주 판정 기준(프록시가 본 h에 같은 P_fix 규칙, `h_override`)과 보조 열(호출 시각 기준)을 시뮬레이터 구동 호스트 하위 실행으로 계산한다.
- **재현 명령**(이 폴더에서): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (이어서: `--resume`, 집계만: `--aggregate-only`, 사전 단계만: `--pre-only`)
- **예상 실행 시간**(기록용, 지표 아님): 스모크에서 1회 12–17초 → 560회 약 2–3시간 + 프레임워크 점검 2회 약 2분. 등록서 3절 추정 3–6시간 안. 자원 중단 360분.
- **환경**: `env.txt`(Bash 명령 출력 그대로). Python 3.10.11(시스템 · E08 `_env/venv` · `_env/venv_lc`). 설치 0 · 네트워크 0(루프백만) · LLM 0 · 비용 0.

## 실행 전 점검 P0 (등록서 0절 · 3절 "P0 사실")

| 항목 | 확인한 원문 줄 | 결과 |
|---|---|---|
| ① 합성 서버 스키마 | `E15/code/freshgate/catalog.py` 18–32행 `synthetic_profile`: 도구 4개, `inputSchema` properties `x`(string), required `["x"]`. 프록시 모드 상류는 `synth_proc.py` 27–31행이 `Catalog.served_tools`로 이 정의를 낸다(`servers.py`는 sdk 모드 서버라 합성 스키마를 따로 정의하지 않는다). | 허용 변경 3의 인자 = `{"x": "k<k>-v<판>"}` |
| ② 프록시 로그 `call` 행 필드 | `E19/code/freshgate/proxy.py` 208–209행(E15 187–188행) `host · idx · h · origin · name · call_t`. 응답 본문 없음. | 범주 A에 "내용 미확인"을 단다 |
| ③ freshgate 병합 위치 | `code/freshgate/` = `E15/code/freshgate` 20개 파일 바이트 복사. `proxy.py`만 바꿨다: 17–19행(설명) · 46–62행 `assign_call_idx`(= `E09b/code/freshgate/proxy.py` 45–62행 그대로) · 108–109행 `counts`에 `seq_key_present` · `seq_key_mismatch`(= E09b 104–105행) · 199행 `idx = assign_call_idx(st.counts, params.meta)`(= E09b 195행; E15 177행 `counts["calls"] += 1`과 179행 `_meta` 키 읽기를 대체). diff `proxy_py_vs_E015.diff`. `core.py` 87ee01b751f2… · `e015.py` 8edd1301d847… · `link.py` 65f02d906116…는 E15와 같다. | `proxy.py`에만 병합, 판정 코드 불변 |
| ④ 칸 G16 = E14 `G16m1` | `E14/config.yaml` 26행 `"G16": [60, 60, 300, 0.05]`(d, g, r, p_late) · 29행 `late_max_mult` [0.5, 1, 2, 4] · `E14/run.py` 1251–1255행(`for mult` · `name = "%sm%s"` · `cell_params(... late_max_mult=mult)`) → G16m1 = d 60 · g 60 · r 300 · p_late 0.05 · 배수 1 · L 300. `run.py check_cells`가 실행 때마다 E14 config와 대조한다(G15 · D06m2 · D16m2 포함). | `config.yaml` cells.G16 |
| ⑤ 늦은 응답 도착 수 복원 | `E15/code/freshgate/link.py` 23행 `rng = random.Random(seed*1000 + host)` · 25행 `late_hi` · 31–35행 `draw_delay`(u < p_late → d + randint(1, late_hi), 아니면 randint(0, d)) · 39행 `send`가 요청마다 1회 뽑음. `core.py` 184·209행: 송신마다 `query` 행 1개가 바로 앞에 남는다. → `run.py` `gate_view`(473–498행 부근)가 프록시 로그의 구동 호스트 `query` 행 수만큼 `HostLink(dh, seed, cell).draw_delay()`를 다시 뽑아 δ > d인 수를 센다. 범위 요청의 적용 틱 = 그 `catchup` 행 바로 앞 `query` 행의 송신 틱 + 그 순번의 δ. | 늦은 응답(δ > d) 도착 수 · 범위 대기 구간 |
| ⑥ 목록 h | `proxy.py` 8–10 · 190–195행: 호출의 h = 마지막 `tools/list` 때 기록한 정의. | 주 판정 기준이 이 h를 쓴다(v1.4) |
| 허용 변경 4 위치 | `code/e009/drive_one.py` 126–137행(E09b 93행 `wait_for`): TimeoutError를 잡아 남은 작업 취소 → `freshgate/log` → 결과 없는 호출 = D, `log["liveness_guard"] = true`. `liveness_timeout_s` = 120(`config.yaml` resource, 운영 가드). | 판정 코드 밖 |
| 허용 변경 7 줄 대응 | `sims/sim_e019.py` = `E18/sims/sim_e018.py`(ed655ae050f3…) + 1행(머리 주석) + 253–259행(복사 원본 246–251행 호출 배열 생성 직후: `cp["h_override"] = {"host", "v"}`가 있으면 구동 호스트 호출 ci의 `v`를 바꿈). P_fix 판정 가지(복사 원본 624–642행 = 이 파일 632–650행) · 레지스트리 사건 · 지연 난수열은 그대로다. v = `Catalog.by_hash[h_ci]`(`catalog.py` 53행)는 `run.py`가 계산해 넘긴다. diff `sims/sim_e019_vs_sim_e018.diff`. | 끄면 기존 경로 |
| 판 번호 공간 동일성 `[확인 필요]` | V4로 확인(아래). 실행마다 `Script.same_as_sim(gen_workload)`도 확인한다(`run.py pre_run`). | 사전 단계 결과: `v4_check.csv` 120/120 같음, 대본 동일 120/120 |

결론: 허용 변경 1–7은 모두 판정 코드 밖에 그대로 들어갔다. 등록 변경 요청 없음.

## 구동 호스트와 경로 사건 하한 예상 (실행 전, `sim_e019` 순차 지연 · P_fix)

- 구동 호스트(결정 3 = A): (칸, 시드)마다 10호스트 시뮬레이션에서 범위 요청 수(모든 틱)가 가장 많은 호스트, 같으면 작은 번호. 값은 `drive_hosts.csv`.
- 예상 발생 수(30시드 합, 구동 호스트 하위 실행) — 출처 `expected_events.csv`(run.py `--pre-only` 출력, 2026-11-21 20:30):

| 칸 | 호출 | 보류 | 범위 요청 | 늦은 응답(δ > d) | 시간 초과 |
|---|---|---|---|---|---|
| G15 | 3040 | 11 | 0 | 0 | 0 |
| G16 | 3040 | 42 | 0 | 28 | 0 |
| D06m2 | 2960 | 309 | 31 | 191 | 19 |
| D16m2 | 2918 | 388 | 39 | 191 | 35 |

- 예상 표시: G15 보류만 "시험됨", 범위 요청 · 늦은 응답 · 시간 초과는 "미시험(설계상)". G16은 범위 요청 · 시간 초과 0 → "미시험"(G16 30시드 모두 10호스트에 범위 요청이 없어 구동 호스트 = 0). D06m2 · D16m2는 네 사건 모두 ≥ 5. 이 값은 예상이고 문턱이 아니다. 실제 표시는 게이트 로그에서 센 값(`event_bounds.csv`)으로 한다.
- 참고 자료 `검증/2026-11-21_E019_사전점검/` 두 스크립트의 값(1,258건 · 5건)은 예상치로만 둔다.

## 하네스 확인

- V2: 구동 호스트 하위 실행(10호스트 작업 부하 그대로, 구동 호스트 호출만 스케줄)의 판정 열·카운트 = 10호스트 시뮬레이터의 같은 호스트 열. 4칸 × 30시드. `v2_check.csv`.
- V3: openai-agents 기본 · G15 · 시드 1–30 첫 시도의 게이트 로그 호스트 투영(`harness.host_projection`, 필드 ev·t·host·idx·verdict·reason·comp·what·h) = `E15/parts/proxy__G15__P_fix/logs/G15_P_fix.jsonl.gz`(sha256 97c78a18e21588dc42cb3be0c7e9f42678d57ac372c52ec17f0dd4ed30f1cad6)의 같은 호스트 투영. `v3_check.csv`.
- V4: `h_override`에 호출 시각 정의의 h(→ by_hash)를 넣은 실행 = 선택지 끈 실행, 4칸 × 30시드. `v4_check.csv`.
- V1(프레임워크 코드 변경 0)은 결과다: 실행 전후 site-packages 파일 sha256 트리 · pip RECORD · pip freeze 대 E08 기록(`checks.json`).

## 구현 선택 (등록서가 정하지 않은 세부 — 실행 전에 정했다)

- K-1 순서: 반복 1(시드 1–30) → 반복 2(시드 1–5), 시드 안에서 칸(G15, G16, D06m2, D16m2) → 설정(cache_on, 기본, langchain, pydantic-ai). 병렬도 1.
- K-2 구동 호스트 하위 실행: `gen_workload`로 10호스트 작업 부하를 만든 뒤 다른 9호스트의 호출 목록만 비워 시뮬레이터에 넣는다(시뮬레이터 코드 변경 없음, 호스트 사이 상호작용 없음). 같음은 V2가 확인한다.
- K-3 호출 단위 대응: 호출 = 대본 순번 ci = 프록시 `assign_call_idx`. 게이트 판정 = 그 idx의 마지막 non-DEFER `verdict` 행 (판정, 사유, 틱). 기준 = 같은 ci의 시뮬레이터 (판정, 사유, 틱). `call` 행 0개 · 2개 이상 · h가 카탈로그에 없음은 불일치("h 없음" · "h 중복" · "h 미등록")로 센다. 이때 그 호출의 `h_override` 값은 호출 시각 판으로 채운다(그 호출은 이미 불일치).
- K-4 카운트(모든 틱): N1_run = 허용된 철회 정의 호출의 (판정 틱 − τ) 최댓값 · 보류 = 첫 판정 DEFER 호출 수 · 범위 요청 = `catchup` query 행 수(시뮬레이터: `x_range` 길이) · 시간 초과 거부 = 최종 REJECT timeout 수. 게이트 쪽 N1_run의 정의 판은 주 판정 기준에서 v = by_hash[h_ci](보낸 정의), 보조 열에서 v = 호출 시각 판.
- K-5 범위 요청 대기 중 보류 = 보류 호출 중 [호출 틱, 최종 판정 틱]이 [범위 송신, 적용] 구간과 겹치는 것(호출당 1회). 동시 진행 범위 요청 최대 수 = 구간 겹침 최댓값.
- K-6 범주 판정(대응표): langchain 결과는 드라이버가 남긴 `repr`를 `ast.literal_eval`로 읽어 text 블록을 잇는다(읽지 못하면 C). openai-agents · pydantic-ai는 `is_error` · 예외 문자열. B는 텍스트(또는 예외 메시지)가 `freshgate: REJECT (<게이트 최종 사유>)`로 시작(pydantic-ai는 예외 `ToolError`이고 메시지에 포함)할 때. 게이트 최종 판정이 로그에 없으면 C.
- K-7 forward_err = 게이트 ALLOW인데 범주가 A가 아닌 호출 수.
- K-8 캐시 관찰 F의 방향 이름은 "호출 시각 기준 판정 → 주 판정 기준 판정"이다.
- K-9 반복 일치 = 반복 2의 게이트 로그 호스트 투영 sha256과 범주 열이 같은 (시드, 칸, 설정)의 반복 1과 같은지.
- K-10 10호스트 참조 분포: 같은 (칸, 시드)의 10호스트 시뮬레이터에서 호스트별 N1 · 보류 · 범위 요청 · 늦은 응답 · 시간 초과(`hosts10.csv`), 칸별 최소 · p50 · p95 · 최대(최근순위법, 0절) · 구동 호스트 합(`hosts10_summary.csv`).
- K-11 운영 가드: 드라이버 하위 프로세스 시간 상한 900초, `liveness_timeout_s` 120초(판정에 쓰지 않음). 첫 시도 실패면 같은 입력으로 1회 재시도하고 `results.csv`에 attempt 2 행으로 따로 둔다(주 값 아님).
- K-12 저장: 중계 트래픽 기록 · 드라이버 출력 · 결과 JSON은 gzip(mtime 0)으로 두고 원 트래픽 sha256을 `traffic_sha256.txt`에 적는다.
- K-13 스모크: 임시 폴더(`e019_pre`, `e019_smoke`: D16m2 시드 1 × 4설정)에서 코드 경로만 확인했고 수치는 버렸다. 스모크 뒤 바꾼 것은 `run.py`의 저장 방식(gzip) 2곳뿐이다.

## 복사한 것과 바꾼 줄

| 파일 | 출처 (sha256) | 바꾼 것 | 이 폴더 sha256 |
|---|---|---|---|
| `code/freshgate/*.py` 19개 | `E15/code/freshgate` | 없음 | 같음(`run.py check_code`가 매번 대조) |
| `code/freshgate/proxy.py` | E15 7b01433f42e1… | P0 ③ | 13ebd82bf70339a4c67ace750ba7d1e6483248f1e54e772ed225cb0fce948a95 |
| `code/e009/shim.py` · `connector.py` | `E09b/code/e009` | 없음 | b6d43114abc6… · c1858ad6af0d… |
| `code/e009/drive_one.py` | E09b f2180a10e00b… | 허용 변경 1–4(바꾼 줄에 `E19`), diff `drive_one_py_vs_E009b.diff` | cb6da217aea7cc980da159e86ee286aad5cc607eb7df062c8e97799b461db630 |
| `sims/sim_e019.py` | `E18/sims/sim_e018.py` ed655ae050f3… | 허용 변경 7 | 40cf8e0c97346752f92e6465baa8a21aa8ef1b845dc218714b9409ed7ef9e2d5 |
| `run.py` · `config.yaml` | 새로 | — | 실행 때 `log.txt` 머리줄에 적는다 |

## 출력 파일

| 파일 | 내용 |
|---|---|
| `log.txt` | 진행 로그(사전 단계 · 실행마다 1줄 · 점검 · 집계) |
| `results.csv` | 행 = (반복, 시드, 칸, 설정, 시도) 1회 |
| `summary.csv` | (설정, 칸) 보고 줄 · 일치율 · 카운트 차 · 범주 · 사건 수 · MET/NOT MET |
| `event_bounds.csv` | 경로 사건 하한(반복 1, 30시드 합) |
| `cache_obs.csv` · `aux_calltime.csv` | 캐시 관찰 M · S · F · 보조 열 |
| `repeat_check.csv` · `hosts10.csv` · `hosts10_summary.csv` | 반복 일치 · 10호스트 참조 |
| `drive_hosts.csv` · `expected_events.csv` | 구동 호스트 · 사전 예상 |
| `v2_check.csv` · `v3_check.csv` · `v4_check.csv` · `checks.json` · `framework_pre.json` · `framework_post.json` | 하네스 확인 · 프레임워크 코드 점검 |
| `verdict.md` | 판정(코드 생성) |
| `parts/<실행>/` · `logs_sha256.txt` | 실행별 spec · 결과 · 트래픽 · 투영 · 세부 |
| `대장행.md` | 실험대장에 덧붙일 행 1개 |

## 실행 기록 (2026-11-21) — 중단

- 사전 단계(`--pre-only`, 20:30): V2 120/120 · V4 120/120 같음, 대본 동일 120/120(`v2_check.csv` · `v4_check.csv` · `log.txt`).
- 본 실행 시작 20:32:01(run.py f93e3f1b03b4… · config.yaml 0cfcc0ad288a…). 프레임워크 점검(pre) `framework_pre.json`.
- 20:32–21:39: 반복 1 시드 1–18 전부와 시드 19의 G15 · G16 (각 4설정) = 첫 시도 296회 완료(`results.csv` status ok).
- 21:39–22:10: `r1_s19_D06m2_openai_agents_cache_on` 첫 시도 · 재시도 모두 드라이버 상한 900초 초과(`results.csv` attempt 1 · 2 status failed, "driver rc=timeout, no result"). 두 시도 모두 `traffic.jsonl`이 생기지 않았다(중계 허브가 연결을 받기 전에 멈춤). 재시도의 프록시 프로세스는 상류 서버 · 레지스트리 자식을 하나도 띄우지 못했다.
- 원인 조사(실행 관리 기록, 지표 아님): 같은 시각 이 동기화 폴더 안 파일 열기 1회 약 2초(밖 0.01초), venv python 시작 26–40초(시스템 python 0.1초), CPU 부하 9 %. 21:40 무렵부터 이어졌다. 그대로 두면 남은 실행이 모두 같은 상한에 걸려 환경 탓 실패로 남는다고 보고 22:2x에 실행자가 orchestrator를 멈췄다. 이때 진행 중이던 `r1_s19_D06m2_openai_agents_default`는 결과 행이 없다(미실행). 실패 시도에서 남은 허브 · 프록시 프로세스 트리는 손으로 종료했다.
- 하지 못한 것: 남은 263회(반복 1 시드 19 D06m2의 나머지 3설정 · D16m2 4설정 · 시드 20–30 · 반복 2 시드 1–5), 프레임워크 점검(post) · V3 · 집계(`summary.csv` · `verdict.md`).
- 이어 하기: 환경이 돌아오면 같은 명령에 `--resume`. `results.csv`에 이미 있는 첫 시도(실패 포함)는 다시 돌지 않는다. 시작 전에 동기화 폴더 파일 열기 속도를 확인한다.

## 이어 하기 기록 (2026-11-21 23:37 – 2026-11-22 00:28) — 동기화 폴더 밖 로컬 복사본

- 결정: (동기화 폴더 밖에서 이어 한다) · (저자 2026-11-21 "B, 설치 승인": venv는 복사하지 않고 새로 만든다).
- 실행 위치: `<home>\p7_e019_local\../E19`(이 폴더의 복사본). `실험/` 아래 상대 경로 구조를 그대로 두었다. [withheld run]은 복사하지 않았다.
- 이유(측정값): 저자 재측정 2.02초/열기. 실행자 측정 23:0x에 PowerShell `[IO.File]::ReadAllText`로 이 폴더 `config.yaml` 3회 2.0197 · 2.0206 · 2.0066초, 동기화 폴더 밖 파일 0.0135초. 00:28 뒤에도 2.0187 · 2.0212 · 2.0022초.
- 코드 · 입력 복사: 87개 파일, 원본 대 복사본 sha256 87/87 같음(`local_copy_sha256.txt`). 대상: 이 폴더 최상위 파일 · `code/` · `sims/` · E15 freshgate 20개 · E15 G15 P_fix 로그 · E14 config · E09b drive_one.py · E18 sim_e018.py · E08 freeze 기록 2개 · V3용 `parts/r1_s01–19_G15_openai_agents_default/projection.json` 19개. run.py f93e3f1b03b4… · config.yaml 0cfcc0ad288a…(바뀌지 않음).
- venv: 원본 `E08/_env/venv` · `venv_lc`의 `python -m pip freeze`를 1회씩 받아 `requirements_freeze_venv.txt`(72줄) · `requirements_freeze_venv_lc.txt`(54줄)로 두었다. 둘 다 E08 기록(`E08/env/pip_freeze_*.txt`)과 같았다. 시스템 Python 3.10.11로 `<home>\p7_e019_local\venv` · `venv_lc`를 만들고 `pip install --no-deps -r <freeze>`로 설치했다(pip 23.0.1, 추가 패키지 없음 — `--no-deps`). 새 venv freeze 대 원본 freeze 정렬 diff 0줄 · 0줄(`freeze_diff_venv.txt` · `freeze_diff_venv_lc.txt`), `pip check` 문제 없음. 로컬 `../E08/_env/venv` · `venv_lc`는 새 venv를 가리키는 디렉터리 연결(junction)이라 `config.yaml` `env_dir`는 그대로다. 차이: 설치 위치 · 파일 경로(RECORD 경로 외 내용 같음은 확인하지 않음). 기록 `env.txt` 끝 "resume section".
- 프레임워크 코드 점검(V1): 앞 296회(synced folder venv)의 사전 점검은 `framework_pre_synced_venv.json`(= 원래 `framework_pre.json`)이다. 그 venv의 사후 트리 점검은 하지 않았다(파일 수천 개 × 2초). 대신 23:0x freeze가 E08 기록과 같았다. 뒤 263회(새 venv)는 실행 전후 트리 sha256 같음 · RECORD 불일치 0 · freeze = E08 기록 → `checks.json` code_change_lines venv 0 · venv_lc 0. 현재 `framework_pre.json`은 새 venv의 사전 점검이다.
- 첫 시도 실패 1건 `r1_s19_D06m2_openai_agents_cache_on`은 다시 돌리지 않았다(`--resume`이 attempt 1 행을 건너뜀). 0절대로 결과(그 (설정, 칸) NOT MET 사유 "first_attempt_failed=1")로 둔다. 환경 원인 증거(사실): 그 시각 동기화 폴더 파일 열기 약 2초/회 · venv python 시작 26–40초 · 두 시도 모두 `traffic.jsonl` 없음(허브가 프레임워크 연결을 받지 못함) · 재시도 프록시는 상류 자식 프로세스 0개. 무효로 재분류하지 않았다.
- 이어 하기 결과: 남은 263회 첫 시도 모두 완료, 실패 0 · 재시도 0 · 미실행 0 · 자원 중단 없음(`stdout_resume.txt`, 50.2분 기록용). 이어 하기 첫 실행은 중단 때 결과 행 없이 끊긴 `r1_s19_D06m2_openai_agents_default`.
- `logs_sha256.txt`는 로컬 집계 때 만든 것이라 이어 한 263회의 parts와 V3용 projection 19개만 담는다. 앞 296회 parts의 sha256은 담지 않는다.
- 결과 수치: `verdict.md` · `summary.csv` · `event_bounds.csv` · `cache_obs.csv` · `aux_calltime.csv` · `repeat_check.csv` · `hosts10_summary.csv` · `v3_check.csv`(모두 run.py 출력).

## 재집계 반영 (저자 결정, 2026-11-22)

- 사실: `r1_s19_D06m2_openai_agents_default`의 첫 시도는 2026-11-21 22:10:01에 시작했다(`log.txt` 320행 직후; 드라이버 프로세스 생성 22:10:02). 22:14:15에 실행자가 orchestrator를 손으로 멈췄다(`log.txt` 321행 "STOPPED BY RUNNER"; 위 "실행 기록 — 중단" 절의 "22:2x"는 이 값으로 고친다). 그 시도는 결과 행을 남기지 않았다. 그 시도의 `parts/r1_s19_D06m2_openai_agents_default/` 폴더는 이어 하기(23:38:02)가 같은 이름으로 지우고 새로 만들었다(`run.py` `run_all`의 `shutil.rmtree`). 그래서 중단된 시도의 부분 파일은 남아 있지 않다.
- 이탈: `--resume`이 이 실행을 attempt 1로 다시 돌려 주 값으로 썼다(재현 검증자 지적).
- 결정: 중단된 시도를 **첫 시도 실패**로 센다. 이어 하기가 낸 값은 재시도(보조) 값으로만 남긴다.
- 처리: 코드 · 원 결과 파일(`results.csv` · `summary.csv` · `verdict.md` 등) · parts는 고치지 않았다. `recount_d14.py`(sha256 8b8968444fd2…)가 `results.csv`를 읽어 그 행을 attempt 1 failed + attempt 2(보조, 이어 한 값)로 바꾼 뒤 `run.py`의 `aggregate` · `write_verdict`를 그대로 불러 새 파일을 쓴다: `results_recount.csv` · `summary_recount.csv` · `verdict_recount.md` · `event_bounds_recount.csv` · `cache_obs_recount.csv` · `aux_calltime_recount.csv`. 재현 명령: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B recount_d14.py <이 폴더 절대 경로>`.
- 바뀐 칸: openai-agents 기본 / D06m2 MET → **NOT MET**(사유 first_attempt_failed=1). 그 칸 첫 시도 완료 34/35, 호출 3,335, 일치 3,335, 카운트 차 0, C · D 0(`summary_recount.csv`). 사건 하한(반복 1, 29시드): 보류 300 · 범위 요청 30 · 늦은 응답 184 · 시간 초과 19, 모두 "시험됨"(`event_bounds_recount.csv`). 캐시 관찰 M 2,960 → 2,858(S 0). 다른 15칸은 바뀌지 않았다.
- 새 판정 줄: MET 14/16, NOT MET 2(openai-agents cache_on / D06m2 · openai-agents 기본 / D06m2, 둘 다 반복 1 시드 19의 첫 시도 실패). 전체 주 판정 기준 일치 55,244/55,244호출(첫 시도 완료 558회).
- 새 회계: 계획 560 → 첫 시도 완료 558 · 첫 시도 실패 2 · 재시도 완료 1(이어 하기 값, 보조) · 재시도 실패 1 · 제외 0 · 미실행 0.
- 보조로 남긴 값(`results_recount.csv` attempt 2 행 = 원 `results.csv` 300행): 호출 102, 일치 102/102, 범주 A 101 · B 1 · C 0 · D 0, 보류 9, 범위 요청 1, 늦은 응답 7, 시간 초과 0, S 0.
