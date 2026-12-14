# E32 — Post hoc sensitivity analysis, added after the results of E29 were seen

Run E32 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml` (reads `../E29/`).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E29/`.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E32 — E29 끝 구간 효과 사후 민감도 분석 (에폭 인증서 1개 추가)

- **성격**: E29 결과를 본 뒤 추가한 **사후 민감도 분석**이다. 사전 등록 분석이 아니다. 판정을 내지 않는다. H11 등록 판정(성립)은 E29 값 그대로다.
- **근거(이것만)**: `01_B08a_사후민감도.md` v1(등록 커밋 61a8cad7) 0절 · 2절 변경 1 · 3절 · 4절(4-1 V-1–V-6 · 4-2 표 J-1 · J-2 · E32-diff · 4-3 분류) · 끝 "결정 결과". `02_설계.md` 변경로그 2026-12-09 "8절 · 사후 분석" 행. 기준 실행 `../E29/`(읽기만 함. `재현.md`는 열지도 고치지도 않았다). `실험/[withheld run]/`은 열지도 검색하지도 않았다. (비공개 기록)도 열지 않았다.
- **무엇을**: E29 부 S 전체 = 9칸 × 14방식 × 시드 1–200 = 25,200회를 (사슬형 서명 루프 · 주기 조회 루프 경계 `while k * L < T` → `while k * L < T + L`, 에폭 20 = 틱 6000 추가)만 바꿔 재실행. 그 밖의 칸 · 시드 · 방식 · 상수 · 작업 부하 · 지표 · 부트스트랩 · ε2 · ε3 · 비교 문장 규칙은 E29와 같다.
- **재현 명령(한 줄)**: `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml` (이 폴더에서. Python 3.10.11 + numpy 2.2.6, 설치 0 · 네트워크 0. `../E29/`의 `sims/sim_e029.py` · `config.yaml` · `results.csv` · `summary.csv` · `compare_EF.csv`가 있어야 한다 — sha256은 `config.yaml` `inputs`)
- **예상 실행 시간**: 이 PC에서 약 3분(본 실행 13:44:28–13:47:17). 시각은 기록용, 지표에 쓰지 않는다.
- **비용**: 0원. LLM 0 · 설치 0 · 네트워크 0.

## 복사한 것과 바꾼 줄

| 파일 | 출처 | 바꾼 것 | sha256 |
|---|---|---|---|
| `sims/sim_e032.py` | `../E29/sims/sim_e029.py` (e500d1750b2f…) | 374 · 379행 두 줄만(`# E32 (B08a change 1)` 표시). diff = `sims/sim_e032_vs_sim_e029.diff` | 5949424891ccf4125fcc21ac7f17ebecda97739c9b99bd0637c270a39e17ae6f |
| `sims/sim_e018.py` | `../E29/sims/sim_e018.py` | 없음(I-1 기준) | ed655ae050f3… |
| `code/canon.py` | `../E29/code/canon.py` | 없음(E29와 같이 `ObsSim.cbytes`에 건다) | bbfa4ff7… |
| `run.py` | `../E29/run.py` (88caf8f9c59b…) 일부 복사 | 부 S 실행 · 행 형식 · 요약 · 부트스트랩 · EF 짝 비교 · 불변식 I-1–I-6 코드는 그대로 옮김. 뺀 것: P0-2 · R1 · R2 · 부 Q · R3 · table_nd · H8–H11 판정. 더한 것: V-1 · V-2 · V-3 · V-5 점검, 표 J-1 · J-2 · E32-diff, 4-3 분류, H11 식 적용 관측(`observation.json`) | 02c706cbf251df05ea692d882ea59d1e4bc33a30adea659e12958347848e8a72 |
| `config.yaml` | `../E29/config.yaml`에서 생성 | seeds · workload · consts · cells · methods · i4_methods · bootstrap · eps2 · eps3 값 그대로 복사. files(sim_e032) · inputs(E29 기준 파일) · 표 · 분류 설정 추가. r1 · r2 · part_q · p0_2 · p0_4 제외 | 48bb9dc1471a089df660c83aca2cde8b5ef6fad1bd0181ce033b855ba2461200 |

## 구현 선택 (등록이 정하지 않은 세부 — 본 실행 전에 정했다)

- **하네스 인자 확인(등록 3절 `[확인 필요]`)**: E29 run.py에는 `--skip-q`(스모크 전용)가 있었다. 이 run.py는 부 Q · R1 · R2 · R3 코드를 아예 넣지 않았다(인자로 건너뛰지 않음). 그래서 `--skip-q`가 없다.
- **유효성**: valid = V-1 ∧ V-2 ∧ V-3 ∧ V-4 ∧ V-5 ∧ 전체 시드 실행. V-6은 별도 프로세스 재실행(아래).
- **V-1**: 실행 때 두 파일을 줄 단위 바이트 대조. 줄 수 같음 ∧ 다른 줄 = [374, 379] ∧ 그 줄이 `while k * L < T:` → `while k * L < T + L: … # E32 (B08a change 1)`.
- **V-2 · V-3**: E29 `results.csv`와 (칸, 방식, 시드) 키로 맞춤. V-2 = `calls` · `ev_calls` · `revoked_calls` 문자열 같음(25,200행). V-3 = (c1) · (c2) · (d) 행 전체 줄 바이트 같음(5,400행). 머리줄 같음도 확인. 어긋난 행 목록 = `v23_mismatch.csv`(이번 실행은 머리줄만, 0행).
- **V-4**: E29 코드 그대로 I-1–I-6(I-4는 EF 바탕 8방식, B08a 5절). P0-2(add_evasion 문자열 대조)는 V-4 범위 밖이라 다시 하지 않았다 → 점검 수 226(E29는 P0-2 포함 227).
- **표 J-1**: 주 칸 6 × 6방식. E29 값은 `../E29/compare_EF.csv`(N2_nq 행) · `summary.csv`(P_fix N2_nq)에서 문자열 그대로 옮김. E32 값은 이 폴더 `compare_EF.csv` · `summary.csv`.
- **표 J-2**: 6방식 × **9칸 전부**(등록 4-2가 칸 범위를 적지 않아 E32-diff와 같은 범위로 둠) × 11지표 E29 · E32 나란히.
- **표 E32-diff**: `summary.csv` 지표 열 전부(cell · kind · nd · offset · r · method를 뺀 44열) × 9칸 × 14방식 = 5,544행. `changed` = 문자열이 다르면 1. 차이 = E32 − E29(둘 다 수일 때).
- **분류(4-3)**: EF_M2mr · EF_M2ma × 주 칸 6. Δ = `compare_EF.csv` N2_nq `point_method_minus_EF`. Δ(E32) ≤ 0.5 · Δ(E29)이면 confirmed. 모두 confirmed면 "확인", 모두 아니면 "불확인", 섞이면 "혼재".
- **H11 식 적용**: |N2_nq(변형) − N2_nq(EF)| > ε2를 E32 값에 적용해 "would exceed / would not exceed eps2"로만 적는다(`observation.json`). 성립 · 기각을 쓰지 않는다.
- **인터프리터**: E29와 같은 시스템 Python 3.10.11(`<home>\AppData\Local\Programs\Python\Python310\python.exe`, numpy 2.2.6 기설치). E08 venv는 쓰지 않았다(E29 env.txt와 같게 하려는 것).
- **스모크**: 임시 폴더 `E32_smoke/`(시드 1–3). 코드 경로만 확인했고 수치는 버렸다. 스모크와 본 실행 사이에 `run.py` · `config.yaml` · `sims/`를 바꾸지 않았다(sha256은 `log.txt` 머리줄).

## 실행 기록

- 본 실행: 2026-12-09 13:44:28–13:47:17 KST(`log.txt`). 종료 코드 0. `stderr_run.txt` 0바이트. 표준 출력 = `stdout_run.txt`(= `log.txt`).
- 회계: 부 S 계획 25,200 → 완료 25,200 · 첫 시도 실패 0 · 재시도 0 · 결측 0 · 제외 0(`log.txt` "results.csv rows" 줄, `observation.json` accounting).
- **V-6 결정성**: 같은 명령을 새 프로세스에서 임시 폴더 `E32_det/`로 한 번 더 돌려 출력 10개(csv 9 · json 1)의 sha256을 대조 — 10/10 같음(`v6_determinism.txt`). 독립 재현은 재현 검증자 몫(B08a 6절).

## 결과 (수치 출처: `log.txt` · `observation.json` · `table_J1.csv` · `table_J2.csv` · `table_E032_diff.csv` · `compare_EF.csv` — 모두 run.py 계산)

- **유효**(`observation.json` valid = true): V-1 PASS(다른 줄 [374, 379]) · V-2 PASS 25,200/25,200 · V-3 PASS 5,400/5,400 · V-4 PASS(226건 위반 0) · V-5 PASS(결측 0) · V-6 10/10 같음.
- **분류(4-3, 관측)**: `observation.json` classification_overall = "end-of-horizon effect confirmed"(EF_M2mr · EF_M2ma × 주 6칸 12건 모두 confirmed).
- 표 J-1 · J-2 · E32-diff는 파일 그대로 본다. E32-diff 바뀐 행 673/5,544.
- 판정 아님. 원고 수치는 재현 판정(B08a 6절)을 통과한 뒤에만 쓴다.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` · `config.yaml` | 실행 코드 · 설정 |
| `sims/sim_e032.py` · `sims/sim_e032_vs_sim_e029.diff` · `sims/sim_e018.py` · `code/canon.py` | 시뮬레이터( 판) · diff · I-1 기준 원본 · JCS |
| `results.csv` | 행 = 부 S 1회 실행(칸 × 방식 × 시드), 25,200행. 열은 E29와 같음 |
| `summary.csv` · `ci.csv` · `compare_EF.csv` · `invariants.csv` | E29와 같은 코드의 집계 · CI · EF 짝 비교 · 불변식 |
| `table_J1.csv` · `table_J2.csv` · `table_E032_diff.csv` | B08a 4-2절 표 |
| `observation.json` | 유효성 · V 점검 · 4-3 분류 · H11 식 적용 관측 · 회계 |
| `v23_mismatch.csv` · `v6_determinism.txt` | V-2 · V-3 어긋난 행(0행) · V-6 sha256 대조 |
| `env.txt` · `log.txt` · `stdout_run.txt` · `stderr_run.txt` | 환경 · 실행 로그 |
