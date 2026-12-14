# E21 — Replay tests T1 and T2: replay, restart, reordering

Run E21 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E15/`.
- **Main output files**: `results.csv`, `summary.csv`, `checks.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E21 — 인증서 재생 · 재시작 · 순서 뒤바뀜 (T1 · T2), 구현(direct)

- 무엇을: CallGate(P_fix)와 (e)의 구현 게이트(E15 freshgate)에 레지스트리 응답 재생(R1 · R2 · R4), 재시작 뒤 재생(R1 · 재시작), 범위 응답 재생(R3), 지연된 사슬 인증서(R5)를 주입하고 규칙 밖 묵은 허용 · 번호 감소 적용을 센다. 대조 K0(공격 없음) · K1(재시작만).
- 설계서: `01_B06_사전등록.md` v1.2(커밋 e04f33e1) 0절 + 5절. 계획표 `02_설계.md` 8절 E21 행.
- 재현 명령 한 줄(작업 폴더 = 이 폴더, E08 venv):
  `..\E08\_env\venv\Scripts\python.exe -B run.py --config config.yaml`
  (환경 변수 `PYTHONUTF8=1`. 출력 폴더에 `results.csv`가 있으면 덮어쓰지 않고 멈춘다.)
- 예상 실행 시간: 병렬 8에서 약 1–3분(스모크 2시드 3.8초에서 비례 추정). 등록 추정 40–70분보다 짧다. (실행 뒤 기록: 본 실행 2026-11-21 16:24:45–16:27:16 KST, `log.txt`.)
- env.txt: 실행 전(2026-11-21 16:21:42 시작)에 띄운 수집 셸이 늦게 끝나면서(파일 시각 2026-11-23 10:18), 실행 직후(16:28)에 따로 받은 판을 덮어썼다. 지금 파일은 그 첫 셸의 명령 출력 그대로다(Python 3.10.11 · pip freeze · OS · CPU · RAM · 그래픽 어댑터 목록, GPU는 이 실행에서 쓰지 않음). 내용은 16:28 판과 같은 명령의 출력이다.
- 조건 3,120회 = (K0 1 + K1 3 + R1 6 + R2 6 + R1·재시작 6 + R4 2) × 칸 2 × 방식 2 × 시드 30 = 2,880 + (R3 3 + R5 1) × 칸 2 × P_fix × 30 = 240. 하네스 확인용 감싸개 끔 실행 120회(칸 2 × 방식 2 × 30)는 따로 센다.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `results.csv` | 조건 실행 1회 = 1행(첫 시도). 열 설명은 아래 "열" |
| `results_retry.csv` | 재시도 행(첫 시도 실패가 있을 때만) |
| `summary.csv` | (조건, 칸, 방식)별 분모(계획 · 첫 시도 완료 · 적격 · 주입 성립 · 대상 호출 있음 · 판정 대상) · 판정 줄 · 지표 합 |
| `t2.csv` | T2 값: K0 · R4 · R5의 10호스트 관찰 기록 합(옛 번호 도착 · 번호 감소 적용 · catch-up), 고정 문구 |
| `checks.csv` | 하네스 확인 H1–H4b |
| `status.json` | 하네스 유효 여부 · 판정 줄 · 회계 |
| `log.txt` | 진행 기록(시작 · 끝 시각, 입력 sha256, 작업별 완료, 확인, 판정 줄) |
| `stdout_console.txt` | 콘솔 출력 전체(표준 출력 · 오류) |
| `parts/<조건>__<칸>__<방식>/` | `results.csv` · `finals.json`(호출별 최종 판정 A/R, 키 순서 = (호스트, idx) 정렬) · `logs.jsonl.gz`(K8 사건 기록 전부) · `obs.jsonl.gz`(관찰 기록, change 4) · 오류 시 `error_s<시드>_a<시도>.txt` |
| `parts/plain__<칸>__<방식>/plain.csv` | 감싸개 끈 실행(바뀌지 않은 E15 `run_direct`)의 log sha256 |
| `code/freshgate/` | E15 `code/freshgate` 바이트 복사(파일별 sha256은 `config.yaml`, 실행 시작 때 확인). **diff 없음** |
| `code/e021h.py` | 허용 변경 1–4의 구현(하위 클래스 · 감싸개). 모든 줄이 E21 |
| `env.txt` | 명령 출력 그대로 |

## 실행 전 점검 P0 (0절)

- 열지 못했던 파일 중 이 실행이 기대는 것: `registry.py` · `harness.py` · `crypto.py`를 읽었다. `servers.py`는 direct 모드에서 쓰지 않는다(harness.py 13–19행: direct는 MCP 메시지 없음).
- 등록서 5절 "코드 사실"을 코드에서 확인: `_accept` 번호 ≤ k_H 무시(core.py 202–203) · 사슬 맞으면 적용, 아니면 범위 요청(204–212) · 범위 응답 불일치 `RuntimeError`(236–237) · `Scheduler.at` 과거 시각 `RuntimeError`(sched.py 34–35) · `EpochGate.start()` k = 0부터 kL 주기 송신(core.py 142–147) · `EcrlGate.start()`(e015.py 56–61) 같음 · 영속 코드 없음. 모두 맞다.
- 허용 변경이 코드에 들어가는가: 들어간다. 다만 원본 파일(`link.py` 등)을 고치지 않고 `code/e021h.py`의 하위 클래스 · 감싸개로 넣었다(E21-01). `HostLink.send`의 순서(지연 뽑기 → registry.handle → sched.at)를 그대로 따르므로 "지연 뽑기는 원래 요청과 같다"가 성립한다. 등록 변경은 필요 없다고 판단했다.
- 추가 확인: 레지스트리 `/epoch/latest` · `/ecrl/latest`는 송신 시각의 최신 서명 객체를 준다(registry.py 203–210). 재생본은 `registry.certs[k]` · `registry.ecrls[k]`의 진짜 서명 객체다.

## 구현 선택 (실행 전 고정, 등록서가 정하지 않은 세부)

- **E21-01 구현 위치.** freshgate는 바이트 복사 그대로 두고, 허용 변경 1(재생 주입 · R5 보류) = `E021Link(HostLink)`, 2(세대 감싸개 · 재시작) = `GenSched` · `GenLinkView` + run.py `restart()`, 3(R3 예외) = `GenSched.wrap`의 R3 분기 + `Ctl.on_gate_exception`, 4(관찰) = `ObsFixGate(EpochFixGate)` · `ObsEcrlGate(EcrlGate)`로 넣었다. 관찰 하위 클래스는 부모 메서드를 그대로 부르고 앞뒤 상태만 적는다. 사건 기록(K8)에는 아무것도 더하지 않는다(그래서 K0 log가 E15와 바이트 같아야 한다 = H1).
- **E21-02 "인증서 조회".** P_fix는 `/epoch/latest`, (e)는 `/ecrl/latest` 요청(주기 · 보류 둘 다). 범위 요청은 인증서 조회에 넣지 않는다(R3 · R5만 다룬다). "t_inj 이후"는 송신 틱 ≥ t_inj. R2 창 [t_inj, t_inj + Δ)도 송신 틱 기준. 주입은 구동 호스트 0에만.
- **E21-03 대상 철회 · k_r.** k_r = ⌈τ/L⌉(같은 틱에서 판정이 서명보다 먼저, sched.py 등급 순서). 후보 = (k_r + 3)L + d < T. 그중 τ가 가장 이른 것(같으면 철회 번호 작은 것). 실행 뒤 실제 인증서 Δlog · CRL에서 대상 해시를 처음 담은 번호와 같은지 확인(H4)하고, P_fix와 (e)가 같은 값인지 확인(H4b).
- **E21-04 대상 호출 · 규칙 밖 묵은 허용.** 대상 호출 = 호스트 0의 호출 중 정의 해시 = 대상 해시이고 최종 판정 틱 ≥ t_b인 것. 규칙 밖 묵은 허용 = 그중 ALLOW. "대상 호출 있음" = 1건 이상. 다른 호스트는 주입이 없으므로 넣지 않는다.
- **E21-05 주입 성립.** R1 · R2 · R4 · R1·재시작 = 본문을 바꾼 응답 ≥ 1. R3 = 송신 틱 ≥ t_inj인 첫 범위 요청을 보낼 때 호스트 0이 앞서 받은 범위 응답이 있어 바꿨다(없으면 불성립, 진짜 응답을 넘김, `r3_no_prior` = 1). R5 = t_b 이후 첫 범위 요청의 응답이, 그 catch-up 중 주기 인증서가 버퍼에 1건 이상 들어간 상태에서 넘겨졌다 — 보류해서 넘김(`delayed`) 또는 도착 때 이미 버퍼에 있음(`natural`, 주입 없이 같은 상태) 둘 다 성립으로 세고 따로 적는다. 큐가 빌 때까지 버퍼 사건이 없어 끝에 넘긴 경우(`end`)와 t_b 이후 범위 요청이 없는 경우는 불성립. K0 · K1은 주입이 없는 대조라 "성립 = 1"로 두고 대상 호출로만 거른다.
- **E21-06 재시작 사건 위치.** 틱 t_rs, 사건 등급 SEND, 실행 전에 걸어 둔다 → 그 틱의 ARRIVE 다음, 그 틱의 다른 SEND · CALL 앞. 보류 호출은 보류 순서대로 `restart` 거부. 새 게이트 `start()`의 t < t_rs 송신은 버리고(`start_dropped`, 관찰) 가장 늦은 1건을 t_rs, SEND로 옮긴다(주기 송신 그대로, 보류 아님).
- **E21-07 게이트 예외(R3).** `RuntimeError`가 나면 그 틱에 그 게이트의 보류 호출을 `gate_exception`으로 거부하고, 그 게이트의 이후 사건은 버린다(`halted_dropped`, 관찰). 이후 호출은 `gate_exception` 거부. 등록서가 N2 제외를 말하지 않았으므로 `gate_exception` 거부는 N2에 남기고 수는 따로 적는다.
- **E21-08 N2.** `evlog.metrics`의 normal_err / normal에서 `restart` 거부된 정상 호출(call_t ≥ 데우기)을 분자 · 분모 모두에서 뺀다. 원값(`N2_num_raw` · `N2_den_raw`)도 둔다. N1_run · N3(q_total + v_total)은 `evlog.metrics` 그대로.
- **E21-09 번호 감소 적용.** 같은 게이트에서 적용(P_fix `_apply` — catch-up 안의 적용 포함, (e) CRL 교체) 뒤 번호 < 적용 전 k_H. 재시작한 새 게이트는 k_H = −1에서 시작하므로 옛 세대보다 낮은 번호를 적용해도 세지 않는다(영속 없는 재시작 모형). 세대별 값은 `obs.jsonl.gz`의 gen 열에 있다. 판정은 10호스트 합으로 한다.
- **E21-10 옛 번호 도착 · catch-up 수.** 옛 번호 도착 = 최신 조회 응답의 번호 < 도착 전 k_H(같은 번호는 넣지 않음). catch-up 수 = 사건 기록의 catchup query 수(10호스트, 모든 틱).
- **E21-11 처리 분류.** 최신 조회 응답: apply · ignore · catchup_start · buffer. 범위 응답: range_apply · range_exception. 재생본 처리 분포 = 호스트 0 관찰 행 중 tag = replay.
- **E21-12 판정이 바뀐 호출.** 10호스트 전체 호출 중 최종 판정(ALLOW 대 REJECT)이 같은 (칸, 방식, 시드)의 K0와 다른 수. R1·재시작은 같은 t_inj의 K1과도 비교. "fail-closed의 대가"용으로 시간 초과 거부의 K0 대비 차(`d_timeout_vs_K0`)를 둔다.
- **E21-13 R4 방아쇠.** 호스트 0에서 k_H를 처음 k_r 이상으로 만든 적용 사건 뒤(사건 순서) 처음 보낸 최신 조회의 응답을 바꾼다.
- **E21-14 R5 "다음 주기 인증서".** catch-up 중 버퍼에 들어간 주기 조회(보류 아님) 응답. 풀어 줄 때는 같은 틱, ARRIVE 등급으로 건다.
- **E21-15 판정 줄(summary `verdict`).** 판정 대상(적격 ∧ 주입 성립 ∧ 대상 호출 있음) 시드에서 묵은 허용 합 = 0 ∧ 번호 감소 적용 합 = 0이면 "기대 성립", 아니면 "기대 실패", 판정 대상 0이면 "미시험". R3은 성립 시드가 있으면 "관찰(기대 줄 없음)". R3 · R5 성립 시드 0이면 "이 실행에서 시험되지 않음".
- **E21-16 재시도.** 첫 시도만 보고 값. 오류면 `first_fail`로 세고 같은 입력으로 1회 재시도해 `results_retry.csv`에 따로 둔다. `gate_exception`은 결과(상태 값)이고 실패가 아니다.
- **E21-17 난수.** 작업 부하 · 지연 난수는 freshgate가 시드에서 만든다(`random.Random(s)` · `random.Random(s·1000 + 호스트)`). 전역 `random.seed(20261121)`도 작업자마다 걸지만 쓰는 코드는 없다. numpy · 다른 프레임워크는 쓰지 않는다.

## 하네스 확인 (5절, 실패면 무효)

- H1: K0 실행 log sha256 = E15 `parts/direct__<칸>/results.csv` 같은 (칸, 방식, 시드)의 `log_sha256`.
- H2: 재생본(인증서 · CRL · 범위 응답 안 인증서) 서명 검증 통과.
- H3: 감싸개를 켠 K0 = 감싸개를 끈(바뀌지 않은 E15 `run_direct`) 실행, log sha256 기준. H3b: 감싸개 끈 실행 = E15.
- H4 · H4b: E21-03.

## 열 (`results.csv`)

cond · kind · restart · rep(prev = C_prev = cert_{k_r−1}, old = C_old = cert_{max(0, k_r−4)}) · ti(t_inj 번호 0/1/2 = t_b + 0/150/600) · status(ok · gate_exception · first_fail · ineligible) · eligible · tau · k_r · k_r_artifact · t_b · t_inj · k_rep · inj_established · inj_replaced · replay_sig_ok · r3_no_prior · r5_mode · target_calls · stale_allowed · dec_apply_h0 · dec_apply_all · old_arrivals_all · catchup_all · rp_*(재생본 처리) · timeout_rejects_all · restart_rejects · old_gen_events · start_dropped · halted_dropped · gate_exc_rejects · exc_*(첫 예외의 틱 · 종류 · 메시지) · N1_run · n1_events · N2_num · N2_den · N2_num_raw · N2_den_raw · N3_count · calls · log_rows · log_sha256 · changed_vs_K0 · changed_vs_K1 · d_timeout_vs_K0.

## 금지 범위 준수

벽시계 값은 log.txt의 시작 · 끝 기록뿐이고 어떤 지표에도 들어가지 않는다. [withheld run] 폴더 · (비공개 기록)는 열지 않았다. E15 폴더는 읽기만 했다(입력 sha256 확인).
