"""Tests for date, ID, cross-column, over-time and payments checks."""
import numpy as np
import pandas as pd

from engine.checks.base import CONSISTENT, STRONGLY_UNUSUAL
from engine.checks.crosscol import consistency_rules
from engine.checks.dates import impossible_dates, timing_clusters
from engine.checks.ids import id_integrity
from engine.checks.payments import bank_change_then_large, just_under_limit, new_vendor_ramp
from engine.checks.temporal import change_point


def g(seed=0):
    return np.random.default_rng(seed)


# ---- dates ------------------------------------------------------------------
def test_impossible_dates():
    raw = pd.Series(["2024-01-05", "2023-02-30", "2024-13-01", "N/A", "2999-01-01", "2024-03-03"])
    parsed = pd.to_datetime(raw, errors="coerce", format="mixed")
    r = impossible_dates(raw, parsed, "d")
    assert r.statistics["impossible"] == 2 and r.statistics["future"] == 1
    assert r.flagged_rows == [1, 2, 4]


def test_timing_burst_found():
    r = g(1)
    normal = pd.Timestamp("2024-01-01 09:00") + pd.to_timedelta(r.integers(0, 300 * 24 * 3600, 2_000), unit="s")
    burst = pd.Timestamp("2024-06-01 02:13") + pd.to_timedelta(r.integers(0, 300, 200), unit="s")
    t = pd.Series(np.concatenate([normal, burst]))
    res = timing_clusters(t, "t")
    assert res.level == STRONGLY_UNUSUAL
    assert set(range(2_000, 2_200)) <= set(res.flagged_rows)
    assert timing_clusters(pd.Series(normal), "t").level == CONSISTENT


# ---- IDs --------------------------------------------------------------------
def test_id_duplicates_gaps_order():
    ids = pd.Series(["A-1", "A-2", "A-4", "A-2", "B-10", "B-11"])
    dates = pd.to_datetime(pd.Series(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-09", "2024-02-05", "2024-01-01"]))
    r = id_integrity(ids, "id", dates)
    assert r.statistics["duplicates"] == 1 and 3 in r.flagged_rows  # second "A-2"
    assert r.statistics["largest_gap"] == 1  # A-3 missing
    assert 5 in r.flagged_rows  # B-11 dated a month before B-10


# ---- cross-column -----------------------------------------------------------
def test_cross_column_rule_found_and_broken_rows_flagged():
    r = g(2)
    qty = r.integers(2, 20, 500).astype(float)
    price = np.round(r.uniform(1, 50, 500), 2)
    total = np.round(qty * price, 2)
    total[[7, 77]] *= 1.5  # two edited totals
    df = pd.DataFrame({"qty": qty, "price": price, "total": total})
    res = consistency_rules(df, ["qty", "price", "total"])
    assert res.flagged_rows == [7, 77]
    assert res.statistics["rules"][0]["rule"] == "total = qty x price"


def test_cross_column_ignores_trivial_multiply_by_one():
    df = pd.DataFrame({"qty": [1.0] * 100, "price": np.arange(100.0) + 1, "total": np.arange(100.0) + 1})
    res = consistency_rules(df, ["qty", "price", "total"])
    assert res.flagged_rows == [] and "no rules" in res.finding.lower()


# ---- over time --------------------------------------------------------------
def test_change_point_located():
    r = g(3)
    dates = pd.Series(pd.date_range("2023-01-01", "2024-12-31", periods=6_000))
    vals = np.exp(r.normal(7, 1, 6_000))
    after = dates >= "2024-03-01"
    vals[after.to_numpy()] = np.round(vals[after.to_numpy()] / 5) * 5  # rounding starts in March 2024
    res = change_point(pd.Series(vals), dates, "v", "d", reps=300, rng=g(4))
    assert res.statistics["change_date"] == "2024-03-01"
    assert res.p_value < 0.01


def test_no_change_point_in_clean_data():
    r = g(5)
    dates = pd.Series(pd.date_range("2023-01-01", "2024-12-31", periods=6_000))
    res = change_point(pd.Series(np.exp(r.normal(7, 1, 6_000))), dates, "v", "d", reps=300, rng=g(6))
    assert res.level == CONSISTENT


# ---- payments ---------------------------------------------------------------
def _payments(seed=7, n_vendors=40, n=40):
    r = g(seed)
    rows = []
    for v in range(n_vendors):
        mu = r.normal(7.5, 0.8)
        for d in pd.date_range("2023-01-01", "2024-12-31", periods=n):
            rows.append((f"V{v}", d, round(float(np.exp(r.normal(mu, 0.6))), 2), f"ACCT{v}", f"APR{r.integers(5)}"))
    return pd.DataFrame(rows, columns=["vendor", "date", "amount", "bank", "approver"])


def test_just_under_limit_flags_splitter():
    df = _payments()
    split = pd.DataFrame({"vendor": "SPLIT", "date": pd.date_range("2023-02-01", periods=30, freq="10D"),
                          "amount": g(8).uniform(4_600, 4_999, 30).round(2), "bank": "X", "approver": "APR1"})
    df = pd.concat([df, split], ignore_index=True)
    res = just_under_limit(df, "amount", "vendor", [5_000], reps=2_000)
    assert [x["group"] for x in res.flagged_groups] == ["SPLIT"]
    assert res.level == STRONGLY_UNUSUAL


def test_new_vendor_ramp_flags_shell():
    df = _payments()
    shell = pd.DataFrame({"vendor": "SHELL", "date": pd.date_range("2024-05-01", periods=30, freq="2D"),
                          "amount": (2_000 * 1.1 ** np.arange(30)).round(-1), "bank": "Y", "approver": "APR9"})
    df = pd.concat([df, shell], ignore_index=True)
    res = new_vendor_ramp(df, "amount", "vendor", "date", approver="approver")
    assert [x["group"] for x in res.flagged_groups] == ["SHELL"]


def test_bank_change_then_large():
    df = _payments()
    m = (df.vendor == "V3") & (df.date >= "2024-06-01") & (df.date < "2024-07-01")
    df.loc[m, "bank"] = "NEW"
    med = df.loc[df.vendor == "V3", "amount"].median()
    big = pd.DataFrame({"vendor": "V3", "date": pd.to_datetime(["2024-06-10", "2024-06-15"]),
                        "amount": [med * 8, med * 9], "bank": "NEW", "approver": "APR1"})
    df = pd.concat([df, big], ignore_index=True)
    res = bank_change_then_large(df, "amount", "vendor", "date", "bank")
    assert res.level == STRONGLY_UNUSUAL
    assert set(res.flagged_rows) == set(df.index[-2:])
