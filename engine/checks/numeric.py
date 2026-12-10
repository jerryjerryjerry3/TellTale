"""Integrity checks for numeric columns.

Each function takes a cleaned numeric Series and returns a CheckResult. If the
test's assumptions don't hold for this column, it returns a "skipped" result
that explains why, instead of reporting a misleading number.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import stats
from .base import CONSISTENT, WORTH_A_LOOK, CheckResult, rate, score_from_p, skipped

BENFORD = np.log10(1 + 1 / np.arange(1, 10))  # P(first digit = d), d = 1..9
UNIFORM10 = np.full(10, 0.1)


# --------------------------------------------------------------------------
# Benford's Law (first digit)
# --------------------------------------------------------------------------
def first_digits(x: np.ndarray) -> np.ndarray:
    """First significant digit of each positive number (e.g. 0.0372 -> 3, 815 -> 8)."""
    x = np.asarray(x, dtype=float)
    exponent = np.floor(np.log10(x) + 1e-12)
    d = np.floor(x / 10**exponent + 1e-9).astype(int)
    return np.clip(d, 1, 9)


def benford_first_digit(
    s: pd.Series, column: str, reps: int = stats.DEFAULT_REPS, min_n: int = 300,
    min_orders: float = 2.0, rng: np.random.Generator | None = None,
) -> CheckResult:
    cid, title = "benford_first_digit", "Benford's Law (first digit)"
    rng = rng or np.random.default_rng(0)
    x = s.dropna().to_numpy(dtype=float)
    x = x[x > 0]

    # Assumptions: Benford only describes data that is positive, plentiful,
    # and spread across several orders of magnitude (e.g. $12 to $40,000).
    if len(x) < min_n:
        return skipped(cid, title, column, f"Only {len(x):,} positive values; Benford needs about {min_n}+ to be reliable.")
    p01, p99 = np.percentile(x, [1, 99])
    orders = np.log10(p99 / p01) if p01 > 0 else 0
    if orders < min_orders:
        return skipped(
            cid, title, column,
            f"Values span only {orders:.1f} orders of magnitude ({p01:,.4g} to {p99:,.4g}); "
            f"Benford only applies to data spanning about {min_orders:.0f}+ (e.g. 10 to 1,000).",
        )

    digits = first_digits(x)
    counts = np.bincount(digits, minlength=10)[1:10]
    n = int(counts.sum())
    observed = counts / n
    obs_tvd = stats.tvd(observed, BENFORD)
    null = stats.simulate_null_tvds(BENFORD, n, reps, rng)
    p, hits = stats.empirical_p_value(null, obs_tvd)
    ci_low, ci_high = stats.bootstrap_proportion_ci(counts, rng=rng)

    # Nigrini's mean absolute deviation: a sample-size-free measure of fit.
    # Published thresholds: <0.006 close, <0.012 acceptable, <0.015 marginal,
    # above 0.015 nonconformity. We only call data unusual past 0.015.
    mad = float(np.mean(np.abs(observed - BENFORD)))
    level = rate(p, big_effect=mad > 0.022, medium_effect=mad > 0.015)

    worst = int(np.argmax(np.abs(observed - BENFORD)))
    d = worst + 1
    direction = "more" if observed[worst] > BENFORD[worst] else "less"
    finding = (
        f"First digits of {column} differ from Benford's Law by a TVD of {obs_tvd:.3f} (MAD {mad:.4f}). "
        f"The biggest gap: digit {d} leads {100 * observed[worst]:.1f}% of values vs {100 * BENFORD[worst]:.1f}% expected "
        f"({direction} often than natural data). {stats.describe_p(p, hits, reps)}"
    ) + (repetition_note(s) if level != CONSISTENT else "")
    return CheckResult(
        cid, title, column, "ran", p_value=p, score=score_from_p(p, reps), level=level,
        statistics={"n": n, "tvd": obs_tvd, "mad": mad, "orders_of_magnitude": float(orders), "hits": hits, "reps": reps},
        finding=finding,
        caption=(
            "In many natural datasets, about 30% of numbers start with 1 and fewer than 5% start with 9. "
            "Bars show how often each first digit appears here; dots show what Benford's Law expects. "
            "Error bars are 95% bootstrap intervals."
        ),
        chart={
            "type": "digits",
            "labels": [str(i) for i in range(1, 10)],
            "observed": observed.round(5).tolist(),
            "expected": BENFORD.round(5).tolist(),
            "ci_low": ci_low.round(5).tolist(),
            "ci_high": ci_high.round(5).tolist(),
            "null": stats.histogram_payload(null, obs_tvd) | {"p_value": p},
        },
    )


# --------------------------------------------------------------------------
# Last-digit uniformity
# --------------------------------------------------------------------------
def last_digit_uniformity(
    s: pd.Series, column: str, reps: int = stats.DEFAULT_REPS, min_n: int = 300,
    rng: np.random.Generator | None = None,
) -> CheckResult:
    """In natural measurements the last whole-number digit is close to uniform
    (each of 0-9 about 10%). People who invent numbers favour 0 and 5."""
    cid, title = "last_digit", "Last-digit uniformity"
    rng = rng or np.random.default_rng(0)
    x = np.abs(s.dropna().to_numpy(dtype=float))
    # Only use numbers with 3+ whole digits. For small numbers (like a
    # quantity of 1-20) the last digit is also one of the leading digits,
    # which are not uniform, so the test would raise false alarms.
    x = x[x >= 100]
    if len(x) < min_n:
        return skipped(cid, title, column, f"Only {len(x):,} values of 100 or more; this test needs about {min_n}+ three-digit values.")
    last = (np.floor(x).astype(np.int64)) % 10
    counts = np.bincount(last, minlength=10)
    n = int(counts.sum())
    observed = counts / n
    if observed[0] > 0.9:
        return skipped(cid, title, column, "Over 90% of values end in 0, so the column seems to be recorded in units of 10 or more.")

    obs_tvd = stats.tvd(observed, UNIFORM10)
    null = stats.simulate_null_tvds(UNIFORM10, n, reps, rng)
    p, hits = stats.empirical_p_value(null, obs_tvd)
    ci_low, ci_high = stats.bootstrap_proportion_ci(counts, rng=rng)
    share05 = float(observed[0] + observed[5])
    level = rate(p, big_effect=obs_tvd > 0.05, medium_effect=obs_tvd > 0.03)

    finding = (
        f"{100 * share05:.1f}% of values in {column} end in 0 or 5 (about 20% expected if last digits were random); "
        f"TVD from uniform is {obs_tvd:.3f}. {stats.describe_p(p, hits, reps)}"
    ) + (repetition_note(s) if level != CONSISTENT else "")
    return CheckResult(
        cid, title, column, "ran", p_value=p, score=score_from_p(p, reps), level=level,
        statistics={"n": n, "tvd": obs_tvd, "share_0_or_5": share05, "hits": hits, "reps": reps},
        finding=finding,
        caption=(
            "If numbers come from real measurements, each last digit (0-9) shows up about 10% of the time, the dashed line. "
            "Spikes at 0 and 5 often mean numbers were typed in or estimated by a person."
        ),
        chart={
            "type": "digits",
            "labels": [str(i) for i in range(10)],
            "observed": observed.round(5).tolist(),
            "expected": UNIFORM10.tolist(),
            "ci_low": ci_low.round(5).tolist(),
            "ci_high": ci_high.round(5).tolist(),
            "null": stats.histogram_payload(null, obs_tvd) | {"p_value": p},
        },
    )


# --------------------------------------------------------------------------
# Round-number rate
# --------------------------------------------------------------------------
def round_number_rate(
    s: pd.Series, column: str, reps: int = stats.DEFAULT_REPS, min_n: int = 100,
    rng: np.random.Generator | None = None,
) -> CheckResult:
    """How many values are exact multiples of 100 (e.g. $4,300.00)?

    Null model: among values recorded in whole units, the last two digits are
    random, so about 1 in 100 should be a multiple of 100. We condition on the
    observed whole-unit share so a column that is recorded without cents isn't
    penalised for that alone.
    """
    cid, title = "round_numbers", "Round-number rate"
    rng = rng or np.random.default_rng(0)
    x = np.abs(s.dropna().to_numpy(dtype=float))
    x = x[x >= 100]
    if len(x) < min_n:
        return skipped(cid, title, column, f"Only {len(x):,} values of 100 or more; this test needs about {min_n}+.")
    cents = np.round(x * 100).astype(np.int64)
    whole_share = float(np.mean(cents % 100 == 0))
    is_r100 = cents % 10_000 == 0
    is_r1000 = cents % 100_000 == 0
    n = len(x)
    obs = float(is_r100.mean())
    expected = whole_share / 100
    if whole_share > 0.99 and obs > 0.95:
        return skipped(cid, title, column, "Almost every value is a multiple of 100, so the column seems to be recorded in hundreds.")

    sims = rng.binomial(n, expected, size=reps) / n
    p, hits = stats.empirical_p_value(sims, obs)
    ratio = obs / expected if expected > 0 else (np.inf if obs > 0 else 1.0)
    excess = obs - expected
    level = rate(p, big_effect=ratio > 3 and excess > 0.01, medium_effect=ratio > 2 and excess > 0.005)
    finding = (
        f"{100 * obs:.2f}% of values in {column} are exact multiples of 100 ({100 * is_r1000.mean():.2f}% are multiples of 1,000); "
        f"about {100 * expected:.2f}% would be expected by chance. {stats.describe_p(p, hits, reps)}"
    ) + (repetition_note(s) if level != CONSISTENT else "")
    return CheckResult(
        cid, title, column, "ran", p_value=p, score=score_from_p(p, reps), level=level,
        statistics={"n": n, "rate_100": obs, "rate_1000": float(is_r1000.mean()), "expected_rate_100": expected,
                    "whole_unit_share": whole_share, "hits": hits, "reps": reps},
        finding=finding,
        caption=(
            "Real amounts rarely land exactly on a round hundred. A high share of values like 2,500.00 "
            "can mean amounts were estimated or invented rather than calculated."
        ),
        chart={
            "type": "rate_vs_null",
            "observed": obs,
            "expected": expected,
            "null": stats.histogram_payload(sims, obs) | {"p_value": p},
        },
    )


# --------------------------------------------------------------------------
# Regular spacing between consecutive rows
# --------------------------------------------------------------------------
def sequence_regularity(
    s: pd.Series, column: str, reps: int = 1_000, min_n: int = 200,
    rng: np.random.Generator | None = None,
) -> CheckResult:
    """Do consecutive rows step by the same amount again and again?

    Statistic: the share of rows where the change from the previous row equals
    the change before it (e.g. 100, 110, 120). Permutation test: shuffling the
    row order keeps the same values but destroys any pattern in their order.
    """
    cid, title = "regular_spacing", "Regular spacing between rows"
    rng = rng or np.random.default_rng(0)
    x = s.dropna().to_numpy(dtype=float)
    if len(x) < min_n:
        return skipped(cid, title, column, f"Only {len(x):,} values; this test needs about {min_n}+.")
    d = np.diff(x)
    if np.mean(d >= 0) > 0.95 or np.mean(d <= 0) > 0.95:
        return skipped(cid, title, column, "Rows appear to be sorted by this column, so the order of values carries no information.")

    def stat(v: np.ndarray) -> float:
        # Repeating a step of 0 just means the same value twice in a row;
        # the duplicates check covers that, so only non-zero steps count here.
        dd = np.round(np.diff(v), 6)
        return float(np.mean((dd[1:] == dd[:-1]) & (dd[1:] != 0)))

    obs = stat(x)
    sims = np.array([stat(rng.permutation(x)) for _ in range(reps)])
    p, hits = stats.empirical_p_value(sims, obs)
    excess = obs - float(sims.mean())
    level = rate(p, big_effect=excess > 0.02, medium_effect=excess > 0.01)
    finding = (
        f"{100 * obs:.2f}% of consecutive rows in {column} repeat the previous step size; "
        f"shuffled versions of the same values average {100 * sims.mean():.2f}%. {stats.describe_p(p, hits, reps)}"
    )
    return CheckResult(
        cid, title, column, "ran", p_value=p, score=score_from_p(p, reps), level=level,
        statistics={"n": len(x), "repeat_step_share": obs, "shuffled_mean": float(sims.mean()), "hits": hits, "reps": reps},
        finding=finding,
        caption=(
            "Generated or copied data often climbs in equal steps (100, 110, 120...). We compare the real row order "
            "with 1,000 random shuffles of the same values."
        ),
        chart={"type": "rate_vs_null", "observed": obs, "expected": float(sims.mean()),
               "null": stats.histogram_payload(sims, obs) | {"p_value": p}},
    )


# --------------------------------------------------------------------------
# Repeated amounts (number duplication)
# --------------------------------------------------------------------------
def repeated_values(s: pd.Series, column: str, top: int = 10, min_n: int = 100) -> CheckResult:
    """Which exact values occur again and again, and what share of the data are they?

    Many real datasets contain fixed amounts (a $50 fee, a $230 refund). They
    are usually legitimate, but they break the digit tests' assumptions and
    can also be the fingerprint of copied or invented records. No p-value:
    there's no general "natural" rate of repeats to compare against.
    """
    cid, title = "repeated_values", "Repeated amounts"
    x = s.dropna()
    if len(x) < min_n:
        return skipped(cid, title, column, f"Only {len(x):,} values; this check needs about {min_n}+.")
    vc = x.value_counts()
    if len(vc) < 50:
        return skipped(cid, title, column, f"Only {len(vc)} distinct values, so repeats are expected (e.g. a count or a rating).")
    share = float(vc.head(top).sum() / len(x))
    unique_share = float(len(vc) / len(x))
    level = WORTH_A_LOOK if share > 0.15 else CONSISTENT
    tops = [{"value": float(v), "count": int(c), "share": float(c / len(x))} for v, c in vc.head(top).items()]
    examples = ", ".join(f"{t['value']:,.2f} ({t['count']:,}x)" for t in tops[:4])
    finding = (f"The {top} most common values of {column} make up {100 * share:.1f}% of all rows "
               f"(e.g. {examples}); {100 * unique_share:.1f}% of values are unique.")
    if share > 0.15:
        finding += (" Fixed amounts like these are often legitimate (fees, refunds, subscriptions), "
                    "but they also distort Benford and last-digit tests.")
    return CheckResult(cid, title, column, "ran", score=min(1.0, share), level=level,
                       statistics={"n": len(x), "top_share": share, "unique_share": unique_share},
                       finding=finding,
                       caption="The most frequent exact values. A handful of amounts repeated thousands of times "
                               "usually means fixed fees or refunds, and sometimes copied records.",
                       chart={"type": "top_values", "values": tops})


def repetition_note(s: pd.Series, top: int = 10) -> str:
    """Sentence to append to digit-test findings when repeated values dominate."""
    x = s.dropna()
    if not len(x):
        return ""
    share = x.value_counts().head(top).sum() / len(x)
    if share > 0.15:
        return (f" Note: {100 * share:.0f}% of values are just {top} repeated amounts, which alone can produce "
                "this pattern; see 'Repeated amounts'.")
    return ""


NUMERIC_CHECKS = [benford_first_digit, last_digit_uniformity, round_number_rate, sequence_regularity, repeated_values]
