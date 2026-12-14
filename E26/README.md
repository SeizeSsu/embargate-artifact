# E26 — Clock-offset simulation T4

Run E26 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `python run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E16/`, `../E17/`.
- **Refers to development runs that are not released**: E05. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E26: 최악 고정 시계 오차에서 CallGate (B06 9-1절, T4)

- **근거**: `01_B06_사전등록.md` v1.2(커밋 e04f33e1, sha256 c96c4348…c036)의 0절 공통 규칙, 9-1절 전부, 17절 상한식 ②(B_θ = L + d − θ − 2). 계획표는 `02_설계.md` 8절 E26 행이다.
- **무엇을**: 이산 사건 시뮬레이션이다. 논리 정수 틱만 쓴다.
  - 칸 2개: **G15f** = E05 기준점(G15 꼴: L 300 · d 60 · g 60 · r 300 · p_late 0 · 균등). **G16f** = 같은 기준점에 p_late 0.05(G16 꼴, 늦은 지연 d + randint(1, L)).
  - 조건 5개: σ = 0(`s0`), θ = +10(`p10`), −10(`m10`), +60(`p60`), −60(`m60`). 모든 호스트가 같은 θ = 부호 × σ를 쓴다. 레지스트리 시계가 기준(0)이다.
  - 방식 3개: CallGate = P_fix, (e), 대조용 이전 변형 P.
  - 시드 1–200. 본 실행은 2 × 5 × 3 × 200 = 6,000회다. 회귀용 재실행은 300회다.
- **재현 명령**: `python run.py --config config.yaml` (Python 3.10.11. 시뮬레이션은 표준 라이브러리만 쓴다. 부트스트랩에는 이미 설치된 numpy 2.2.6을 쓴다. 설치하지 않았다. 병렬 프로세스 8개를 쓰고 결과는 정렬한 뒤 쓴다.)
- **예상 실행 시간**: 이 PC에서 수 분 `[추정]`. 스모크는 시드 3개, 99회(회귀 9회 포함)에 약 4초 걸렸다. 시각은 `log.txt`에 기록용으로만 남긴다. 어떤 지표에도 쓰지 않는다.
- **비용**: 0. 네트워크를 쓰지 않는다.

## 코드 변경 (9-1절 허용 변경 1–3만)

`run.py`는 `E05/run.py`(sha256 436997a13c86…)를 복사한 것이다. 시뮬레이터에서 바꾼 줄에는 모두 "E26" 표시를 달았다. 전체 diff는 `run_py_vs_E005.diff`(`git diff --no-index`)에 있다.

1. **P_fix**: `E17/run_py_vs_E004b.diff`의 P_fix 줄을 그대로 옮겼다. 옮긴 곳은 `chan_of` · 서명 일정 · kL 주기 조회 · `ev_sign` · `evaluate` · `ev_periodic` · `n3min_count`다. 시계 오차가 있을 때 판정 시각은 호스트 시계 `now + θ_h`다. 그래서 `t = (now if P_fix else c["t"]) + θ_h`로 썼다. 9-1절의 "판정 시각 k*(now + θ_h)"와 같다.
2. **(e)**: `E16/sims/sim_e016_vs_e004b.diff`의 (e) 항목을 옮겼다. 옮긴 것은 호스트 `ek` · `eclist`, `ecrls` · `ecrl_latest`, 서명 일정, `ev_sign` CRL 분기, `ecrl` 채널 송신, `arr_ecrl`, `evaluate` (e) 분기, `ev_periodic`, 처리기 표, `n3min_count`다. 호스트 시계는 두 곳에서 읽는다. 만료 판정은 `now + θ_h ≥ ek·L + L + d`다. 주기 CRL 조회는 P와 같은 블록에 들어가며, 호스트 시계 kL, 곧 참 시각 kL − θ_h에 보낸다. 둘 다 E05 C-E06 ①②를 따른다.
3. **오프셋 모형 "고정"**: `host_offsets`에 분기 2줄을 더했다. `cp["offset_model"] == "fixed"`이면 모든 호스트에 θ_h = `theta_sign` × σ를 준다. 이 키가 없으면 E05 "균등" 모형이 그대로 돈다. 균등 모형은 회귀에 쓴다.

- 시뮬레이터 아래의 드라이버와 분석은 새로 썼다. 대상은 칸 · 조건 · 회귀 · 지표 · 출력이다. E05의 `run_task` · `build_cells` · 행 형식 함수는 그대로 두었다. E05 칸을 재현할 때는 `build_cells(E05 config)`를 쓴다.
- 판정 차 수는 `Sim.run()`이 끝난 뒤 `sim.calls`(호출별 dec · at · entered_hold)와 `sim.R_revoked`를 읽어 계산한다. 판정 경로에는 손대지 않았다(E22와 같은 방식).
- 머리 문서 문자열도 바뀌었다.

### P0 점검 (9-1절 `[확인 필요]`, 실행 전 E05 run.py를 열어 확인)

- E05 C-E06의 호스트 시계 읽기는 코드의 다음 곳에 있다. ① P 성숙 판정은 `evaluate`의 `t = c["t"] + θ_h`(원본 518행)다. ② P 주기 조회는 `setup`의 `ts = kL − θ_h`, 0 ≤ ts < T 블록(원본 280–290행)이다. ③ (b⁺) 만료는 원본 534행이다. ④ 위상 주기는 원본 295행이다. C-E07에 따라 상쇄되는 곳(캐시 나이, Δ, ρ)은 호스트 시계 두 값의 차이다.
- 변경 2는 이 구조에 그대로 들어간다. (e)의 주기 조회는 ② 블록에 들어가므로 P와 같은 송신 시각을 받는다. (e)의 만료 판정에는 ③과 같은 꼴로 `now + θ_h`를 넣었다. (e)의 CRL 발급과 응답 내용은 R의 참 시각을 따른다. E16과 같다.
- 변경 1도 그대로 들어간다. E17의 P_fix 줄은 E04b 기준이고 E05도 E04b 복사본이다. 두 파일에서 줄 문맥이 같다.
- 결론: 등록 변경이 필요 없다. 회귀 R1–R3(아래)로 실행에서 다시 확인한다.

## 구현 선택 (등록서가 정하지 않은 것, 본 실행 전에 고정)

- **E26-01 칸 · 조건 이름**: 칸 이름은 `G15f`와 `G16f`다(f = "꼴"). 조건 이름은 `s0` · `p10` · `m10` · `p60` · `m60`이다. θ는 호스트 시계 − 레지스트리 시계다. 그래서 `m60`(θ = −60, 느린 호스트)이 17절의 최악 쪽이다. 상대 오프셋만 판정에 들어가므로 "호스트 −σ"는 "레지스트리 +σ"와 같다(9-1절 3).
- **E26-02 고정 모형의 난수**: θ가 고정이므로 오프셋 난수를 쓰지 않는다. 작업 부하 난수 `Random(s)`와 지연 난수 `Random(s·1000 + h)`는 E05와 같다. 지연은 순차 지연 모형(0절 기본)이다. 같은 시드에서는 조건이 달라도 작업 부하(호출 목록)가 같다. 지연은 요청 순서가 달라지면 달라진다.
- **E26-03 경계**: 참 시각 0 전이나 T 이후의 주기 송신은 버린다(E05 C-E06 그대로). θ = +σ이면 cert_0 / CRL_0 주기 조회가 없다. 이 경우 호스트는 첫 판정에서 보류용 조회를 보낸다. (e)는 `ek < 0`이면 보류한다(E16 그대로).
- **E26-04 판정 차 수** (9-1절 "판정 차 수"):
  - 대상 호출은 t ≥ 데우기(300)인 호출이다. N2 · 보류와 같은 모집단이다. 같은 (칸, 방식, 시드)의 σ = 0 실행과 호출 단위로 짝짓는다. 짝은 (호스트, 호출 순번)이다.
  - 호출마다 판정 등급을 매긴다. 0 = 보류 없이 허용, 1 = 보류 뒤 허용, 2 = 차단 또는 Δ 시간 초과 거부.
  - **추가 허용** = 등급이 내려간 호출이다(보류 · 거부였는데 허용, 또는 보류 뒤 허용이 즉시 허용으로 바뀜).
  - **추가 보류 · 거부** = 등급이 올라간 호출이다(허용이었는데 보류 또는 거부).
  - **철회 정의로 간 추가 허용**(`add_allow_stale`) = 추가 허용 중에서 σ ≠ 0 실행의 허용 시각에 그 정의가 이미 철회된 호출이다(τ ≤ 허용 시각). 같은 틱이면 철회 사건이 먼저 처리된다.
  - 분해표 `tr_ab`(σ = 0 등급 a → σ ≠ 0 등급 b의 건수)도 함께 낸다. 두 등록 수치는 이 표에서 나온다(a > b의 합, a < b의 합).
  - 두 실행 중 하나라도 첫 시도가 아니면 그 시드의 판정 차는 계산하지 않는다(`diff_seeds`).
- **E26-05 회귀 순서와 범위** (9-1절 "회귀", 허용 오차 0, 바이트 대조):
  - R1: E05 C00 · C09 · C10(균등 모형) 칸을 E05 config로 다시 만들어 방식 P, 시드 1–100을 다시 돌린다. 이것이 등록서의 "300회 추가"다. 출력은 E05 `results.csv` · `results_extra.csv`의 같은 키 행과 비교한다.
  - R2: 본 실행 G15f · s0 · P의 시드 1–100 행을 E05 형식으로 써서(C00 · base 표시) E05 C00 행과 비교한다.
  - R3: 본 실행 G15f · s0 · P_fix의 시드 1–200 행을 E04b 형식으로 써서(sweep_g · S10 표시) E17 S10 P_fix 행과 비교한다. S10은 E17에서 g 60 · r 300인 칸이다.
  - 순서: R1을 먼저 돌리고, 실패하면 멈춘다. 다음 1단계로 G15f × {P, P_fix}를 모든 조건과 함께 돌린 뒤 R2 · R3를 본다. 실패하면 멈추고 `results_phase1_invalid.csv`를 남긴다. 모두 통과하면 2단계로 나머지를 돌린다.
- **E26-06 σ = 0 대비 차** (0절 3단계):
  - N2: 절대 차(조건 − σ0), ε2 = 0.01.
  - N3-full: 상대 차(조건 ÷ σ0 − 1), ε3 = 0.10.
  - CI는 짝 시드 부트스트랩으로 낸다. `random.Random(20261111)`, 10,000 × 200 재표집 횟수 행렬을 쓰고, 같은 행을 두 조건에 함께 쓴다. 분위수는 numpy percentile 2.5 · 97.5(선형 보간)다.
  - N1 차와 보류 수 차는 값만 적는다. N1은 결정적 최댓값이고, 보류 수에는 등록 문턱이 없다.
  - 짝 시드는 두 조건 모두 첫 시도에 완료된 시드다.
- **E26-07 17절 상한 대비**:
  - 칸 · 조건 · 방식마다 B_θ = L + d − θ − 2와 N1 최댓값(시드 1–200, 첫 시도)을 나란히 적는다. 차 N1 − B_θ, 넘음 여부, 최댓값을 낸 시드도 적는다.
  - 17절 대조 대상은 P_fix · (e)다. P 행은 참고로만 적고 `in_17_contrast_set` = 0으로 표시한다.
  - 대조 판정은 17절 대조자(독립 검증자)가 재현 판정 뒤에 한다. 이 실행은 표만 만든다.
- **E26-08 N2 사유**: block(차단), timeout(Δ 초과 거부), late(Δ 초과 뒤 허용 = 오류 − block − timeout).
- **E26-09 분위수**: 0절 최근순위법을 쓴다. 실행 단위(`N1_run_*`)와 사건 단위(`N1_event_*`)를 따로 적는다. 보류 길이 분위수는 E05 `pct()`(누적 ≥ q·n)를 쓴다. 정수 건수에서는 이것도 최근순위법과 같은 값이다.
- **E26-10 결과 형식**: `results.csv`는 E05 형식 65열에 E26 열을 더한 것이다. E05 열에서 `var` = "cond", `val` = 조건 이름, `host_offsets` = σ ≠ 0일 때의 θ 목록이다. E26 열은 cond · offset_model · theta · 판정 차 수 · `tr_ab`다.
- **E26-11 재시도**: E05 규칙 그대로 같은 입력으로 1회 재시도한다. 0절 W7에 따라 attempts = 2인 행은 주 값에서 빼고 "첫 시도 실패 + 재시도 완료"로 센다.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` | 시뮬레이터(E05 복사 + 변경 1–3), 회귀, 집계, 부트스트랩, 17절 표, 그림 데이터, `report.md` 생성 |
| `run_py_vs_E005.diff` | 출발 파일 대비 diff |
| `config.yaml` | 칸 · 조건 · 방식 · 시드 1–200 · 부트스트랩 · 회귀 입력 경로와 sha256. JSON 부분집합 YAML이다. 데이터는 없다(합성, 시드 고정) |
| `env.txt` | python · pip freeze · OS · CPU · RAM · GPU 명령 출력 |
| `log.txt` | 실행 로그(sha256, 회귀, 진행, 상한 대비, 시각은 기록용) |
| `stdout_full.txt` · `stderr_full.txt` | 본 실행의 표준 출력 · 오류 원본 |
| `results.csv` | 행 = (칸, 방식, 시드, 조건) 1회. 6,000행 |
| `summary.csv` | 칸 × 조건 × 방식 집계: N1 · B_θ 대비 · N2(사유) · N3 · 보류 · 판정 차 수 |
| `compare.csv` | σ = 0 대비 차(N1 · 보류 값, N2 · N3-full CI와 3단계 문구) |
| `bound_s17.csv` | 17절 상한 대비 표 |
| `fig_n1_theta_<칸>.csv` | pgfplots용(θ별 N1 · B_θ · N2 · N3-full · 판정 차 수) |
| `regression.csv` | 회귀 행별 바이트 동일 여부(R1 300 · R2 100 · R3 200) |
| `status.json` | 회귀 · 회계 · 상한 초과 행(코드 생성) |
| `report.md` | 표 요약(코드 생성, 손으로 적은 수치 없음) |
| `대장행.md` | 실험대장에 덧붙일 행(저자이 옮긴다) |

## 원고 문장 (등록서 고정, 결과와 무관)

"clock offsets were fixed at ±σ for all hosts (worst-case direction), registry clock as reference; simulator only". 구현의 시계 오차 동작은 측정하지 않았다.

## 실행 기록

- 본 실행은 1회, 2026-11-21 15:08:00–15:08:16 KST다(`log.txt`, 기록용). run.py sha256은 84d5922aa15f…다. 스모크와 같은 파일이다. config.yaml sha256은 0bf6be66192b…다. 종료 코드 0, `stderr_full.txt` 0바이트였다.
- 회귀(`log.txt` "regression" 세 줄 · `regression.csv` 600행)는 셋 다 **PASS**였다. R1 300/300(E05 C00 · C09 · C10 P) · R2 100/100(G15f s0 P = E05 C00) · R3 200/200(G15f s0 P_fix = E17 S10)이다. results와 extra 모두 바이트가 같았다.
- 회계(`status.json`): 계획 6,000 → 첫 시도 완료 6,000 · 첫 시도 실패 0 · 재시도 0 · 결측 0 · 제외 0 · 미실행 0. 회귀 재실행은 300회, 시도 실패 0이다.
- 17절 상한 대비(`bound_s17.csv`, `log.txt` "17절 bound"): 대조 대상 20행(2칸 × 5조건 × {P_fix, (e)}) 중 N1 > B_θ인 행은 0이다. 이것은 대조 판정이 아니다. 판정은 17절 대조자가 재현 판정 뒤에 한다.
- 스모크는 2회 돌렸다(시드 1–3, 임시 폴더 `e026smoke`, 수치 폐기). 두 회의 출력 9개 파일 sha256이 같았다. 스모크 회귀 R1–R3도 PASS였다. 스모크 뒤 run.py · config.yaml은 바꾸지 않았다.
- env.txt: 지금 파일은 PowerShell(python --version · where · pip freeze · Get-CimInstance OS/CPU/RAM/GPU) 명령 출력이다. 이 명령은 실행 당일 120초 안에 끝나지 않아 백그라운드로 남았고, 2026-11-23 10:18에 끝나면서 파일을 덮어썼다. 그 사이에는 Bash로 만든 판(wmic 실패 줄 + python · nvidia-smi 출력)이 있었다. 두 판의 내용은 같은 PC의 명령 출력이다. 이 실행은 GPU를 쓰지 않는다.

## 한계

- 같은 PC에서만 돌렸다. 재현 검증 전이다(대장 "미실시").
- 시뮬레이터 결과만이다. 구현의 시계 오차 동작은 측정하지 않았다. 호스트마다 다른 오프셋도 다루지 않았다(등록서 10절).
- E05 C-E06 ②를 따랐다. 그래서 θ > 0 호스트는 R이 cert_k / CRL_k에 서명하기 전에 주기 조회를 보낸다. θ = +σ 조건에서 보류와 N3가 늘어난 데에는 이 모형 선택이 들어 있다(E05 README 한계 3과 같은 성질).
