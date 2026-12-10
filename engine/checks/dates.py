"""Checks for date/time columns: impossible dates and timing clusters."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as sps

from ..profile import DATE_SHAPE, MISSING_TOKENS
from .base import CONSISTENT, STRONGLY_UNUSUAL, WORTH_A_LOOK, CheckResult, skipped

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def impossible_dates(raw: pd.Series, parsed: pd.Series, column: str) -> CheckResult:
    """Dates that look like dates but cannot exist (Feb 30), lie in the
    future, or are implausibly old (before 1900)."""
    cid, title = "impossible_dates", "Impossible dates"
    text = raw.astype("string").str.strip()
    present = text.notna() & ~text.str.lower().isin(MISSING_TOKENS)
    shaped = text.str.contains(DATE_SHAPE, na=False)
    unparseable = present & shaped & parsed.isna()
    future = parsed > pd.Timestamp.now() + pd.Timedelta(days=1)
    ancient = parsed < pd.Timestamp("1900-01-01")
    bad = unparseable | future | ancient
    n_bad, n = int(bad.sum()), int(present.sum())
    share = n_bad / max(n, 1)
    level = STRONGLY_UNUSUAL if share > 0.01 else WORTH_A_LOOK if n_bad else CONSISTENT
    examples = text[bad].head(5).tolist()
    finding = (
        f"{int(unparseable.sum()):,} values in {column} look like dates but don't exist (e.g. February 30), "
        f"{int(future.sum()):,} are in the future and {int(ancient.sum()):,} are before 1900."
    )
    if examples:
        finding += " Examples: " + ", ".join(examples) + "."
    return CheckResult(
        cid, title, column, "ran", score=min(1.0, share * 20), level=level,
        statistics={"impossible": int(unparseable.sum()), "future": int(future.sum()), "ancient": int(ancient.sum()), "n": n},
        finding=finding,
        caption="Real systems rarely produce dates that can't exist. They usually come from manual entry or edited records.",
        flagged_rows=[int(i) for i in text.index[bad]],
    )


def timing_clusters(parsed: pd.Series, column: str, bucket_minutes: int = 10, alpha: float = 0.001) -> CheckResult:
    """When are records created? Reports weekend and off-hours shares and
    finds bursts: short windows with far more records than usual (a sign of
    bulk inserts, e.g. many records back-filled by a script at 2am).

    Burst test: if records arrive at the typical rate lambda per busy
    10-minute window, the count in a window is roughly Poisson(lambda).
    We flag windows whose count would be very unlikely under that model,
    multiplying by the number of windows (a Bonferroni correction) because
    we look at every window and pick the busiest.
    """
    cid, title = "timing_clusters", "Timing clusters"
    t = parsed.dropna()
    if len(t) < 50:
        return skipped(cid, title, column, f"Only {len(t):,} timestamps; this check needs about 50+.")

    has_time = (t.dt.hour * 3600 + t.dt.minute * 60 + t.dt.second != 0).mean() > 0.5
    weekend = float((t.dt.day_of_week >= 5).mean())
    heat = np.zeros((7, 24), dtype=int)
    np.add.at(heat, (t.dt.day_of_week.to_numpy(), t.dt.hour.to_numpy()), 1)
    stats_out = {"n": len(t), "weekend_share": weekend, "has_time": bool(has_time)}
    chart = {"type": "heatmap", "rows": DAYS, "cols": list(range(24)), "values": heat.tolist() if has_time else None,
             "by_day": heat.sum(axis=1).tolist()}

    if not has_time:
        finding = (f"{100 * weekend:.1f}% of {column} values fall on a weekend. "
                   "This column has no time of day, so off-hours and burst checks were skipped.")
        return CheckResult(cid, title, column, "ran", level=CONSISTENT, statistics=stats_out, finding=finding,
                           caption="Records per day of the week.", chart=chart)

    hour = t.dt.hour
    off = float(((hour < 7) | (hour >= 20)).mean())
    bucket = t.dt.floor(f"{bucket_minutes}min")
    counts = bucket.value_counts()
    # Typical rate per busy window, ignoring the busiest 1% so bursts don't inflate it.
    lam = float(counts[counts <= counts.quantile(0.99)].mean())
    p_adj = np.minimum(1.0, sps.poisson.sf(counts.to_numpy() - 1, lam) * len(counts))
    burst_windows = counts.index[(p_adj < alpha) & (counts.to_numpy() >= 10)]
    in_burst = bucket.isin(burst_windows)
    burst_rows = [int(i) for i in t.index[in_burst]]
    share = len(burst_rows) / len(t)
    level = STRONGLY_UNUSUAL if share > 0.01 else WORTH_A_LOOK if burst_rows else CONSISTENT

    bursts = []
    for w in sorted(burst_windows, key=lambda w: -counts[w])[:10]:
        bursts.append({"start": w.isoformat(), "count": int(counts[w]), "typical": round(lam, 2)})
    finding = f"{100 * weekend:.1f}% of {column} values fall on weekends and {100 * off:.1f}% outside 7am-8pm."
    if bursts:
        b = bursts[0]
        finding += (
            f" {len(burst_rows):,} records arrived in {len(burst_windows)} unusually busy {bucket_minutes}-minute windows; "
            f"the busiest ({b['start'].replace('T', ' ')}) has {b['count']:,} records vs about {lam:.1f} in a typical busy window. "
            "Bulk inserts like this can mean records were loaded or back-filled all at once."
        )
    else:
        finding += f" No {bucket_minutes}-minute window is unusually busy."
    stats_out.update({"off_hours_share": off, "typical_per_window": lam, "burst_rows": len(burst_rows)})
    chart["bursts"] = bursts
    return CheckResult(
        cid, title, column, "ran", score=min(1.0, share * 10), level=level,
        p_value=float(p_adj.min()), statistics=stats_out, finding=finding,
        caption="Each cell counts records created in that hour of that weekday. Bright spots at odd hours can mean "
                "records were entered in bulk rather than as business happened.",
        chart=chart, flagged_rows=burst_rows,
    )
