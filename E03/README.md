# E03 — Baseline simulation (main paper, Section V-B)

Run E03 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Refers to development runs that are not released**: E02. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `verdict.json`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E03 — 셈법·기준선 강도 민감도 (B02 판정 격자 × 시드 1–200)

- **설계서**: `02_설계.md` v1(확정 2026-11-11, 결정 : N3 두 셈법 모두 보고 · 둘 다 성립하는 칸만 주장 · P_sig 병기 / : (a′)(b⁺) 추가). 8절 계획표 E03 행 · 7절(지표·시드·부트스트랩·판정 규칙·불변식) · 6절(기준선) · 2절 H1–H3 · 9절 반론 ①–③. 지표·격자·문턱 정의는 `01_B02_사전등록.md`(2026-11-11 등록판) 4–6절 그대로.
- **무엇을**: 이산 사건 시뮬레이션(논리 정수 틱만). 방식 9개 — P · P_sig · (a) · (a′)=`a_cache` · (b) · (b⁺)=`b_plus` · (c1) · (c2) · (d) — × B02 판정 격자 16칸(G01–G16, B02와 같은 번호) × 시드 1–200 = 28,800회. N3-full · N3-core · N3-min 동시 산출. N2·N3 시드 단위 부트스트랩 95% CI(재표집 10,000, 난수 시드 20261111).
- **출발 코드**: `../E02/run.py`(sha256 41fcaa33312a…fb18)와 `config.yaml`(5eefa3151126…4407)을 복사해 확장. B02 방식(P·a·b·c1·c2·d)의 시뮬레이터 경로는 바꾸지 않았고 새 방식은 별도 분기로 넣었다.
- **재현 명령**: `python run.py --config config.yaml` (Python 3.10.11. 시뮬레이션은 표준 라이브러리만, 부트스트랩은 이미 설치된 numpy 2.2.6 — 설치한 것 없음)
- **예상 실행 시간**: 수 분(병렬 14 프로세스). 시작·끝 시각은 `log.txt`에 기록용으로만 있고 어떤 지표·판정에도 쓰지 않는다(공통 규칙 5).
- **결정성**: 스모크(시드 1–32, 임시 폴더)를 같은 명령으로 두 번 돌려 출력 8개 파일이 해시 단위로 같았다.

## 회귀 점검 (설계서 7절, 허용 오차 0)

- 1단계로 B02 방식 × 시드 1–30(2,880회)만 돌려 `../E02/results.csv`의 grid 행과 행 단위로 바이트 대조한다. 다르면 2단계를 돌리지 않고 멈춘다.
- 결과: **PASS** — 2,880/2,880행 바이트 동일, 블록 sha256 양쪽 282556e3…872c (`log.txt`, 행별 `regression.csv`). B02 results.csv sha256 7501211054b9…af6e를 실행 전에 확인했다.
- `results.csv`는 B02와 같은 열·형식이다(새 열은 `results_extra.csv`에 따로 둠 — 바이트 대조를 지키려고).

## 결과 (수치 출처: `verdict.json` · `verdict.md` · `summary.csv` · `compare.csv`)

- 계획표 판정(`verdict.json` plan_row_verdict): **성공(a·a_cache·b·b_plus) + 약화 신호(c 3칸)**. Stop 신호 없음.
- N3-core 기준으로 (c)가 S인 칸: G02 · G05 · G06 (`verdict.json` weakening_cells_S_under_N3core). (d)는 없음.
- 불변식 137건 위반 0 · 시도 실패 0 · 결측 0.
- 자세한 칸 × 방식 표, N2 CI, N3 CI, P_sig 대비 표, H1·H2 점검은 `verdict.md` ①–⑦.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` | 시뮬레이터(B02 복사 + 새 방식 분기) · 회귀 점검 · 집계 · 부트스트랩 · 판정 · `verdict.md` 생성 |
| `config.yaml` | 설계서·B02 고정값, 시드 1–200, 부트스트랩 설정, 회귀 입력 경로·sha256 (JSON 부분집합 YAML) |
| `env.txt` | `python --version` · `pip freeze` · OS · CPU · RAM · GPU 명령 출력 |
| `log.txt` | 실행 로그(sha256, 회귀 점검, 판정 요약) |
| `results.csv` | 행 = (칸, 방식, 시드) 1회. B02와 같은 50열. 28,800행 |
| `results_extra.csv` | 같은 키의 추가 원값: v_toolsig_init · n3_full_count · n3_core_count · n3_min_count |
| `summary.csv` | 칸 × 방식 집계(시드 1–200 합산): N1(최댓값·사건 p50·p95·평균) · N2(+부분) · N3_full · N3_core · N3_min · 구성 요소 |
| `ci.csv` | 칸 × 방식 N2 · N3_full · N3_core 점 추정과 95% CI |
| `compare.csv` | 칸 × 기준선 × {대 P, 대 P_sig}: N2 차이 CI · N3 상대 차이 CI(두 셈법) · 주장 가능 표시 |
| `verdict.csv` | 칸 × 기준선 × 셈법: N1·N2·N3, 제안 값, 나쁨 표시, S_B |
| `verdict.json` | 계획표 판정 · 약화 칸 · Stop 기준선 · ¬S 칸 수 · H1–H3 점검 · 회귀 · 불변식 |
| `invariants.csv` | 설계서 7절 불변식 137건 |
| `regression.csv` | 회귀 점검 2,880행 바이트 동일 여부 |
| `fig_n3_ratio.csv` | pgfplots용: 칸 × 기준선 N3 비(B/P) full · core · min |
| `verdict.md` | run.py가 CSV 값으로 생성한 판정 보고(손으로 적은 수치 없음) |

## 구현 선택 (설계서에 없는 세부 — 결과 해석 때 확인할 것)

B02 README의 I-01–I-19는 그대로 유지한다. 아래는 E03에서 새로 정한 것이다.

- **E-01 (a′) `a_cache`**(6절: (a) + 응답 캐시, 최대 나이 L): 키 = 정의 해시. 호스트마다 캐시. 캐시 나이는 응답 **수신 시각**부터 잰다(MCPS 8.9, B02 I-10과 같은 기준). 나이 ≤ L이면 캐시 값으로 바로 허용·차단, 아니면 보류하고 조회. 같은 (호스트, 정의)의 진행 중 조회는 1건으로 묶고, 응답 1건(검증 1회)으로 기다리던 호출을 모두 판정한다(강한 쪽 선택, 6절 공정 규칙). 철회 응답도 같은 최대 나이 L로 캐시한다. 응답 내용은 조회 송신 시각의 R 상태(B02 2절 32행).
- **E-02 (b⁺) `b_plus`**(6절: 새 timestamp를 snapshot·targets 도착 뒤에만 신뢰): 새 timestamp 판을 받으면 신뢰 상태는 그대로 두고 snapshot → targets를 받는다. targets가 도착하면 그 주기의 timestamp·targets를 한꺼번에 신뢰한다(신뢰 중인 판보다 새것일 때만). 중간 도착 시점에는 보류 재평가를 하지 않는다(상태가 바뀌지 않았으므로). 그 밖은 (b)와 같다.
- **E-03 P_sig**(6절: P + 저자 도구 서명 검증, (c)와 같은 규칙으로 셈): 게이트가 성숙 조건을 통과한 호출을 판정할 때, 호스트마다 처음 보는 정의 1개당 서명 검증 1회(`v_toolsig`). 키 = 정의(저자 키 세대 개념 없음). 판정·N1·N2는 P와 같다. P_sig는 기준선이 아니라 제안의 변형이라 계획표 판정(대 P)에는 쓰지 않고 `compare.csv` versus = P_sig 행과 `verdict.md` ⑥에만 쓴다.
- **E-04 N3-core**(7절: N3-full − v_toolsig − 데우기 뒤 초기 정의 첫 확인분): v_toolsig는 이미 데우기 뒤 초기 정의 첫 확인분을 포함한다(B02 I-13). 그래서 N3-core = N3-full − v_toolsig로 계산하고 두 번 빼지 않는다. 포함분은 `v_toolsig_init`(results_extra.csv, summary `v_toolsig_init_per1000`)로 따로 보인다. v_toolsig가 없는 방식은 N3-core = N3-full.
- **E-05 N3-min**(7절 보조, 판정 미사용; 재현.md A-1·A-2 방식): 데우기 뒤 송신된 **예정 주기 조회**만 센 최소치. 주기당 P·P_sig 1 + 1, (b)(b⁺) 3 + 3, (c1)(c2)(d) 1 + 1. (a)는 호출마다 1 + 1(주기 없음, 이것이 하한). **(a′)는 해당 없음(빈 칸)** — 주기 일정이 없고 조회 수가 응답 지연에 달려 지연 없는 하한이 정의되지 않는다. 스모크에서 0지연 탐욕 계산을 시험했더니 실제 N3보다 커서(하한이 아님) 본 실행 전에 뺐다.
- **E-06 부트스트랩**(7절): 단위 = 시드. `random.Random(20261111)`으로 재표집 10,000회 × 200 시드 번호를 뽑아 개수 행렬을 만들고 모든 칸·방식에 같은 행렬을 쓴다(공통 난수 → 짝지은 비교). 합은 정수 행렬곱(numpy int64)이라 정확하다. 비율은 재표집별 합의 비(N2 = Σ오차단/Σ정상, N3 = 1000·Σ카운트/Σ호출). CI = 백분위 2.5·97.5(`numpy.percentile` 기본 선형 보간).
- **E-07 "낫다" 판정**(7절): N2는 (N2_B − N2_P)의 CI 하한 > 0.01, N3는 (N3_B/N3_P − 1)의 CI 하한 > 0.10. 계획표의 S·¬S는 B02 6절의 점 추정 정의 그대로(대 P). 두 규칙을 따로 보고한다.
- **E-08 계획표 판정 코드**: 성공 = N3-core에서 (a)(a′)(b)(b⁺) 각각 16칸 모두 ¬S. 약화 신호 = 어느 기준선((c) = c1 ∨ c2, (d) 포함)이든 N3-core 기준 S인 칸. Stop 신호 = 한 기준선이 N3-full·N3-core 둘 다에서 16칸 모두 S. (c)는 B02 6절처럼 칸마다 (c1) ∨ (c2).
- **E-09 불변식**(7절): 동기 칸(p_late = 0)에서 P·P_sig N1 < L + d · (a) N1 ≤ d · (c1)(d) 밖 방식 철회 기인 오차단 0 · 회귀 점검 일치. P_od·P_q는 이 실행에 없어 점검 대상이 아니다.
- **E-10 범위**: 계획표 행대로 판정 격자만 돈다. B02의 스윕·회피 시나리오는 이 실행에 없다(E04–E06 몫).
- **E-11 출력 분리**: B02 바이트 대조를 지키려고 `results.csv`는 B02 열 그대로, 새 원값은 `results_extra.csv`.

## 실패 · 재실행 · 변경

- 본 실행 1회, 결측 0, 같은 시드 재시도 0.
- 스모크(시드 1–32, 임시 폴더, 수치 폐기) 3회. 1차 뒤 E-05의 (a′) N3-min 계산을 뺐다(하한이 아니었음). 그 뒤 run.py 변경 없음(본 실행 sha256 0f9901bc96aa…, `log.txt`).
- 설계서 변경 요청: 없음.

## 한계

- 같은 PC에서만 돌렸다. 재현 검증 전이다(대장 "미실시").
- (a′)의 캐시는 수신 시각 기준 최대 나이 L이라, 지연 위반 칸에서는 응답 내용이 L + δ만큼 묵을 수 있다(그래서 N1이 Δ를 넘는 칸이 있다 — `verdict.md` ② 차이 출처).
