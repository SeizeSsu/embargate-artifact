# E36 — Large initial denylists (main paper, Section V-K)

Run E36 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): scripts are in `code/`; in order: `p0_checks.py`, `run_l.py --config config.yaml --out out/L`, `run_s.py ... --out out/S`, `run_o.py ... --out out/O`, `run_v.py ... --mode vs|vo|cmp --out out/V` (E08 venv for L, O and V-S/V-O; system Python with numpy for S and the V comparison). They read byte copies of E14/E18/E34 files from `../ref/` (paths in `config.yaml`); see "Run notes".
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Main output files**: `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E36 — 큰 철회 목록: 사슬형 인증서 대 (e) 서명 목록 (부 L · S · O · V)

- **근거**: `01_B10_사전등록.md` v1(등록 커밋 22cdfb1f) 전 절, 결정 (같은 파일 끝 "결정 기록", 결정 기록(비공개) ). 설계 요약 `02_설계.md` v1.6 끝 절. 실행 중 · 뒤 정정 ER36-1–5는 등록 파일 "정정" 절(본문 변경 없음).
- **무엇을**: 초기 철회 목록 |Rev_0| ∈ {0, 10^3, 10^4, 10^5}에서 사슬형(EpochFixGate P_fix · RC300 · RC300w)과 (e) 서명 목록(EcrlGate)의 응답 바이트 · 요청 · 검증 · 게이트 상태 · 장애 뒤 따라잡기를 논리 시계로 잰다.
  - 부 L: 레지스트리 인코더로 이력 K ∈ {20, 10^2, 10^3, 10^4, 10^5} · λ ∈ {0.2, 1, 10} · |Rev_0| 4값 · 누락 m의 바이트 · 저장 · 상태 · 교차점 계산(시뮬레이션 아님, 60행).
  - 부 S: sim_e018 48칸 × {P_fix, e} × |Rev_0| 4값 × {순차, CRN} × 시드 1–200 = 153,600회.
  - 부 O: E34 하네스 + 분할 장애(t_o = 750, k ∈ {1, 4, 12}) · 냉 재시작(C) · 체크포인트 재시작(W), 17 (조건, 방식) × 3칸(G15 · D06m2 · D16m2) × 시드 1–200 = 10,200회, 실행당 10호스트. |Rev_0| > 0 바이트는 4-4절 재인코딩.
  - 부 V: 구현에서 미리 넣는 항목을 실제로 만들어 대조 120회(V-S 90 · V-O 30).
- **실행 순서**: P0 → L(+ 결정성 점검 2차) → S → O → V-S → V-O → V 대조(등록 0절). 부끼리 동시에 돌지 않았다. 스모크 시험(S · O 시드 1–2, V 단건)은 본 실행 전 값을 버렸다.
- **실행 장소**: 동기화 폴더 밖 로컬 복사본 `<home>\p7_e036_local\`(`ref/` = 원 폴더 바이트 복사 64파일, 대조표 `local_copy_sha256.csv` 전부 일치; `run/` = 이 실행 코드 · 출력).
- **실행 시각**(log.txt, 시간 값은 지표 아님): L 01:55:32–01:57:22 · L 2차 01:58:26–02:01:07 · S 02:01:54–02:15:18 · O 02:15:46–02:37:24 · V-S 02:37:34–02:44:07 · V-O 02:44:07–02:47:39 · V 대조 02:47:39–02:47:42 (2026-12-11 KST). 본 실행 합계 약 52분(등록 추정 1.5–4.5시간 안).

## 재현 명령 (로컬 복사본 `run/`에서, 순서대로)

부 L · O · V-S · V-O는 E08 freeze와 같은 venv(`<home>\p7_e019_local\venv`, cryptography 50.0.2, numpy 없음), 부 S와 V 대조는 시스템 Python 3.10.11 + numpy 2.2.6. 모두 `PYTHONUTF8=1`. 코드는 `code/` 아래(이 폴더), `ref/`는 `../E18/` · `../E34/` · `../E14/config.yaml`의 바이트 복사본 자리.

1. `<venv>\python.exe -B p0_checks.py`
2. `<venv>\python.exe -B run_l.py --config config.yaml --out out/L` (결정성 점검: 같은 명령 `--out out/L_pass2_d36`)
3. `python -B run_s.py --config config.yaml --out out/S` (분석 analyse_s.py 자동 호출) · 보조 대조 1 `python -B d1_check.py <E18/summary.csv>`
4. `<venv>\python.exe -B run_o.py --config config.yaml --out out/O` (analyse_o.py 자동 호출)
5. `<venv>\python.exe -B run_v.py --config config.yaml --mode vs --out out/V` · `... --mode vo --out out/V` · `python -B run_v.py --config config.yaml --mode cmp --out out/V`

예상 시간(이 PC, 작업자 12): L 2분 · S 14분 · O 22분 · V 10분.

## 코드 sha256(앞 12자)

config.yaml 803b6748f302 · run_l.py 86a23088b004 · run_s.py 6300cf594e40 · run_o.py 78b693beb4db · run_v.py 260509ff090c · code/e036h.py c63cdf27a99f · code/prereg36.py 0b63dba820f7 · sims/sim_e036.py e72adf289362. 전체는 `manifest_sha256.csv`. 재사용 원본: sim_e018.py ed655ae0… · E18 run.py 6ee7e61e… · E34 run.py 046fd48e… · e034h.py 0338bf45…(실행 시 sha 대조, 각 log.txt 머리).

## P0 사전 점검 (`P0/p0_checks.txt`)

- P0-1 sim_e018.py sha256 일치. P0-2 dlog 키 [kind, seq, t_judged, target], kind = REVOKE_DEF, 서명 길이 88. P0-3 JCS 배열 덧셈 규칙 16/16 일치. P0-4 · P0-5 E034Link · RecoveringGate · EcrlGate 공동 구동 · RC300w 체크포인트 꼴 사용 가능, V-2 기준 = E18 구현 로그(스모크로 일치 확인). P0-6 venv freeze = E08 기록 72줄, 차이 0. P0-7 48칸 · 상수(Δ 360 · T 6000 · ρ 30 · 데우기 300, E14 L 300) 기록.

## 결과 요약 (값은 아래 파일에서 옮김)

- 유효성: 부 S `S/checks.csv` 7/7 ok · 부 O `O/checks.csv` 6/6 ok · 부 V `V/checks.csv` 11/11 ok · 부 L `L/L_checks.csv` 6/6 ok · 결정성 점검 L(`d36_L.csv` 4/4) · S · O 2차 바이트 일치.
- H15 = 성립(`S/verdicts.csv` 2행; `S/ratio.csv` ratio_bytes, |Rev_0| > 0 288행 최댓값 0.005948 = 순차 D16m4 |Rev_0| 10^3).
- H16 = 성립(`O/verdicts.csv` H16 행; 27군 모두 chain max < e min, 예: O12 D06m2 10^5 11846 < 6700222).
- H17 = 성립(`O/verdicts.csv` H17 행; 판정 실행 10,200, 위반 0; `O/summary.csv` N1_run_max 최댓값 G15 331 · D06m2 302 · D16m2 341).
- I-36-1: 부 S 115,200/115,200(42열) · V-S 투영 90/90 · V-O 투영 30/30.
- 주입 불성립 5% 초과: O1 · C1 · W1 D16m2 146–149/2,000(`O/verdicts.csv` 끝 행).

## 구현 선택 (결과에 영향 없는 세부)

- E36i-1 부 S의 |Rev_0| > 0 바이트: sim_e018 ObsSim 하위 클래스(sims/sim_e036.py)가 EC_0를 담은 응답 · (e) 목록 길이에 미리 넣는 항목의 정확한 JCS 길이(접두 합 PE · PH, 덧셈 규칙)를 더한다. 실행마다 4개 |Rev_0|를 같은 시드로 돌린다.
- E36i-2 부 O 재인코딩 표: (칸, 시드)마다 P_fix 인증서 · (e) 목록 길이를 |Rev_0|별로 실제 레지스트리(prereg36.py)로 만든다. |Rev_0| = 0 재인코딩이 측정값을 재현함을 O-reenc-0 102,000/102,000으로 확인.
- E36i-3 t_fresh = 장애 뒤 첫 낡은 구간이 t_e에서 시작하면 그 끝, 아니면 t_e. fresh_delay는 그 값 − t_e.
- E36i-4 부 V-S는 실행 중 harness.Registry · core.GateBase.verify_signed를 관찰용으로 감싼다(판정 경로 불변, V-2b 로그 전체 sha256 90/90 일치).
- E36i-5 common36.py: csv_text_rows는 S 시작 전, projection_sha는 S 실행 중 추가(부 S가 쓰는 함수는 바뀌지 않음; 부 S 결과는 R-36-S · 결정성 점검로 확인).
- E36i-6 V-O 체크포인트 파일(`run/out/V/_ckpt/`, 60개, 최대 6.7 MB)은 로컬에만, sha256은 `local_only_sha256.csv`.
- E36i-7 작업자 12(16 논리 코어), 실행은 논리 시계라 지표에 영향 없음.
- 정정 ER36-1–5(등록 파일 정정 절): 냉 합류 m = K + 1 · m* 정수 전수 탐색 · 부 L 키 key_seed 1 · d 60 · ver_bytes = 서명 뺀 본문 JCS 바이트 · 주입 성립 [해석] 오류.

## 출력 파일

- `config.yaml` · `code/`(실행 코드 14파일) · `env.txt` · `log.txt`(부별 로그 이어 붙임) · `console/`(표준 출력 · 오류, 오류 파일 전부 0바이트) · `manifest_sha256.csv` · `local_copy_sha256.csv` · `local_only_sha256.csv` · `d36_L.csv`
- `P0/p0_checks.txt`
- `L/`: L_table.csv(S10c) · L_catchup.csv · L_kstar.csv · L_checks.csv · log.txt, `L_pass2_d36/`(결정성 점검)
- `S/`: results.csv(153,600행) · results_pass2_d36.csv · summary.csv(S10a) · ratio.csv · pair_ci.csv · fig_bytes_rev0.csv · pre_table.csv · checks.csv · verdicts.csv · status.json · d1_rev0_vs_e018_summary.csv · log.txt
- `O/`: results.csv(10,200행) · hosts.csv · hosts_bytes_rev0.csv · summary.csv(S10b) · pair_diff.csv · checks.csv · verdicts.csv · status.json · log.txt
- `V/`: vs_results.csv · vo_results.csv · vo_hosts.csv · checks.csv · verdicts.csv · log_vs.txt · log_vo.txt · log_cmp.txt
