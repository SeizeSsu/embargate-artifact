# E23 — Definition-variant test T5

Run E23 of the EmbarGate code and data artifact. The heading gives the name that the paper uses for this run.

- **Rerun** (from this folder): `../E08/_env/venv/Scripts/python.exe -B run.py --config config.yaml --out rerun`, then `../E08/_env/venv/Scripts/python.exe -B run.py --compare . rerun`.
- **Environment**: Python 3.10; implementation and framework runs use the virtual environment `../E08/_env/venv` (recreate it as described in the top-level README). Set `PYTHONUTF8=1`.
- **Seeds and settings**: `config.yaml`.
- **Other released run folders named in code or configuration** (relative paths `../<run>/`): `../E08/`, `../E15/`.
- **Main output files**: `results.csv`, `summary.csv`, `log.txt`, `env.txt`, `재현.md`. `재현.md` is the record of the independent rerun (in Korean).
- **Notes**: The section "Run notes" below is the run record written when the run was made (most records are in Korean). Design and registration documents that it cites (for example `02_설계.md`, `01_B06_사전등록.md`) are internal and are not part of this package. Logs, data files and program output keep the internal run identifiers `P7-E0NN` (see the top-level README).

---

## Run notes

### E23 — 정의 변이 표 (T5 · 지적 5), E23-attempt1 재시도

- **이번 변경(저자 결정, E23-attempt1 재현 판정 "불일치" 뒤): M13 오른쪽 설명 = `unicodedata.normalize("NFD", 설명 전체)`(run.py가 `is_normalized("NFD")`로 확인). 그 밖의 변이 · 적용 표 · 코드는 E23-attempt1과 같다. 합성 정의 20개 sha256을 실행 전에 아래 표로 적었다.** 원 폴더 E23-attempt1은 고치지 않았다. 출발 파일 대비 diff: `run_py_vs_E023.diff`.

- 근거: `01_B06_사전등록.md` v1.2(커밋 e04f33e1) 7절 · 부록 A · 0절 공통 규칙 · 12절 자원. 설계서 `02_설계.md`.
- 무엇: 정의 23개(고정 F1–F3 + E15 합성 서버 정의 20개 S00–S19) × 등록 변이 M01–M21(적용되는 칸만) 쌍마다, 경로 J와 경로 S로 정의 해시 `canon.def_hash`가 바뀌는지 잰다. 해시 변화는 호출 허용 시험이 아니다(등록 7절).
  - 경로 J: JSON 텍스트 → `json.loads` → `canon.def_hash`.
  - 경로 S: JSON 텍스트 → `json.loads` → `mcp.types.Tool.model_validate` → `model_dump(mode="json", by_alias=True, exclude_none=True)` → `canon.def_hash`. 검증 오류면 `S_reject`.
- 난수 · 시드 없음. 결정적 계산만 한다.

## 재현 명령

```
"..\E08\_env\venv\Scripts\python.exe" -B run.py --config config.yaml --out .
"..\E08\_env\venv\Scripts\python.exe" -B run.py --config config.yaml --out rerun
"..\E08\_env\venv\Scripts\python.exe" -B run.py --compare . rerun
```
(첫 줄이 재현 명령 한 줄이다. 둘째 · 셋째 줄은 등록 7절의 "2회 실행 출력 바이트 동일" 확인이다.) 예상 실행 시간: 1회 수 초(등록 12절 상한 1분).

## 하네스 확인(등록 7절)
- `lib/fg/canon.py` = E15 `code/freshgate/canon.py` 바이트 복사. sha256 `bbfa4ff718920d665c5be0a70800c6ce3f83481ee7f2b915937d430a45016a08`. run.py가 복사본 · 원본 · 등록값 세 개를 매번 대조한다.
- `lib/fg/catalog.py` = E15 `catalog.py` 바이트 복사(합성 정의 20개의 출처). sha256 `81cbb9b0cf9ef10fe37a2d5e7be4de9fd7935b2d8da71c18010d93b3ab24650b`.
- 문자열 자체 점검: E15 `run.py`(sha256 `d81afd0a…4fb04dd9`) 799행의 `probe` 식을 그대로 읽어 평가하고 `canon._str(x) == canon._str_ref(x)`를 본다.
- SDK: E08 venv `mcp` 2.3.0을 실행만 한다(설치 0). run.py가 버전을 확인한다.
- 2회 실행 출력 바이트 동일: `determinism.txt`.

## 실행 전 점검 P0 (등록 0절)
- E23 관련 "열지 못한 것"은 `servers.py`다. 읽었다: 101행 `t.model_dump(mode="json", by_alias=True, exclude_none=True)` — 등록 경로 S와 같은 호출이다. `proxy.py` 167–169행 · `session.py` 39–41행도 같은 호출이다(확인). E15 direct 모드의 카탈로그는 `run.py` 330행 `Catalog([synthetic_profile(j) for j in range(5)], ...)`이므로 합성 정의 20개 = `synthetic_profile(j)` j 0–4 × 슬롯 0–3이다.
- 허용 변경: E23에는 기존 코드 변경이 없다(canon.py · catalog.py는 바이트 복사, 새 코드는 run.py뿐). 등록 변경 필요 없음.
- 합성 정의 S00–S19의 모양(catalog.py 18–32행): `name` · `title` · `description` · `inputSchema{type, properties{x{type, description}}, required["x"]}` · `annotations{readOnlyHint true, openWorldHint false}`. `_meta` · `icons` · `execution` · 숫자 · 비ASCII · null · `$defs` · `enum`이 없다.
- **적용 표(실행 전 고정).** 규칙: 부록 A의 "적용 대상 · 방법"이 가리키는 자리가 그 정의에 있을 때만 적용한다.

| 변이 | F1 | F2 | F3 | S00–S19 | 합성 정의 제외 이유 |
|---|---|---|---|---|---|
| M01 들여쓰기 2칸 | O | O | O | O | — |
| M02 최상위 · inputSchema 키 역순 | O | O | O | O | — |
| M03 1.0 ↔ 1 | | O | | | 숫자 없음 |
| M04 100 ↔ 1e2 | | | O | | 숫자 없음 |
| M05 0 ↔ -0.0 | | O | | | 숫자 없음 |
| M06 é 이스케이프 | | O | | | 비ASCII 없음 |
| M07 title null ↔ 삭제 | | O | | | null title 없음 |
| M08 `_meta` +1 | O | | O | | `_meta` 없음 |
| M09 `icons` | | | O | | `icons` 없음 |
| M10 `execution` | | | O | | `execution` 없음 |
| M11 since에 `"default": null` | O | | | | `$defs.Filter` 없음 |
| M12 설명 끝 공백 | O | O | O | O | — |
| M13 NFC ↔ NFD | | O | | | é 없음 |
| M14 `required` 순서 | O | | | | 원소 1개 — 뒤집어도 같은 텍스트 |
| M15 `enum` 순서 | O | | O | | `enum` 없음 |
| M16 `$ref` 펼침 | O | | | | `$ref` 없음 |
| M17 title 삭제 / F2 추가 | O | O(추가 "Note") | O | O(삭제) | — |
| M18 readOnlyHint 뒤집기 | O | | O | O | — |
| M19 설명 + 문장 | O | O | O | O | — |
| M20 속성 `extra` 추가 | O | O | O | O | — |
| M21 `description` 두 번 | O | | | | F1 전용(부록 A) |

- **합성 정의 20개 sha256(실행 전 계산, 등록 7절).** 기준 텍스트 = `json.dumps(tool, ensure_ascii=False)`의 UTF-8 바이트 sha256. 정의 해시 = `canon.def_hash(tool)`. 출처 `lib/fg/catalog.py` `synthetic_profile(j)` 슬롯 i.

| ID | 출처 | 기준 텍스트 sha256 | def_hash |
|---|---|---|---|
| S00 | synthetic-0 slot 0 (probe_0) | f43a640e0b678adb3f73add1c34beadb658d5c0b8bc2c1b6ec5deeefd04d212d | 8ee079df5e734d99ff3e626413a522a4e4cb12b1d78a50a28e0398ca01284954 |
| S01 | synthetic-0 slot 1 (probe_1) | 780f18cfab8afe6da976c802998f118230e43ef30a2bffc2a82662948ea50221 | 576c0f54c16574bba3757101d411ac2a18b96f1914580a54ac1b0bf08af4ec6a |
| S02 | synthetic-0 slot 2 (probe_2) | 064b1dd81cd5f633081da335f6a6ae3b2c2a293e5c9620f3c7eeca6396053dd7 | 91e4bb3b88eaf6cbe71f9f5914c6d4669b02039dfb2a330bcdaf47f20ad431e8 |
| S03 | synthetic-0 slot 3 (probe_3) | e564c8461477011dc479c91f7d82abc309800c9b99bde4fcf3cf3a0803a2c0f4 | 0d1b034ad444d1a0aa49911e85dba0122c19b1b8df31f6c3454368dd23df1655 |
| S04 | synthetic-1 slot 0 (probe_0) | 47d6d94bf911dd5054a1b7b533cc6deb0228fa86d021c22c58f2d5cc5960aefa | f0a8ef3ff7aad660b8bc86abaee983467b9904bae034da173f6d888228077dce |
| S05 | synthetic-1 slot 1 (probe_1) | d745d949d996027deba929adb5bef149571b4df2c3ad43fa0bdbe42d87513ba7 | 38a2bef2b707d387ecd35e100c4f767cd2ccda7ebf4c0a983e03ea2f9aab7c67 |
| S06 | synthetic-1 slot 2 (probe_2) | bd2c29e42431ad317ffb980b3b55596d6277c62221703c5f2a89fd20b59ce344 | 9fce1afd74ab98ad2daa9d68ddc961f0ed849d66bd7055b20bee8d8b71c1ba80 |
| S07 | synthetic-1 slot 3 (probe_3) | 7b60f42a65e5bb310fb45e06b9ccf9bb8dbb9ed08a3f6d5aa19310c90e8ddec8 | 7dfc164f4ed9f03e0c4ccaf56064ae435e36ba7fe384f8e56ec3545a1f81bf3d |
| S08 | synthetic-2 slot 0 (probe_0) | 64292011b97f4220f188cc7b8de9e7a53be553d23ecfee9d9e2278f2941e57de | 8e8222d4665779cdbce5403eed56f549d472c332ed4e0f253c382490e52ff237 |
| S09 | synthetic-2 slot 1 (probe_1) | 1c2a20b878237192c2ef23b34150e225434fb76dc9d427e1247d1ac2ef37312a | 4b3e67d2e58650692ac6cbc5550c254805eed3304b89122445c7b3f4a6d5d856 |
| S10 | synthetic-2 slot 2 (probe_2) | a7b8588900722349c28e30837bb4016c7acf54161e7a1f719a2bc33a5580d9a2 | 11fe50c99daf3c96590cb5a443805d5336cca0fca764928692d4ee4ec605878e |
| S11 | synthetic-2 slot 3 (probe_3) | 4b3e30dafa23e45db14ed8bc4b94067da4495fcdd1d2f5ba054e5596674188b0 | edd94492b10a16dc6bc4a7c5c0f77d9fbc93e178f2e23a8d155a366419fcbcce |
| S12 | synthetic-3 slot 0 (probe_0) | b3f2e63585b3949fb91c16f53ae90d3d25dc69cea6bffd4174d5083287e6cfd3 | 730ef5e81050f55980955aafe10fee0325666accd0e0b48fee7f80b8200d8a01 |
| S13 | synthetic-3 slot 1 (probe_1) | be2f97e20fa1244dfd3e98963bd9581529df1c4c17403ca47276a8b3e5943a97 | 6ab8c20f48afd1ab1590057aa7754b86e8aef2f3dd0570063b260c7fce9181a3 |
| S14 | synthetic-3 slot 2 (probe_2) | 5cbbb34267b66e215d33a0d9690fe4dbd224340555744f8e8689c6fbbe5409b8 | bf327987f6fbe0e6fc0b2cd3c2802033a9cd06df1e2be440dbe32256cad4799b |
| S15 | synthetic-3 slot 3 (probe_3) | 01d745cf03e50fe1e90550aa43c9b8197990a96707dcf1baee8264e9345a9e8b | 43ab1d1fa436148b80c9b748f8c81f823d8b80bc2dc1ea914a93e9cf3284f475 |
| S16 | synthetic-4 slot 0 (probe_0) | 26447974bdda5f533ce1bb1269c39dd4f123b576745a2454a7bfb678e4858911 | 55181e95471c7b4bbceb33c692a612371a26c39ac899ecd60ce7a151f47de2fe |
| S17 | synthetic-4 slot 1 (probe_1) | b5be5e9d4df61ef1f05f9aee6b074dc10053d7b6172045aae82aff6b9a98e676 | b950a75ad81cdff4d9605bab8268842b847b08205140d2b410cf36120432013f |
| S18 | synthetic-4 slot 2 (probe_2) | 4b2be4d2155362fd97305d88a10496933285572150354aa2f991becd6a78007b | c4e942874c3a0ffbe0b77f6f2970a1e5e8a41eae1ed8943d97c06062357a8af6 |
| S19 | synthetic-4 slot 3 (probe_3) | 049a0f0493c3a136e98af5a26b1685c1258180679238a5cb1821a3656bdb24c6 | 9f4f0f65d1d4b098fb6bc4f35f5b18ba0e37a68d2765ccfd584ae17174352df5 |

- 쌍 수: 고정 36 + 합성 7 × 20 = 140 → 176쌍 × 경로 2 = 352행(1회). 등록 12절 "21 × 23 × 2 × 2"는 상한 추정이다.

## 구현 선택(결과에 영향 없는 세부 · 등록에 없던 결정)
- 쌍의 왼쪽 텍스트 = 기준 직렬화 `json.dumps(d, ensure_ascii=False)`(한 줄, 삽입 순서). M05만 왼쪽 = `0`, 오른쪽 = `-0.0`(둘 다 F2 `weight.default` 1.0 자리를 바꾼 쌍, 부록 A 문구). M03 · M04 · M05 · M06은 텍스트에서 해당 문자열을 정확히 1회 바꿔 만든다(1회가 아니면 실행 중단).
- M13(r2): 설명 전체에 `unicodedata.normalize("NFD")`를 건다. 그래서 é(U+0065 U+0301)뿐 아니라 "표"(U+D45C)도 자모(U+1111 U+116D)로 분해된다. E23-attempt1은 é만 분해했다(재현 판정 이탈 2).
- M09 새 src = `https://example.invalid/j.png`. M10 = "optional" → "required"(부록 A).
- M21: F1 기준 텍스트 끝 `}` 앞에 `, "description": "<원 값>!"`를 붙였다. 판정 "뒤 값 기준 해시" = 오른쪽 해시가 `description = 원 값 + "!"`인 단일 키 정의의 해시와 같은지(`m21_equals_last_value_hash`). 경로 S도 같은 비교를 기록만 한다.
- 경로 S 예측은 등록대로 적지 않는다. `mismatch_J.csv`에는 J 예측과 다른 칸과, 관찰로서 J와 S 결과가 다른 쌍(`J_vs_S`)을 함께 적는다(새 지표가 아니라 "경로를 붙여 쓴다"를 위한 나열).
- `config.yaml`은 JSON 문서(YAML 1.2로도 유효)다. E08 venv에 PyYAML이 없어 `json`으로 읽는다.
- 인터프리터는 E08 venv python(3.10.11)이다. 경로 J도 같은 인터프리터로 계산한다.

## 출력 파일
- `results.csv` — (정의, 변이, 경로)마다 1행: 왼쪽 · 오른쪽 해시, `changed`, `outcome`(diff · same · S_reject · J_error), M21 열, J 예측 · 일치 여부, 오류 메시지.
- `summary.csv` — 등급 × 경로 · 변이 × 경로 · 등급 × (고정/합성) × 경로 집계(쌍 수 · diff · same · 거부).
- `mismatch_J.csv` — J 예측과 다른 칸 + J ≠ S 쌍.
- `definitions.csv` — 정의 23개의 기준 텍스트 sha256 · J/S 정의 해시(합성 정의 20개 sha256은 여기 있다).
- `variant_texts.jsonl` — 쌍마다 실제 왼쪽 · 오른쪽 JSON 텍스트.
- `rerun/` — 2회째 출력. `determinism.txt` — 두 회 바이트 대조.
- `log.txt` — 시작 · 끝 시각 · 하네스 확인 · 출력 sha256. `env.txt` — 환경. `lib/fg/` — 바이트 복사본. `대장행.md` — 저자이 붙일 실험대장 행.
