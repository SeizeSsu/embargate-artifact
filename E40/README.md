# E40 — Round trips with registry queries and held calls (main paper, Section V-E)

Run E40 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder, Windows only): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py check`, then `run.py smoke`, then `run.py main` (the same command continues after an interruption; the program refuses to start the main run while Dropbox runs, unless `--allow-dropbox` is given). Recompute the csv files of the released measurement from `main/blocks/*.json`: `python -B analyze.py --out main` (standard library only); second sample (rounds 1–3): `python -B analyze.py --out repro --rounds 3`, then `python -B analyze.py --compare main repro` (writes `repro/repro_compare.csv`). The run notes call the interpreter `$py`; the original run used a local copy of the E08 venv.
- **Environment**: Python 3.10; implementation and timing runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Inputs**: none outside this folder. The reused code in `code/` (byte copies from E35 and E37) is checked against `fixed_sha256` in `config.yaml` and the file list in `manifest_sha256.csv` at every start.
- **Seeds and settings**: `config.yaml`.
- **Main output files**: `main/` (`results.csv`, `summary.csv`, `diffs.csv`, `hypotheses.csv`, `blocks.csv`, `hold_late.csv`, `accounting.csv`, `log.txt`, `env.txt`, `blocks/`), `p0/` (pre-run checks), `repro/` (the same files for the second sample of rounds 1–3 on the same machine, with `repro/blocks/` and `repro_compare.csv`), `load_summary.csv`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Not released**: the old bundle `e040_bundle.zip`. `results_sha256.csv` lists the files as they were collected.
- **Edits for release**: `manifest_sha256.csv` and `fixed_sha256` in `config.yaml` were updated to the released bytes of the edited files; `origin_sha256.csv` and the sha256 values in logs are records of the original run.
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B13_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E40 — 호출 경로 벽시계 왕복: 호출마다 상태 질의 (a) 대 게이트

- **상태(2026-12-14): 본 측정 완료, 독립 재현 전.** 결과는 `main/`, 실험대장에 행 1개.
- **기준**: `01_B13_사전등록.md` v1 0절(환경 · 재시도 · 회계) · 4-1절 · 5절(R-40-1 · I-40-1 · I-40-2) · 6절 · 8절. 저자 결정(r ∈ {0, 10, 50} ms · 9조건 · 라운드 10 · Dropbox 정지), 저자 결정(시뮬레이션 보류 비율과 곱하지 않음).
- **측정 장소**: 측정 PC(등록 환경 그대로 — i5-13400, 기존 venv `%USERPROFILE%\p7_e019_local\venv`). 동기화 폴더 밖 로컬 복사본 `%USERPROFILE%\p7_e040_local`에서 돈다. 2026-12-14에 다른 PC에서 이 PC로 바뀌었다. 조건 · 라운드 · 시드 · 판정 줄은 그대로다.

## 사전 점검 P0-40 (`p0_check.py` → `p0/p0_log.txt`, `p0/p0_results.json`)

| 항목 | 결과 | 확인한 것 |
|---|---|---|
| P0-40-1 (a) 게이트 끼우기 | **된다. 등록 변경 없음** | `baselines.StatusGate`를 실행기 `code/e040proxy.py`가 끼운다. `freshgate.proxy` 모듈의 이름(`E015_METHODS` · `make_gate_e015` · `ProxyState` · `HostLink` · `assign_call_idx` · `anyio`)만 실행 때 바꾼다. `proxy.py`는 바이트 그대로다(sha256 대조) |
| P0-40-2 (a) 응답 서명 | **서명이 있고 프록시가 검증한다** | `registry.py` `/status`는 `crypto.sign_obj`(Ed25519)로 응답마다 서명한다. `StatusGate._on_status`는 `verify_signed`를 부른다. 시험: 응답 50개 → 검증 50번, 서명 1비트를 바꾼 응답은 거부, 철회된 정의는 REJECT. 그래서 PA는 "질의 + 검증"이고 I-40-1을 적용한다 |
| P0-40-3 PH 구성 | **방법 (i)로 된다** | 아래 절. 시험: 2,200호출 모두 DEFER → 질의 1 → 검증 1 → 적용 → ALLOW, 어긋난 호출 0 |
| P0-40-4 중계기 기록 | **요청마다 기록한다** | `e037net.py` `Relay.rows`: 레지스트리 응답 도착 ns · 내보낸 ns · 요청한 대기 ns · 늦음 ns. hold_late = (내보낸 ns − 응답 도착 ns) − r. 시험: r 0 · 10 · 50에서 요청당 1행, 일찍 나간 응답 0 |

`p0/`에는 `p0_log.txt` · `p0_results.json` · 환경 점검 JSON · `env.txt` · `smoke_console.txt`(연기 시험, 조건마다 데우기 5 + 15호출, 9/9 통과)가 있다. 모두 동작 확인이고 시간 값은 없다. 중단(Ctrl+C · STOP 파일 · 강제 종료) 뒤 이어 하기, 실패 주입 뒤 재시도, 집계, 복사도 축소 설정의 임시 복사본에서 확인했다(시간 값은 보지 않았고 그 폴더는 지웠다). PH0 · PA0은 전체 길이(200 + 2,000호출)로 한 번씩 시간 값을 저장하지 않고 돌려 오류 0을 확인했다.

## PH 구성 방법 — (i), 측정 전에 정함

1. 시작 상태는 PG와 같다. 논리 시계 61, 인증서 0 적용.
2. 호출 n(0부터)이 프록시의 `tools/call` 처리기에 들어오면 첫 줄(`assign_call_idx`)에서 프록시 시계를 d + 1 + L·(n + 1)로 옮긴다. 프록시 안의 대입 한 번이고 하네스 제어 메시지는 없다.
3. 게이트(P_fix, 바이트 그대로)는 에폭 n + 1의 인증서를 요구하지만 n까지만 있다. 그래서 DEFER → 최신 인증서 질의 → 중계기 r ms → 서명 검증 → 적용 → 재판정 → ALLOW가 프록시 안에서 끝난다. 호출마다 레지스트리 요청은 1이다.
4. 정기 질의(kL마다)는 PH에서 돌지 않는다. 호출이 왔을 때 인증서가 신선하지 않은 상태를 만드는 것이 이 조건이기 때문이다.

**등록 문서가 정하지 않았던 세부(측정 전에 정함: K40-1은 저자 결정, 정정 3):**
- **K40-1 인증서 서명 시점.** PH의 인증서는 블록 시작 때 모두 서명해 둔다. 레지스트리는 인증서 k를 시각 kL에 서명하고 호출은 그 뒤 61틱에 온다. 등록 표의 PH 경로(보류 → 조회 → 적용 → 재판정 → 허용)에도 서명이 없다. 원래 서버 코드는 질의가 올 때 밀린 서명을 그 자리에서 하므로, 그대로 두면 PH 왕복에 서명 한 번이 더 들어간다. 이 선택은 PH를 조금 짧게 만든다(EmbarGate에 유리한 쪽). 응답 바이트는 원래 레지스트리와 같다(59에폭 대조, 다른 것 0).
- **K40-2 레지스트리 지평.** PH는 호출마다 에폭 하나를 쓰므로 레지스트리 쪽 T만 300 × (2,200 + 2)틱으로 늘린다. 게이트 · 서버 설정은 E035와 같다. 정의 버전과 철회는 바뀌지 않는다(대조함). 철회 4건은 모두 데우기 구간에 든다.

## 코드

| 파일 | 내용 |
|---|---|
| `code/freshgate/` 20파일 · `code/block.py` · `code/e035proxy.py` | E35에서 바이트 그대로 복사 |
| `code/e037net.py` · `e037rt.py` · `e037proxy.py` · `pinrun.py` | E37에서 바이트 그대로 복사 |
| `origin_sha256.csv` | 위 26파일의 원본 sha256 = 복사본 sha256(모두 같음). 기댓값은 `config.yaml` `fixed_sha256`에도 있고 실행 때마다 대조한다 |
| `code/e040proxy.py` (새 파일) | 프록시 실행기(PT · PG · PA · PH) |
| `code/e040net.py` (새 파일) | `e037net.RegistryServer`를 상속해 시각만 프록시의 논리 시각으로 바꾼 레지스트리 서버 |
| `code/e040block.py` (새 파일) | 블록 1개. 측정 루프는 `block.run_block` 그대로이고, 서버를 띄우는 명령만 바꾼다 |
| `run.py` · `analyze.py` (새 파일) | 점검 · 연기 시험 · 본 측정 · 재현 · 묶기 · 집계와 판정 |
| `p0_check.py` · `make_bundle.py` | 사전 점검 · 묶음 만들기(묶음에는 안 들어감) |
| `requirements.txt` | E08 freeze 72줄과 같은 바이트 |
| `manifest_sha256.csv` | 실행에 쓰는 36파일의 sha256 |

새 파일은 등록 문서가 이름을 적은 `e040proxy.py` 말고도 `e040net.py` · `e040block.py` · `run.py` · `analyze.py`가 있다. 바이트 고정 파일은 하나도 바꾸지 않았다. 측정 전에 정정 표 4행으로 등록됐다(저자 결정). `post_summary.py`는 측정 뒤에 쓴 기술 정리(블록 부하 · 프로세스 고정 수)이고 판정에 쓰지 않는다.

## 구현 선택 (측정 전에 정함)

- K40-3 순서: `rng = random.Random(20261214)`, 라운드마다 등록 표 순서의 9조건을 `shuffle`(E35 K35-5와 같은 꼴).
- K40-4 부트스트랩: 변형(variant)마다 새 `random.Random(20261214)`, 조건 순서대로 블록 복원 추출, 10,000회, 최근순위 250 · 9,750번째(E35 K35-8). 짝은 등록된 것만: PA0−PG · PA_r−PH_r · PA_r−PA0 · PG−PT.
- K40-5 주 값 = 첫 시도. 첫 시도가 값을 남기지 못한 블록은 주 값이 없다(E37 K37-7a · E38 K38-4 선례, 저자 결정 · 정정 5). 재시도 값을 넣은 집계는 `*_retry` 변형으로 따로 낸다. 재시도는 그 라운드 끝에 1회다.
- K40-6 실행 오류 = 블록 실패 또는 PA · PH에서 호출 오류. D · PT · PG의 호출 오류는 R-40-1 위반이다. R-40-1 · I-40-1 · I-40-2 위반이나 보류되지 않은 PH 호출이 나오면 멈추고 `STOPPED.json`을 남긴다.
- K40-7 중단된 시도(값이 파일에 남지 않음)는 `attempts.jsonl`과 `accounting.csv`의 `interrupted_attempts`에 남고, 같은 시도 번호로 다시 돈다. 시간 값은 화면과 로그에 나오지 않으므로 값을 보고 중단할 수 없다. 코드 · CPU · 코어 배치가 첫 세션과 다르면 이어 하지 않는다. `run.py`만 강제로 죽고 블록이 혼자 끝까지 돈 경우 그 값은 첫 시도로 쓰고 `ended_without_orchestrator`로 센다.
- K40-8 invalid-timer: r > 0 블록에서 측정 호출의 hold_late p99 > 2.5 ms. `valid`(주 판정)와 `all`(전체)을 함께 낸다. r = 0에는 적용하지 않는다.
- K40-9 코어: 가장 빠른 등급의 물리 코어를 하나씩 쓴다(첫 논리 CPU만). 5개 이상이면 E38 배치 — 클라이언트 p1 · 프록시 p2 · 서버 p3 · 레지스트리와 중계기 p4 · `run.py`는 E 코어(없으면 p5 이후). 4개면 레지스트리와 중계기가 p0으로 간다. 4개보다 적으면 시작하지 않는다. 모든 프로세스가 `pinrun.py`로 뜨고 마스크를 되읽어 기록한다.
- K40-10 블록 앞 5초 부하 기록(Get-Counter)은 E035와 같다. 실행 중에는 자동 절전만 막는다. 전원 계획 · 서비스 · 시계는 바꾸지 않고 기록만 한다.
- K40-11 Dropbox가 돌고 있으면 본 측정이 시작되지 않는다(저자 결정). 직접 끄거나 `--allow-dropbox`를 붙인다(기록에 남음). 프로그램이 끄지는 않는다.

## 실행 (측정 PC, PowerShell)

설치할 것은 없다(venv 72패키지가 `requirements.txt`와 같음을 환경 점검이 확인한다).

```
cd $env:USERPROFILE\p7_e040_local
$py = "$env:USERPROFILE\p7_e019_local\venv\Scripts\python.exe"
```

1. 환경 점검: `& $py -B run.py check` — sha256 · 패키지 · 코어 · CPU/RAM/OS/전원 계획 · Dropbox 실행 여부와 활동(CPU · 입출력으로 어림) · CPU를 많이 쓰는 프로세스 목록. 아무것도 끄지 않는다.
2. 짧은 연기 시험: `& $py -B run.py smoke` (약 1–2분)
3. **Dropbox를 실행자가 직접 끈다**(저자 결정).
4. 본 측정: `& $py -B run.py main` (끊기면 같은 명령. 1.5–2시간, 등록 문서 추정)
5. **재현 명령(라운드 1–3)**: `& $py -B run.py repro`
6. 작업공간으로 복사: `& $py -B run.py collect --to "<workspace>\…\E40"` — `main\` · `repro\`로 들어가고 sha256을 대조한다. 덮어쓰지 않는다.

다른 PC에서 새로 설치할 때: Python 3.10.11 64비트 → `py -3.10 -m venv venv` → `.\venv\Scripts\python.exe -m pip install --no-deps -r requirements.txt`. 안내는 `RUN.md`.
`e040_bundle.zip`은 장소가 바뀌기 전에 만든 묶음이다(sha256 8f2d7cf45d7c…). 지금 `run.py`(프로세스 목록 · collect 추가)보다 옛 판이므로 쓰지 않는다.

출력은 `out\`에만 쓴다(`--out 폴더`로 바꿀 수 있고, 동기화 폴더면 시작하지 않는다). 연기 시험 출력은 `out\smoke\<시각>\`에 따로 있고 시간 값을 저장하지 않는다.

8절 재현은 "독립 재현자"를 요구한다. 같은 사람이 이어서 돌린 `repro`는 두 번째 표본이고, 독립 판정은 재현 검증자가 원값으로 따로 한다.

## 출력 파일 (`out/main`, `out/repro`)

| 파일 | 내용 |
|---|---|
| `log.txt` · `attempts.jsonl` · `sessions.jsonl` · `run_header.json` | 진행 · 시도(시작 · 끝 · 중단 · 부하) · 세션별 환경 점검 · 첫 세션의 코드와 코어 배치 |
| `env.txt` | 측정 앞뒤 환경(명령 출력) |
| `block_order.csv` · `blocks/` | 순서 · 블록 원본 JSON과 stderr |
| `results.csv` | 측정 호출 1개 = 1행 |
| `blocks.csv` | 시도 1개 = 1행(분위 · 오류 · 요청 수 · 판정 수 · hold_late · invalid_timer · 부하) |
| `hold_late.csv` · `violations.csv` · `accounting.csv` | 실현 대기 − r · 위반 · 회계 |
| `summary.csv` · `diffs.csv` · `hypotheses.csv` | 조건별 분위 · 분위 차와 95% 구간 · H26/H27 판정(변형별) |
| `repro_compare.csv` (`out/repro`) | 원 실행과 재현의 판정 · 분위를 나란히 |

## 실행 기록

- 2026-12-14 18:05:06 환경 점검(FAIL 0 · Dropbox 0), 18:05:23 시작, 19:17:19 측정 끝, 19:20:03 집계 끝(`main/log.txt`). 중단 0 · 세션 1.
- 시작 전에 코드 sha256이 정정 4행과 같음을 확인했다. 측정 중 코드 변경 없음.
- 회계(`main/accounting.csv`): 계획 90 · 첫 시도 완료 90 · 실패 0 · 재시도 0 · 결측 0 · 제외 0 · 미실행 0 · invalid-timer 0 · 위반 0. 재시도가 없어서 `*_retry` 집계는 없다.
- 환경 조건: 동기화 프로그램(Dropbox)과 백그라운드 프로그램 하나는 저자가 측정 전에 끔. 1–5분 간격 예약 작업과 다른 사용자 프로그램은 그대로 돎. 블록 앞 5초 평균 부하(load_summary.csv): 90블록 평균 3.57%, 블록 평균 범위 1.62–8.19%, 1초 표본 최대 20.60%.
- 블록이 도는 동안의 부하는 기록하지 않았다(블록 앞 5초만). 그래서 꼬리 값의 원인은 이 기록으로 가를 수 없다.
- hold_late(r > 0, 40블록): 블록 p99 최대 0.1681 ms(문턱 2.5 ms), 단일 최대 32.2894 ms(`main/blocks.csv`).
- 프로세스 720개 시작 모두 코어 마스크와 1 ms 타이머 성공, 남은 프로세스 0(`post_summary.py` 출력).

## 결과 (`main/summary.csv` · `main/diffs.csv` · `main/hypotheses.csv`; `valid`와 `all`이 같음)

| 조건 | p50 µs | p95 µs | p99 µs |
|---|---|---|---|
| D | 651.800 | 833.700 | 1130.400 |
| PT | 1599.800 | 2101.100 | 2654.100 |
| PG | 1583.100 | 2064.400 | 2427.900 |
| PA0 | 2337.800 | 3174.000 | 3917.100 |
| PA10 | 13110.600 | 13939.600 | 14372.200 |
| PA50 | 53708.400 | 54102.900 | 54840.300 |
| PH0 | 2262.500 | 3058.100 | 3525.700 |
| PH10 | 13194.000 | 14042.400 | 19129.500 |
| PH50 | 53687.200 | 54071.400 | 55165.600 |

| 짝 | p50 차 [95% 구간] µs | p95 차 | p99 차 |
|---|---|---|---|
| PA0-PG | 754.700 [647.800, 838.200] | 1109.600 [937.900, 1317.700] | 1489.200 [1085.100, 2316.900] |
| PA0-PH0 | 75.300 [-22.000, 155.700] | 115.900 [-51.100, 320.100] | 391.400 [-94.000, 1202.900] |
| PA10-PH10 | -83.400 [-170.300, 3.000] | -102.800 [-290.900, 17.100] | -4757.300 [-8704.200, 36.700] |
| PA50-PH50 | 21.200 [-34.100, 81.400] | 31.500 [-32.600, 85.700] | -325.300 [-3623.300, 449.800] |
| PA10-PA0 | 10772.800 [10693.300, 10874.700] | 10765.600 [10564.200, 10935.600] | 10455.100 [9630.900, 10895.400] |
| PA50-PA0 | 51370.600 [51295.100, 51466.000] | 50928.900 [50731.200, 51089.000] | 50923.200 [50065.600, 51441.000] |
| PG-PT | -16.700 [-101.100, 66.100] | -36.700 [-156.800, 87.900] | -226.200 [-2233.700, 34.300] |

- **H26 = 성립.** **H27 = 성립**(PH가 10% 넘게 짧지 않음, 불리 예측). `valid` · `all` 같음.
- PH 왕복에 인증서 서명 시간은 들어 있지 않다(정정 3).
