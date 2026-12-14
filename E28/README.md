# E28 — Recount of requests per 1,000 calls (main paper, Fig. 5; no new runs)

Run E28 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python -I run.py --config config.yaml` (reads `../E20/` and `../E18/`).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E18/`, `../E20/`.
- **Main output files**: `checks.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E28 — 1,000호출당 횟수의 규모 축 재집계 (새 시뮬레이션 없음)

- 등록: `01_B07_사전등록.md` v1(커밋 f90ab1cb) 4절 · 0절(P0) · 11절 결정 기록(: 그림 = E20 C부 11칸, P_fix, 시드 기준 최소 · 평균 · 최대. E18 축 · 바이트는 부록 표용 출력).
- 무엇을: 재현 판정을 받은 E20 C부 · E18 부 S · C · I의 실행 행을 읽어 1,000호출당 요청 · 서명 검증 · N3(요청 + 검증) · 범위 요청 · 바이트를 실행 단위로 다시 셈하고, 칸별 시드 기준 최소 · 평균 · 최대 · 시드 합산 · 부트스트랩 CI, E18 칸 기준 집계를 낸다.
- **재현 명령**: `python -I run.py --config config.yaml` (이 폴더에서)
- 예상 실행 시간: 약 35초(이 PC, 작업자 8). 표준 라이브러리만. 설치 0 · 네트워크 0.

## 입력 (읽기만, 시작 · 끝 sha256 대조 = `checks.csv` H-1, 12/12 일치)

| 입력 | 경로 | sha256 |
|---|---|---|
| E20 C부 | `../E20/results_partC.csv` | 52fc85d5deb962850297f70a8c3cc5bb04f7f84b88666b61bddb3b3e014090c0 |
| E20 summary | `../E20/summary.csv` | 6fa435b2487c3c3bf1730805bf17306fcccf2b4a32a507a41d1cf6c0cb5b4054 |
| E20 config | `../E20/config.yaml` | f61047d5416fa857850123a867efa4b69bfebfa8d4b9583face1a07cb8df6d33 |
| E18 results | `../E18/results.csv` | cbbd8dff400f6fd13c1dbfca4e851da1a71e9db78a66803098d843cd4e89402b |
| E18 summary | `../E18/summary.csv` | 479b4b021b2605b05779ae5c90615884ba1623e7eb8f06e5ec46a9caee1ccb51 |
| E18 config | `../E18/config.yaml` | d40969c341f5272438560337a35ff23717de082efae7dc78dfced99756bed314 |

다른 실행 폴더의 파일은 고치지 않았다.

## P0 (등록 0절 · 12절 4행) — 셈 범위 확인 결과

코드에서 읽은 것이다(줄 번호는 각 파일 기준).

- **E20 C부** (`E20/run.py` 296–329 `task_C` → `sims/sim_e020c.py` `Sim`):
  - `calls` = `m_calls`. 호출 사건 시각 `now ≥ warm`일 때만 센다(sim_e020c 661–662). → **데우기 뒤 호출**.
  - `q_total` = Q 성분 7개(`q_cert` … `q_pp`) 합, `v_total` = V 성분 8개(`v_cert` … `v_toolsig`) 합(sim_e020c 41–42 · 742–743). 각 성분은 `q()` · `ver()`가 `now ≥ warm`일 때만 더한다(sim_e020c 261–267). 요청은 보낸 시각, 검증은 응답 도착(검증) 시각 기준이다. → **데우기 뒤**.
  - `q_cert`에는 주기 조회 · 보류 조회 · catch-up 범위 요청이 모두 들어간다(sim_e020c 363 · 406). `catchup_queries` = 데우기 뒤 범위 요청 수(sim_e020c 407–408).
  - `n3_full_count` = `q_total + v_total`(run.py 321–322). C부 P_fix는 `v_toolsig` = 0(1,100/1,100행).
  - `warm` = config `warmup_end` 300, `T` = 6000(config 317 · 327). 데우기 게이팅 줄은 원본 `sims/orig_E005_run.py`(257–263)와 같고, `sim_e020c_vs_E005_run.diff`는 이 줄들을 바꾸지 않는다 → E05 계열 `Sim`의 같은 열 정의와 같다.
- **E18 부 S · C · I** (`E18/run.py` 111–196 · 363–387):
  - 부 S(사슬 `sims/sim_e018.py` `ObsSim`) · 부 C(누적 `sims/cum_e018.py` `CumObsSim`): `calls` = `m_calls`, `now ≥ warm` 호출만(sim_e018 775–776 · cum_e018 820–821). `q()` · `ver()`도 `now ≥ warm`(sim_e018 314–320 · cum_e018 331–337). `req_c*_warm` · `bytes_c*_warm` · `bytes_warm` = 요청 기록 `x_req`에서 보낸 시각 ≥ warm(run.py 179–183). `epochs` = |{k : warm ≤ kL < T}|(run.py 185).
  - 부 I(구현): `calls` · `q_total` · `v_total`은 `code/evlog.py` `metrics(rows, warm, …)` — 호출은 `call_t ≥ warm`, 요청은 보낸 시각 ≥ warm, 검증은 수행 시각 ≥ warm(evlog 14–15 · 81–87 · 122 · 146–147). 요청 · 바이트 종류별 열은 구현 관찰 로그의 `obs_*_warm`(run.py 367–370).
  - → 세 부 모두 **분모 · 분자가 데우기 뒤**. 등록 4-2절의 "분모 = 데우기 뒤 호출"이 코드와 맞는다. 허용 변경이 필요 없어 실행했다.

## 필터 · 행 수 (H-3, `checks.csv`)

- E20: part = C · variant = W0 · status = ok · attempts = 1 → 7,700 = 계획 7,700.
- E18: part ∈ {S, C, I} · delay = seq · method ∈ {P_fix, e} · status = ok · attempt = 1 → S 19,200 · C 19,200 · I 2,880 = 계획. 부 S의 방식 P(3,600행)와 부 X(38,400행)는 필터가 뺀다(등록 4-1절). attempts/attempt = 2 행은 입력에 없다.
- 제외(아웃라이어) 없음 → `excluded.csv` 없음.

## 지표 (등록 4-2절 그대로)

- E20: req = 1000·`q_total`/`calls` · ver = 1000·`v_total`/`calls` · n3 = 1000·`n3_full_count`/`calls` · range = 1000·`catchup_queries`/`calls` · 바이트 = 없음(NA) · excess_req = `q_cert` − hosts·E_w, E_w = |{k : 300 ≤ k·L < 6000}| = 19(L 300).
- E18: req = 1000·`q_total`/`calls` · ver = 1000·`v_total`/`calls` · n3 = 1000·(`q_total`+`v_total`)/`calls` · range = 1000·`req_c3_warm`/`calls` · bytes = 1000·`bytes_warm`/`calls` · bytes_per_epoch = `bytes_warm`/`epochs` · excess_req = `q_total` − `req_c1_warm`. 종류별(등록 4-2 "종류별")은 `by_cell.csv`에만 `req_c1/c2/c3/c45_per1000`로 둔다(c45 = c4 + c5 = CRL).
- 집계(4-3절): 시드 기준 최소 · 산술 평균 · 최대(실행 단위 값), 시드 합산 = 1000·Σ분자/Σ분모(bytes_per_epoch는 Σbytes/Σepochs), CI = `random.Random(20261111)` 10,000 × n_seed 행렬(n마다 새 Random, 행마다 `randrange(n)` n번), 최근순위법 2.5 · 97.5. 칸 기준(`by_axis.csv`) = 같은 late_group 칸들의 시드 합산 값의 최소 · 평균 · 최대.

## 하네스 확인 결과 (`checks.csv`, `log.txt` 끝 줄들)

- H-1 시작 6/6 · 끝 6/6 일치.
- H-3 4/4 일치.
- 4-4: E18 사슬 P_fix 부 S 9,600실행 · 부 I 1,440실행 모두 `req_c1_warm` = 10·`epochs`(같지 않은 실행 0).
- **H-2(등록 기준, 상대 차 ≤ 1e-9): 811/1,229 통과 · 418 불통과.** 열별: E20 `N3_full` 0/77(최대 상대 차 4.08e-6) · E18 `N3_full_per1000` 170/288(최대 6.72e-9) · `req_total_per1000` 65/288(최대 1.39e-8) · `bytes_per1000` 288/288 · `bytes_per_epoch` 288/288.
  - 원인: 원 summary.csv는 값을 반올림해 적었다. E20 run.py `fmt`는 `%.6g`(유효숫자 6자리, run.py 342–347), E18 run.py `fmt`는 `%.6f`(소수 6자리, run.py 563–568). 재집계는 정수 합의 정확한 비율이다. 반올림 폭 안의 차는 1e-9보다 클 수 있다(예: 403.517은 유효숫자 6자리라 상대 오차 최대 약 1.2e-6).
  - 진단(등록 밖, 판정에 쓰지 않음) H-2f: 재집계 값을 원 파일과 같은 서식(`%.6g` · `%.6f`)으로 찍은 문자열이 원 summary 문자열과 **1,229/1,229 같다**. 그래서 차이는 출력 자릿수에서만 온다 `[해석]`.
  - 등록 4-5절 규칙("다르면 그 파일의 재집계 값을 쓰지 않고 원인을 보고")을 글자대로 적용하면 **E20 · E18 두 파일 모두 재집계 값을 쓰지 않는다**. 결과 파일은 코드 출력 그대로 두었다. 사용 여부는 저자 결정이다 → "설계 변경 요청" 참조.

## 설계 변경 요청

- H-2 허용 오차: 등록 "상대 차 ≤ 1e-9"는 원 summary.csv의 출력 자릿수(E20 `%.6g` · E18 `%.6f`)보다 엄격하다. 대안: 원 파일 서식으로 찍은 문자열이 같을 것(H-2f, 1,229/1,229) 또는 |차| ≤ 마지막 자리의 반 단위. 결과를 본 뒤 문턱을 바꾸는 것이므로 이 실행은 바꾸지 않았다. 저자 · 저자 결정이 필요하다.

## 구현 선택 (등록이 정하지 않은 세부, 결과에 영향 없는 것 + 표시 방식)

- E28-01 excess_req는 주기 채널이 사슬형 인증서인 방식에만 낸다: E20 = P_fix · P(`q_cert` > 0), E18 = P_fix. 다른 방식(E20 a_cache · b_plus · c1 · c2 · d — `q_cert` = 0, E18 (e) — `req_c1_warm` = 0)은 `NA`. 등록 식을 그 방식에 넣으면 주기 하한(2-3절, 사슬형 인증서 기준)과 무관한 음수 · 전체 요청 수가 나온다.
- E28-02 excess_req는 시드 기준 최소 · 평균 · 최대만 낸다(등록 4-4절). 시드 합산 · CI 칸은 `NA`.
- E28-03 E18 칸의 늦음 분류 = 원 summary 부 S P_fix 행의 `p_late` > 0(늦은 칸 10개 × late_max_mult 4값 = 40, 동기 칸 8개 — `checks.csv` 1행으로 확인). `axis` = late_max_mult, `axis_value` = 늦은 칸은 그 값, 동기 칸은 `sync`. `by_axis.csv`의 `late_group` = `sync` · `late_m0.5` · `late_m1` · `late_m2` · `late_m4`.
- E28-04 E20 `axis` · `axis_value` = 입력 `var` · `val` 그대로(C00 = base/base).
- E28-05 config.yaml은 JSON 문법(YAML의 부분집합)으로 쓰고 표준 라이브러리 `json`으로 읽는다.
- E28-06 부트스트랩은 `multiprocessing.Pool` 작업자 8. 결과는 행렬(고정 시드)로만 정해져 병렬 순서와 무관하다. 실수 출력은 `repr`(왕복 정밀도).
- E28-07 per_run.csv = 행당 1실행(일반 규칙의 results.csv 역할), by_cell.csv = 집계(summary.csv 역할). 파일 이름은 등록 4-6절을 따랐다.

## 실행 기록

- **정정(2026-11-24)** — 등록 0절 회계 분류로 다시 적는다(근거: `재현.md` 이탈 2 · `01_B07_사전등록.md` v1.2 변경 기록 ② · 사용자 저자 결정). 아래 두 줄과 회계 줄(옛 문장)은 지우지 않고 남긴다.
  - 첫 시도 완료: 2026-11-24 16:32, exit 0. 보조 점검 버그(late_max_mult 문자열 비교)로 거짓 불일치 8,600건. 출력은 재시도가 덮어써서 남지 않는다.
  - 조치: run.py 1줄 수정(보조 점검 비교를 실수 비교로).
  - 재시도 완료: 2026-11-24 16:33:04–16:33:38, exit 0.
  - 첫 시도 출력이 재시도 출력과 같았는지는 확인 불가다(첫 시도 출력 · 로그 없음).
  - 회계(정정): 계획 1 → 첫 시도 완료 1(보조 점검 버그, 출력 덮어씀) · 재시도 완료 1 · 미실행 0. 입력 행 48,980 → 재집계 48,980 · 제외 0.
- [정정(2026-11-24) 전 문장] 1차 실행 2026-11-24 16:32:14–16:32:47: 정상 종료(exit 0)였으나 `checks.csv`의 보조 점검 "late_max_mult results = summary"가 문자열로 비교해 8,600행 거짓 불일치를 냈다(summary는 `0.500000`, results는 `0.5`). 지표 계산 경로와는 무관하다. 그 비교를 실수 비교로 고친 뒤(run.py 1줄) 출력 5개를 지우고 다시 돌렸다. 1차 log.txt는 2차가 덮어썼다(1차 콘솔 끝부분 기록은 이 문단이 전부다).
- [정정(2026-11-24) 전 문장] 2차(본) 실행 2026-11-24 16:33:04–16:33:38, 34.0초, exit 0, stderr 0바이트. run.py sha256 ac9f151223af… · config.yaml sha256 72bdcd43652a…(`log.txt` 첫 줄).
- [정정(2026-11-24) 전 문장 — 첫 시도/재시도 분류 없음, 위 정정 회계로 대체] 회계: 입력 행 계획 48,980 → 재집계 48,980 · 실패 0 · 제외 0 · 미실행 0.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` · `config.yaml` | 코드 · 설정(입력 경로 · sha256 · 필터 · 계획 행 수 · 부트스트랩) |
| `env.txt` | python --version · where python · pip freeze · OS · CPU · RAM · GPU(명령 출력) |
| `log.txt` | 진행 · 점검 요약 · 시작 · 끝 시각. `stdout_run.txt` · `stderr_run.txt`(빈 파일) = 콘솔 |
| `per_run.csv` | 48,980행, 등록 4-6절 열 |
| `by_cell.csv` | 365행(E20 77 + E18 288), 지표별 _min · _mean · _max · _pooled · _ci_lo · _ci_hi |
| `by_axis.csv` | 30행(E18 3부 × 5 late_group × 2방식), 칸 기준 _cellmin · _cellmean · _cellmax · n_cells |
| `fig_count.csv` | 22행(E20 C부 P_fix 11칸 × {req, ver}), 시드 기준 min · mean · max |
| `checks.csv` | H-1 · H-2 · H-2f(진단) · H-3 · 4-4 · 칸 분류 |
| `대장행.md` | 실험대장 행 사본 |

## 그림 · 원고 주의

- 재현 판정 전이며, H-2 등록 기준 불통과 상태다. 원고에 수치를 쓰지 않는다.
- 그림 캡션 기준: "min/mean/max over seeds"(fig_count.csv), E18 by_axis = "over cells". 두 기준을 한 그림에 섞지 않는다(등록 4-3절).
- E20 C부 P_fix는 req = ver(모든 칸)이고 range = 0 · excess_req = 0(모든 실행, p_late 0)이다. 이 값은 `by_cell.csv`에서 읽는다.
- E27 시간과 곱하거나 더하지 않는다(등록 0절).
