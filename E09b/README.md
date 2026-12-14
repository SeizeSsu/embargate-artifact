# E09b — Variant-P framework integration

Run E09b of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B unit_test_f1.py`, then `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (`--resume`, `--aggregate-only`).
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E08/`.
- **Refers to development runs that are not released**: E09. Steps that read these runs (mostly regression checks against a predecessor run) report missing inputs when rerun from this package.
- **Main output files**: `results.csv`, `summary.csv`, `verdict.md`, `checks.json`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E09b — 프레임워크 통합 재실행(프록시 모드, F-1 고침)

- **상태**: 준비만 끝남(2026-11-16). 본 실행(480회)·스모크 실행은 하지 않았다. 실험대장 행은 본 실행 때 더한다.
- **설계서**: `02_설계.md` 8절 E09b 행(284행, 변경로그 567행). 나머지 정의는 E09 행(276행)과 `../E09/README.md` E9-01…E9-14를 따른다. 아래 E9b 항목이 그 위에서 바꾸는 것만 적는다.
- **무엇을**: E09 코드를 복사해 프록시 결함 F-1만 고친다. 중계 허브(shim)의 순번 주입을 끈다. 설정 4 × 모드 2 × 시드 1–30 × 반복 2 = 480회를 논리 시계로 돈다.
- **재현 명령**(이 폴더에서): `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml` (중단 뒤 이어서: `--resume`, 집계만: `--aggregate-only`)
- **실행 전 단위 시험**: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B unit_test_f1.py` (서버·프레임워크 프로세스를 띄우지 않음)
- **예상 실행 시간**(기록용, 지표 아님): E09 실행 1회 평균 약 8.8 s × 480 ≈ 70분(설계서 행 추정과 같음).
- **환경**: E09와 같다. E08 `_env/venv`(Python 3.10.11)와 `_env/venv_lc`를 실행만 한다. 설치 0 · 네트워크 0(루프백만) · LLM 호출 0. 명령 출력은 `env.txt`(준비 때 기록).

## 고정 항목 E9b-01… (본 실행 전에 고정. 결과를 본 뒤 바꾸지 않는다)

- **E9b-01 그대로 두는 것.** E9-01(대상·설정 4) · E9-03(시나리오: G15, 방식 P, 호출 13회 = 철회 전 3 + 철회 뒤 10) · E9-04(L 300 · d 60 · Δ 360 · ρ 30) · E9-05(논리 시계 주입: 구동기의 `freshgate/advance`) · E9-07(프록시 없음 서버) · E9-09(지표 정의) · E9-10(허용 판정 출처) · E9-12(반복 일치) · E9-13(제외 없음, 오류 시 같은 시드 1회 재실행, 생존 상한 180 s)는 E09와 같다. 판정 로직·시계·코어(`core.py`)는 바꾸지 않았다.
- **E9b-02 바꾼 파일과 sha256(E09 대비).** `code/freshgate/`의 19개 중 `proxy.py` 하나만 바뀌었다. 나머지 18개는 E09 복사본과 sha256이 같다(`run.py`가 실행 때마다 대조). `core.py` 87ee01b751f2…(E09와 같음).

  | 파일 | E09 sha256 | E09b sha256 | 바꾼 줄(E09b 기준) | 무엇을 |
  |---|---|---|---|---|
  | `code/freshgate/proxy.py` | 39210c0688ae4757e9b4e9e9e89f649886da96978a8bbd0b76fe4d43eda274c2 | 20ad632d4e4a6d0d9f66994955eaa499b11c5b298ad01900474848d553c97af7 | 13–15(설명) · 45–62(`assign_call_idx` 신설) · 104–105(`counts`에 `seq_key_present`·`seq_key_mismatch`) · 195(`on_call_tool` 순번 = `assign_call_idx`), E09 175행 `idx = int((params.meta or {})[CALL_META])` 삭제 | F-1 고침 |
  | `code/e009/shim.py` | cc59ec3aa0884536c61046ae21d0ea4dc43c7ca4e5cbe0133c97254b7fbb0773 | b6d43114abc6c906c2208c3321dc86d65f3689d791165d6aab22cf93850035f8 | 9–12(설명) · 77–78(`--inject-seq`·`--stats` 인자) · 146 · 165(주입 조건에 `a.inject_seq`) · 173(주입 횟수) · 257–258(`shim_stats.json` 기록) | 순번 주입 끄기 |
  | `code/e009/direct_server.py` | 5e8358e2332b048ac26bc46a8ea3deb991f9312b10a581c32f709172cc3ad380 | 40abd451e43d5d8894f2efe93f50fd65d43a8bfc3c74fcb4ce3516a77bf83722 | 12–13(설명) · 24–25(import) · 57(`counts`) · 88(순번 = `assign_call_idx`), E09 87행 삭제 | 프록시 없음 서버도 E09에서 같은 키를 요구했다(E09 87행). 주입을 끄면 KeyError가 나므로 같은 함수로 바꿨다 |
  | `code/e009/drive_one.py` | 1e128e6e5fde36ea3cccc68b225615b441f555807a59f220d1a399a1b98b1dc0 | f2180a10e00bd89a3d5ad81bfa96b46f1679f82423c32d256cb597650539a5ee | 179–180 | 허브에 `--inject-seq`·`--stats` 전달 |
  | `code/e009/connector.py` | c1858ad6af0d… | 같음 | — | 변경 없음 |
  | `run.py` | 42199d0e372d92e11c63da998a5fc6f94bfca8c5635b770edcb232278d66be34 | b7f12ce34fd2c001ec354522ecafe423480f537e34ca8d28df4400922bca3c37 | 3–6 · 14 · 53–54(결과 열) · 195–197(spec) · 269–285(트래픽에서 주입 수 셈, 허브 stats 읽기) · 303–305 · 418–423(집계 열) · 435 · 440 · 451–457(기준 3) · 461–462 · 506–526(구현 대조: E09 복사본 기준 + 고정 sha256) | 집계·대조 |
  | `config.yaml` | — | — | `run_id` · `design_version` · `repeats` 2 · `order` · `resource.stop_after_minutes` 180 · `relay.shim_inject_seq` 0 · `parallelism` 1 · `implementation`(바뀐 파일 sha256) · `success.shim_seq_injected` | 설계서 행대로 |

- **E9b-03 F-1 고침의 규칙.** 프록시는 `freshgate/reset` 뒤 `tools/call`이 `on_call_tool`에 들어온 순서대로 0, 1, 2, …를 매긴다(`assign_call_idx`, `counts["calls"]`가 계수기). E09 허브 계수기와 시작값·증가가 같다. `_meta["io.freshgate/call"]`이 있으면 순번으로 쓰지 않고 대조만 한다. 있으면 `seq_key_present`, 프록시 순번과 다르면 `seq_key_mismatch`를 1 늘린다(결과 열 `seq_key_present`·`seq_key_mismatch`). 순서가 결정적인 이유: 구동기는 호출 k를 낸 뒤 `advance(n_calls = k)`가 끝나야(호출 k가 게이트에 들어가야) 다음 호출을 낸다(E9-05). 그래서 계수기에 동시에 들어오는 호출은 없다.
- **E9b-04 F-2 우회는 E09와 같다.** 프레임워크의 stdio 명령은 `code/e009/connector.py`(sha256이 E09와 같음)다. 구동기가 중계 허브와 서버 쪽을 먼저 띄우고, 프록시 프로세스 트리(자손 18개)가 생긴 뒤 0.5 s 여유를 두고 프레임워크를 연결기로 붙인다(`config.yaml` `relay`: `expect_descendants_proxy` 18 · `ready_margin_s` 0.5 · `ready_limit_s` 60, E09와 같음). 프록시 기동 지연(F-2) 자체는 고치지 않았다.
- **E9b-05 shim 순번 주입 끔과 그 셈.** `config.yaml` `relay.shim_inject_seq` = 0(`run.py`가 0인지 단언). 이때 허브는 호스트 줄을 바이트 그대로 서버 쪽에 넘긴다. 결과 열 `shim_seq_injected` = 그 실행의 `traffic.jsonl`에서 `dir = "host>child(meta)"`(허브가 다시 쓴 호스트 줄) 개수. 허브 자신의 셈은 `parts/<실행>/shim_stats.json`에 따로 남고 `shim_stats_injected` 열로 대조한다(요약 열 `shim_stats_missing`·`shim_stats_disagree`). 판정에는 `shim_seq_injected`만 쓴다.
- **E9b-06 반복·시드·순서.** 시드 1–30 × 반복 2 × 설정 4 × 모드 2 = 480회. 반복 우선 순서(E9-08과 같은 순서 규칙). 반복 2의 근거는 설계서 행("E09 반복 3회 불일치 0").
- **E9b-07 성공 기준(설계서 행 그대로).** 프록시 있음에서 4설정 모두 N1 < L + d(= 360), 프레임워크 코드 변경 0, shim 순번 주입 0. 프록시 없음은 동기로만(판정 없음). 반복 2. **허용 오차 0(정수).** `verdict.md`가 기계적으로 낸다: 기준 1 = 프록시 모드 각 설정의 완료 실행 모두 N1 < 360(E9-11과 같음) · 기준 2 = 코드 변경 0(E9-09 3번과 같은 점검) · 기준 3 = 두 모드 모든 완료 실행에서 `shim_seq_injected` = 0.
- **E9b-08 실행 전 단위 시험.** `unit_test_f1.py`. 프로세스를 띄우지 않고 `assign_call_idx`를 직접 부른다(T1–T7), config·구현 sha256을 대조한다(T8), E09 완료 611회의 서버 쪽 `call` 행 순서를 읽기만 해서 자체 순번이 E09 주입 키와 같았을지 본다(T9). 결과는 `unit_test_f1_log.txt`.
- **E9b-09 자원 중단 규칙.** 본 루프가 **180분**을 넘으면 다음 실행부터 하지 않는다(`log.txt` RESOURCE STOP, 남은 실행 = 미실행). 병렬도 1(`config.yaml` `parallelism`, `run.py`에 병렬 경로 없음).
- **E9b-10 아웃라이어.** 제외 없음(7절 258행, E9-13과 같음).

## 구현 선택(결과에 영향 없는 것)

- 순번 함수는 `proxy.py` 모듈 수준 함수 하나로 두고, 프록시 없음 서버가 그것을 import한다(규칙 한 곳).
- 단위 시험 파일과 그 로그는 이 폴더에 둔다(재현 패키지의 일부).
- 그 밖의 구현 선택은 `../E09/README.md` "구현 선택"과 같다.

## 출력 파일(본 실행 뒤)

E09와 같다(`log.txt` · `results.csv` · `summary.csv` · `verdict.md` · `checks.json` · `framework_pre.json`·`framework_post.json` · `logs_sha256.txt` · `parts/<실행>/`). 추가: `results.csv` 열 `shim_seq_injected`·`shim_stats_injected`·`seq_key_present`·`seq_key_mismatch`, `summary.csv` 열 `shim_seq_injected_sum`·`shim_stats_missing`·`shim_stats_disagree`·`seq_key_present_sum`·`seq_key_mismatch_sum`, `parts/<실행>/shim_stats.json`.

## 준비 기록(2026-11-16)

- 복사: `../E09/`의 `run.py` · `config.yaml` · `code/freshgate/`(19) · `code/e009/`(4). parts·결과·로그는 복사하지 않았다. E09 폴더는 고치지 않았다.
- 단위 시험(`unit_test_f1_log.txt`): T1–T9 PASS. T9 = E09 완료 611회, 호출 7,943건, 자체 순번 ≠ 주입 키인 실행 0. 수정 파일 5개 구문 분석과 `direct_server` import 확인.
- 스모크·본 실행: 하지 않았다(지시: 다른 작업 측정 중, CPU 사용 최소).

## 실행 기록(2026-11-17)

- `env.txt`를 실행 직전에 다시 기록했다(2026-11-17 02:37:12 +09:00, 준비 때 22:15 기록을 덮어씀. 머리 줄 외 내용은 준비 때와 같음).
- 스모크용 부분 실행 인자 `--only-seeds`·`--only-reps`(쉼표 목록)를 `run.py`에 더했다. 계획 목록을 거르기만 하고 실행 ID·순서·판정·집계 코드는 바꾸지 않았다. 걸러진 실행은 미실행으로 세지 않고 뒤의 `--resume`이 이어받는다. `run.py` sha256: b7f12ce34fd2… → 38c6ae1c2b470ddcb52a7bc25f7740943ba167b860a0427c557001f87adb3cb0.
- 스모크 명령: `PYTHONUTF8=1 ../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml --only-seeds 1 --only-reps 1`(8회, 본 실행과 같은 `results.csv`·`parts/`). 본 실행: 같은 명령에 `--resume`(필터 없음). 스모크가 쓴 `summary.csv`·`verdict.md`·`checks.json`·`framework_post.json`·`logs_sha256.txt`는 본 실행이 덮어쓴다. `framework_pre.json`은 스모크 때 만든 것을 `--resume`이 읽는다(첫 실행 전 상태).
