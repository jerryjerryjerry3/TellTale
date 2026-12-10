"""Exact and near-duplicate records (dataset-level check)."""
from __future__ import annotations

import pandas as pd

from .base import CONSISTENT, STRONGLY_UNUSUAL, WORTH_A_LOOK, CheckResult, skipped


def exact_and_near_duplicates(
    df: pd.DataFrame,
    id_cols: list[str],
    value_col: str | None = None,
    group_col: str | None = None,
    date_col: str | None = None,
    window_days: int = 30,
) -> CheckResult:
    """Look for records that repeat.

    1. Exact duplicates: rows identical in every column except ID columns.
       (A re-submitted invoice usually gets a new payment ID, so we ignore IDs.)
    2. Near duplicates: same group (e.g. vendor) and same value to the cent
       within `window_days` days of each other, e.g. one invoice paid twice.

    The earlier record is treated as the original; the later one is flagged.
    """
    cid, title = "duplicates", "Exact and near-duplicate records"
    content_cols = [c for c in df.columns if c not in id_cols]
    if not content_cols:
        return skipped(cid, title, None, "Every column is an ID column, so there is no content to compare.")

    exact_mask = df.duplicated(subset=content_cols, keep="first")
    exact_rows = set(df.index[exact_mask])

    near_rows: set[int] = set()
    pairs: list[dict] = []
    if value_col and group_col and date_col:
        sub = df[[group_col, value_col, date_col]].dropna().sort_values(date_col)
        for (_, _), g in sub.groupby([group_col, value_col], sort=False):
            if len(g) < 2:
                continue
            dates = g[date_col]
            gaps = dates.diff().dt.days
            for idx, gap in zip(g.index[1:], gaps.iloc[1:]):
                if gap <= window_days and idx not in exact_rows:
                    near_rows.add(idx)
                    prev = g.index[g.index.get_loc(idx) - 1]
                    pairs.append({"original": int(prev), "duplicate": int(idx), "days_apart": int(gap)})

    flagged = sorted(exact_rows | near_rows)
    share = len(flagged) / max(len(df), 1)
    if share > 0.01:
        level = STRONGLY_UNUSUAL
    elif flagged:
        level = WORTH_A_LOOK
    else:
        level = CONSISTENT

    near_text = ""
    if value_col and group_col and date_col:
        near_text = (
            f" {len(near_rows):,} more repeat the same {group_col} and the same {value_col} (to the cent) "
            f"within {window_days} days of an earlier record."
        )
    else:
        near_text = " Near-duplicate search needs a group column, a date column and an amount column."
    finding = (
        f"{len(exact_rows):,} records are exact copies of an earlier record (ignoring ID columns).{near_text} "
        f"Repeats can be legitimate (e.g. fixed monthly fees) but are worth reviewing."
    )
    return CheckResult(
        cid, title, None, "ran", score=min(1.0, share * 20), level=level,
        statistics={"exact": len(exact_rows), "near": len(near_rows), "share": share, "window_days": window_days},
        finding=finding,
        caption="Each flagged record matches an earlier one. Paying the same invoice twice is one of the most common payment errors.",
        chart={"type": "pairs", "pairs": pairs[:200]},
        flagged_rows=[int(i) for i in flagged],
    )
