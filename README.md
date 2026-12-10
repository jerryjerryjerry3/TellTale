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
- [ ] Stage 2: date/ID/cross-column/over-time checks, payments profile
- [ ] Stage 3: anomaly model, explanations, JSON export
- [ ] Stage 4: validation metrics ("Methods Lab")
- [ ] Stages 5–8: website, charts, deploy, upload API

## Quick start

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python generate_fake_data.py --seed 0
.venv/bin/python -m engine scan data/synthetic/payments.csv --group vendor_id --date date --amount amount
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

A finding is rated **strongly unusual** only when the p-value is below 0.001
*and* the effect is large, because with many rows even a tiny harmless
deviation can produce a small p-value.
