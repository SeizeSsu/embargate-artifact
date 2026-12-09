# P7-E011b 판정 보고 (run.py가 생성 — 손으로 적은 수치 없음)

설계서 `02_설계.md` 8절 P7-E011b 행(P7-28 = A) · P7-E011 행 · 6절 (b⁺) R-TUF · 7절 허용 오차 0. 출처: `summary.csv` · `regression.csv` · `judgements.csv` · `reanalysis/<원 실험>/{spec,rtuf}/`. spec = (b⁺) R-TUF 끔, rtuf = (b⁺) R-TUF 켬(본 규칙). 둘 다 만료 보정 시뮬레이터(TS_EXPIRY 켬) 값이다.

## ① 회귀·동치 점검

| 점검 | 원 실험 | 변형 | 칸 | 방식 | 항목 | 실행/행 | 바이트 동일 | 기대 | 통과 |
|---|---|---|---|---|---|---|---|---|---|
| equivalence_ts_expiry_off | E003 | rtuf | G01 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G02 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G03 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G04 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G05 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G06 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G07 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G08 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G09 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G10 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G11 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G12 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G13 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G14 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G15 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | rtuf | G16 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G01 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G02 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G03 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G04 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G05 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G06 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G07 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G08 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G09 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G10 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G11 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G12 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G13 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G14 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G15 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E003 | spec | G16 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S01 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S02 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S03 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S04 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S05 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S06 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S07 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S08 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S09 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S10 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S11 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S12 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S13 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S14 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S15 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S16 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S17 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S18 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S19 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | rtuf | S20 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S01 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S02 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S03 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S04 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S05 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S06 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S07 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S08 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S09 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S10 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S11 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S12 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S13 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S14 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S15 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S16 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S17 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S18 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S19 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E004b | spec | S20 | b_plus | sim_e004b | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E006 | rtuf | E-r0 | b_plus | sim_e006 | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E006 | rtuf | E-r300 | b_plus | sim_e006 | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E006 | rtuf | E-r60 | b_plus | sim_e006 | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E006 | spec | E-r0 | b_plus | sim_e006 | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E006 | spec | E-r300 | b_plus | sim_e006 | 200 | 200 | identical | True |
| equivalence_ts_expiry_off | E006 | spec | E-r60 | b_plus | sim_e006 | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S01 | P | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S01 | P_od | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S01 | a | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S01 | a_cache | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S01 | c2 | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S10 | P | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S10 | P_od | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S10 | a | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S10 | a_cache | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S10 | c2 | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S20 | P | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S20 | P_od | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S20 | a | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S20 | a_cache | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E004b | spec | S20 | c2 | sim_e004b | 200 | 200 | identical | True |
| regression_other_method | E006 | spec | E-r60 | P | sim_e006 | 200 | 200 | identical | True |
| regression_other_method | E006 | spec | E-r60 | P_q | sim_e006 | 200 | 200 | identical | True |
| regression_other_method | E006 | spec | E-r60 | c1 | sim_e006 | 200 | 200 | identical | True |
| regression_other_method | E006 | spec | E-r60 | c2 | sim_e006 | 200 | 200 | identical | True |
| regression_other_method | E006 | spec | E-r60 | d | sim_e006 | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_common_keys | E006 | rtuf | E-r0 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_common_keys | E006 | rtuf | E-r300 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_common_keys | E006 | rtuf | E-r60 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_common_keys | E006 | spec | E-r0 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_common_keys | E006 | spec | E-r300 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_common_keys | E006 | spec | E-r60 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_expired_count | E006 | rtuf | E-r0 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_expired_count | E006 | rtuf | E-r300 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_expired_count | E006 | rtuf | E-r60 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_expired_count | E006 | spec | E-r0 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_expired_count | E006 | spec | E-r300 | b_plus | sim_e004b | 200 | 200 | identical | True |
| xcheck_e006_sim_e004b_expired_count | E006 | spec | E-r60 | b_plus | sim_e004b | 200 | 200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | P | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | P_sig | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | a | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | a_cache | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | b | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | b_plus | results.csv | 3200 | 3196 | info (expired > 0) |  |
| rows_vs_E011_reanalysis | E003 | spec |  | c1 | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | c2 | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | d | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | P | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | P_sig | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | a | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | a_cache | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | b | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | b_plus | results.csv | 3200 | 3197 | info (expired > 0) |  |
| rows_vs_E011_reanalysis | E003 | rtuf |  | c1 | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | c2 | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | d | results.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | P | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | P_sig | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | a | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | a_cache | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | b | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | b_plus | results_extra.csv | 3200 | 3199 | info (expired > 0) |  |
| rows_vs_E011_reanalysis | E003 | spec |  | c1 | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | c2 | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | spec |  | d | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | P | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | P_sig | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | a | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | a_cache | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | b | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | b_plus | results_extra.csv | 3200 | 3198 | info (expired > 0) |  |
| rows_vs_E011_reanalysis | E003 | rtuf |  | c1 | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | c2 | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E003 | rtuf |  | d | results_extra.csv | 3200 | 3200 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | P | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | P_od | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | a | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | a_cache | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | b_plus | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | c2 | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | P | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | P_od | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | a | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | a_cache | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | b_plus | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | c2 | results.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | P | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | P_od | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | a | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | a_cache | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | b_plus | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | spec |  | c2 | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | P | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | P_od | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | a | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | a_cache | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | b_plus | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E004b | rtuf |  | c2 | results_extra.csv | 4000 | 4000 | identical | True |
| rows_vs_E011_reanalysis | E006 | spec |  | P | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | spec |  | P_q | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | spec |  | b_plus | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | spec |  | c1 | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | spec |  | c2 | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | spec |  | d | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | rtuf |  | P | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | rtuf |  | P_q | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | rtuf |  | b_plus | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | rtuf |  | c1 | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | rtuf |  | c2 | results.csv | 600 | 600 | identical | True |
| rows_vs_E011_reanalysis | E006 | rtuf |  | d | results.csv | 600 | 600 | identical | True |

파일 단위(E011b 재분석 출력 = P7-E011 `reanalysis/` 같은 이름 파일, sha256):

| 원 실험 | 변형 | 파일 수 | 바이트 동일 | 기대 | 통과 |
|---|---|---|---|---|---|
| E003 | rtuf | 10 | 2 | info (expired > 0) |  |
| E003 | spec | 10 | 2 | info (expired > 0) |  |
| E004b | rtuf | 14 | 14 | identical | True |
| E004b | spec | 14 | 14 | identical | True |
| E006 | rtuf | 7 | 7 | identical | True |
| E006 | spec | 7 | 7 | identical | True |

- 실패 행: 0

## ② (b⁺) 만료 사건 수 (칸별, `summary.csv` `ts_expired_sum_*` · `runs_with_expired_*`)

| 원 실험 | 칸 | 만료 spec | 만료 rtuf | 만료 있는 실행 spec | rtuf | E011과 다른 실행 spec | rtuf |
|---|---|---|---|---|---|---|---|
| E003 | G01 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G02 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G03 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G04 | 9 | 23 | 1 | 2 | 1 | 2 |
| E003 | G05 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G06 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G07 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G08 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G09 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G10 | 3 | 0 | 1 | 0 | 1 | 0 |
| E003 | G11 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G12 | 7 | 1 | 2 | 1 | 2 | 1 |
| E003 | G13 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G14 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G15 | 0 | 0 | 0 | 0 | 0 | 0 |
| E003 | G16 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S01 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S02 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S03 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S04 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S05 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S06 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S07 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S08 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S09 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S10 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S11 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S12 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S13 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S14 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S15 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S16 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S17 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S18 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S19 | 0 | 0 | 0 | 0 | 0 | 0 |
| E004b | S20 | 0 | 0 | 0 | 0 | 0 | 0 |
| E006 | E-r0 | 0 | 0 | 0 | 0 | 0 | 0 |
| E006 | E-r300 | 0 | 0 | 0 | 0 | 0 | 0 |
| E006 | E-r60 | 0 | 0 | 0 | 0 | 0 | 0 |

- 만료 사건 합계 43 · 만료 사건이 있는 칸 3/39: E003 G04, E003 G10, E003 G12

## ③ N3 · rtuf/spec 비 (E011 → E011b)

| 원 실험 | 칸 | N3-full spec | N3-full rtuf | N3-core spec | N3-core rtuf | 비 full | 비 core |
|---|---|---|---|---|---|---|---|
| E003 | G01 | 467.2758 → 467.2758 | 384.1571 → 384.1571 | 467.2758 → 467.2758 | 384.1571 → 384.1571 | 0.8221 → 0.8221 | 0.8221 → 0.8221 |
| E003 | G02 | 445.6958 → 445.6958 | 364.3411 → 364.3411 | 445.6958 → 445.6958 | 364.3411 → 364.3411 | 0.8175 → 0.8175 | 0.8175 → 0.8175 |
| E003 | G03 | 731.4924 → 731.4924 | 624.9588 → 624.9588 | 731.4924 → 731.4924 | 624.9588 → 624.9588 | 0.8544 → 0.8544 | 0.8544 → 0.8544 |
| E003 | G04 | 640.8742 → 640.8742 | 551.9932 → 551.9895 | 640.8742 → 640.8742 | 551.9932 → 551.9895 | 0.8613 → 0.8613 | 0.8613 → 0.8613 |
| E003 | G05 | 1938.6156 → 1938.6156 | 1596.0372 → 1596.0372 | 1938.6156 → 1938.6156 | 1596.0372 → 1596.0372 | 0.8233 → 0.8233 | 0.8233 → 0.8233 |
| E003 | G06 | 1939.7730 → 1939.7730 | 1593.7331 → 1593.7331 | 1939.7730 → 1939.7730 | 1593.7331 → 1593.7331 | 0.8216 → 0.8216 | 0.8216 → 0.8216 |
| E003 | G07 | 2630.8653 → 2630.8653 | 2204.8696 → 2204.8696 | 2630.8653 → 2630.8653 | 2204.8696 → 2204.8696 | 0.8381 → 0.8381 | 0.8381 → 0.8381 |
| E003 | G08 | 2495.6943 → 2495.6943 | 2095.1188 → 2095.1188 | 2495.6943 → 2495.6943 | 2095.1188 → 2095.1188 | 0.8395 → 0.8395 | 0.8395 → 0.8395 |
| E003 | G09 | 431.9854 → 431.9854 | 343.4881 → 343.4881 | 431.9854 → 431.9854 | 343.4881 → 343.4881 | 0.7951 → 0.7951 | 0.7951 → 0.7951 |
| E003 | G10 | 419.9623 → 419.9623 | 335.5669 → 335.5669 | 419.9623 → 419.9623 | 335.5669 → 335.5669 | 0.7990 → 0.7990 | 0.7990 → 0.7990 |
| E003 | G11 | 551.2191 → 551.2191 | 462.2348 → 462.2348 | 551.2191 → 551.2191 | 462.2348 → 462.2348 | 0.8386 → 0.8386 | 0.8386 → 0.8386 |
| E003 | G12 | 510.1792 → 510.1774 | 430.6790 → 430.6753 | 510.1792 → 510.1774 | 430.6790 → 430.6753 | 0.8442 → 0.8442 | 0.8442 → 0.8442 |
| E003 | G13 | 2029.6675 → 2029.6675 | 1614.3326 → 1614.3326 | 2029.6675 → 2029.6675 | 1614.3326 → 1614.3326 | 0.7954 → 0.7954 | 0.7954 → 0.7954 |
| E003 | G14 | 2026.2856 → 2026.2856 | 1615.5590 → 1615.5590 | 2026.2856 → 2026.2856 | 1615.5590 → 1615.5590 | 0.7973 → 0.7973 | 0.7973 → 0.7973 |
| E003 | G15 | 2403.4637 → 2403.4637 | 1962.7935 → 1962.7935 | 2403.4637 → 2403.4637 | 1962.7935 → 1962.7935 | 0.8167 → 0.8167 | 0.8167 → 0.8167 |
| E003 | G16 | 2331.1477 → 2331.1477 | 1908.5286 → 1908.5286 | 2331.1477 → 2331.1477 | 1908.5286 → 1908.5286 | 0.8187 → 0.8187 | 0.8187 → 0.8187 |
| E004b | S01 | 74.4151 → 74.4151 | 59.8338 → 59.8338 | 74.4151 → 74.4151 | 59.8338 → 59.8338 | 0.8041 → 0.8041 | 0.8041 → 0.8041 |
| E004b | S02 | 88.8406 → 88.8406 | 75.5803 → 75.5803 | 88.8406 → 88.8406 | 75.5803 → 75.5803 | 0.8507 → 0.8507 | 0.8507 → 0.8507 |
| E004b | S03 | 241.5235 → 241.5235 | 193.0251 → 193.0251 | 241.5235 → 241.5235 | 193.0251 → 193.0251 | 0.7992 → 0.7992 | 0.7992 → 0.7992 |
| E004b | S04 | 302.1198 → 302.1198 | 254.9598 → 254.9598 | 302.1198 → 302.1198 | 254.9598 → 254.9598 | 0.8439 → 0.8439 | 0.8439 → 0.8439 |
| E004b | S05 | 431.9854 → 431.9854 | 343.4881 → 343.4881 | 431.9854 → 431.9854 | 343.4881 → 343.4881 | 0.7951 → 0.7951 | 0.7951 → 0.7951 |
| E004b | S06 | 551.2191 → 551.2191 | 462.2348 → 462.2348 | 551.2191 → 551.2191 | 462.2348 → 462.2348 | 0.8386 → 0.8386 | 0.8386 → 0.8386 |
| E004b | S07 | 1118.3062 → 1118.3062 | 889.3507 → 889.3507 | 1118.3062 → 1118.3062 | 889.3507 → 889.3507 | 0.7953 → 0.7953 | 0.7953 → 0.7953 |
| E004b | S08 | 1384.8982 → 1384.8982 | 1140.3557 → 1140.3557 | 1384.8982 → 1384.8982 | 1140.3557 → 1140.3557 | 0.8234 → 0.8234 | 0.8234 → 0.8234 |
| E004b | S09 | 2029.6675 → 2029.6675 | 1614.3326 → 1614.3326 | 2029.6675 → 2029.6675 | 1614.3326 → 1614.3326 | 0.7954 → 0.7954 | 0.7954 → 0.7954 |
| E004b | S10 | 2403.4637 → 2403.4637 | 1962.7935 → 1962.7935 | 2403.4637 → 2403.4637 | 1962.7935 → 1962.7935 | 0.8167 → 0.8167 | 0.8167 → 0.8167 |
| E004b | S11 | 3617.5634 → 3617.5634 | 2894.9116 → 2894.9116 | 3617.5634 → 3617.5634 | 2894.9116 → 2894.9116 | 0.8002 → 0.8002 | 0.8002 → 0.8002 |
| E004b | S12 | 4098.3723 → 4098.3723 | 3332.2087 → 3332.2087 | 4098.3723 → 4098.3723 | 3332.2087 → 3332.2087 | 0.8131 → 0.8131 | 0.8131 → 0.8131 |
| E004b | S13 | 7731.2232 → 7731.2232 | 6273.2722 → 6273.2722 | 7731.2232 → 7731.2232 | 6273.2722 → 6273.2722 | 0.8114 → 0.8114 | 0.8114 → 0.8114 |
| E004b | S14 | 8318.0946 → 8318.0946 | 6796.3143 → 6796.3143 | 8318.0946 → 8318.0946 | 6796.3143 → 6796.3143 | 0.8171 → 0.8171 | 0.8171 → 0.8171 |
| E004b | S15 | 13919.0954 → 13919.0954 | 11414.1335 → 11414.1335 | 13919.0954 → 13919.0954 | 11414.1335 → 11414.1335 | 0.8200 → 0.8200 | 0.8200 → 0.8200 |
| E004b | S16 | 14569.1528 → 14569.1528 | 12003.0816 → 12003.0816 | 14569.1528 → 14569.1528 | 12003.0816 → 12003.0816 | 0.8239 → 0.8239 | 0.8239 → 0.8239 |
| E004b | S17 | 26098.2115 → 26098.2115 | 21591.7791 → 21591.7791 | 26098.2115 → 26098.2115 | 21591.7791 → 21591.7791 | 0.8273 → 0.8273 | 0.8273 → 0.8273 |
| E004b | S18 | 26809.8525 → 26809.8525 | 22214.5173 → 22214.5173 | 26809.8525 → 26809.8525 | 22214.5173 → 22214.5173 | 0.8286 → 0.8286 | 0.8286 → 0.8286 |
| E004b | S19 | 63097.4318 → 63097.4318 | 52552.8197 → 52552.8197 | 63097.4318 → 63097.4318 | 52552.8197 → 52552.8197 | 0.8329 → 0.8329 | 0.8329 → 0.8329 |
| E004b | S20 | 63793.2221 → 63793.2221 | 53197.7760 → 53197.7760 | 63793.2221 → 63793.2221 | 53197.7760 → 53197.7760 | 0.8339 → 0.8339 | 0.8339 → 0.8339 |
| E006 | E-r0 | 2066.7679 → 2066.7679 | 1645.6353 → 1645.6353 | 2066.7679 → 2066.7679 | 1645.6353 → 1645.6353 | 0.7962 → 0.7962 | 0.7962 → 0.7962 |
| E006 | E-r300 | 2426.8240 → 2426.8240 | 1983.4461 → 1983.4461 | 2426.8240 → 2426.8240 | 1983.4461 → 1983.4461 | 0.8173 → 0.8173 | 0.8173 → 0.8173 |
| E006 | E-r60 | 2121.2504 → 2121.2504 | 1700.3408 → 1700.3408 | 2121.2504 → 2121.2504 | 1700.3408 → 1700.3408 | 0.8016 → 0.8016 | 0.8016 → 0.8016 |

| 원 실험 | 칸 | 비 full 최소 E011 → E011b | 비 full 최대 E011 → E011b | N3 값이 E011과 다른 칸 |
|---|---|---|---|---|
| E003 | 16 | 0.7951 → 0.7951 | 0.8613 → 0.8613 | 2 |
| E004b | 20 | 0.7951 → 0.7951 | 0.8507 → 0.8507 | 0 |
| E006 | 3 | 0.7962 → 0.7962 | 0.8173 → 0.8173 | 0 |

## ④ 판정 줄 (E11-11 필드, `judgements.csv`)

| 원 실험 | 칸 수 | E011 rtuf → E011b rtuf 바뀐 칸 | E011 spec → E011b spec 바뀐 칸 | E011b spec → rtuf 바뀐 칸 (E011 줄) | E011 spec → rtuf (참고) |
|---|---|---|---|---|---|
| E003 | 16 | 0  | 0  | 0/16 | 0/16 |
| E004b | 20 | 0  | 0  | 0/20 | 0/20 |

verdict.json 항목 (E011 → E011b):

| 원 실험 | 변형 | 키 | E011 | E011b | 같음 |
|---|---|---|---|---|---|
| E003 | spec | H2_N2_claim_cells_CI_lo_gt_eps2 (b_plus) | ["G11", "G12", "G15", "G16"] | ["G11", "G12", "G15", "G16"] | True |
| E003 | spec | H3_N3_claim_cells_both_accountings_CI (b_plus) | ["G01", "G02", "G03", "G04", "G05", "G06", "G07", "G08", "G09", "G10", "G11", "G12", "G13", "G14", "G15", "G16"] | ["G01", "G02", "G03", "G04", "G05", "G06", "G07", "G08", "G09", "G10", "G11", "G12", "G13", "G14", "G15", "G16"] | True |
| E003 | spec | cells_S_under_N3full (b_plus) | [] | [] | True |
| E003 | spec | notS_cells_both (b_plus) | 16 | 16 | True |
| E003 | spec | notS_cells_core (b_plus) | 16 | 16 | True |
| E003 | spec | notS_cells_full (b_plus) | 16 | 16 | True |
| E003 | spec | weakening_cells_S_under_N3core (b_plus) | [] | [] | True |
| E003 | spec | plan_row_verdict | "성공(a·a_cache·b·b_plus) + 약화 신호(c·d 칸 — 아래 목록)" | "성공(a·a_cache·b·b_plus) + 약화 신호(c·d 칸 — 아래 목록)" | True |
| E003 | spec | success_N3core_a_acache_b_bplus_all_cells_notS | true | true | True |
| E003 | rtuf | H2_N2_claim_cells_CI_lo_gt_eps2 (b_plus) | ["G11", "G12", "G15", "G16"] | ["G11", "G12", "G15", "G16"] | True |
| E003 | rtuf | H3_N3_claim_cells_both_accountings_CI (b_plus) | ["G01", "G02", "G03", "G04", "G05", "G06", "G07", "G08", "G09", "G10", "G11", "G12", "G13", "G14", "G15", "G16"] | ["G01", "G02", "G03", "G04", "G05", "G06", "G07", "G08", "G09", "G10", "G11", "G12", "G13", "G14", "G15", "G16"] | True |
| E003 | rtuf | cells_S_under_N3full (b_plus) | [] | [] | True |
| E003 | rtuf | notS_cells_both (b_plus) | 16 | 16 | True |
| E003 | rtuf | notS_cells_core (b_plus) | 16 | 16 | True |
| E003 | rtuf | notS_cells_full (b_plus) | 16 | 16 | True |
| E003 | rtuf | weakening_cells_S_under_N3core (b_plus) | [] | [] | True |
| E003 | rtuf | plan_row_verdict | "성공(a·a_cache·b·b_plus) + 약화 신호(c·d 칸 — 아래 목록)" | "성공(a·a_cache·b·b_plus) + 약화 신호(c·d 칸 — 아래 목록)" | True |
| E003 | rtuf | success_N3core_a_acache_b_bplus_all_cells_notS | true | true | True |
| E004b | spec | H3_fail_core_cells (b_plus) | [] | [] | True |
| E004b | spec | H3_fail_full_cells (b_plus) | [] | [] | True |
| E004b | spec | H3_failing_cells_by_baseline_point_rule (b_plus) | [] | [] | True |
| E004b | spec | H3_not_claimable_by_CI_rule (b_plus) | [] | [] | True |
| E004b | spec | H4_verdict | "H4 기각" | "H4 기각" | True |
| E004b | rtuf | H3_fail_core_cells (b_plus) | [] | [] | True |
| E004b | rtuf | H3_fail_full_cells (b_plus) | [] | [] | True |
| E004b | rtuf | H3_failing_cells_by_baseline_point_rule (b_plus) | [] | [] | True |
| E004b | rtuf | H3_not_claimable_by_CI_rule (b_plus) | [] | [] | True |
| E004b | rtuf | H4_verdict | "H4 기각" | "H4 기각" | True |
| E006 | spec | H5_verdict | "H5 성립" | "H5 성립" | True |
| E006 | rtuf | H5_verdict | "H5 성립" | "H5 성립" | True |

- E004b h4.csv = P7-E011 h4.csv(바이트): {"spec": true, "rtuf": true}

## 종합

- 회귀·동치 점검 실패 행: 0
- 만료 사건 합계: 43 (칸 3/39)
- 재분석 출력 파일 전부 P7-E011과 바이트 같음: False
- 판정이 바뀐 칸(E011 → E011b, spec·rtuf 합): E003 0/16 · E004b 0/20 · verdict.json 항목 차이 0
- 결론: **만료 사건 있음 · 판정 변화 없음** (바뀐 값은 ②·③)
