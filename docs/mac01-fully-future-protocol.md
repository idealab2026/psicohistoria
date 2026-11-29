# MAC-01B — Fully future employment contraction (2026-11-29)

Protocol fixed before new endpoint evaluation. Unlike MAC-01A, the target covers only whole calendar months AFTER the vintage month v: net payroll contraction EMPLOY(v+3) < EMPLOY(v), using both levels from the resolution vintage v+5. A candidate at v must be generated and publicly registered before v+1 begins; never backdate. Historical evaluation 420 origins Jan 1990–Dec 2024, features from vintage v ending v-2, training origins o with o+5 <= v-1, starting Jan 1970. Same five models and k=24, no tuning. Extend the reader's selected columns through May 2025, no other parsing changes. Fixed original November 2026 workbook SHA-256 from MAC-01A; reject any mismatch. Report Brier, log loss, mean forecast, 3 chronological slices, 3 nonoverlapping offsets, yearly results. Compare MAC-01A on identical origins descriptively, not as the same endpoint. Retrospective vintage reconstruction, not original time-stamped forecasts. Monthly vintage availability within month is not proof of availability on day 1; whole-month target avoids this issue provided actual publication pre-target. No new issue, no investment or recession claim.

## MAC-01A exploratory uncertainty
Independent JS calculation from the frozen 35 annual paired average loss rows (12 origins each), circular year blocks of lengths 1,3,5, 20000 draws each, LCG seed 27012026 reset each length, multiplier 1664525 and increment 1013904223 modulo 2^32, common draws for four contrasts; truncate to 35 years. Percentile endpoints sorted indices 499 and 19499. Skill=1-sum(model)/sum(reference). Post-benchmark, not independent; assumes stable dependence and no multiplicity correction.

| Contrast | Skill | 1-year blocks | 3-year blocks | 5-year blocks |
|---|---:|---|---|---|
| Joint vs recent Brier | 25.52% | [13.24%,37.36%] | [11.28%,39.83%] | [8.86%,39.65%] |
| Joint vs global Brier | 24.08% | [8.80%,37.46%] | [9.73%,38.01%] | [10.30%,36.55%] |
| Momentum vs recent Brier | 24.22% | [10.16%,38.22%] | [9.79%,39.87%] | [7.09%,39.96%] |
| Joint vs recent log loss | 22.40% | [12.48%,31.40%] | [10.11%,33.45%] | [7.69%,34.16%] |

No result for the new target has yet been obtained.

## Observed results
Run 46249126507, job 141303050394, 420 origins, 71 positives. Joint Brier 0.11789795832166644 vs recent 0.14606752537080406 (+19.2853% skill) and global 0.14303297527693984 (+17.5729%); joint log loss 0.3912148728348164 vs recent 0.4698091593708952. Momentum log loss 0.3894796287201544 (slightly better). Joint skill vs recent in three slices +11.7751%, +33.2906%, +9.1139%; three offsets +23.7369%, +18.0995%, +16.4625%. Same 744 source vintages, 665 selected, unchanged exact hash. Not prospective skill. Frozen data/mac01-fully-future.json. No issued forecasts changed.
