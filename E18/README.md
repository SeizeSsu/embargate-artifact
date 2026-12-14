# E18 — Chained simulation: main evaluation and implementation runs

Run E18 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): implementation part first: `cd impl && PYTHONUTF8=1 ../../E08/_env/venv/Scripts/python.exe -B jobs.py --workers 10`, then `python -B run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E04b/`, `../E08/`, `../E08d/`, `../E11b/`, `../E13/`, `../E14/`, `../E15/`, `../E16/`.
- **Refers to development runs that are not released**: E02, E12. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E18 — 사슬형 주 평가: 시뮬레이터 + 구현, 누적형과 나란히 (B06 지적 10 · 12 카운트)

- **근거(이것만)**: `01_B06_사전등록.md` v1.2(커밋 e04f33e1) 0절 공통 규칙 · 2절 E18 전부. 설계서 `02_설계.md` 2절(H1–H3) · 7절. 출발 코드 `E16/sims/sim_e016.py` · `E14/run.py` · `E15/`(run.py · jobs.py · code/freshgate · sims). 원 폴더는 읽기만 했다.
- **무엇을**: 부 S 사슬형 시뮬레이터(순차 지연) 48칸 × {P_fix, (e)} × 시드 1–200 + 18칸 × P × 1–200 = 22,800 · 부 C 누적형(= V3 재실행, CRN 끔) 19,200 · 부 X CRN 48칸 × {P_fix, (e)} × 1–200 × {누적, 사슬} = 38,400 · 부 I 구현(E15 하네스 direct) 48칸 × {P_fix, (e)} × 시드 1–30 = 2,880 · 회귀 V2 420(+ V3 = 부 C 19,200). 시뮬레이션 합계 80,820회 + 구현 2,880회.
- **재현 명령(두 줄, 순서대로)**:
  1. `cd impl && PYTHONUTF8=1 ../../E08/_env/venv/Scripts/python.exe -B jobs.py --workers 10` (부 I, `impl/parts/`)
  2. `python -B run.py --config config.yaml` (시스템 Python 3.10.11 + numpy 2.2.6; 나머지 전부와 대조·집계)
- **예상 실행 시간**: 부 I 약 2분, 본 실행 약 17분(14 프로세스). 등록서 12절 추정 45분–1시간 50분 안. 벽시계 값은 기록용이고 어떤 지표·판정에도 쓰지 않는다.
- **환경**: `env.txt`(명령 출력 그대로). 설치 0 · 네트워크 0 · LLM 0 · 비용 0. 구현 쪽은 E08 venv(cryptography 포함)를 실행만 했다.

## 실행 전 점검 P0 (등록서 0절 · 머리말 "열지 못한 것")

- `E15/code/freshgate/registry.py`를 열었다: 인증서 본문 155–160행 `{k, L, d, seq, dlog, prev}` + 서명, 범위 응답 `{certs: [...]}`(211–213행), CRL 162–165행 `{k, issued, expires, revoked}`. dlog 항목 = `{seq, kind, target, t_judged}`(117–118행). 등록서 2절 바이트 꼴 정의와 같다.
- `crypto.py` 24–34행: 서명 = base64(Ed25519 64바이트). venv에서 실제 서명 1건을 만들어 길이 88자를 확인했다. 해시 필드(`target` · `prev` · GENESIS) = 소문자 hex 64자.
- `harness.py` `run_direct`: 호스트마다 `HostLink` 1개, 게이트 `start()` 뒤 호출 일정. 허용 변경(링크 관찰 기록 · late_hi 정수 변환)은 판정 코드(core.py · e015.py) 밖에서 그대로 들어간다.
- 결론: 허용 변경은 모두 등록서 2절 범위 안에 들어갔다. 등록 변경 요청 없음.

## 복사한 것과 바꾼 줄 (모든 바꾼 줄에 `E18` 표시)

| 파일 | 출처 (sha256) | 바꾼 것 | 이 폴더 sha256 |
|---|---|---|---|
| `sims/sim_e018.py` | `E16/sims/sim_e016.py` (d8c18dc6abf1…) | 머리 주석 · `late_hi = int(late_max_mult·L)`, 정수 아니면 ValueError · CRN 선택지(`cp["crn"]`, `delay(h, lab)`, `_lab`, `_crn_delay`; 끄면 기존 경로) · cert/ecrl/범위 요청 송신 3곳에 라벨 · 관찰 하위 클래스 `ObsSim`(요청 종류·송신 틱·논리 바이트, 범위 요청 [송신, 적용] 틱, 도착 기록). diff `sims/sim_e018_vs_sim_e016.diff` | **ed655ae050f3acd310adff9ae832c8ff902be003019625a95bae2c8926806660** |
| `sims/cum_e018.py` | `E14/run.py` (4c687601aa8f…) | 머리 문서 문자열 · CRN 선택지(같은 함수) · cert/ecrl 송신 3곳 라벨 · 관찰 하위 클래스 `CumObsSim`. E14 드라이버는 돌지 않는다. diff `sims/cum_e018_vs_E014_run.diff` | d711445168760e7a98473410c68f50b38df99ed44b4adb26e999796946c722f5 |
| `code/canon.py` · `code/evlog.py` | `E15/code/freshgate/` | 없음(바이트 복사). JCS 길이 계산 · 구현 로그 지표 | bbfa4ff7… · 6b9125d7… (같음) |
| `impl/code/freshgate/link.py` | E15 (65f02d90…) | late_hi 정수 변환·멈춤 · 관찰 기록 `obs`(송신 틱, 종류, 도착 틱, 본문 바이트). 종류의 hold 여부는 게이트 콜백 기본 인자에서 읽는다(코드 변경 없음). diff `impl/link_py_vs_E015.diff` | 95fed40b… |
| `impl/code/freshgate/` 나머지 · `impl/code/simref*.py` · `impl/sims/*` | E15 | 없음(cmp 동일) | 같음 |
| `impl/run.py` | E15 (d81afd0a…) | 머리말 · `OBS_RES` 관찰 열 · direct 실행의 링크 관찰을 결과 열로 · 로그 문자열. 판정·대조 코드 그대로(sim_e014 대조 열은 진단만). diff `impl/run_py_vs_E015.diff` | 2bce8bb4… |
| `impl/jobs.py` | E15 (ccd1739a…) | 작업 목록 = direct × 48칸 · 집계 단계 없음 · log 머리줄. diff `impl/jobs_py_vs_E015.diff` | cd6ce666… |
| `impl/config.yaml` | 새로(E15 형식) | 48칸 · {P_fix, e} · 시드 1–30 · direct만 | 2968d4b7… |
| `run.py` · `config.yaml` | 새로 | 부 S · C · X · V1–V5 · 대조 · 집계 · 보고 생성 | 6ee7e61e… · d40969c3… |

**sim_e018 고정**: `sims/sim_e018.py`는 V1–V3를 통과한 판 그대로 고정한다. sha256 = `ed655ae050f3acd310adff9ae832c8ff902be003019625a95bae2c8926806660`. 본 실행 전후 같다(log.txt 머리줄). E22가 복사했다고 저자이 알린 sha256(ed655ae050f3…)과 같은 파일이다.

입력 sha256(본 실행 시작 때 대조, `log.txt`): E13 `results.csv` d984c9f825fe9bfff808605196d36d459a3831db57a2780ea7920ae11fb5d632 · E14 `results.csv` 1da88829bd6a73c413cd0e2bff71d03d3c71d22df0219aaea5d91cce2bab45f8 · E14 `config.yaml` dd930ad4… · E16 `results.csv` fcae2292… · E15 `results.csv` 7da1905f… · E03 `results.csv` c61134f3… · E11b `results.csv` 93c7faeb….

## 구현 선택 (등록서가 정하지 않은 세부 — 실행 전에 정했다)

- K-1 요청 수·논리 바이트: N3와 같은 셈으로 **송신 시각 ≥ 데우기(300)인 요청**과 그 응답만 센다. 1,000호출당 = 1000 × 합 ÷ 데우기 뒤 호출 수. 에폭당 = 바이트 합(10호스트 합) ÷ (실행 수 × 19에폭[kL ∈ [300, 6000)]). 종류: 주기 인증서(c=1) · 최신(보류) 인증서(c=2) · 범위(c=3) · CRL(c=4+5). 종류별 합 = q_total인지 `req_total_eq_q_total` 열로 확인했다(요청 기록이 있는 498행 모두 1; E13 읽기 18행은 기록 없음).
- K-2 catch-up 빈도·회복 길이·보류 셈은 모든 틱(데우기 포함)에서 센다. 회복 길이 = 범위 응답 적용 틱 − 요청 송신 틱(구현은 범위 응답 도착 틱 = 적용 틱).
- K-3 연쇄: 같은 호스트에서 다음 범위 요청이 앞 요청의 적용 틱에 보내졌으면 같은 연쇄. 연쇄 길이 = 첫 송신 → 마지막 적용.
- K-4 "catch-up 진행 중 보류된 호출" = 보류에 들어간 호출 중 [호출 틱, 최종 판정 틱]이 그 호스트의 [범위 송신, 적용] 구간과 겹치는 것(호출 단위로 1회). 그중 최종 REJECT timeout 수.
- K-5 (실행, 호스트) 분류: 호출별 (첫 판정, 최종 판정, 사유, 판정 틱)을 사슬·누적 사이에서 비교. 차이 틱 = 첫 판정이 다르면 호출 틱, 아니면 두 판정 틱 중 작은 쪽. 호스트의 첫 차이 틱을 사슬 쪽 범위 구간과 대조. 순차·CRN 두 모형 모두 낸다.
- K-6 사건 순서 예시: 순차 지연 모형, 칸 × 방식마다 |N1_run 차| 최대 실행(동률은 작은 시드) 1개, 호스트 = 두 모형 중 최대 지연 허용이 큰 쪽의 호스트. 차가 0인 칸은 예시 없음. `trace_examples.txt`.
- K-7 V2는 부 S와 별도 실행(420회, 등록서 회계와 같게). V3 재실행 = 부 C(바이트 열의 출처).
- K-8 기준선 판정 줄: 기준선 = (a) · (a′) · (c1) · (c2) · (d)(E03) · (b⁺) R-TUF(E11b `variant = rtuf`). B02 6절 S_B를 N3-full · N3-core 각각으로 계산, (c) = c1 ∨ c2. 판정 줄 B 집합 = {a, a′, b⁺, c, d}. H2 · H3 필드는 E03 `analyse()`와 같은 정의. 누적형 비교 열 = E13 `results.csv` P_fix.
- K-9 18칸 누적형 P는 E13 `results.csv`에서 읽는다(재실행 등록 없음 → 요청 수·바이트 열 없음).
- K-10 부트스트랩 행렬: `random.Random(20261111)` 10,000 × 200, 모든 비교 쌍에 같은 행렬(짝 재표집), numpy `percentile` 선형 보간.
- K-11 스모크: 임시 폴더 `E18_smoke/`(impl 3칸 × 시드 1–3, 본 파이프라인 시드 1–3). 코드 경로만 확인했고 수치는 버렸다. 스모크에 쓴 run.py는 본 실행 run.py와 바이트가 같다. sim_e018 · cum_e018 · impl 코드는 스모크 뒤 바꾸지 않았다.

## 실행 기록

- 부 I: 2026-11-21 14:14:37–14:16:15(기록용), 작업 48개 모두 rc 0, `driver_stderr.txt` 0바이트, 오류 0.
- 본 실행: 14:16:20–14:33:43(기록용), rc 0, `stderr_run.txt` 0바이트. 표준 출력 `stdout_run.txt`(= log.txt).
- 시도 실패 0 · 재시도 0 · 결측 0(모든 부). CRN 라벨 j ≥ 10^4 멈춤 0. `__pycache__` 없음.

## 결과 (수치 출처: `report.md` · `regression.csv` · `summary.csv` · `compare_chain_vs_cum.csv` · `baseline_lines.json` — 모두 run.py 계산)

- 하네스 확인: V1 · V2 · V3 · V4 · V5 모두 True(`regression.csv` 405행 전부 runs = runs_equal).
- 경보: 부 S · 부 I의 P_fix 칸 중 N1 > Δ 360 없음(`report.md` 첫 줄). 이전 변형 P(부 S, 18칸)는 D06m2에서 N1 468(`summary.csv` S_chain_sim_seq/D06m2/P) — P_fix가 아니므로 경보 대상 아님.
- 구현 대 시뮬레이터: 48칸 × 2방식 × 30시드에서 호출 8,553,096 중 8,553,096 일치, 카운트 차 0, 차이 있는 실행 0, 표시 칸 0(`summary.csv` I_impl 행 합).
- 칸 N1 최댓값(48칸): 사슬 시뮬 P_fix · (e) 348(G10m0.5) · 누적 348 · 구현(시드 1–30) 332.
- 나머지 표 · 비교 줄 · 기준선 판정 줄은 `report.md`.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `results.csv` | 행 = 1회 실행(부 S · C · X · I), 83,280행 |
| `summary.csv` | (그룹, 칸, 방식) 집계 516행: N1(최댓값·실행/사건 분위수) · N2(+분자·분모·사유) · N3 · 보류 · catch-up · 회복 · 연쇄 · 요청 수 · 바이트 · 구현 일치 |
| `agreement.csv` · `agreement_detail.csv` | 부 I 대 부 S 시드 1–30, 실행 단위 · 불일치 호출(0행) |
| `regression.csv` | V1–V5 |
| `compare_chain_vs_cum.csv` · `decomposition.csv` | 칸 × 방식 × 지연 모형 비교 줄(3단계) · (실행, 호스트) 분류 · Δ_순차 · Δ_CRN · 나머지 |
| `baseline_verdict.csv` · `baseline_compare.csv` · `baseline_lines.json` | 기준선 대비 판정 줄(사슬 P_fix와 누적 P_fix 나란히) |
| `fig_n1_for_s17.csv` | 17절 대조용 칸별 N1 최댓값 세 열(대조는 하지 않음) |
| `trace_examples.txt` | 사건 순서 예시(예시임) |
| `report.md` | 등록서 2절 보고 ①–⑧ 생성본 |
| `impl/parts/` · `impl/log.txt` · `impl_logs_sha256.txt` | 부 I 원 로그 묶음(jsonl.gz)과 sha256 |
| `env.txt` · `log.txt` · `stdout_run.txt` · `stderr_run.txt` | 환경 · 실행 로그 |
| `대장행.md` | 실험대장에 덧붙일 행(저자이 옮김) |

## 한계

- 같은 PC에서만 돌렸다. 재현 검증 전이다. 재현 판정 전에는 원고에 수치를 쓰지 않는다(등록서 0절).
- 누적형 바이트는 저자가 정한 비교용 인코딩이다(구현 없음).
- 구현 열은 시드 1–30뿐이다: "implementation runs: 48 cells × seeds 1–30; simulator: seeds 1–200".
