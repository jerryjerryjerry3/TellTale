"""Checks for ID-like columns: duplicates, gaps and out-of-order sequences."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base import CONSISTENT, STRONGLY_UNUSUAL, WORTH_A_LOOK, CheckResult


def split_id(s: pd.Series) -> pd.DataFrame:
    """Split IDs like "INV-083-0012" into a prefix ("INV-083-") and a number (12).

    Gaps and ordering are judged within each prefix, so invoice numbers that
    count up separately per vendor are handled correctly.
    """
    text = s.astype("string")
    parts = text.str.extract(r"^(.*?)(\d+)\D*$")
    return pd.DataFrame({"prefix": parts[0].fillna(""), "num": pd.to_numeric(parts[1], errors="coerce")}, index=s.index)


def id_integrity(s: pd.Series, column: str, dates: pd.Series | None = None) -> CheckResult:
    cid, title = "id_integrity", "ID sequence integrity"
    present = s.dropna()
    # Placeholders: a single "ID" shared by many rows (e.g. "Multiple", "0000")
    # isn't an ID at all, so we set those rows aside instead of calling them reuse.
    vc = present.astype("string").value_counts()
    placeholders = vc[(vc >= 10) & (vc > 0.01 * len(present))]
    if len(placeholders):
        present = present[~present.astype("string").isin(placeholders.index)]
    n = len(present)

    # Duplicates: the same ID used more than once. Later uses are flagged.
    dup_mask = present.astype("string").duplicated(keep="first")
    dup_rows = [int(i) for i in present.index[dup_mask]]

    # Gaps: within each prefix, how many numbers between min and max never appear?
    parts = split_id(present).dropna(subset=["num"])
    missing, expected = 0, 0
    largest_gap = 0
    for _, g in parts.groupby("prefix"):
        nums = np.unique(g["num"].to_numpy())
        if len(nums) < 2:
            continue
        expected += int(nums[-1] - nums[0] + 1)
        missing += int(nums[-1] - nums[0] + 1 - len(nums))
        largest_gap = max(largest_gap, int(np.max(np.diff(nums)) - 1))
    missing_share = missing / max(expected, 1)

    # Out of order: when sorted by ID, does the date ever jump backwards by more than a day?
    backwards_share, backwards_rows = None, []
    if dates is not None:
        d = pd.DataFrame({"prefix": parts["prefix"], "num": parts["num"], "date": dates.reindex(parts.index)}).dropna()
        d = d[~d.index.isin(dup_rows)].sort_values(["prefix", "num"])
        step = d.groupby("prefix")["date"].diff()
        back = step < -pd.Timedelta(days=1)
        backwards_share = float(back.mean()) if len(back) else 0.0
        backwards_rows = [int(i) for i in d.index[back]]

    dup_share = len(dup_rows) / max(n, 1)
    level = CONSISTENT
    if dup_rows or (backwards_share or 0) > 0.01 or missing_share > 0.10:
        level = WORTH_A_LOOK
    if dup_share > 0.01 or (backwards_share or 0) > 0.05:
        level = STRONGLY_UNUSUAL

    finding = (
        f"{len(dup_rows):,} values of {column} are reused IDs (an ID that already appeared earlier). "
        f"{100 * missing_share:.1f}% of numbers in the ID sequence are missing (largest gap: {largest_gap:,})."
    )
    if backwards_share is not None:
        finding += f" {100 * backwards_share:.2f}% of IDs are out of date order (a later ID dated more than a day earlier)."
    if len(placeholders):
        finding += (f" Set aside {int(placeholders.sum()):,} rows whose ID is a shared placeholder ("
                    + ", ".join(f"'{v}'" for v in placeholders.index[:3]) + ").")
    finding += " Small gaps are normal (voided or cancelled records); reused IDs are worth reviewing."
    return CheckResult(
        cid, title, column, "ran", score=min(1.0, 20 * dup_share + 10 * (backwards_share or 0)), level=level,
        statistics={"n": n, "duplicates": len(dup_rows), "missing_share": missing_share, "largest_gap": largest_gap,
                    "out_of_order_share": backwards_share},
        finding=finding,
        caption="IDs are usually issued once, in order. Reused or out-of-order IDs can mean records were copied or inserted later.",
        flagged_rows=sorted(set(dup_rows) | set(backwards_rows)),
    )
