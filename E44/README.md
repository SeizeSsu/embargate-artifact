# E44 — Signing and verification times (main paper, Section V-L)

Run E44 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder, Windows): `powershell -NoProfile -ExecutionPolicy Bypass -File go.ps1 main` (measurement, statistics, environment record). `go.ps1` calls the interpreter `$env:USERPROFILE\p7_e019_local\venv\Scripts\python.exe`, a local copy of the E08 venv; set `$py` in `go.ps1` to `..\E08\_env\venv\Scripts\python.exe` or to your copy. Re-analysis of the released measurement without a new measurement: `python -B analyze.py --out main` (standard library only); reproduction rerun: `python -B analyze.py --out repro`, then `python -B analyze.py --compare main repro`.
- **Environment**: Python 3.10; implementation and timing runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Inputs**: none outside this folder (`ref/L39_table.csv` is a byte copy of an E39 output; `code/` and `bench/` are byte copies from E27, E36, and E39). Their sha256 values are in `config.yaml` and are checked during the run.
- **Seeds and settings**: `config.yaml` (input order, seeds, sha256 of fixed files); `PYTHONHASHSEED=20261124` is set by `go.ps1`.
- **Main output files**: `main/` (`results.csv`, `summary.csv`, `growth.csv`, `epoch_sign_calc.csv`, `fig_size.csv`, `checks.csv`, `validity.txt`, `log.txt`, `raw.json`, `samples/*.csv.gz`), `repro/` (the same files for the reproduction rerun, with `compare.csv`, `compare_growth.csv`, and the verifier's `out_of_tolerance.csv` and `recalc_independent.py`), `p0/`, `env_*.txt`, `재현.md`.
- **Reproduction rerun**: `repro/`; `env_before_repro.txt` and `env_after_repro.txt` are its environment records.
- **Edits for release**: the expected sha256 values in `config.yaml` were updated to the released bytes of the reused code; `manifest_sha256.csv`, `origin_sha256.csv`, and the sha256 values in logs are records of the original run.
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B13_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E44 — 서명 · 검증 시간: 메시지 크기 훑기(부 Z) · 네 인코딩의 실제 객체(부 O)

- **상태: 본 측정 완료(2026-12-14 21:39:00–22:48:08 KST, `main/log.txt`), 독립 재현 전.** 유효(`main/validity.txt`), 시도 1회, 재시도 없음. 코드 · 설정은 본 측정 전 커밋 19dc1171과 같다.
- **기준**: `01_B13_사전등록.md` v1(커밋 c0bbdfc2) 0절 · 4-5절 · 6절 · 8절, 저자 결정(정정 8–12). 측정 방법은 `01_B07_사전등록.md` 3-5 · 3-6 · 3-8 · 3-10절(E27)이다.
- 선택 실험이고 판정이 없다(기술 측정, 증가 꼴만).

## 재현 명령

로컬 복사본 폴더(동기화 폴더 밖, `%USERPROFILE%\p7_e044_local\E44`)에서 친다. 논리 CPU 0에 고정한다. 다른 프로그램을 끄지 않는다.

```
powershell -NoProfile -ExecutionPolicy Bypass -File go.ps1 main      # 본 측정 + 집계 + 환경 기록
powershell -NoProfile -ExecutionPolicy Bypass -File go.ps1 repro     # 재현(부 Z · 부 O 전체) + 대조
```

`go.ps1`은 `PYTHONHASHSEED=20261124`를 걸고 `run.py --config config.yaml --out <폴더>`와 `analyze.py`를 부른다. 폴더가 이미 있으면 아무것도 돌리지 않는다.
예상 시간은 약 1.2시간이다 `[추정]`: E27의 바이트당 시간으로 계산했다(부 Z 약 20분 · 부 O 약 50분). 등록 추정은 30–60분이다.

## 입력 344개

| 부 | 연산 | 입력 |
|---|---|---|
| Z | `sign`(Ed25519 서명만) · `verify`(검증만) · `jcs`(`canon.cbytes`) · `sha256` | n = 2^8, 2^9, …, 2^24바이트(17개) → 68 |
| O | `sign_obj` · `verify_obj`(`crypto.py` 함수, JCS 포함 — E27 (c1)–(c3)과 같은 경로) | λ {1, 10} × \|Rev_0\| {0, 10^3, 10^5} × 서로 다른 객체 23개 → 276 |

- 부 O 객체(K = 1000, L 300, d 60): `EC` = 사슬형 인증서 · `B<j>` = 에폭 j의 전체 목록((e) list_j이자 (f) base B_j, 바이트가 같다) · `D<b>` = 기준 b의 delta Δ_K · `TS_g` · `SNAP_g` · `LIST_g`.
- (f) 12구성은 모두 들어간다. 바이트가 같은 객체는 한 번만 잰다. `summary.csv`가 구성마다 객체를 잇는다.
- (f)의 base는 두 가지 뜻이 있다: Δ_K의 기준 B_b(K)와 레지스트리의 최신 base. 둘 다 잰다.
- 지표는 p50 · p99(최근순위)와 로그-로그 기울기(E27 growth 정의)다. 기울기 축은 부 Z가 n, 부 O가 |Rev_0|(0은 뺌, 점 2개)이다.
- `epoch_sign_calc.csv`는 **측정값이 아니라 계산값**(측정한 객체 p50의 합)이다. 두 열을 낸다: 에폭 K에서 서명하는 객체의 합, 그리고 base 주기 M으로 나눈 에폭 평균.

## 점검

- K-C1 기능(입력마다 전 · 후) · K-C2 객체 길이 = E39 `out/L/L39_table.csv`(96개 대조) · K-T1–K-T7(문턱은 E27과 같음. `bench/checks.py` 바이트 복사).
- 본 측정 전 점검 결과: `p0/smoke_log.txt` · `p0/smoke_validity.txt`. 연기 시험은 344개 입력을 모두 3번씩 돌리고 시간 값을 고정된 가짜 값으로 바꾼다. 로그에 시각도 적지 않는다.

## 구현 선택(측정 전에 정함)

- E44-1 부 Z 본문: 사슬형 인증서 꼴({k, L, d, seq, dlog, prev})에 항목을 들어가는 만큼 넣고, 남는 바이트는 `pad` 문자열로 채워 정확히 n바이트로 만든다. `sign` · `verify` · `sha256`의 시간은 본문 꼴과 관계없다. `jcs`만 관계있다. 목록 꼴은 `--z-body list`로 만든다.
- E44-2 부 Z의 `sign` · `verify`는 JCS를 넣지 않는다. JCS는 따로 잰다. `sign_obj` · `verify_obj`까지 재려면 `--z-ops`에 더한다.
- E44-3 측정 방식: `sha256`은 묶음(B = 201), 나머지는 단일(N = 2,001, 데우기 중앙값 > 10 ms면 201). `jcs`를 단일로 잰 이유는 범위가 큰 쪽에서 1회가 1초를 넘기 때문이다. 작은 n이 K-T3에 걸리면 E27 규칙대로 "해상도 미달"로 표시하고 쓰지 않는다.
- E44-4 시드: 순서 = `Random(20261214).shuffle`(부 Z · 부 O 한 목록) · `PYTHONHASHSEED` = 20261124(E27과 같음).
- E44-5 부 O 검증은 공개키 바이트를 받아 호출마다 키 객체를 만든다(게이트 경로와 같음). 부 Z `verify`는 만들어 둔 키 객체를 쓴다.
- E44-6 부 O 객체는 측정 전에 모두 만든다. 부 Z 본문은 입력마다 시간 밖에서 만든다.

## 파일

- `run.py` · `objects.py` · `analyze.py` · `go.ps1` · `env_capture.ps1` · `config.yaml`(JSON 형식. 입력 순서와 고정 파일 sha256 포함)
- `bench/timer.py` · `bench/checks.py` · `code/freshgate/`(E27 바이트 복사) · `code/e039enc.py`(E39) · `code/common36.py`(E36) · `ref/L39_table.csv`(E39)
- `p0/`(점검 기록) · `origin_sha256.csv`(원본 대조) · `manifest_sha256.csv`(이 폴더 전체) · `env.txt`(준비 때 환경)
- `env_before_main.txt` · `env_after_main.txt`(측정 전 · 후 환경)
- `main/`: `log.txt` · `raw.json` · `samples/` · `results.csv` · `summary.csv` · `growth.csv` · `epoch_sign_calc.csv` · `fig_size.csv` · `checks.csv` · `validity.txt`
