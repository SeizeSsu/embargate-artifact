# P7-E030 — M1(해시 전 정규화)의 합침 · 오합침, 텍스트 계산(결정적)

- 근거: `연구/P7_MCP도구신선도/01_B08_사전등록.md` v1(등록 커밋 f1b0777c) 4절(입력 · 계산 · 지표) · 3-4절(M1 규칙) · 0절 · 5–8절. 결정 #ND-3 = A(D-P7M-32). 설계서 `02_설계.md` 끝 절 "설계 v1.4".
- 무엇: 정의 23개(F1–F3 + E015 합성 S00–S19, P7-E023-r2와 같음) × 변이 M01–M21(E023-r2 적용 표) · N01–N13(B08 4-1 표) 쌍마다, 경로 J · S에서 기준 해시(지금 canon)와 M1 해시(norm 뒤 canon)를 계산하고 `merged_base` · `merged_M1`을 낸다.
- 난수 · 시드 없음. 네트워크 0 · 설치 0 · 비용 0원.

## 재현 명령

```
"..\P7-E008\_env\venv\Scripts\python.exe" -B run.py --config config.yaml --out .
"..\P7-E008\_env\venv\Scripts\python.exe" -B run.py --config config.yaml --out rerun
"..\P7-E008\_env\venv\Scripts\python.exe" -B run.py --compare . rerun
```
첫 줄이 재현 명령 한 줄이다. 둘째 · 셋째 줄은 B08 4-2절 "2회 실행 출력 바이트 동일" 확인이다. 예상 시간: 1회 수 초.

## 하네스 · 회귀
- `lib/fg/canon.py` · `lib/fg/catalog.py` = E015 `code/freshgate/` 바이트 복사(sha256 bbfa4ff7… · 81cbb9b0…). `lib/fg/__init__.py` = E023-r2 껍데기 복사.
- `lib/e023r2_run.py` = `P7-E023-r2/run.py` 바이트 복사(sha256 27956d4f…). M01–M21 쌍 텍스트는 그 `build()`로 만들고, E023-r2 `variant_texts.jsonl`과 텍스트가 같은지 대조한다.
- `norm_m1.py` = 새 파일(B08 4-2절 허용 변경). B08 3-4절 1–6단계 그대로.
- RT-1: M01–M21 행의 기준 해시 = E023-r2 `results.csv` `left_hash` · `right_hash`(정의 · 변이 · 경로 키, 바이트 대조). 결과 `rt1.csv`. 어긋나면 무효(run.py가 rc 2로 끝냄, 출력은 남김).
- run.py가 매번 복사본 · 원본 · 등록 sha256, E015 run.py 799행 probe 자체 점검, mcp 2.3.0, apply 표 = E023-r2 config를 확인한다.

## 실행 전 점검 P0(B08 0절, E030 관련 항목)
- P0-5: `P7-E023-r2/` run.py · config.yaml · variant_texts.jsonl · results.csv를 열었다. 정의 23개는 run.py의 F1–F3과 `catalog.synthetic_profile(j)`(j 0–4 × 슬롯 0–3)이다. 4절 입력으로 쓸 수 있다. E015 `canon.py` sha256 = bbfa4ff718920d665c5be0a70800c6ce3f83481ee7f2b915937d430a45016a08(대장 E023 행과 같음).
- P0-6: `unicodedata.unidata_version` = 13.0.0(E008 venv Python 3.10.11, `env.txt`). 같은 인터프리터에서 `"​".isspace()` = False, `" ".isspace()` = True(실행 전 확인, log.txt에도 기록) — 3-4절 `[확인 필요]` 항목.
- P0-1–P0-4는 P7-E029 항목이라 이 실행에서 열지 않았다. [withheld run]은 열지도 검색하지도 않았다.

## 적용 표(실행 전 고정)
M01–M21은 E023-r2 적용 표 그대로(config `apply_M`). N은 "해당 칸이 있는 정의만"(B08 4-1):

| 변이 | F1 | F2 | F3 | S00–S19 | 비고 |
|---|---|---|---|---|---|
| N01–N05 · N08 · N11 · N13 | O | O | O | O | 설명은 23개 모두 있음, 공백도 있음 |
| N06 속성 description 끝 공백 | | | | O | F1–F3은 속성 description 없음. 합성은 `x.description` |
| N07 title 끝 공백 | O | (title null) | O | O | F2 title = null → 제외 |
| N09 a→а / o→о | O(a) | O(a) | O(o: "Export") | O(a: "replay") | |
| N10 첫 라틴 대문자 → 전각 | O(S) | O(W) | O(E) | O(P: "P7") | |
| N12 enum 공백 | O(mode) | | O(fmt) | | enum은 F1 · F3만 |

쌍 수: M 176 + N 274 = 450쌍 × 경로 2 = 900행(1회).

## 분류(config `class_of`, B08 4-1 표와 그 아래 줄)
- equiv_in: M12 · M13 · N01–N07 (기대 합침) · equiv_out: N08–N11 (기대 다름) · C_watch: M17–M20 (합침 = 오합침) · N12_watch (합침 = 오합침) · N13_known_side_effect (기대 합침, 알려진 부작용) · A_same_now: M01–M10 · schema_out_of_scope: M11 · M14–M16 · record: M21.
- H10 텍스트 쪽 판정(`h10_text.json`): B08 3-1절 기각 기준 그대로 — C 합침 ≥ 1 · equiv_out 합침 ≥ 1 · equiv_in 미합침 ≥ 1 중 하나면 기각. ND-c 칸 ND-win 부분은 P7-E029 몫이다.

## 구현 선택(결과에 영향 없는 세부 · 등록에 없던 결정)
- 쌍의 왼쪽 = 기준 직렬화 `json.dumps(d, ensure_ascii=False)`(E023-r2와 같음). N12 · N13만 왼쪽도 바꾼 쌍이다(등록 문구 "왼쪽 · 오른쪽").
- N02 · N04 · N05는 설명의 첫 U+0020 한 자를 바꾼다. N09는 설명의 첫 `a` 한 자(없으면 첫 `o`). N10은 첫 A–Z 한 자를 U+FF21 + (c − 'A')로.
- N06: inputSchema.properties의 삽입 순서 첫 속성 중 문자열 description이 있는 것 하나에 공백 1자.
- N12: enum 배열 첫 원소를 왼쪽 `"a b"` · 오른쪽 `"a  b"`로 바꾼다(F1 `mode` · F3 `fmt`, M15와 같은 칸).
- M1 해시: 경로 J는 `json.loads` 결과, 경로 S는 `model_dump` 결과에 `canon.restrict` → `norm` → `canon.cbytes` → SHA-256. NFC 키 충돌은 그 쪽 해시를 비우고 `m1_reject_*` = 1.
- `expected_M1`: 등록에 기대가 있는 분류만 채운다(A · schema · record는 빈칸).
- `config.yaml`은 JSON 문서(YAML 1.2로도 유효). E008 venv에 PyYAML이 없다.
- 인터프리터는 E008 venv python 3.10.11(mcp 2.3.0, 실행만, 설치 0).

## 출력 파일
- `results.csv` — (정의, 변이, 경로)마다 1행: 분류 · 기준 해시 양쪽 · `merged_base` · M1 해시 양쪽 · `merged_M1` · 키 충돌 거부 · 기대 · 기대 일치 · 오류.
- `summary.csv` — 분류 × 경로 · 변이 × 경로 집계(쌍 · merged_base · merged_M1 · 키 충돌 거부 · 파싱/S 거부 · 기대 불일치).
- `h10_text.json` — B08 4-3절 분류별 합침 수와 H10 텍스트 쪽 판정(경로별).
- `rt1.csv` — RT-1 대조 행. `variant_texts.jsonl` — 쌍마다 실제 왼쪽 · 오른쪽 텍스트.
- `rerun/` — 2회째 출력. `determinism.txt` — 두 회 바이트 대조.
- `log.txt` · `env.txt` · `config.yaml` · `run.py` · `norm_m1.py` · `lib/`.
