# E08 — Implementation fidelity (`freshgate`) and end-to-end runs with real MCP servers, logical clock; holds the pinned environment files used by the implementation runs (not in the accounting table)

Run E08 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONUTF8=1 _env/venv/Scripts/python.exe run.py --config config.yaml` (per mode: `--modes direct` etc.; aggregate only: `--aggregate-only`). Create `_env/` first, see the top-level README.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E04b/`, `../E06/`.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E08 — 구현 충실도 + 실서버 종단 (논리 시계)

- **설계서**: `02_설계.md` v1.1. 8절 E08 행(274행) · 2절 H1(48행)·H6(53행) · 4-2 cert_k(96행)·P_od(103행)·게이트(105–112행) · 4-3 Alg.1–4(117–150행) · 4-4(160행) · 4-6 K1–K8(170–186행) · 6절 기준선 행 · 7절 지표·허용 오차 0(249행) · 8-1 Δ 360·ρ 30 · 10절(426행: 구현은 `code/freshgate/` 한 곳).
- **무엇을**: 설계서 K1–K8을 `code/freshgate/`에 구현했다. 대본 시드 1–30 × 판정 격자 4칸(G05 · G07 · G13 · G15 = g 60, p_late 0, r {0, 300}, d {10, 60}) × 방식 7개(P · P_od · P_q · (a) · (b⁺) · (c2) · (d)). 같은 대본을 시뮬레이터(E04b `run.py`, P_q는 E06 `run.py` — 읽기 전용 import, 고치지 않음)에도 넣는다. 호출마다 판정 열(첫 판정 ALLOW/DEFER/REJECT · 최종 판정 · 사유 · 결정 틱)과 N3 카운트를 대조한다.
- **성공 기준(8절 행)**: 판정 일치 100% · 카운트 차 0 · N1 < L + d(게이트 방식 P · P_od · P_q). 허용 오차 0.
- **재현 명령**: `PYTHONUTF8=1 _env/venv/Scripts/python.exe run.py --config config.yaml` (모든 모드 차례로 실행 후 집계). 모드별: `--modes direct` 등, 집계만: `--aggregate-only`.
- **예상 실행 시간**: direct 약 10분 · sdk_ref 약 1–1.5시간 · proxy 약 1.5–2시간 · sdk_git 약 45분 · diag 수 분(이 PC, 기록용). 시각은 로그에 기록용으로만 남긴다. 지표·판정에 쓰지 않는다.
- **환경**: `_env/venv`(Python 3.10.11, mcp 2.3.0, tuf 7.0.1, cryptography 50.0.2, starlette 1.7.0, httpx 0.28.1, anyio 4.16.0, mcp-server-git 2026.10.28) · `_env/node`(server-filesystem 2.1.0 · server-memory 2.0.1 · server-everything 2.1.0) · Node v24.11.1 · git 2.49.0. 설치는 하지 않았다(설치 기록 `env/`, 고정판 `requirements.txt`). 전체 명령 출력은 `env.txt`.

## 모드

| 모드 | 무엇이 실제로 도나 | 방식 | 시드 |
|---|---|---|---|
| `direct` | K1(core) · K4(registry, Ed25519) · K5(baselines, python-tuf) · K7(스케줄러·지연 래퍼) · K8(로그). MCP 메시지 없음. 합성 카탈로그 | 7개 | 1–30 |
| `sdk_ref` | 위 + 호스트 = 공식 `mcp.ClientSession`을 감싼 K2 `GatedClientSession`. 서버 = SDK 메모리 전송 위 MCP 서버(K6): 서버 0–2는 공식 참조 서버(filesystem · memory · everything)의 실제 정의를 내는 shim이고 tools/call을 stdio로 실제 서버에 전달, 서버 3–4는 합성 서버. K4는 starlette 앱을 httpx ASGI 전송(소켓 없음)으로 | 7개 | 1–30 |
| `proxy` | K3: 별도 OS 프로세스인 stdio 프록시. 호스트 쪽은 수정하지 않은 `ClientSession`. 상류 = 합성 서버 프로세스 5개(stdio MCP) + 레지스트리 프로세스(JSON 줄, stdio) | P · P_od · P_q | 1–30 |
| `sdk_git` | `sdk_ref`와 같고 서버 3 = 공식 `mcp-server-git` | 7개 | 1–2 (E8-17) |
| `diag_tuf_reuse` | **진단 전용, 결과 아님**(P7G-24 원인 분석). (b⁺)에 ngclient `Updater`의 로컬 snapshot 재사용 규칙을 켠 것 | (b⁺) | 1–30 |

## 해석 항목 E8-01… (본 실행 전에 고정. 결과를 본 뒤 바꾸지 않는다)

설계서가 정하지 않은 것과 구현 선택이다. B02 README I-01–I-19, E04b README CB-01–CB-12(특히 CB-02: 누락 인증서마다 검증 1), E06 README C-01–C-13, 저자 결정 는 그대로 따른다. 개발 중 스모크(시드 1–2, 임시 폴더, 수치 폐기)로 동작을 확인했고, 그 뒤 이 목록을 고정했다.

- **E8-01 독립 작성의 범위**: `core.py`(K1)·`baselines.py`(K5)는 시뮬레이터 코드를 import·복사하지 않고 설계서 Alg.2·3과 위 README 규칙 문장에서 새로 썼다. 구조도 다르다(호스트별 게이트 객체 + 주입한 Clock·Transport, 해시 사슬·Ed25519 서명 실검증, python-tuf 실검증). **다만 수행자는 구현 전에 시뮬레이터 원문(E04b `run.py`)을 읽었다.** 그래서 "같은 버그 공유 방지"는 코드 공유가 없다는 수준까지만 성립한다. 규칙을 같은 뜻으로 잘못 읽었으면 둘이 함께 틀릴 수 있다. 재현 검증자가 독립 컨텍스트에서 따로 판정해야 한다.
- **E8-02 대본**: `script.py`가 B02 생성기를 사전 등록 4절·I-01·I-04 문장대로 다시 쓴다. 같은 틱에서는 철회가 발행보다 먼저, 발행끼리는 예약 순서. 실행마다 시뮬레이터 `gen_workload` 출력과 같은지 대조한다(`agreement.csv` `script_equal`).
- **E8-03 정규화(P7G-25 미해결 → 해석으로 고정)**: RFC 8785 JCS 부분집합. 키는 UTF-16 코드 단위 순 정렬, 문자열은 JSON 최소 이스케이프, 수는 ECMAScript 표기, 공백 없음, UTF-8. 무한·NaN은 오류.
- **E8-04 해시 입력**: 설계서 4-2의 6필드 `{name, title, description, inputSchema, outputSchema, annotations}` 중 있는 것만. `_meta`·`icons`·`execution` 등 나머지는 뺀다. 호스트(K2)·프록시(K3)는 받은 Tool을 `model_dump(mode="json", by_alias=True, exclude_none=True)`로 JSON화해 해시한다. 그래서 값이 `null`인 필드는 없는 필드와 같게 해시된다. h = SHA-256 소문자 16진.
- **E8-05 실서버에서 철회·갱신 대본 만들기**: 대본 도구 x는 서버 j = x // 4의 슬롯 x % 4에 놓인다. 초판(v < 20)은 서버가 주는 정의 그대로다. 공식 서버는 시작할 때 stdio `tools/list`로 받은 실제 Tool이다. 갱신·수정판은 설명 끝에 `"\n\n[freshgate script revision v<v>]"`를 붙인 정의다. shim이 논리 시각마다 대본의 현재 판을 낸다. 실제 서버 프로세스의 정의는 바뀌지 않는다. tools/call은 바꾸지 않고 실제 서버에 전달한다(고정 안전 인자, `servers.py` `REFERENCE`). 판정 주체는 shim이 내는 정의의 해시를 철회한다. 그래서 호스트가 계산한 해시와 판정 주체의 해시가 다르면 철회가 새고 N1이 커진다(`hash_mismatch` 열).
- **E8-06 논리 시계·같은 틱 순서**: I-03 그대로. 판정 → 등록·재발급·승인 → 에폭 서명 → 응답 도착 → 조회 송신·재조회 → 호출 → 보류 시간 초과. 같은 (틱, 부류)는 예약 순서(FIFO)다. 벽시계는 어떤 판정·지표에도 들어가지 않는다. time 서버는 쓰지 않는다(E8-17).
- **E8-07 지연 주입**: `link.HostLink`가 요청마다 송신 시각에 δ를 뽑는다. 난수원은 호스트별 `Random(seed·1000 + host)`이고, 뽑는 식은 B02 2절(u = random(); u < p_late면 d + randint(1, L), 아니면 randint(0, d))이다. 레지스트리는 송신 시각의 상태로 답한다. (b⁺)(c2)(d)의 무작위 위상은 그 난수열의 첫 값 `randrange(L)`이다(I-02).
- **E8-08 인증서·키**: cert_k = Ed25519 서명(본문 `{k, L, d, seq, dlog, prev}`). dlog = 직전 서명 이후 로그 항목 `{seq, kind, target, t_judged}`. prev = SHA-256(정규화한 cert_{k−1} 서명 객체), k = 0이면 고정 genesis 값. 키는 라벨과 시드에서 결정적으로 만든다(바이트 재현용). 호스트는 서명을 실제로 검증하고 사슬 해시를 실제로 비교한다. 게이트는 `t_judged`를 읽지 않는다.
- **E8-09 레지스트리 역할**: 한 객체가 B02 2절의 R 역할을 모두 맡는다. 다만 실행 중인 방식의 산출물만 만든다(P·P_od: 인증서 · P_q: 인증서 + QUARANTINE_TOOL·APPROVE_DEF(E06 C-02·C-03 규칙) · (a): 상태 응답 · (b⁺): TUF 저장소 · (c2)(d): CRL·passport). 판정은 판정 주체 키로 서명된 객체로만 받는다(`post_judgment`, 서명이 틀리면 거부).
- **E8-10 SDK 모드의 호스트 동작**: 호스트는 호출마다 그 서버의 `tools/list`를 먼저 보내고, 받은 정의의 해시로 게이트에 묻는다. 근거: B02 2절 "정의는 호출마다 호스트에 함께 전달된다" · 설계서 4-2 "호스트가 근거로 쓴 정의 = 마지막으로 노출한 정의". ALLOW면 tools/call을 전달하고, REJECT면 서버에 닿지 않고 오류 결과를 낸다. 전달 결과(`forward` 행: 받음·is_error)는 판정에 쓰지 않는다. 로그 순서를 결정적으로 하려고 실행 끝에 (호스트, 호출) 순으로 덧붙인다.
- **E8-11 (a)**: 키 = 정의 해시. 서명된 상태 응답 `{h, revoked, as_of}`를 받으면 검증 1회. 시간 초과 뒤 늦은 응답은 검증하지 않고 버린다(I-08).
- **E8-12 (c2)**: 판마다 passport = TA 서명 `{pid = "c2:"+h, h, issued}`. 서버가 발급된 passport를 Tool `_meta["io.freshgate/passport"]`로 함께 낸다(I-12). v_toolsig = (h, pid) 쌍마다 호스트당 1회 그 서명 검증(I-13). 미발급이면 `/passports` 조회(서명된 묶음 응답 1검증), "아직 없음"이면 ρ 뒤 재조회.
- **E8-13 (d)**: 서버 passport `d:<origin>:<세대>`를 Tool `_meta`로 낸다. 호스트는 CRL에 그 pid가 있는지만 본다. passport 서명 자체는 검증하지 않고 세지 않는다. B02 3절의 셈(메시지별 서명·연결 인증은 모든 방식에서 뺌)과 맞춘 것이다.
- **E8-14 TUF 저장소((b⁺), python-tuf 7.0.1 `tuf.api.metadata`)**: targets = 허용 목록(경로 `defs/<h>`, sha256 = h). 철회 때 빼고, pub + r에 등록할 때 넣는다. 바뀔 때마다 targets·snapshot·timestamp를 재서명한다. 에폭 kL마다 timestamp만 재서명한다. timestamp 만료 = 서명 틱 + L + d. consistent snapshot(`<N>.snapshot.json`·`<M>.targets.json`). 역할마다 Ed25519 키 1개, 문턱 1. 논리 틱 t ↔ TUF 시각 2030-01-01T00:00:00Z + t초(TUF가 datetime을 요구해서다. 벽시계가 아니다).
- **E8-15 TUF 클라이언트((b⁺))**: 검증·버전·만료 점검은 ngclient가 쓰는 `TrustedMetadataSet`(tuf 7.0.1 `ngclient/_internal/trusted_metadata_set.py`)이 한다. 갱신 주기마다 새 집합을 만들고(루트 + 확정된 timestamp를 중간본으로 다시 올림 — ngclient `_load_timestamp`과 같은 꼴), `reference_time` = 그 주기의 timestamp 송신 틱으로 둔다(tuf_spec 5.1 "fixed update start time", 1034–1035행). 다시 올린 로컬 메타데이터의 검증은 `local` 행으로 따로 남기고 N3에 넣지 않는다(원격 산출물만 셈, B02 5절). 내려받기는 명세 5.4 → 5.5 → 5.6 문장대로 한다. 새 timestamp를 받으면 snapshot·targets를 매번 내려받는다(왕복 각 1회, 지연 따로). 확정(신뢰)은 targets 도착 뒤다(설계서 6절 (b⁺)). 같거나 낮은 판이면 주기를 끝낸다(5.4).
- **E8-16 진단 모드 `diag_tuf_reuse`**: ngclient `Updater._load_snapshot`·`_load_targets`(updater.py 449–466·469–505행)는 로컬 snapshot·targets가 새 timestamp의 판과 맞으면 내려받지 않는다. 이 규칙을 켠 (b⁺)를 따로 돌려 시뮬레이터와 얼마나 갈리는지 본다. 기준선 결과가 아니다. 원고 표에 쓰지 않는다.
- **E8-17 서버 구성**: `sdk_ref` 서버 = filesystem · memory · everything(공식, stdio 프로세스) + 합성 2. 고른 도구는 4개씩이고 읽기 전용이다(memory만 `create_entities` 1개가 샌드박스 파일에 같은 개체를 씀). time 서버는 도구가 2개라 서버당 4도구 배치에 맞지 않아 뺐다. 응답 내용도 쓰지 않는다. git 서버는 호출당 약 0.13초(개발 측정, 기록용)라 전 범위를 돌리면 이 PC에서 약 10시간 걸린다 `[추정]`. 그래서 `sdk_git`(시드 1–2)로 따로 돌린다. 샌드박스는 run.py가 임시 폴더에 새로 만든다(`fsroot/a.txt`, 커밋 1개 저장소 — 작성자·날짜 고정, `memory.jsonl`).
- **E8-18 프록시 모드**: 호스트끼리 공유하는 가변 상태가 없다(레지스트리 상태는 대본으로만 정해지고, 지연 난수는 호스트별이다). 그래서 실행을 호스트별 부분 실행 10개로 나눈다. 부분 실행마다 프록시·레지스트리 프로세스·합성 서버를 `freshgate/reset`으로 같은 대본으로 되돌린다. 레지스트리 프로세스의 판정 로그가 10번 모두 같은지 대조한다(`registry_rows_equal`). 시계는 시험 구동기의 제어 요청 `freshgate/advance {t, cls, n_calls}`로만 움직인다. 프록시는 (t, CALL) 앞의 자기 사건을 처리한다. 먼저 n_calls 건의 tools/call이 게이트에 들어왔는지 기다린다(비동기 순서가 판정에 끼지 않게 하는 장벽). 서버에는 논리 시각을 요청 `_meta["io.freshgate/now"]`로 넘긴다. 호출 번호 `_meta["io.freshgate/call"]`은 로그 대조용이고 게이트는 읽지 않는다. 프록시는 상류 도구를 `<origin>__<name>`으로 묶어 내보낸다. 해시는 상류 원래 Tool로 계산한다. 제어 메시지는 호스트가 보내지 않는다(시험 구동기 전용).
- **E8-19 일치의 정의**: 호출마다 (첫 판정, 최종 판정, 사유 rev/timeout, 결정 틱) 4개가 모두 같으면 일치다. 카운트 = 조회 7종 + 검증 8종 + 따라잡기 조회·인증서 2종, 각각 구현 − 시뮬레이터(`d_*` 열). 데우기 경계 규칙은 B02 I-05다. 비교 모드(sdk·proxy)는 같은 대본의 direct 로그와 호스트별 사건 열(호출·판정·조회·검증·따라잡기)이 같은지도 본다(`log_equal_direct`).
- **E8-20 지표는 로그에서만**: N1·N2·N3은 `evlog.metrics()`가 K8 jsonl 행에서 계산한다. 철회 여부·갱신·형제 같은 정답 표지는 구동기가 호출 행에 적는다. 게이트는 그 표지를 읽지 않는다. 로그는 `parts/<모드>/logs/<칸>_<방식>.jsonl.gz`(시드마다 `run` 머리 행 + 행들, gzip mtime 0)에 있다.
- **E8-21 실행 오류**: 같은 시드로 1회 재실행하고, 다시 실패하면 결측으로 남긴다(7절). 결측이 있는 칸은 성공 판정에서 성공으로 세지 않는다.

## P7G-24 둘째 질문 — tuf 7.0.1 ngclient 갱신 순서 대 tuf_spec 5.4–5.6 (설치된 소스 대조)

- 순서는 명세와 같다. `Updater.refresh()`가 `_load_root → _load_timestamp → _load_snapshot → _load_targets`를 차례로 부른다(`tuf/ngclient/updater.py` 175–178행 · 명세 5.3 → 5.4(1104행) → 5.5(1141행) → 5.6(1190행)).
- 기준 시각: `TrustedMetadataSet.__init__`이 `reference_time`을 생성 시각으로 한 번 정한다(trusted_metadata_set.py 119행). 명세 5.1의 "fixed update start time"(1034–1035행)과 같은 뜻이다.
- 다른 점 1 — 로컬 재사용: `_load_snapshot`·`_load_targets`는 로컬 사본이 새 timestamp·snapshot의 판과 맞으면 내려받지 않는다(updater.py 449–466·469–505행). 명세 5.5·5.6 본문은 "Download …"로 시작하고 생략 조건을 적지 않는다(1142·1191행). 영향은 진단 모드 `diag_tuf_reuse` 결과에 있다.
- 다른 점 2 — 만료된 새 timestamp: 명세 5.4는 "discard it, abort"(1135–1137행)다. ngclient는 중간본으로 신뢰 집합에 넣은 뒤 `ExpiredMetadataError`를 낸다(trusted_metadata_set.py 219행 주석 · 274·278행). 그 뒤 snapshot 단계(326행)에서 막는다. 결과(갱신 실패)는 같고 상태 보존 방식만 다르다.
- 다른 점 3 — 같은 판 timestamp: 명세는 주기를 끝낸다. ngclient `_load_timestamp`은 `EqualVersionNumberError`를 삼키고 돌아간다(updater.py 442–445행). `refresh()`는 로컬 snapshot·targets로 이어 간다. 내려받기는 없다.
- 새 timestamp를 주기 안에서 바로 신뢰하는 것(trusted_metadata_set.py 274행)은 B02 (b) 모형과 같다. (b⁺)의 "targets 도착 뒤에만 신뢰"는 TUF가 아니라 게이트 쪽 정책이다(설계서 6절). 이 실행은 그 정책을 `TrustedMetadataSet` 바깥의 확정 단계로 구현했다(E8-15).

## 출력 파일

| 파일 | 내용 |
|---|---|
| `code/freshgate/` | K1 `core.py` · K2 `session.py` · K3 `proxy.py`(+ `synth_proc.py` · `registry_proc.py` · `ctl.py`) · K4 `registry.py` · `tufrepo.py` · `crypto.py` · K5 `baselines.py` · K6 `servers.py` · `catalog.py` · K7 `harness.py` · `sched.py` · `link.py` · `script.py` · K8 `evlog.py` · `canon.py` |
| `code/simref.py` | 시뮬레이터 읽기 전용 import(sha256 대조) |
| `run.py` · `config.yaml` | 실행·집계. 설정(시드·칸·방식·모드·시뮬레이터 sha256) |
| `env.txt` · `env/` · `requirements.txt` | 명령 출력 그대로 · 설치 기록 · 고정판 |
| `log.txt` | 실행 로그(모드별 부분 로그 `parts/log_<모드>.txt`를 이어 붙임) |
| `results.csv` | 행 = (모드, 칸, 방식, 시드) 1회. 구현 로그에서 계산한 지표 |
| `agreement.csv` | 같은 행 단위 대조: 일치·불일치 호출 수(종류별), 카운트 차 `d_*`, 대본 일치, direct 로그 일치 |
| `agreement_detail.csv` | 불일치 호출 행 전부(있을 때) |
| `summary.csv` | (모드, 칸, 방식) 집계: 판정 일치율, 카운트 차 합, N1 최댓값 대 L + d, N2, N3-full·N3-core(1000호출당) |
| `verdict.md` | 성공 기준 판정(코드가 생성) |
| `parts/<모드>/` | 모드별 결과·대조·서버 stderr·로그(jsonl.gz) |

## 구현 선택(결과에 영향 없는 것)

- config는 JSON 부분집합 YAML(`#` 줄 주석). B02 I-19와 같다.
- 레지스트리 HTTP는 소켓 없이 `httpx.ASGITransport`로 starlette 앱을 부른다(sdk 모드). 같은 바이트를 내는 직접 호출 경로는 direct 모드에서 쓴다.
- proxy 모드의 레지스트리는 JSON 줄 stdio 프로세스다. HTTP가 아니다.
- 단일 명령은 모드를 차례로 돈다. 이번 실행은 `jobs.py --workers 8`로 (모드, 칸[, 방식]) 작업 76개를 별도 프로세스 8개로 나눠 돌렸다(`run.py --modes M --cells C --methods X`, 결과는 `parts/<모드>__<칸>[__<방식>]/`). 끝난 작업은 건너뛰므로 끊겨도 이어 돌릴 수 있다. 그 뒤 `run.py --aggregate-only`로 합쳤다. 실행은 서로 독립이고 논리 시계로만 판정하므로 순서·병렬도는 결과에 영향이 없다.

## 실패 · 중단 · 재실행

- 1차 본 실행(2026-11-15 05:44 시작, 모드별 프로세스 9개)은 작업 종료로 프로세스가 끝나 중단됐다. 끝난 것은 `direct`뿐이고(840회), 나머지는 결과 파일 없이 부분 로그만 남았다. 지우지 않고 `parts_attempt1_interrupted_2026-11-15/`에 그대로 두었다.
- 재개 때 `run.py`에 작업 분할 옵션(`--methods`)만 더했다(계산 경로는 그대로). 코드 판이 한 가지가 되도록 `direct`를 포함한 모든 작업을 새 코드로 다시 돌렸다. 1차 `direct` 결과는 대조용으로만 남긴다.
- 병렬도 변경(2026-11-16, 저자 요청 — 다른 작업의 벽시계 측정 중 CPU 50% 미만 유지): 8개로 돌던 작업 실행기를 멈췄다(새 작업 시작 중지). 그때 돌던 proxy 작업 7개 중 5개(G13/P_od · G13/P_q · G15/P · G15/P_od · G15/P_q)를 실행 도중 멈췄다(프로세스 트리 종료). 이 5개는 지우지 않고 `parts_interrupted_lowcpu_2026-11-16/`에 두었고 처음부터 다시 돌렸다. 나머지 2개(G07/P_q · G13/P)는 끝까지 돌게 두었다. 그 뒤 남은 작업은 `jobs.py --workers 1`로 하나씩 돌렸다. 기록: `jobs_stdout.txt` · `jobs2_stdout.txt`(→ `log.txt`). 결과는 논리 시계로만 정해지므로 병렬도와 무관하다.

## 결과 (수치 출처: `summary.csv` · `verdict.md` · `agreement.csv`. 코드가 쓴 값을 옮겼다)

- `verdict.md` Overall: 진단이 아닌 네 모드(direct · sdk_ref · proxy · sdk_git) 모두 H6 성공 기준 충족 = **True**.
- 판정 일치(`summary.csv` calls_matched / calls_compared 합): direct 839,888/839,888 · sdk_ref 839,888/839,888 · proxy 359,952/359,952 · sdk_git 56,392/56,392. 불일치 호출 0(`agreement_detail.csv` 본 모드 행 0).
- N3 카운트 차(`count_diff_abs_sum` 합): 네 모드 모두 0.
- 실행 회계(`runs`·`runs_missing`): direct 840 · sdk_ref 840 · proxy 360 · sdk_git 56 · diag 120, 결측 0. 대본 일치 `runs_script_equal` 2,216/2,216.
- direct 로그와의 호스트별 사건 열 일치(`runs_log_equal_direct`): sdk_ref 840/840 · proxy 360/360 · sdk_git 56/56.
- 실서버 전달(`forward_ok`/`forward_err`): sdk_ref 829,253/0 · proxy 357,759/0 · sdk_git 55,510/0. 호스트 해시 ≠ 판정 주체 해시(`hash_mismatch`) 0.
- N1(게이트 P·P_od·P_q, `N1_max` 대 `L_plus_d`): d 10 칸 최댓값 285 < 310 · d 60 칸 최댓값 319 < 360(direct·sdk_ref·proxy 같음). sdk_git(시드 1–2) 269. 게이트의 철회 기인 오차단(`wrongful_rev_blocks`) 0.
- 1차 중단 실행의 direct 840행과 재실행 direct 840행의 로그 sha256이 840/840 같다(`parts_attempt1_interrupted_2026-11-15/direct/results.csv` 대 `results.csv` `log_sha256`).
- 진단(`diag_tuf_reuse`, 결과 아님): ngclient 로컬 재사용 규칙을 켜면 시뮬레이터 (b⁺)와 92,369/119,984 호출만 일치하고 카운트 차 합 47,028이다. (b⁺) N3-full(1000호출당)은 direct 1,924.7474 → 1,585.8476(G05) · 2,642.6817 → 2,218.6711(G07) · 2,019.2254 → 1,642.5063(G13) · 2,405.4869 → 2,004.4204(G15)로 줄어든다(`summary.csv` N3_full_per1000).

## 설계 변경 요청 (실행은 설계서대로 했다)

1. **(b⁺)의 TUF 클라이언트 규칙**: 시뮬레이터와 이 구현은 새 timestamp마다 snapshot·targets를 내려받는다(명세 5.5·5.6 문장). 공식 ngclient `Updater`는 맞는 로컬 사본이 있으면 내려받지 않는다. 그 규칙이면 (b⁺)의 N3가 칸마다 약 16–19% 작다(위 진단 값). E03·E04b·E06의 (b⁺) N3 비교에 영향이 있다. (b⁺)를 어느 규칙으로 둘지 결정이 필요하다.
2. **독립성 한계(E8-01)**: 수행자가 시뮬레이터 원문을 읽은 뒤 구현했다. 재현 검증자가 독립 컨텍스트에서 확인해야 한다.
3. **서버 구성(E8-17)**: git 서버는 시드 1–2만, time 서버는 쓰지 않았다. 범위를 넓힐지 결정이 필요하다.
