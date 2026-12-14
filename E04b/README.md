# E04b — Call-interval sweep with the epoch-certificate model and catch-up (input of E06, E11b, E17; not in the accounting table)

Run E04b of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONIOENCODING=utf-8 python run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E03/`.
- **Refers to development runs that are not released**: E04. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `verdict.json`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E04b — E04 재실행: 설계서 인증서 모형(Δlog 사슬) + Alg.2 따라잡기

- **왜**: E04 재현 검증(`../E04/재현.md` 21·88–101행)이 이탈을 찾았다. E04 run.py(sha256 b9835f09ca1a…)의 `ev_sign`이 cert_k에 전체 거부 집합을 넣었다. 그래서 최신 인증서 하나로 상태가 다 채워졌고, 누락 에폭 따라잡기 비용이 0으로 셈되었다. 저자 결정 ****(2026-11-13): 시뮬레이터에 설계서 인증서 모형과 Alg.2 따라잡기를 넣고 E04를 다시 돌린다. 판정 규칙은 사전 등록 그대로다.
- **설계서**: `02_설계.md` v1.1. 4-2절 96행(cert_k = Sig_R(k, L, d, seq_k, Δlog_k, H(cert_{k−1}))) · 4-3절 Alg.1(117–123행)·Alg.2 HostSync(125–134행)·Alg.3 CallGate(136–145행) · 4-4절 160행(누락 시 따라잡기 O(누락 에폭 수)) · 7절(N3-full·N3-core, 시드, 부트스트랩, 아웃라이어, 불변식) · 8절 E04 행(269행) · 2절 H3·H4(50–51행) · 8-1절(Δ 360, ρ 30).
- **무엇을**: E04와 같은 범위. g ∈ {1, 5, 10, 30, 60, 120, 300, 600, 1200, 3000} × r ∈ {0, 300} × d 60 × p_late 0 = 20칸(S01–S20) × 방식 6개(P · P_od · (a) · (a′)=`a_cache` · (b⁺)=`b_plus` · (c2)) × 시드 1–200 = 24,000회. 나머지 매개변수는 E04와 같다(`config.yaml`).
- **지표**: E04와 같다(N1 · N2 · N3-full · N3-core · 보류 수·길이 + 부트스트랩 CI). 더한 열: `catchup_queries`(누락 범위 조회 수) · `catchup_certs`(검증한 누락 인증서 수). 둘 다 이미 N3 안에 있다(q_cert·v_cert의 부분집합). 새 지표가 아니라 N3 구성 요소의 분해다.
- **출발 코드**: `../E04/run.py`(sha256 b9835f09ca1a…)를 복사해 고쳤다. 고친 곳: `ev_sign`(인증서 내용) · `send`(인증서 응답 인자) · `arr_cert`(Alg.2 사슬 점검) · 새 `accept_cert`·`arr_range` · `Host` 필드 2개 · 결과 열 2개 · 회귀(E04 대조 추가) · 비교 표 · 보고. (a)(a′)(b⁺)(c2) 경로와 작업 부하·지연 난수 생성은 바꾸지 않았다.
- **재현 명령**: `PYTHONIOENCODING=utf-8 python run.py --config config.yaml` (Python 3.10.11. 시뮬레이션은 표준 라이브러리만, 부트스트랩은 이미 설치된 numpy 2.2.6. 설치 없음. 단일 프로세스)
- **예상 실행 시간**: 이 PC에서 수십 분(E04와 비슷). 시각은 `log.txt`에 기록용으로만 있다. 지표·판정에 쓰지 않는다.
- **결정성**: 스모크(시드 1–5, 임시 폴더, 수치 폐기) 2회. 출력 14개 파일(log.txt 제외)의 sha256이 같았다. 두 회와 본 실행 사이 run.py 변경 없음(sha256 f1e8572ea90c…).

## 구현 해석 (설계서가 정하지 않은 것 — 본 실행 전에 고정, 결과를 본 뒤 바꾸지 않음)

B02 README I-01–I-19 · E03 README E-01–E-11 · E04 README C-01–C-12는 그대로 유지한다(E04 C-05 H4 판정 단위 · C-06 범위 축소 · C-07 H3 · C-08 교차점 포함). 아래 C-번호는 E04b에서 새로 정한 것이다. E04의 C-번호와 겹치지 않게 **CB-**를 붙인다.

- **CB-01 인증서 내용**(4-2 96행, Alg.1): cert_k = (k, Δlog_k, prev). Δlog_k = 직전 서명 이후 새로 판정된 철회 항목(이 시뮬레이터의 로그 항목은 REVOKE_DEF뿐). 같은 틱의 철회는 서명보다 먼저 처리된다(E04와 같은 사건 우선순위 I-03). 그래서 Δlog_0 ∪ … ∪ Δlog_k = E04의 cert_k 전체 집합이다. 사슬이 끊기지 않은 호스트의 상태는 E04와 같다.
- **CB-02 사슬 점검과 따라잡기 범위**(Alg.2 131행): 응답 c를 받으면 검증 1을 센다. c.k ≤ k_H이면 적용할 것이 없다(E04와 같음). c.prev = H(cert_{k_H})이면 Apply(c.Δlog), k_H ← c.k. 아니면 사슬 끊김이다. 호스트는 **범위 조회 1건** GET /epoch/{k_H+1..c.k}를 보낸다(레지스트리 조회 1). 범위 응답 **하나**에 요청 범위의 인증서가 모두 들어 있다(문자 그대로: 요청 1건 = 응답 1건). 호스트는 이미 검증한 c를 다시 검증하지 않는다. 누락 인증서 k_H+1..c.k−1을 하나씩 검증한다(누락 1개 = 검증 1). 그 뒤 Δlog를 에폭 순서로 Apply하고(누락분, 그다음 c) k_H ← c.k.
- **CB-03 지연과 진행 중 조회**: 범위 응답도 같은 지연 분포를 따른다(`delay(h)`, 같은 호스트 난수열에서 뽑음 — 그래서 따라잡기가 생긴 호스트의 이후 지연 값은 E04와 달라진다. P는 누락 0이면 뽑기가 없어 E04와 같다). Alg.2의 Fetch는 "on 응답 c" 처리(따라잡기 포함)가 끝나 k_H ← c.k가 될 때까지 진행 중으로 본다. 그래서 따라잡기 동안 그 호스트의 cert 채널 진행 중 표시를 켜 둔다. 이 동안 보류가 생겨도 새 latest 조회를 보내지 않는다(호스트·채널당 진행 중 조회 1건 — 4-2 103행, B02 I-07).
- **CB-04 따라잡기 중 도착한 다른 인증서 응답**: 검증 1을 세고 버퍼에 둔다. 따라잡기가 끝나면 도착 순서대로 같은 Alg.2 규칙(CB-02)으로 처리한다(오래된 것은 버림, 이어지면 Apply, 끊기면 새 따라잡기). P·P_sig의 주기 응답에만 생길 수 있다(P_od는 CB-03 때문에 새 조회가 없음).
- **CB-05 따라잡기 중 새 호출**: 게이트(Alg.3)는 그 시각의 k_H와 거부 집합으로 판정한다. k_H < k*(t)이면 보류한다. 보류 호출은 따라잡기가 끝날 때(k_H ← c.k 직후) 다시 판정한다. Δ 초과 보류는 E04와 같이 거부(fail-closed)다. 사슬 끊김을 탐지한 순간에는 상태가 바뀌지 않으므로 보류 재판정을 하지 않는다.
- **CB-06 처음 받는 인증서**: 호스트는 k_H = −1, H(cert_{−1}) = 시작값(genesis)으로 시작한다. cert_0.prev = genesis이다. 그래서 처음 받은 c가 cert_0이면 바로 Apply한다. c.k > 0이면 사슬 끊김이며 0..c.k−1을 따라잡는다(문자 그대로: 누적 상태는 Δlog를 모두 적용해야만 얻는다). 해시는 에폭 번호 토큰(k−1)으로 모형화한다. 위협 모델(5절)이 R을 정직·서명 위조 불가로 두므로 Verify는 항상 성공하고, 사슬 일치는 c.k − 1 = k_H와 같다.
- **CB-07 셈**(메시지 2항): 범위 조회 1건 = 레지스트리 조회 1(`q_cert`에 더함, 송신 시각 ≥ 데우기일 때). 누락 인증서 1개 = 서명 검증 1(`v_cert`에 더함, 범위 응답 도착 시각 ≥ 데우기일 때). 데우기 경계 규칙은 모든 조회·검증과 같다. `catchup_queries`·`catchup_certs` 열은 같은 규칙으로 센 부분 합이다. N3-core = N3-full − v_toolsig(E03 E-04)이므로 따라잡기 비용은 두 셈법에 모두 들어간다(철회 전파 비용이기 때문).
- **CB-08 적용 범위**: 같은 Alg.2 코드(`arr_cert`·`accept_cert`·`arr_range`)를 P·P_sig·P_od가 함께 쓴다. P_sig는 이 실행에 없다.
- **CB-09 회귀 점검**(메시지 3항): ① E03 대조(7절): g ∈ {10, 60} × r ∈ {0, 300} = E03 G09·G11·G13·G15 × P·(a)·(a′)·(b⁺)·(c2) × 시드 1–200의 행을 E03 형식 열로 만들어 `../E03/results.csv`·`results_extra.csv`와 바이트 대조한다. ② E04 대조: 20칸 × P_od 밖 5방식 × 시드 1–200의 행(E03 형식 열)을 `../E04/results.csv`·`results_extra.csv`와 바이트 대조한다. 호출 지시대로 어긋나도 멈추지 않고 차이를 그대로 낸다. 다만 설계서 7절에 따라 어긋나면 불변식 위반으로 판정이 "무효"가 된다(`verdict.json` `H4_verdict`). 규칙만 적용한 결과는 `H4_rule_result_ignoring_validity`에 따로 둔다. P_od 행이 E04와 같은 수는 참고로 로그에만 적는다.
- **CB-10 E04 탐침 대조**(참고, 판정 근거 아님): 검증자 탐침 출력(`ref_E004_probe_catchup.csv` = 임시 폴더 `E04_probe\catchup.csv` 복사본, sha256 45623008fd89…)의 r = 0 행과 E04b의 `catchup_certs`·`catchup_queries`(r = 0, 시드 합)를 `verdict.json`·`verdict.md` ⓪에 나란히 둔다. 탐침은 E04 동역학(따라잡기 지연 없음) 위에서 latest 도착 시각 기준으로 셌다. E04b는 따라잡기 지연과 진행 중 묶음이 동역학을 바꾸고 범위 응답 도착 시각 기준으로 센다. 그래서 값이 같을 이유는 없다.
- **CB-11 E04 대비 표**(`compare_E004.csv`): 칸 × 방식 × 지표(N1 · N1 p95 · N2 · N3-full · N3-core · 조회·검증 /1000 · 호출 수 · 보류 수 · 보류 p50·p95·max)와 칸 × 셈법의 H4 비·H4 성립·범위 축소 표시. 열 = E04 값 · E04b 값 · 차이 · 문자열 동일 여부. 입력은 `../E04/summary.csv`·`h4.csv`(sha256 `config.yaml`).
- **CB-12 실행 형태**: 단일 프로세스. 출력 파일 형식은 E04와 같다(results.csv는 끝에 열 2개 추가, summary.csv는 끝에 열 4개 추가, h4.csv는 끝에 열 2개 추가, regression.csv는 기준 열 추가).

## 회귀 점검 결과 (`log.txt` "regression check" 두 줄 · `regression.csv` 24,000행)

- vs E03: **PASS** 4,000/4,000행(results·extra 모두 바이트 동일). 블록 sha256 results 8a4ac1100903… = 8a4ac1100903… · extra 7b49c05a3cde… = 7b49c05a3cde…(E04와 같은 값).
- vs E04(P_od 밖 5방식 × 20칸 × 시드 1–200): **PASS** 20,000/20,000행(results E03 형식 열·extra 모두 바이트 동일). P 행은 바뀌지 않았다.
- `compare_E004.csv`: 값이 달라진 블록은 P_od와 H4 행뿐이다(`log.txt` "compare_E004" 줄, 다른 행 176/1,560).
- P_od 행 중 E04와 같은 행 1,582/4,000(참고, `log.txt`).
- E04 탐침 대조(CB-10, r 0, 시드 합, `verdict.json` catchup_vs_E004_probe_reference_only): E04b의 catchup_certs·catchup_queries가 탐침의 miss_certs·range_reqs와 g 10단계 모두 같았다 — 예: g 300 15,266 · 9,917 / g 600 21,912 · 9,376 / g 1200 24,668 · 6,604 / g 3000 19,734 · 3,279. P는 모든 g에서 0.

## 결과 (출처: `verdict.json` · `h4.csv` · `h3.csv` · `crossover.csv` · `summary.csv`)

- 24,000회 전부 완료. 시도 실패 0 · 결측 0 · 제외 0 · 불변식 182건 위반 0(`log.txt`, `invariants.csv`).
- **H4**: `verdict.json` H4_verdict = **H4 기각**. 어긋난 칸 6개 = g 600 · 1200 · 3000 × r 0 · 300, 모두 N3 조건(fail_N3)이고 N1 조건은 20칸 모두 성립. N3-core에서도 같다(H4_core_differs_from_full = false). `h4.csv` N3_P_od/min(N3_P, N3_a), r 0(r 300도 같은 값): g 1–10 1.0 · g 30 1.0000132 · g 60 0.99937 · g 120 0.99368 · g 300 0.91528 · **g 600 1.55157** [CI 1.5342, 1.5692] · **g 1200 2.47901** [2.4404, 2.5184] · **g 3000 3.97625** [3.9061, 4.0519]. P_od N1 최댓값 247–358(< 360).
- **범위 축소 규칙**: 두 r 모두 g ∈ {600, 1200, 3000}에서 N3_P_od > 1.1 · N3_a → 적용 범위 밖 시작 g = **600**(`scope_rule_out_of_scope_from_g_any_r`).
- **H3**: E04와 같다(P 행 불변). 점 규칙 어긋남 — (a)·(a′): S13·S14(g 300) · (b⁺): 없음 · (c2): S11(g 120, r 0)·S13(g 300, r 0), 둘 다 N3-core에서만.
- **교차점**(`crossover.csv`, full·core 같음, r 두 값 같음): (P, a) (300, 600] P<a → P>a(E04와 같음) · (P_od, a) **(300, 600] P_od<a → P_od>a**(E04: 교차 없음) · (P_od, P) (10, 30] equal → P_od>P, (30, 60] P_od>P → P_od<P.
- P_od 보류 최대 길이 120틱(E04 60틱) — latest 응답 + 범위 응답 두 왕복(`compare_E004.csv` hold_max).

## 출력 파일

| 파일 | 내용 |
|---|---|
| `run.py` | 시뮬레이터(E04 복사 + Δlog 인증서 + Alg.2 따라잡기) · 회귀(E03·E04) · 집계 · 부트스트랩 · H3·H4 판정 · 교차점 · E04 비교 · `verdict.md` 생성 |
| `config.yaml` | E04 설정 + run_id·설계서 판·회귀 입력 경로와 sha256 |
| `env.txt` | `python --version` · `pip freeze` · OS · CPU · RAM · GPU 명령 출력 |
| `ref_E004_probe_catchup.csv` | E04 검증자 탐침 출력 복사본(참고, CB-10) |
| `log.txt` | 실행 로그(sha256, 회귀, 진행, 판정 요약, 시각은 기록용) |
| `stdout_full.txt`, `stderr_full.txt` | 본 실행의 표준 출력·오류 원본 |
| `results.csv` | 행 = (칸, 방식, 시드) 1회. E04 50열 + catchup_queries · catchup_certs. 24,000행 |
| `results_extra.csv` | E04와 같은 형식(v_toolsig_init · n3_full · n3_core · n3_min) |
| `summary.csv` | 칸 × 방식 집계(E04 열 + catchup_queries · catchup_certs · 각 /1000) |
| `ci.csv` · `compare.csv` | E04와 같은 형식 |
| `h4.csv` | E04 형식 + Pod_catchup_queries · Pod_catchup_certs |
| `h3.csv` · `crossover.csv` · `fig_n3_vs_g.csv` · `invariants.csv` | E04와 같은 형식(불변식에 E04 회귀 1줄 추가) |
| `regression.csv` | E03 대조 4,000행 + E04 대조 20,000행(행별 바이트 동일 여부) |
| `compare_E004.csv` | E04 대비 칸별 차이(CB-11) |
| `verdict.json` · `verdict.md` | 판정(코드가 생성, 손으로 적은 수치 없음) |

## 실패 · 재실행 · 변경

- 스모크(시드 1–5, 임시 폴더, 수치 폐기) 2회. 이 실행 ID의 앞선 시도 두 번이 중간에 끊겼다(저자 보고: 폴더에 log·results 없음). 남은 편집 잔여 파일 `run.py.tmp.*`는 저자 허락으로 지웠다. 본 실행은 1회다.

## 한계

- 같은 PC에서만 돌렸다. 재현 검증 전이다(대장 "미실시").
- 인증서 크기(바이트)는 세지 않는다(설계서 지표 아님). 범위 응답 1건이 누락 수만큼 커진다는 점은 셈에 없다.
- P_od는 동기 칸만 돌았다(E04와 같은 범위).
