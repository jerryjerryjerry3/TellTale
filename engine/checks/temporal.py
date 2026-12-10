"""Over time: did the data's digit "fingerprint" change at some point?

Natural data keeps the same digit habits month after month. If, from some
date on, values start ending in 0 or 5 much more often, the process that
produces the numbers probably changed, for example a person typing them in.

Method
1. Turn each value into a category: its last digit (or its first digit if
   last digits aren't usable). That's the fingerprint.
2. Group rows into months (or weeks for short date ranges).
3. For every possible split point, compare the fingerprint before vs after
   with the TVD. Big samples on both sides give more trustworthy TVDs, so
   we weight each TVD by sqrt(n1 * n2 / (n1 + n2)) and pick the split with
   the largest weighted value.
4. Permutation test: shuffle the categories across rows (so the time order
   means nothing), redo step 3 and keep the best split's weighted TVD.
   Because the shuffled version also gets to pick its best split, the
   p-value accounts for us searching over every split.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import stats
from .base import CheckResult, rate, score_from_p, skipped
from .numeric import BENFORD, first_digits


def _fingerprint(x: np.ndarray) -> tuple[np.ndarray, np.ndarray, str, np.ndarray] | None:
    """Pick a digit fingerprint whose assumptions hold. Returns (mask, cats, name, expected)."""
    ax = np.abs(x)
    big = ax >= 100
    last = np.floor(ax).astype(np.int64) % 10
    if big.sum() >= 300 and np.mean(last[big] == 0) < 0.9:
        return big, last[big], "last digit", np.full(10, 0.1)
    pos = x > 0
    if pos.sum() >= 300:
        p01, p99 = np.percentile(x[pos], [1, 99])
        if p01 > 0 and np.log10(p99 / p01) >= 2:
            return pos, first_digits(x[pos]) - 1, "first digit", BENFORD
    return None


def _best_split(cats: np.ndarray, period: np.ndarray, n_periods: int, k: int, min_side: int):
    counts = np.bincount(period * k + cats, minlength=n_periods * k).reshape(n_periods, k)
    before = np.cumsum(counts, axis=0)[:-1]  # split after period s-1, for s = 1..P-1
    total = counts.sum(axis=0)
    after = total - before
    n1, n2 = before.sum(axis=1), after.sum(axis=1)
    valid = (n1 >= min_side) & (n2 >= min_side)
    with np.errstate(invalid="ignore", divide="ignore"):
        tvd = 0.5 * np.abs(before / n1[:, None] - after / n2[:, None]).sum(axis=1)
        weighted = tvd * np.sqrt(n1 * n2 / (n1 + n2))
    weighted = np.where(valid, weighted, -np.inf)
    s = int(np.argmax(weighted))
    return float(weighted[s]), s, float(tvd[s]), weighted, counts


def change_point(
    values: pd.Series, dates: pd.Series, column: str, date_column: str, reps: int = 1_000,
    rng: np.random.Generator | None = None,
) -> CheckResult:
    cid, title = "change_point", "Change over time"
    rng = rng or np.random.default_rng(0)
    d = pd.DataFrame({"v": values, "t": dates}).dropna()
    if len(d) < 300:
        return skipped(cid, title, column, f"Only {len(d):,} rows with both a value and a date; needs about 300+.")
    fp = _fingerprint(d["v"].to_numpy(dtype=float))
    if fp is None:
        return skipped(cid, title, column, "Neither last digits nor first digits of this column are usable as a fingerprint.")
    mask, cats, fp_name, expected = fp
    t = d["t"].to_numpy()[mask]

    span_days = (d["t"].max() - d["t"].min()).days
    freq = "M" if span_days >= 180 else "W"
    periods = pd.PeriodIndex(pd.Series(t).dt.to_period(freq))
    labels = sorted(periods.unique())
    if len(labels) < 6:
        return skipped(cid, title, column, f"Only {len(labels)} time periods; needs at least 6 to look for a change.")
    index = {p: i for i, p in enumerate(labels)}
    period = np.array([index[p] for p in periods])
    k, n = len(expected), len(cats)
    min_side = max(50, int(0.05 * n))

    obs, s, obs_tvd, curve, counts = _best_split(cats, period, len(labels), k, min_side)
    if not np.isfinite(obs):
        return skipped(cid, title, column, "Not enough rows on both sides of any split point.")
    null = np.array([_best_split(rng.permutation(cats), period, len(labels), k, min_side)[0] for _ in range(reps)])
    p, hits = stats.empirical_p_value(null, obs)
    level = rate(p, big_effect=obs_tvd > 0.05, medium_effect=obs_tvd > 0.03)
    change = labels[s + 1]  # first period after the split

    # Per-period metric for the timeline: TVD from the expected distribution.
    per_n = counts.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        per_tvd = 0.5 * np.abs(counts / per_n[:, None] - expected).sum(axis=1)
    share05 = (counts[:, 0] + counts[:, 5]) / np.maximum(per_n, 1) if fp_name == "last digit" else None

    finding = (
        f"The {fp_name} pattern of {column} shifts most around {change.start_time.date()} "
        f"(TVD {obs_tvd:.3f} between the periods before and after). {stats.describe_p(p, hits, reps)}"
    )
    if level == "consistent":
        finding += " This is within the range expected from chance, so there is no clear change point."
    return CheckResult(
        cid, title, column, "ran", p_value=p, score=score_from_p(p, reps), level=level,
        statistics={"fingerprint": fp_name, "change_period": str(change), "change_date": change.start_time.date().isoformat(),
                    "tvd": obs_tvd, "weighted": obs, "date_column": date_column, "hits": hits, "reps": reps},
        finding=finding,
        caption=(
            f"Each point shows how far that {'month' if freq == 'M' else 'week'}'s {fp_name}s are from the expected pattern. "
            "The marked line is the most likely point where the data-generating process changed."
        ),
        chart={
            "type": "timeline",
            "periods": [str(x) for x in labels],
            "counts": per_n.tolist(),
            "metric": np.nan_to_num(per_tvd).round(4).tolist(),
            "metric_label": f"TVD of {fp_name}s from expected",
            "share_0_or_5": None if share05 is None else share05.round(4).tolist(),
            "split_scores": [None if not np.isfinite(c) else round(float(c), 4) for c in curve],
            "change_period": str(change),
            "null": stats.histogram_payload(null, obs) | {"p_value": p},
        },
    )
