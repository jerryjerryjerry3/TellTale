# TELLTALE

**Live site:** https://telltale-gold.vercel.app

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
- [x] Stage 3: anomaly model, explanations, JSON export
- [x] Stage 4: validation metrics ("Methods Lab") + Chicago case study
- [x] Stage 5: Next.js static site: home + case-study pages (5 tabs)
- [x] Stage 6: charts everywhere, Methods Lab, How it works
- [x] Stage 7: light/dark polish, mobile layout, Vercel config
- [x] Stage 8: optional FastAPI upload (`api/`) + `/scan` page

![Home page](docs/screenshots/home.jpg)
![Flagged items tab](docs/screenshots/flagged-items.jpg)
![Methods Lab](docs/screenshots/methods-lab.jpg)

## Website

```bash
cd web && npm install && npm run dev      # http://localhost:3000
npm run build                             # static site in web/out
```

The site is fully static: it only reads JSON from `web/public/data/`, which
`python build_cases.py` and `python validate.py` write. To regenerate after
changing the engine, rerun both scripts, then rebuild.

### Optional upload API

```bash
pip install -r api/requirements.txt
uvicorn api.main:app --reload             # http://localhost:8000/docs
```

`POST /scan` takes a CSV plus optional `group_col`, `date_col`,
`amount_col`, `profile` and `reps`, and returns the same JSON bundle the
case pages read. The website's `/scan` page uses it (set
`NEXT_PUBLIC_TELLTALE_API` to point at a deployed server, and
`TELLTALE_ORIGINS` on the server to allow the site). Uploads are not stored.

### Deploy to Vercel

`vercel.json` at the repo root tells Vercel to install and build inside
`web/` and serve `web/out`. Import the GitHub repo at
vercel.com/new, keep the default settings, and deploy; or run
`npx vercel --prod` from the repo root after `npx vercel login`.


## Quick start

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python generate_fake_data.py --seed 0
.venv/bin/python -m engine scan data/synthetic/payments.csv --group vendor_id --date date --amount amount --profile payments
.venv/bin/python build_cases.py        # writes web/public/data/<case>/*.json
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

### Multiple testing

A scan runs 20+ tests, so a few small p-values are expected by chance alone.
After all checks run, p-values are adjusted with the Benjamini–Hochberg
procedure (`engine/fdr.py`), and a rating is lowered if its q-value isn't
small enough too. When a simulation finds zero hits its p-value is only an
upper bound (< 1/10,000), so for those we use an exact formula where one
exists, or a normal approximation of the simulated distribution's tail.

## Anomaly model (`engine/model.py`)

1. **Feature table** per group (e.g. vendor), or per row if there's no group column:
   Benford and 0/5-ending evidence (as z-scores from per-group tests, so small
   groups aren't penalised), share of round hundreds, share just under approval
   limits, variation, largest-vs-median, shares of duplicate / rule-breaking /
   bulk-inserted records, off-hours share, new-and-busy, climbing amounts,
   single-approver share, bank-change spikes.
2. **Shrinkage**: small groups' shares are pulled toward the overall share
   (`(k + 20·overall) / (n + 20)`), so 2 of 3 isn't treated like 600 of 1,000.
3. **One-sided robust z-scores** (median/MAD), keeping only the suspicious direction.
4. **Isolation Forest** (`contamination` 5% for groups, 2% for rows, `random_state` fixed).
5. **Explanations**: the top 3 features by z-score, written out with the item's
   actual value and the typical (median) value.

## Validation (`validate.py`, 10 random seeds)

Each seed generates fresh synthetic data, scans it, and compares the results with
the answer key. A "clean" copy with every planted problem removed measures false alarms.

| Check | Planted target | Precision | Recall |
|---|---|---|---|
| bank_change_large | Bank-detail change (BEC) | 85% | 100% |
| bank_change_large | BEC payments (rows) | 94% | 100% |
| cross_column | Edited amounts | 100% | 100% |
| duplicates | Duplicate invoices | 93% | 100% |
| id_integrity | Duplicate invoices | 100% | 100% |
| just_under_limit | Split payments | 100% | 100% |
| just_under_limit | Split payments (rows) | 97% | 100% |
| new_vendor_ramp | Shell vendor | 100% | 100% |
| timing_clusters | Tampered sales rows | 100% | 100% |
| cross_column | Tampered sales rows | 100% | 99% |

| Planted vendor | Found | In top 10 | Median rank | Right reason in top 3 |
|---|---|---|---|---|
| Split payments | 100% | 100% | 3 | 100% |
| Made-up amounts | 100% | 100% | 5 | 100% |
| Shell vendor | 100% | 100% | 1 | 100% |
| Bank-detail change (BEC) | 100% | 100% | 2 | 100% |

- False alarms on clean data: **4.1%** of checks
  (mostly coincidental same-amount repeats and honest bank changes).
- Change point found in the exact month in **100%** of seeds.
- Vendor-level confusion matrix (all seeds): TP 40, FP 44,
  FN 0, TN 1446. Precision is about 50% by design: the model
  flags its 5% least-typical vendors for review, and 78% of each top-5 list is planted.

## Real data: City of Chicago payments, 2023

`python data/fetch_chicago.py 2023` downloads the city's public payments
(57,610 rows). A third of all rows are just ten fixed amounts (refunds and fees
to individuals), which breaks every digit test's assumptions, so the case study
covers the 465 recurring vendors paid 12+ times. Payees that don't look like
organizations are pseudonymized. Benford is consistent there; last digits and
round hundreds are not, which mostly reflects negotiated whole-dollar fees.
