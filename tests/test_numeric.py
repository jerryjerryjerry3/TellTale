"""Tests for the numeric checks: each should stay quiet on natural data,
speak up on planted problems, and skip when its assumptions fail."""
import numpy as np
import pandas as pd

from engine import stats
from engine.checks.base import CONSISTENT, STRONGLY_UNUSUAL
from engine.checks.duplicates import exact_and_near_duplicates
from engine.checks.numeric import (
    BENFORD, benford_first_digit, first_digits, last_digit_uniformity, round_number_rate, sequence_regularity,
)

REPS = 2_000  # fewer simulations keeps tests fast


def rng():
    return np.random.default_rng(42)


def lognormal(n=3_000, seed=1):
    return pd.Series(np.round(np.exp(np.random.default_rng(seed).normal(6, 1.5, n)), 2))


# ---- stats helpers ----------------------------------------------------------
def test_tvd_basic():
    assert stats.tvd([0.5, 0.5], [0.5, 0.5]) == 0
    assert stats.tvd([1, 0], [0, 1]) == 1


def test_p_value_never_zero():
    p, hits = stats.empirical_p_value(np.zeros(99), 5.0)
    assert hits == 0 and p == 1 / 100


def test_first_digits():
    assert first_digits(np.array([0.0372, 815, 1, 9.99, 1000, 123456])).tolist() == [3, 8, 1, 9, 1, 1]


# ---- Benford ----------------------------------------------------------------
def test_benford_consistent_on_lognormal():
    r = benford_first_digit(lognormal(), "x", reps=REPS, rng=rng())
    assert r.status == "ran" and r.level == CONSISTENT
    assert len(r.chart["observed"]) == 9 and abs(sum(r.chart["expected"]) - 1) < 1e-6


def test_benford_flags_uniform_made_up_numbers():
    # Invented amounts: the leading digit is picked uniformly (1-9, not Benford)
    # at a random size from tens to tens of thousands.
    g = np.random.default_rng(2)
    x = pd.Series(g.integers(1, 10, 3_000) * 10.0 ** g.integers(1, 5, 3_000) * g.uniform(1, 1.1, 3_000))
    r = benford_first_digit(x, "x", reps=REPS, rng=rng())
    assert r.level == STRONGLY_UNUSUAL and r.p_value < 0.001


def test_benford_skips_small_or_narrow():
    assert benford_first_digit(lognormal(100), "x", reps=REPS).status == "skipped"
    narrow = pd.Series(np.random.default_rng(3).uniform(40, 60, 1_000))
    r = benford_first_digit(narrow, "x", reps=REPS)
    assert r.status == "skipped" and "orders of magnitude" in r.skip_reason


def test_benford_expected_sums_to_one():
    assert abs(BENFORD.sum() - 1) < 1e-12


# ---- last digit -------------------------------------------------------------
def test_last_digit_consistent_then_flags_rounding():
    x = lognormal(seed=4)
    assert last_digit_uniformity(x, "x", reps=REPS, rng=rng()).level == CONSISTENT
    y = (np.round(x / 5) * 5)  # everything rounded to the nearest 5
    r = last_digit_uniformity(y, "x", reps=REPS, rng=rng())
    assert r.level == STRONGLY_UNUSUAL and r.statistics["share_0_or_5"] > 0.9


def test_last_digit_skips_small_counts():
    q = pd.Series(np.random.default_rng(5).integers(1, 21, 2_000))
    assert last_digit_uniformity(q, "qty", reps=REPS).status == "skipped"


# ---- round numbers ----------------------------------------------------------
def test_round_numbers():
    x = lognormal(seed=6)
    assert round_number_rate(x, "x", reps=REPS, rng=rng()).level == CONSISTENT
    y = x.copy()
    y.iloc[:300] = np.round(y.iloc[:300] / 100) * 100 + 100  # 10% become round hundreds
    r = round_number_rate(y, "x", reps=REPS, rng=rng())
    assert r.level == STRONGLY_UNUSUAL


# ---- regular spacing --------------------------------------------------------
def test_regular_spacing():
    x = lognormal(1_000, seed=7)
    assert sequence_regularity(x, "x", reps=200, rng=rng()).level == CONSISTENT
    y = x.copy()
    y.iloc[100:200] = 1_000 + 10 * np.arange(100)  # a generated block: 1000, 1010, 1020...
    assert sequence_regularity(y, "x", reps=1_000, rng=rng()).level == STRONGLY_UNUSUAL  # 200 reps cannot reach p < 0.001


def test_regular_spacing_skips_sorted():
    r = sequence_regularity(lognormal(1_000).sort_values(), "x", reps=50)
    assert r.status == "skipped" and "sorted" in r.skip_reason


# ---- duplicates -------------------------------------------------------------
def test_duplicates_exact_and_near():
    df = pd.DataFrame({
        "id": [1, 2, 3, 4, 5],
        "vendor": ["A", "A", "B", "A", "B"],
        "amount": [100.0, 250.5, 100.0, 250.5, 75.0],
        "date": pd.to_datetime(["2024-01-01", "2024-01-03", "2024-01-03", "2024-01-20", "2024-01-05"]),
    })
    df.loc[5] = [6, "B", 75.0, pd.Timestamp("2024-01-05")]  # exact copy of row 4 except id
    r = exact_and_near_duplicates(df, id_cols=["id"], value_col="amount", group_col="vendor", date_col="date")
    assert r.statistics["exact"] == 1 and r.statistics["near"] == 1
    assert r.flagged_rows == [3, 5]  # row 3 repeats row 1 (same vendor/amount, 17 days later)
