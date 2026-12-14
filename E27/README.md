# E27 — Microbenchmark of single operations (main paper, Section V-E)

Run E27 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `../E08/_env/venv/Scripts/python.exe run.py --config config.yaml --out attemptN`, then `../E08/_env/venv/Scripts/python.exe analyze.py --out attemptN` (released results: `attempt1/`; re-analysis only: `analyze.py --out attempt1`).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E08/`, `../E15/`, `../E23/`.
- **Main output files**: `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E27 — CallGate 단일 연산 시간 마이크로벤치마크

- 설계서: `01_B07_사전등록.md` v1(커밋 f90ab1cb) 3절 전부 · 0절(P0 · 공통 규칙) · 5절. 결정 ((e) 계열 crl_epoch_e 포함) · (재시도 1회, 둘 다 무효면 시간 칸 없음, 3번째 시도 금지). 저자 결정 .
- 무엇: 게이트 연산 하나의 계산 시간(perf_counter_ns)을 한 프로세스 · 한 스레드 · 논리 CPU 1개 고정으로 잰다. 대기 · 수면 · 프로세스 사이 통신 · 네트워크 없음. 프록시 종단 오버헤드가 아니다.
## 재현 명령

```
set PYTHONHASHSEED=20261124
<E08/_env/venv/Scripts/python.exe> run.py --config config.yaml --out attemptN
<같은 python> analyze.py --out attemptN
```
- 실행 위치는 동기화 폴더 밖 로컬 복사본(`<home>\p7_e027_local\E27`, 3-2절). 복사본 대 이 폴더 sha256 19/19 같음(`local_copy_sha256.txt`).
- `config.yaml`은 `python run.py --make-config`로 한 번 만들었다(측정 전). venv에 YAML 패키지가 없어 JSON 형식(YAML 1.2 부분집합)으로 썼다. 설치 0.
- 예상 실행 시간: 수 분–40분(등록 3-11절 추정 15–40분).

## P0 (0절, 실행 전 점검)

- `E15/code/freshgate/harness.py` 25행 `pk = registry.pk`, `registry.py` 64행 `self.pk = crypto.pub_bytes(self.sk.public_key())` → 게이트가 받는 `registry_pk`는 **bytes**다. 그래서 `crypto.verify_obj` 31–32행이 검증마다 `Ed25519PublicKey.from_public_bytes`로 공개키 객체를 다시 만든다. 프록시 경로(`E19/code/freshgate/proxy.py` 137행 `base64.b64decode(r["pk"])`)도 bytes다. 이 실행은 같은 bytes 키를 쓴다((c1) · (c3) · (e1)–(e4) · (f)의 검증 시간에 키 재구성이 들어간다).
- gate 생성 인자: `harness.make_gate` 26–27행 → `e015.make_gate_e015("P_fix", host, cell, consts, sched, link, log, pk)` → `EpochFixGate(..., "periodic")`. 등록 3-4절 생성식과 같다. `start()`는 부르지 않았다.
- 허용 변경(새 파일 `bench/objs.py` · `stubs.py` · `timer.py` · `checks.py` · `run.py` · `analyze.py`)만으로 3-4절 연산 전부가 들어간다. 복사 코드 수정 0.
- import 때문에 복사한 파일: 등록 목록 10개 + `__init__.py` + `tufrepo.py`(`baselines.py` 26행 import). sha256은 `config.yaml` `code_sha256_E015`(E15 원본에서 계산), K-T7이 시작 · 끝에 대조한다.
- CPU: GetSystemCpuSetInformation EfficiencyClass 1 = 논리 CPU 0–11(P코어), 0 = 12–15. 고정 = 논리 CPU 0(mask 0x1).

## 구현 선택 (결과에 영향 없는 세부, 등록에 없는 결정)

- E27-01 config.yaml = JSON 형식(위).
- E27-02 적중 키 1,024개: |R| < 1,024이면 i mod |R|번째 원소, 아니면 ⌊i·|R|/1,024⌋번째 원소와 같은 값의 **새 문자열 객체**(집합 안 객체와 다른 객체 — 프록시에서 정의 해시와 인증서 파싱 문자열이 다른 객체인 것과 같다).
- E27-03 비적중 키 = sha256("p7e027/miss/%d") (i = 0–1,023). (e3) 보류 호출의 해시도 이 키를 쓴다.
- E27-04 (d)의 노출 사상은 등록대로 n_T = 20 사전이다. 그래서 (d)에서 도는 해시는 20개다: 항목 e의 h = 키[⌊e·1,024/20⌋]. 1,024개 순환은 (b) · (d0)에 적용했다.
- E27-05 (d) 호출 생성 = `CallCtx(0, 0, sched.clock.now, origins[j], uname, h, None, None)`. 프록시의 `on_final`(anyio 이벤트)과 `call` 로그는 MCP 입출력 쪽이라 뺐다(등록 (d) 행).
- E27-06 인증서 사슬: EC_0–EC_40, 인증서마다 REVOKE_DEF 1항목(대상 sha256("p7e027/new/k")), t_judged = max(0, kL − 1). q 변형 = EC_9(q항목, 대상 "p7e027/new/(100000+i)", prev = H(EC_8)). (c1) · (c2) · (e1)–(e3)은 q 변형을, (f)는 기본 사슬 EC_9–EC_{8+m}(k0 = 8)을 쓴다.
- E27-07 (e4) 되돌리기: ek = k − 1에 더해 deny를 측정 전 객체(빈 frozenset, 참조 유지)로, expires를 (k−1)L + L + d로 되돌린다. 앞 표본이 만든 frozenset 해제가 다음 표본 시간 안에 들어가지 않게 하려는 것이다.
- E27-08 (e1)–(e3) 되돌리기: 등록 목록 + catchup = None · buffer = []. (f): 등록 목록 + held = {} · 추가 대상 discard.
- E27-09 K-C1: 측정 직전 1회 · 직후 1회를 입력마다 한다. 판정을 확인해야 하는 연산((d) · (e1)–(e3))은 점검 때만 log를 기록용 RecLog로 바꾼다. (a) "별도 계산 값" = json.dumps(sort_keys) 기반 참조 해시(정수값 float → int) + (a1)은 E23 `definitions.csv` def_hash_J(sha256 config).
- E27-10 묶음 방식 루프 비용(빈 루프)은 연산 묶음 블록 뒤 별도 GC 블록에서 B회 잰다. 빼지 않는다.
- E27-11 process_time_ns 교차 확인 값은 `raw.json` items[].process_ns(블록 전체, 되돌리기 포함)에 둔다. 지표에 쓰지 않는다.
- E27-12 K 블록: K1 = 첫 항목 전, K2 = 69번째 항목 뒤(139 // 2), K3 = 마지막 항목 뒤.
- E27-13 growth.csv 비율의 분모는 축의 가장 작은 값(0 포함), 기울기는 축 값 0 제외. K-T3 실패 입력은 fig_time · growth에서 뺀다.
- E27-14 results.csv 행 순서는 표 순서(op · path · 축 값)로 정렬했다. 실제 실행 순서는 `config.yaml` `order`와 `raw.json`.
- E27-15 venv 환경에 PYTHONDONTWRITEBYTECODE가 켜져 있다(sys.flags dont_write_bytecode=1, `log.txt` env 줄). 바꾸지 않았다.

## 출력 파일

- `config.yaml` · `env.txt` · `local_copy_sha256.txt` · `run.py` · `analyze.py` · `bench/` · `code/freshgate/`(E15 바이트 복사 12개)
- 시도 폴더 `attemptN/`: `log.txt` · `raw.json` · `results.csv` · `samples/*.csv.gz`(원자료) · `bytes.csv`((g)) · `checks.csv` · `fig_time.csv` · `growth.csv` · `validity.txt` · `stdout/stderr`
- `대장행.md`(실험대장 행 사본)

## 실행 기록

### 측정 전 기능 점검(시간 측정 아님)
- 2026-11-24, 본 측정 시작(17:32) 전에 이 폴더에서 임시 스크립트(임시 폴더, 보관 안 함)로 139개 입력 전부 `build_op` → `check()` → 연산 8회 → `check()`를 돌렸다. K-C1 실패 0/139. 시간 값은 재지 않았고 남기지 않았다. 이때 생긴 `__pycache__`는 지웠다.

### 시도 1 (본 측정) — **유효**
- 시각: 2026-11-24 17:32:05–17:38:33 KST(`attempt1/log.txt`). 항목 실행 385.6 s. 종료 코드 0, stderr 비어 있음.
- 위치: `<home>\p7_e027_local\E27`. 측정 중 이 PC에서 다른 무거운 작업 없음(저자 지시). 동기화 폴더 프로세스는 실행 중이었다(기록만, `env.txt`).
- 점검(`attempt1/checks.csv` 430행, 불통과 0): K-T7 시작 · 끝 통과 · K-T5 시작 · 끝 mask 0x1 = 0x1 · K-T1 감소 0/10⁶ · K-T2 r = 100 ns · K-C1 139/139 전 · 후 통과(+ 대조 블록 3) · K-T6 142/142 · K-T3 해상도 미달 0 · **K-T4 = 1.030051**(K1 1038.50 · K2 1008.20 · K3 1009.18 ns/연산, 문턱 1.10).
- 판정(`attempt1/validity.txt`): verdict = valid. 그래서 재시도(의 1회)는 쓰지 않았다.
- 단일 방식 N = 201로 줄어든 입력(데우기 중앙값 > 10 ms, 등록 규칙): c3 |R| = 10⁴ · 10⁵, e4 |R| = 10⁴ · 10⁵(`results.csv` n 열).
- 분석 수정 1건: 첫 `analyze.py` 실행에서 validity.txt의 K-T4 비율 출력이 growth 계산 변수(`ratio`)에 덮여 24.65로 찍혔다(checks.csv의 K-T4 값 1.030051은 맞았다). 변수 이름만 `kt4_ratio`로 바꾸고(5줄) 분석을 다시 돌렸다. 측정 · 원자료 · 판정 규칙은 바뀌지 않았다. 첫 출력은 `attempt1/validity_firstanalyze_bug.txt` · `analyze_stdout.txt`로 남겼다. analyze.py sha256 95ba2e93a2b9… → 8adf7b2613a8….
- 결과 복사: 로컬 `attempt1/` 155개 파일 → 이 폴더, sha256 155/155 같음(`attempt1_copy_sha256.txt`). 코드 · config 로컬 대 이 폴더 같음.

### 회계
- 계획: 본 측정 1회(139 입력 + 대조 블록 3). 첫 시도 완료 1 · 첫 시도 무효 0 · 재시도 0 · 미실행 0. 입력 139/139 측정, 해상도 미달 0, 제외 0(아웃라이어 규칙 없음).

### 파일 sha256(앞 12자)
- run.py 1f4e7b67e415 · config.yaml f09e9fa94429 · analyze.py 8adf7b2613a8 · bench/ · code/ 전체는 `local_copy_sha256.txt`(analyze.py 행은 수정 전 값).
