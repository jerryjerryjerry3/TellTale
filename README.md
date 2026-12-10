# TELLTALE

> Every dataset has a fingerprint. TELLTALE finds the ones that don't fit.

An explainable data integrity scanner. A Python engine flags records or groups
that look fabricated, tampered with or synthetically generated, explains **why**
in plain English, and shows the probability behind every finding. A Next.js
dashboard (coming in stage 5) displays the results.

TELLTALE reports what is *statistically unusual and worth reviewing*. It never
decides that something is fraud.

## Status

- [x] Stage 1: profiling, numeric checks, synthetic data, tests
- [x] Stage 2: date/ID/cross-column/over-time checks, payments profile
- [ ] Stage 3: anomaly model, explanations, JSON export
- [ ] Stage 4: validation metrics ("Methods Lab")
- [ ] Stages 5–8: website, charts, deploy, upload API

## Quick start

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python generate_fake_data.py --seed 0
.venv/bin/python -m engine scan data/synthetic/payments.csv --group vendor_id --date date --amount amount --profile payments
.venv/bin/python -m pytest
```

## Checks so far

| Check | Null hypothesis | Statistic | p-value | Skipped when |
|---|---|---|---|---|
| Benford first digit | first digits follow log10(1 + 1/d) | TVD (and Nigrini MAD for effect size) | 10,000 multinomial simulations | < 300 positive values, or < 2 orders of magnitude |
| Last digit | last whole digit uniform 0–9 | TVD | 10,000 multinomial simulations | < 300 values ≥ 100, or values recorded in tens |
| Round numbers | among whole-unit values, 1 in 100 is a multiple of 100 | share of multiples of 100 | 10,000 binomial simulations | < 100 values ≥ 100 |
| Regular spacing | row order is unrelated to value | share of repeated step sizes | 1,000-shuffle permutation test | < 200 values, or rows sorted by the column |
| Duplicates | – | exact copies (ignoring IDs); same group + amount within 30 days | – | – |
| Impossible dates | – | dates that can't exist, future dates, pre-1900 | – | – |
| Timing clusters | records arrive at the typical rate (Poisson) per 10-min window | busiest windows | Poisson tail × number of windows (Bonferroni) | < 50 timestamps; bursts need a time of day |
| ID integrity | – | reused IDs, gaps per prefix, IDs out of date order | – | – |
| Cross-column rules | – | discovers `c = a × b` / `c = a + b` holding for ≥ 60% of rows; flags rows that break it | – | < 3 numeric columns |
| Change over time | digit fingerprint doesn't depend on time | max over split points of weighted TVD (before vs after) | 1,000-shuffle permutation test (accounts for searching every split) | < 300 rows or < 6 periods |
| Just under approval limit *(payments)* | near the limit, three equal log-width bands are equally likely | count in the band just under the limit | 10,000 binomial simulations; per vendor: binomial tail, Bonferroni | < 30 payments near the limit |
| New vendor ramp-up *(payments)* | payment order is unrelated to amount | rank correlation of amount vs order | permutation test, Bonferroni across candidate vendors | vendor present from the start, or < 8 early payments |
| Bank change then large payments *(payments)* | – | payments > 3× the vendor's prior median and above its prior 95th percentile, within 30 days of a change | – | < 5 prior payments |

A finding is rated **strongly unusual** only when the p-value is below 0.001
*and* the effect is large, because with many rows even a tiny harmless
deviation can produce a small p-value.
