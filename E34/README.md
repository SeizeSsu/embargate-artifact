# E34 — Lost range responses and gate-state restarts (main paper, Section V-G)

Run E34 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E15/`.
- **Main output files**: `results.csv`, `summary.csv`, `checks.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E34 — 범위 응답 손실 · 오류 · 게이트 상태 재시작 복구

- **무엇을**: 범위 응답(`/epoch/range`)이 사라지거나(F1a · F1b · F1c) 요청과 다르거나(F2), catch-up 앞뒤에 게이트 상태가 재시작될 때(F3a · F3b), 현 구현(NR)과 복구 규칙(RC60 · RC300 · RC300w)이 안전(N1 · 낡은 상태 허가 · 번호 감소 적용)과 복구(stuck · R_rec)에서 어떻게 되는지 논리 시계로 잰다.
- **등록**: `01_B09_사전등록.md` v1 — 0절(공통 규칙 · P0) · 3절(E34) · 5–8절. 설계 요약 `02_설계.md` "설계 v1.5". 결정 (RC300w 포함) · (게이트 상태 재시작 + 실제 디스크 체크포인트 파일, 프록시 프로세스 재시작 아님).
- **재현 명령 한 줄**(이 폴더에서, E08 venv와 같은 freeze의 venv): `..\E08\_env\venv\Scripts\python.exe -B run.py --config config.yaml`
  - 실제 실행: 동기화 폴더 밖 로컬 복사본 `<home>\p7_e034_local\../E34`에서 `<home>\p7_e019_local\venv\Scripts\python.exe`(E19 로컬 venv, 아래 P0-7)로, `PYTHONUTF8=1`.
  - 시험 실행(값은 버림): `... run.py --config config.yaml --out <다른 폴더> --seeds 1,2`
- **예상 실행 시간**: 약 1시간(이 기계, 병렬 14). 등록 추정 15–60분. 시간 대부분은 RC300w의 체크포인트 파일 쓰기다(아래 "실행 시간").
- **규모**: 21(조건 × 방식) × 3칸 × 시드 1–200 = 12,600회 + H3-34 확인 600회 + H5-34 두 번째 전체 실행.
- **환경**: `env.txt`(명령 출력 그대로). Python 3.10.11. 설치 0 · 네트워크 0 · 비용 0.

## 출력 파일

| 파일 | 내용 |
|---|---|
| `results.csv` | 실행(조건 · 방식 · 칸 · 시드)마다 1행, 첫 시도 값. 12,600행 |
| `hosts.csv` | (실행, 호스트)마다 1행: 주입 성립 · t_f · stale_ticks · R_rec · stuck · N1_rec · N2_rec · 요청 수 · 바이트 · 복구 경로 개수 · Δstale(`d_stale`) · extra_req · extra_bytes |
| `summary.csv` | (조건, 방식, 칸)마다 1행. 등록 3-9절 표 E34의 열 |
| `verdicts.csv` | 3-8절 판정 줄: 무효 · H13(S) · H14(Lv) · NR 관찰 · 주입 불성립 5% 초과 여부 |
| `checks.csv` | 3-7절 회귀 H1–H5-34 + E21-03 k_r 확인 |
| `status.json` | 회계(계획 · 첫 시도 완료 · 실패 · 불성립 대상 없음 · 재시도 행) · 판정 |
| `h5_part_sha256.csv` | H5-34: 두 번의 전체 실행의 부분 파일 sha256 |
| `results_retry.csv` | 재시도 행이 있을 때만 |
| `log.txt` | 실행 기록(시작 · 끝 시각, 입력 sha256, 작업별 완료, 확인, 판정) |
| `console_stdout.txt` · `console_stderr.txt` | 표준 출력 · 오류 그대로 |
| `local_copy_sha256.csv` | 원본 대 로컬 복사본 sha256 |
| `parts_no_logs.zip` | `parts/`(작업 = 조건 · 방식 · 칸 · 시드 묶음별 results · hosts · ktrace(K0만)) 압축본. 사건 로그 `logs.jsonl.gz`는 크기 때문에 로컬 복사본 `<home>\p7_e034_local\../E34\parts\`에만 있다(각 실행 로그의 sha256은 `results.csv` `log_sha256`) |
| `manifest_sha256.csv` | 이 폴더 파일의 sha256 · 바이트 |
| `code/` · `run.py` · `config.yaml` | 실행 코드 · 설정 |

## 실행 전 점검 P0 (등록 0절)

- **P0-4**: `E21/code/e021h.py`의 `Ctl` · `GenSched` · `GenLinkView`는 바꾸지 않고 재사용할 수 있다(바이트 복사, sha256 907bd32c…). `E021Link`는 재사용하지 않았다 — 주입 종류가 R1–R5(호스트 0만)라 E34 주입(G · F1 · F2, 10호스트)과 다르다. 같은 위치(응답 전달 순간)에 같은 지연 추첨 순서로 `E034Link`를 새로 썼다. `restart()`는 E21 `run.py` 204–224행 절차를 그대로 옮기고 호스트 번호만 인자로 받게 했다. `E15/config.yaml` direct 칸 = D06m1 · D06m2 · D06m4 · D16m1 · D16m2 · D16m4 · G15, 시드 1–30. 그래서 H1-34의 기준 범위는 세 칸 × 시드 1–30(90 키)이다.
- **P0-5**: `registry.py` 200–213행 — `/epoch/latest` = 마지막 서명 인증서의 정규 바이트, `/epoch/range?from=a&to=b` = `certs[a:b+1]`의 정규 바이트. `crypto.py` 29–37행 — 서명 실패는 `ValueError("bad signature")`. `core.py` 231–244행 — 범위 불일치 · 사슬 끊김은 `RuntimeError`. 범위 응답 본문은 `bytes`라 `len()`으로 센다(`range_bytes`).
- **P0-7**: `<home>\p7_e019_local\venv`(E19 로컬 venv)의 `pip freeze` 72줄 = `E08/env/pip_freeze_venv.txt` 72줄, 차이 0줄. 새 설치 0.
- P0-1 · P0-2 · P0-3(E33) · P0-6(E35)은 이 실행 대상이 아니다.

## 구현 선택 (등록에 없는 결정, 결과 전 고정)

- **E34-01 응답 버림 시점.** 주입은 응답이 전달되는 순간(ARRIVE 사건)에 판단한다. 버린 응답은 게이트에 전달하지 않는다(콜백 없음). 지연 추첨 · 레지스트리 호출 · 사건 예약 순서는 `HostLink.send`와 같다. 그래서 t_f = 처음 버린 k_r 최신 응답이 도착했을 틱 = 버린 응답 도착 틱의 최솟값.
- **E34-02 "t_f 뒤 범위 응답".** F1a · F1b · F2: t_f가 정해진 뒤(같은 틱 앞선 ARRIVE 포함) 도착하는 범위 응답을 도착 순서로 센다. F1c: 범위 요청 송신 틱이 [k_r L, k_r L + 600)이면 버린다(등록 문구 그대로 송신 틱 기준). F2의 대체 본문 = `registry.handle("/epoch/range", from − 1, to)`(진짜 서명 인증서). from = 0이면 바꾸지 않고 `f2_from0`에 센다.
- **E34-03 F3b 재시작 시각.** 호스트의 t_f가 정해진 뒤 그 호스트가 보낸 첫 범위 요청의 송신 틱 + 1, 등급 SEND. 호스트마다 1회. 성립 = 재시작 순간 옛 게이트의 catch-up이 걸려 있음.
- **E34-04 예외 정지(E21-07).** 모든 실행에서 게이트 콜백의 `RuntimeError`를 E21-07대로 처리한다(E21은 R3에서만 켰다). 예외가 없으면 동작 · 로그는 같다(H1 · H3로 확인).
- **E34-05 낡은 상태 틱.** 틱 t의 k_H = 그 틱의 모든 사건 뒤 현재 세대 게이트의 값. k*(t) = ⌊(t − d)/L⌋(t ≥ d), 아니면 0. stale_ticks = [t_f, T)에서 k_H < k*(t)인 틱 수. R_rec = t_f 이후 첫 낡은 구간의 [시작, 끝) 길이. t_f 뒤 낡은 구간이 없으면 R_rec = 0(`rec_start` 빈칸). 끝이 T면 `censored` = 1. stuck = 기준 틱 r 이후 첫 낡은 구간이 T까지 이어짐(r = t_f, F1c는 max(t_f, k_r L + 600)).
- **E34-06 N1_rec · N2_rec 구간.** 판정 틱이 [t_f, t_f + R_rec]에 든 호출(그 호스트). N2_rec 분모 = 데우기 뒤 정상 호출, `restart` 거부 호출 제외(E21-08과 같은 처리).
- **E34-07 복구 경로 개수.** abandon = 기한 점검에서 버린 catch-up 수. range_error = RC-2로 버린 범위 응답 수(같은 "버린다" 절차를 돌지만 abandon에는 넣지 않는다). retry = "버린다" 절차 안에서 다시 시작한 범위 요청 수. late_ignored = 버린 요청의 늦은 응답 수. ckpt_missing = 체크포인트 파일이 없어 냉 시작한 수(ckpt_reject와 따로 센다).
- **E34-08 RC300w의 K0 짝.** 등록 3-4절에서 RC300w는 K0를 돌지 않는다. Δstale · extra_req · extra_bytes의 K0 짝은 같은 칸 · 시드 · 호스트의 RC300 K0로 잡는다(고장 · 재시작이 없으면 체크포인트는 판정 · 요청을 바꾸지 않는다).
- **E34-09 요청 · 바이트 수.** 링크에서 보낸 `/epoch/latest` · `/epoch/range` 요청 수와 레지스트리가 낸 범위 응답 바이트(버린 응답 포함), 실행 전체(데우기 포함), 모든 세대 합.
- **E34-10 병렬 · 묶음.** 병렬 14 프로세스, 시드 묶음(RC300w 10개, 나머지 50개). 결과는 병렬도 · 묶음과 무관하다(논리 시계, H5-34). 등록 3-4절 · E21의 병렬 8에서 바꾼 이유: RC300w 실행 1회가 이 기계에서 약 15초(체크포인트 쓰기 1회 + os.replace 약 70 ms, 측정 기록은 아래)라 병렬 8이면 등록 추정 60분을 넘는다.
- **E34-11 S(H13) 분모.** 3-3절 "불성립 (실행, 호스트)는 판정 분모에서 뺀다"를 실행 단위 지표(N1_run · allow_stale · dec_apply)에는 "성립 호스트가 1개 이상인 실행 + K0 전부"로 적용했다. 모든 완료 실행 기준 값도 `summary.csv` `safety_ok_all_runs`에 둔다.
- **E34-12 체크포인트 파일.** 실행마다 `<out>/parts/_ckpt/<작업>/h<호스트>.json`(+ `.tmp` → `os.replace`). 실행 시작 때 지우고, 작업이 끝나면 폴더를 지운다. 내용 = {k, last_hash, cert(적용한 마지막 서명 인증서), deny · rev_servers · quarantine · approved 정렬 목록}, JSON(sort_keys).

## 실행 시간 (실행 관리 기록, 지표 아님)

- 시험 측정(2026-12-10, 이 기계): 단일 실행 D16m2 시드 5 — K0 NR 0.46초 · F1a RC60 0.57초 · F3a RC300w 14.85초. 체크포인트 쓰기 100회 측정: 쓰기 약 29–32 ms + os.replace 약 37–47 ms(로컬 폴더 · 임시 폴더 둘 다 비슷, 8프로세스 동시에도 비슷).
- venv python 시작이 느려(수십 초) 작업 프로세스 시작에 시간이 든다.
- 본 실행: 2026-12-10 09:43:51–10:59:42 KST(`log.txt`), 약 76분 = 1차 약 38분 + H5-34 2차 약 38분. **등록 자원 추정 15–60분을 넘었다.** 1차가 끝난 뒤 남은 일이 H5-34 결정성 확인뿐이라 중단하지 않고 끝까지 돌렸다(중단하면 집계 · 확인이 하나도 남지 않음).

## 판정 결과가 나온 곳

- `verdicts.csv` 1–3행(무효 여부 · H13 · H14), `checks.csv`(H1–H5-34), `summary.csv`(표 E34), `hosts.csv`(stuck 호스트 행).
- 관찰(판정 아님, `hosts.csv` stuck = 1 · established = 1 · method ≠ NR 11행): F3a RC300w 10행은 재시작(t_f) 뒤 낡은 구간이 없다가 실행 끝 무렵(시작 틱 5410–5760) 시작한 낡은 구간이 T = 6000에서 잘린 경우다. F1b RC300 D06m2 시드 191 호스트 1은 t_f = 3601 뒤 범위 요청이 6번 연달아 기한 300 안에 답을 받지 못했다(주입 버림 3 · 기한 뒤 도착 3, 이 행 `abandon` 6 · `late_ignored` 3). 낡은 구간은 3610에서 시작해 T까지 이어졌다. 3-8절 규칙대로 모두 stuck으로 센다.
