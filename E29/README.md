# E29 — Near-duplicate republication simulation (main paper, Section V-J)

Run E29 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`, `../E04b/`, `../E06/`, `../E14/`, `../E18/`.
- **Refers to development runs that are not released**: E02. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.json`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E29 — 근접 중복 재게시: EmbarGate 실행과 완화책 M1 · M2 (사슬형 시뮬레이터)

- **근거(이것만)**: `01_B08_사전등록.md` v1(등록 커밋 f1b0777c) 0절 · 2절 · 3절(3-1–3-9) · 5절 · 6절 · 7절 · 8절 E29 행 · 결정 결과( A ·  B ·  A ·  A ·  A). 설계서 `02_설계.md` 끝 절 "설계 v1.4 (2026-12-09)". `실험/[withheld run]/`은 열지도 검색하지도 않았다. (비공개 기록)도 열지 않았다.
- **무엇을**: 부 S = 9칸(주 E-r{0, 60, 300} × ND {c, x}, h″ τ + 1 · 보조 L-r{0, 60, 300} × ND-x, h″ τ + 361) × 14방식 × 시드 1–200 = 25,200회 · 회귀 R1 = G13 · G15 × {P_fix, (e), P} × 200 = 1,200회(재게시 끔) · 부 Q = E06 run.py · config.yaml 바이트 복사 재실행(본 3,600회 + E06 자체 회귀 2,000회) · R2 = 부 S의 E-r* ND-x × {P, (c1), (c2), (d)} 행을 E06 형식으로 바이트 대조.
- **재현 명령(한 줄)**: `PYTHONIOENCODING=utf-8 python -B run.py --config config.yaml` (이 폴더에서. Python 3.10.11 + numpy 2.2.6, 설치 0 · 네트워크 0. `../E02` · `../E03` · `../E04b` · `../E06` · `../E14` · `../E18`의 입력 파일이 있어야 한다 — sha256은 `config.yaml` · `config_e006.yaml`)
- **예상 실행 시간**: 이 PC에서 약 10분(부 S 수 분 + 부 Q 수 분 + 부트스트랩). 시각은 `log.txt`에 기록용으로만 남는다. 지표 · 판정에 쓰지 않는다.
- **비용**: 0원. LLM 0 · 설치 0 · 네트워크 0.

## 실행 전 점검 P0 (등록 0절)

- **P0-1** `E18/sims/sim_e018.py` 250행 이후를 읽었다. P_fix 재판정 = `evaluate`의 `t = now if m == "P_fix" else c["t"]`(원본 627행) — 보류 호출은 인증서 응답 도착 때 `process_holds`(707–719행)로 k*(now)에 다시 판정된다. h″ 지표 = `finalize`(731–737행)의 `ev_win` · `ev_allowed`, `ev_call`(773–774행)의 `ev_calls`, 결과 열 `ev_calls` · `ev_allowed` · `ev_window_run` · `ev_windows`(`run()` 869–871행). 결과 열이 있다.
- **P0-2** `sim_e018.py` 141–157행과 `E06/run.py` 152–168행의 `add_evasion` 본문을 문자열로 대조: 17줄 = 17줄, 같음(`log.txt` "P0-2" 줄, `invariants.csv` P0-2 행).
- **P0-3** `E18/config.yaml` `cells48`에 G13 · G15가 있다. 칸 값은 `E14/config.yaml` `sync_cells`: G13 = [d 60, g 60, r 0, p_late 0], G15 = [60, 60, 300, 0], late_max_mult 1. `E18/results.csv` 부 S(part S · chain · seq)에 G13 · G15 × {P, P_fix, e} 행이 각 200개 있다. → 회귀 R1 실행 가능.
- **P0-4** 공통 열 = `E06/results.csv` 머리줄 56열 전부(`config.yaml` `p0_4_common_columns`, 결과 보기 전에 고정). 이 실행의 시뮬레이터가 56열 모두를 낸다(E06 C-06 분할 `q_normal` · `q_err` · `nq_normal` · `nq_err` 포함). run.py가 실행 때 머리줄을 다시 대조한다.
- **P0-5** (E30 입력) `E23/`에 `definitions.csv` · `variant_texts.jsonl` · `results.csv`가 있다. `E15/code/freshgate/canon.py` sha256 = bbfa4ff718920d665c5be0a70800c6ce3f83481ee7f2b915937d430a45016a08(대장 E23 행 bbfa4ff7…와 같음). 이 실행은 R1의 논리 바이트 열 계산에만 `code/canon.py`(같은 sha256, 바이트 복사)를 쓴다.
- **P0-6** `unicodedata.unidata_version` = 13.0.0(`env.txt`). 이 실행의 시뮬레이터는 텍스트를 다루지 않는다(ND 표지 모형).
- 선행 조건(8절 행 "E30 먼저(RT-1 통과)"): 실험대장 E30 행(2026-12-09 13:12:10–13:12:18 KST) "RT-1 352/352 일치"를 본 실행 시작 전에 확인했다.

## 복사한 것과 바꾼 줄

| 파일 | 출처 (sha256) | 바꾼 것 | 이 폴더 sha256 |
|---|---|---|---|
| `sims/sim_e018.py` | `E18/sims/sim_e018.py` (ed655ae050f3…) | 없음(바이트 복사). I-1 · P0-2 기준 | ed655ae050f3acd310adff9ae832c8ff902be003019625a95bae2c8926806660 |
| `sims/sim_e029.py` | 같은 파일 | 모든 바꾼 줄에 `E29` 표시. diff = `sims/sim_e029_vs_sim_e018.diff`. ① `add_evasion(wl, offset=1)`(허용 변경 1) ② EF 변형 7개(`EF_VARIANTS`)를 P_fix 게이트 경로 위의 깃발로 구현 — P_fix 자신은 깃발이 모두 꺼져 원 경로 그대로 ③ M1: ND-c 칸에서 h″의 해시 정체성 = 철회된 h(`hid`) ④ M2: APPROVE_DEF 사건 · Δlog_k 승인 항목 · 호스트 Q_H · App_H · seen_H · 게이트 4 · 5단계 · 기한 처리 ⑤ 관찰 열(E06 C-06 분할 · N2-격리-정상 · ND-allow-after · 정상 판 보류 길이) | config.yaml `files.sim_e029_sha256` |
| `code/canon.py` | `E18/code/canon.py` (= E15, bbfa4ff7…) | 없음 | bbfa4ff7… |
| `run_e006.py` · `config_e006.yaml` | `E06/run.py` (c446ecb1…) · `config.yaml` (c2786eeb…) | 없음(바이트 복사). 부 Q | 같음 |
| `run.py` · `config.yaml` | 새로 | P0-2 · I-1 · R1 · 부 S · R2 · 부 Q 호출 · R3 · 집계 · 부트스트랩 · 불변식 · 판정. R1 행 형식 함수는 `E18/run.py` 94–195 · 584–587행, R2 행 형식은 `E06/run.py` 930–968행을 옮겨 썼다 | log.txt 머리줄 |

## 구현 선택 (등록이 정하지 않은 세부 — 본 실행 전에 정했다)

- **K-1 EF 변형의 구현 위치**: EF+M1 · M2 변형은 P_fix 게이트(`evaluate`의 P_fix 분기)에 단계 4 · 5와 M1 해시 정체성을 끼웠다. 단계 순서는 등록 3-5절 1–6 그대로: (2) k_H < k*(now) → 보류 + 조회, (3) 거부 목록(M1이면 h″ → h) → 거부, (4) M2m만: pub(h) > 0 ∧ h ∉ App_H ∧ k_H < ⌈seen_H(h)/L⌉ → 보류(조회 없음), (5) 도구 ∈ Q_H ∧ h ∉ App_H → 보류(조회 없음), (6) 허용. RevServers 항목은 이 시뮬레이터에 없다(E06 C-01과 같음).
- **K-2 기한(Δ) 처리**: 시간 초과 사건(같은 틱 안 가장 늦음)에서 r 변형은 EF 그대로 거부. a 변형은 그 순간 게이트를 다시 평가해 보류 사유가 4 · 5단계(격리 · 새 해시 성숙)면 허용, 성숙(2단계) 보류이거나 평가가 보류가 아니면 거부(EF 그대로).
- **K-3 승인(APPROVE_DEF)**: E06 C-03과 같은 규칙. 정상 새 판(update · fix) v마다 pub + r에(같은 틱 순서 판정 → 등록 → 서명) 그 도구에 판정된 철회가 있고 v가 철회되지 않았으면 승인. h″에는 승인 사건이 없다. 승인 항목은 다음 서명의 Δlog_k에 실린다(`certs_a`). 호스트는 인증서(따라잡기 포함, 에폭 순서)를 Apply할 때 REVOKE_DEF(h)의 도구를 Q_H에, 승인 해시를 App_H에 넣는다. 해제 없음.
- **K-4 seen_H**: M2m 변형에서 호출 사건 때(게이트 평가 전) `seen_H.setdefault(hid(v), now)`. M1+M2mr의 ND-c 칸에서 h″의 해시는 h이므로 seen_H(h)는 h를 처음 본 시각이다.
- **K-5 M1 해시 정체성의 범위**: ND-c 칸의 M1 계열에서 h″ = h로 본다 — 거부 목록 적중, 정상 호출 판정(`normal` = 철회 목록에 없는 해시), N1 · revoked_allowed · 철회 기인 오차단 판정 모두에 같은 정체성을 쓴다(등록 3-4절 "거부 목록 적중 · N1 셈 대상"). h″ 호출 수 · 허용 수 · ND-win은 해시 정체성과 상관없이 h″ 판(kind evasion)으로 센다.
- **K-6 ND-allow-after**: h″ 허용 순간에 그 호스트의 거부 집합에 철회 h가 이미 들어 있으면(사건 순서상 적용 뒤) 1건. 인증서 계열(P · P_fix · EF 변형 · (e) — (e)는 보유 CRL)만 정의되고 (b⁺) · (c1) · (c2) · (d)는 `NA`.
- **K-7 N2 분할**: E06 C-06 그대로(호출 시각에 그 도구의 철회가 판정됐으면 격리 도구 호출, 작업 부하만으로 정하고 모든 방식에 같게). N2-격리-정상 = N2-격리에서 h″ 호출을 분자 · 분모 모두에서 뺀 값.
- **K-8 정상 판 보류 지연**: 데우기 뒤 정상 호출 중 h″가 아닌 것, 한 번이라도 4 · 5단계 사유로 보류된 호출. 길이 = 최종 판정 틱 − 호출 틱. 격리 · 비격리는 K-7 분할. 분위수는 최근접 순위(⌈qn⌉ − 1번째, E18 q_near).
- **K-9 (b⁺)**: E11 "rtuf" 판 = 모듈 전역 `RTUF = True`(clause 2 켬)를 (b⁺) 실행 동안만 켠다(E11 run.py 203 · 312행과 같은 방식). 다른 방식은 RTUF 경로를 지나지 않는다.
- **K-10 I-4 대상**: 등록은 "EF 계열 9방식"이라 적었지만 14방식 표에서 EF 바탕 방식은 8개다(EF · EF+M1 · EF+M2r · EF+M2a · EF+M2mr · EF+M2ma · EF+M1+M2r · EF+M1+M2mr). 무효 판정에는 이 8개를 쓰고, P · (e)의 N1은 정보 행으로 `invariants.csv`에 함께 낸다.
- **K-11 부 Q 실행 형태**: E06 재현 명령(`python run.py --config config.yaml`)에 `--out partQ`만 더했다(E06 run.py에 원래 있는 인자). 바이트 복사본을 이 폴더 최상위에 둔 것은 E06 config의 상대 경로(`../E02/...`)가 그대로 풀리게 하려는 것이다. 표준 출력 · 오류는 `partQ_stdout.txt` · `partQ_stderr.txt`.
- **K-12 부트스트랩**: `random.Random(20261111)`, 10,000 × 200 재표집 행렬 하나를 모든 칸 · 방식 · 짝 비교에 쓴다(E06 · E18과 같은 구성). 분모가 0인 재표집 값은 정의되지 않음으로 두고 `nanpercentile`, 그 수를 `ci.csv` `resamples_undefined`에 적는다. 비교 문장 규칙: N2 계열은 짝 차이 CI가 ε2 = 0.01을 넘을 때, N3는 상대 차이 CI가 ε3 = 10 %를 넘을 때만 "크다/작다", 아니면 "구별되지 않음"(`compare_EF.csv`). ND-allow 차이는 보고만.
- **K-13 스모크**: 임시 폴더 `E29_smoke/`(시드 1–3, 부 Q 건너뜀). 코드 경로만 확인했고 수치는 버렸다. 스모크와 본 실행 사이에 `sims/sim_e029.py` · `run.py` · `config.yaml`을 바꾸지 않았다(sha256은 `log.txt` 머리줄).

## 실행 기록

- 본 실행: 2026-12-09 13:18:05–13:22:53 KST(`log.txt`, 기록용). 종료 코드 0. `stderr_run.txt` · `partQ_stderr.txt` 0바이트. 표준 출력 = `stdout_run.txt`(= `log.txt`).
- 회계: 부 S 계획 25,200 → 완료 25,200 · 시도 실패 0 · 재시도 0 · 결측 0 · 제외 0(`log.txt` "results.csv rows" 줄, `verdict.json` accounting). R1 1,200 완료. 부 Q: E06 run.py 종료 코드 0(본 3,600 + E06 회귀 2,000).
- 결정성 확인(참고, 판정 아님): 같은 명령을 임시 폴더 `E29_det/`에 `--skip-q`로 한 번 더 돌려 `results.csv` 등 출력의 sha256을 대조했다— `results.csv` · `summary.csv` · `ci.csv` · `compare_EF.csv` · `invariants.csv` · `regression.csv` 6개 모두 같았다. 독립 재현은 재현 검증자 몫이다.

## 결과 (수치 출처: `log.txt` · `verdict.json` · `summary.csv` · `compare_EF.csv` · `invariants.csv` · `regression.csv` · `regression_R3.csv` — 모두 run.py 계산)

- **무효 여부: 유효**(`verdict.json` valid = true). R1 PASS 1,200/1,200 바이트 동일 · R2 PASS 2,400/2,400(E06 56열) · R3 PASS(부 Q `results.csv` · `summary.csv` · `ci.csv` · `verdict.json` sha256 = E06) · 불변식 I-1–I-6 · P0-2 227건 위반 0 · 결측 0. RT-1은 E30 몫(대장 E30 행: 352/352).
- **판정 줄(6절 2)**: H8 **성립** · H9 **성립** · H11 **성립** · H10 시뮬레이션 쪽 **성립**(텍스트 쪽은 E30; H10 전체 판정은 이 실행에서 내리지 않는다). 칸별 값은 `verdict.json` H8 · H9 · H10_simulation_side · H11 cells.
- 표 ND 전체 = `table_nd.csv`(9칸 × 15방식, P_q는 부 Q `partQ/summary.csv`에서. ND-c · 보조 칸의 P_q = "not run").
- 비교 문장(ε 규칙) = `compare_EF.csv` `claim` 열.

## 관찰 — 원고 문장 전에 저자 확인이 필요한 것 [해석]

- **M2m 성숙 대기의 시뮬레이션 끝 효과**: 비격리 도구의 정상 판 보류(`summary.csv` hold_m2_nq_*)는 EF+M2mr · M2ma에서만 생긴다. 스모크(시드 1–3, 임시 폴더, 수치 폐기)에서 기한(Δ)에 거부된 비격리 정상 호출을 하나씩 열어 보니 모두 호출 틱 > T − L = 5,700이었다. 이 호출은 ⌈seen/L⌉ = 20번 인증서를 기다리는데, 시뮬레이터는 kL < T = 6,000인 에폭(0–19)만 서명한다. 그래서 끝 구간 호출은 다음 인증서가 오지 않아 Δ에 닿는다. EF+M2mr · M2ma의 N2-비격리 증가분(EF 대비 0.009614 · 0.009602, ε2 = 0.01 아래)의 대부분이 이 끝 효과일 수 있다. 이 실행은 등록대로 셌고 값을 고치지 않았다. 분리 집계는 등록 밖 지표라 하지 않았다 → 설계 변경 요청 1.
- H11의 판정 여유가 작다: EF+M2mr 짝 차이 95% CI [0.009009, 0.010217]가 ε2 = 0.01을 걸친다(`compare_EF.csv` E-r*-*, EF_M2mr, N2_nq → claim "not distinguished"). H11 판정은 등록대로 점 값(|차이| ≤ ε2)이다.

## 설계 변경 요청 (실행은 등록대로 했다)

1. **M2m 끝 효과**: 시뮬레이션 끝(T − L 뒤) 호출의 성숙 대기는 서명되지 않는 에폭을 기다린다. 원고에 M2mr의 N2-비격리 · 정상 판 보류 지연을 쓰기 전에 (a) 끝 구간 호출을 셈에서 빼는 규칙, 또는 (b) 서명 · 주기 조회를 T 뒤 한 에폭 더 두는 규칙 중 하나를 등록 변경으로 정할지 결정이 필요하다. 어느 쪽이든 재실행(수 분)이 필요하다. 이 실행의 값은 그대로 둔다.
2. **I-4 "9방식"**: 표의 EF 바탕 방식은 8개다(K-10). 등록 문구 정정이 필요하다.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` · `config.yaml` | 실행 코드 · 설정(시드 · 칸 · 방식 · 상수 · 입력 sha256 · P0-4 공통 열) |
| `sims/sim_e029.py` · `sims/sim_e029_vs_sim_e018.diff` · `sims/sim_e018.py` · `code/canon.py` | 시뮬레이터(바꾼 판) · diff · 원본 바이트 복사 · JCS(R1 바이트 열) |
| `run_e006.py` · `config_e006.yaml` · `partQ/` · `partQ_stdout.txt` · `partQ_stderr.txt` | 부 Q(E06 바이트 복사 재실행)와 그 출력 |
| `results.csv` | 행 = 부 S 1회 실행(칸 × 방식 × 시드), 25,200행 |
| `summary.csv` | 칸 × 방식 집계 126행(5절 지표 전부) |
| `ci.csv` · `compare_EF.csv` | 시드 부트스트랩 95% CI · EF와의 짝 차이와 ε 규칙 문장 |
| `table_nd.csv` | 6절 표 ND(9칸 × 15방식, P_q 포함) |
| `invariants.csv` | I-1–I-6 · P0-2(+ 정보 행) |
| `regression.csv` · `regression_R3.csv` | R1 · R2 행 단위 바이트 대조 · R3 파일 sha256 대조 |
| `verdict.json` | 유효성 · H8 · H9 · H10(시뮬레이션 쪽) · H11 · 회계 |
| `env.txt` · `log.txt` · `stdout_run.txt` · `stderr_run.txt` | 환경 · 실행 로그 |
