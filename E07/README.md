# E07 — Bounded exhaustive check of a small model (supplementary material)

Run E07 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python run.py --config config.yaml` (standard library only, no randomness).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E07 — 유한 전수 점검(bounded exhaustive check): P · P_od · P_q의 N1 < L + d

- **설계서**: `02_설계.md` v1(확정, 저자 결정). 8절 계획표 E07 행 · 4-2 프로토콜 명세 · 4-3 Alg.2(HostSync)·Alg.3(CallGate) · 5절 가정 · 2절 H1·H5 · 7절 불변식. 시간 모델·d·N1·fail-closed는 `01_B02_사전등록.md` 2·5절과 같다.
- **무엇을**: 논리 정수 틱에서 명시 상태 너비 우선 탐색을 한다. 다음 비결정 선택을 모두 펼친다.
  - 철회 시각 τ ∈ [0, E·L − 1].
  - 호스트마다, 틱마다 (호출 없음 | 철회된 정의 h0로 호출 | 회피판 h2로 호출(t ≥ τ + 1)).
  - 레지스트리 조회마다 왕복 지연 δ ∈ [0, d].
  - 범위: 방식 P·P_od·P_q × L ∈ {3, 5} × d ∈ {0, 1, 2} × 호스트 {1, 2} × 에폭 E ∈ {1, 2, 3, 4}.
  - ALLOW 전이마다 다음 성질을 확인한다.
    - N1_sync: h0 허용 시각 a ≥ τ이면 a − τ < L + d. 세 방식 모두.
    - N1_failclosed: a − τ ≤ Δ.
    - H5_h2_window(P_q만): h2 허용 시각 a에 대해 a − τ < L + d.
  - 반례가 있으면 최소 대본(가장 적은 틱, 호스트 1개)을 `counterexamples.csv`에 쓴다.
- **"bounded"**: 위 유한 범위 안의 전수 점검이다. 증명이 아니다(설계서 2절 "verify", 정리 없음).
- **재현 명령**: `python run.py --config config.yaml` (Python 3.10.11, 표준 라이브러리만, 의존성 0, 난수 없음).
- **예상 실행 시간**: 수십 분(단일 프로세스) `[추정]`. 시작·끝 시각은 `log.txt`에 기록용으로만 남긴다. 지표가 아니다(공통 규칙 5).
- **결정성**: 난수가 없다. 작업을 고정 순서로 한 프로세스에서 차례로 돌려 집계한다. 같은 명령은 같은 csv를 낸다.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` | 모형(Alg.2·Alg.3)·탐색·성질 점검·집계 |
| `config.yaml` | 설계서 8절 E07 행 범위 + Δ·ρ·예산(JSON 부분집합 YAML). 외부 데이터 없음 → sha256 대상 없음 |
| `env.txt` | `python --version`·`pip freeze`·OS·CPU·RAM·GPU 명령 출력 |
| `log.txt` | 실행 로그(행별 결과·게이트 분기 진단·자체 시험·총계) |
| `results.csv` | 행 = (방식, L, d, 호스트, E). 상태 수·전이 수·N1 최댓값·h2 구간 최댓값·성질별 반례 수·명시/곱 모드 τ 수 |
| `summary.csv` | 방식 × (L, d) 집계와 방식 전체 행 |
| `counterexamples.csv` | 세 방식의 반례 최소 대본. 반례가 없으면 머리행만 있다 |
| `selftest.csv`, `selftest_counterexamples.csv` | 점검기 자체 시험. 일부러 망가뜨린 변형 2개가 반례를 내는지 본다. 설계서 지표가 아니다 |
| `stdout_full.txt`, `stderr_full.txt` | 본 실행의 표준 출력·오류 원본(끝 줄 = 종료 코드) |
| `failed_attempt1/` | 1차 시도 산출물(실패, 그대로 보존) |
| `aborted_2026-11-11/` | 2차 시도 산출물(실패·사용자 중단, 그대로 보존) |

## 구현 선택 (설계서가 정하지 않은 것 · 설계서와 B02 구현이 다른 것)

게이트 논리는 E02 `run.py`의 P 구현(`Sim.evaluate`의 `m == "P"` 분기, 412–423행)과 같은 꼴이다. 단, 코드는 복사하지 않고 설계서 4-3을 따라 새로 썼다. 같은 틱 안의 순서와 "조회 시점 상태로 응답"은 E02 README I-03·사전 등록 2절 32행에서 가져왔다. 아래 C-02–C-04·C-07은 **설계서와 B02 구현이 달라 설계서를 따른 곳**이다.

- **C-01 모형 범위**: 서버 1 · 도구 1 · 철회 1건(정의 h0)으로 둔다. 회피판 h2는 τ + 1부터 제공된다(B02 회피 시나리오, 사전 등록 55행). h2는 승인되지 않는다. 수정판 h′·APPROVE_DEF는 넣지 않았다. 승인은 격리된 정상 호출(N2)에만 영향을 주고 E07 성질(N1·h2 구간)과 무관하다. 서버는 철회된 h0을 계속 줄 수 있다(5절 위협 모델). 그래서 τ 뒤에도 매 틱 h0·h2 호출을 모두 허용한다.
- **C-02 k\*(t)**: 설계서 4-2·4-3대로 ⌊(t − d)/L⌋를 쓴다. t < d이면 −1이 되어 요구가 없다. B02 I-06은 t < d일 때 cert_0을 요구했다. 다르다 → 설계서를 따른다.
- **C-03 보류 호출 재평가 시각**: Alg.3 입력 t를 재평가하는 시각(현재)으로 쓴다. B02 I-06은 호출 시각의 k\*(t)를 썼다. 다르다 → 설계서를 따른다(더 엄격하다).
- **C-04 조회 합치기**: Alg.2 `Fetch`는 "진행 중 조회 없음이면 보냄"이다. 그래서 주기 조회도 진행 중 조회가 있으면 보내지 않는다. B02 I-07은 주기 조회를 합치기에서 뺐다. 다르다 → 설계서를 따른다.
- **C-05 Δ**: 설계서 E07 행이 Δ를 정하지 않았다. B02 6절 규칙(Δ = L + 격자 최대 d)을 옮겨 Δ = L + 2로 둔다(L = 3 → 5, L = 5 → 7).
- **C-06 ρ**: 설계서 E07 행이 ρ를 정하지 않았다. 가장 작은 정수 ρ = 1틱으로 둔다(B02는 L = 300에 ρ = 30). 재확인(recheck) = Fetch(latest) 후 보류 호출을 재평가한다(4-2 3단계 "ρ마다 다시 조회").
- **C-07 fail-closed 시각**: Alg.3 1행(t − t0 > Δ → REJECT)대로 처리한다. t − t0 > Δ가 되는 첫 틱 시작에 거부한다. 보류가 정확히 Δ인 호출은 허용될 수 있다. B02(I-03)는 t0 + Δ 틱 끝에 거부했다. 한 틱 차이다 → 설계서를 따른다.
- **C-08 같은 틱 순서**: (보류 시간 초과) → 철회 기록 → 에폭 서명 → 인증서 도착·재평가 → 주기 조회 → 격리 재확인 → 새 호출. 철회가 서명보다 먼저다(B02 I-03). 그래서 cert_k에 철회가 들어갈 조건은 τ ≤ kL이다. 레지스트리는 송신 시각 s의 최신 인증서 cert_⌊s/L⌋로 응답한다. δ = 0이면 같은 틱에 도착해 바로 재평가한다(B02 힙 처리와 같다). 호스트당 틱마다 호출은 최대 1건이다(B02 I-04: 간격 ≥ 1).
- **C-09 방식 정의**:
  - P = 주기형(kL마다 Fetch) + Alg.3.
  - P_od = 주기 조회 없음. Alg.3이 성숙 조건으로 DEFER할 때만 Fetch.
  - P_q = P + τ에 QUARANTINE_TOOL을 함께 발행한다(E06 행). 격리된 도구의 미승인 해시는 DEFER하고 ρ 뒤 재확인한다.
- **C-10 지평 뒤 처리**: t ≥ T = E·L이면 새 호출과 주기 조회가 없다. 레지스트리는 계속 서명한다. 모든 호스트가 조용해질 때까지 진행한다. 조용함 = 진행 중 조회 없음 ∧ 보류 없음 ∧ 재확인 예약 없음.
- **C-11 호스트 2개 계산(곱 구성)**: 이 모형에서 호스트는 변하는 상태를 공유하지 않는다. 레지스트리 상태는 τ와 t의 함수다. 그래서 틱 t의 2-호스트 층은 1-호스트 층의 곱 A_t × A_t와 정확히 같다. 상태 수 = Σ_t |A_t|², 전이 수 = Σ_t (Σ_s b(s))², 위반 수 = Σ_t 2·V(t)·Σ_s b(s)로 센다.
  - 곱 예측이 τ당 2,000,000 상태 이하인 칸은 2-호스트를 명시적으로 따로 펼친다. 상태·전이·종료·위반 수·첫 위반 틱·구간 최댓값이 모두 같아야 한다. 하나라도 다르면 `AssertionError`로 실행이 실패한다.
  - 예산을 넘는 칸(주로 P_q, L = 5)은 곱 계산만 한다. 1-호스트 P_q 층이 틱당 최대 약 1,500 상태라 명시 2-호스트는 τ당 약 10^7 상태가 된다(스모크 측정, 수치 폐기).
  - 칸별로 어느 모드였는지는 `results.csv`의 `tau_explicit`·`tau_product_only` 열에 있다.
- **C-12 최소 대본**: 너비 우선이라 가장 이른 틱의 위반을 찾는다. 위반 호스트만 있으면 되므로 호스트 1개로 뽑는다.
- **C-13 "탐색 상태 수"**: (설정, τ)마다 틱별 서로 다른 전역 상태 수의 합이다. 상태는 틱에 묶여 있다. 마지막 조용한 층도 센다.
- **C-14 점검기 자체 시험(설계서 지표 아님)**: 일부러 틀린 변형 두 개가 반례를 내는지 확인한다. 공허한 점검이 아님을 보이려는 것이다.
  - `P_od_lag1`: k\* − 1, 한 에폭 느슨하게.
  - `P_od_nomat`: 성숙 조건 제거.
  - 결과는 `selftest*.csv`에 있고 판정에 쓰지 않는다. 스모크에서 P에 k\* − 1을 건 변형은 동기 칸에서 반례가 없었다. 주기 조회만으로도 L + d 안에 들어오기 때문이다. 그래서 P_od 변형으로 바꿨다(스모크 뒤 코드 변경).
- **C-15 N1_failclosed의 성격**: 설계서 E07 행의 지연 범위는 δ ∈ [0, d](동기)뿐이다. 그래서 Δ ≥ L + d인 이 범위에서 N1 ≤ Δ는 N1 < L + d에 포함된다. 지연 위반(δ > d)에서의 fail-closed는 이 실행이 점검하지 않는다 → 설계 변경 요청(대장 비고).
- **C-16 실행 방식(3차 시도에서 바꿈)**: (설정, τ)마다 작업 1개를 만들고 한 프로세스에서 고정 순서로 차례로 돌린다. 2차 시도의 `multiprocessing.Pool(13)`은 Windows 자식 프로세스 생성에서 `PermissionError [WinError 5]`(DuplicateHandle)로 실패했다. 모형·성질·집계 코드는 2차 시도 `run.py`와 같다. 바뀐 줄은 Pool 생성·`imap`·`close/join` 세 곳뿐이다(아래 시도 기록).

## 스모크·변경 기록

- 스모크(임시 폴더, 축소 범위, 수치 폐기) 뒤 바꾼 것:
  1. 콘솔 cp949 인코딩 오류 → stdout을 UTF-8로 재설정.
  2. 자체 시험 변형을 `P_lag1` → `P_od_lag1`로 교체(C-14).
  3. 2-호스트 P_q의 상태 폭증 → 곱 구성 + 예산 내 명시 대조로 바꿈(C-11).
  4. 병렬화.

## 시도 기록 (실패한 시도도 기록이다 — 파일을 지우지 않았다)

| 시도 | 날짜 | run.py sha256[:12] | 폴더 | 결과 |
|---|---|---|---|---|
| 1차 | 2026-11-11 | 2a5b2d23a66e | `failed_attempt1/` | **실패**. 본 탐색(P·P_od·P_q)은 끝까지 돌았다. 자체 시험 첫 변형(`P_od_lag1`)에서 반례 행을 만들다 `TypeError: 'int' object is not subscriptable`(run.py 405행 `st["first"][p][0]`)로 종료했다(`failed_attempt1/stderr_full.txt`). 그래서 `selftest*.csv`가 머리행뿐이다. 이 시도의 수치는 쓰지 않는다 |
| 2차 | 2026-11-11 | c4a395d47d77 | `aborted_2026-11-11/` | **실패 후 사용자 중단**. 405행을 `st["first"][p]`로 고쳤다. P·P_od는 끝까지 돌았다(`aborted_2026-11-11/log.txt`). P_q 단계에서 `multiprocessing` 자식 프로세스가 `PermissionError [WinError 5]`(DuplicateHandle)로 실패했다(`aborted_2026-11-11/stderr_full.txt`). 결과 csv는 쓰이지 않았다. 저자 지시로 2026-11-11에 중단했다 |
| 3차 | 2026-11-12 | (log.txt 2행) | 이 폴더 최상위 | 본 실행. 2차 `run.py`에서 병렬만 걷어 냈다(C-16). 결과는 이 폴더의 csv와 `log.txt` |

- 저자 지시문은 "1차 시도 = PermissionError"라고 적었다. 남은 파일로 보면 PermissionError는 2차 시도(`aborted_2026-11-11/stderr_full.txt`)에 있다. 1차 시도의 오류는 TypeError다(`failed_attempt1/stderr_full.txt`). 이 README는 파일을 따른다.
