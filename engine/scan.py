"""Run the whole pipeline on one DataFrame.

    profile -> pick checks per column -> run them -> collect results

Stage 1 covers profiling, numeric checks and duplicates. Later stages add
date/ID/cross-column/over-time/payments checks and the anomaly model.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .checks.base import LEVEL_ORDER, CheckResult
from .checks.duplicates import exact_and_near_duplicates
from .checks.numeric import NUMERIC_CHECKS
from .profile import Profile, profile_dataframe


@dataclass
class ScanOptions:
    group_col: str | None = None  # e.g. vendor
    date_col: str | None = None  # e.g. payment date
    amount_col: str | None = None  # main value column; guessed if not given
    profile: str = "generic"  # "generic" or "payments"
    reps: int = 10_000  # simulations per test
    seed: int = 0  # fixed seed so every run gives the same answer


@dataclass
class ScanResult:
    profile: Profile
    options: ScanOptions
    checks: list[CheckResult] = field(default_factory=list)

    def column_levels(self) -> dict[str, str]:
        """Worst rating each column received across its checks."""
        out: dict[str, str] = {c: "consistent" for c in self.profile.columns}
        for r in self.checks:
            if r.status == "ran" and r.column and LEVEL_ORDER[r.level] > LEVEL_ORDER[out[r.column]]:
                out[r.column] = r.level
        return out


def guess_amount_col(profile: Profile) -> str | None:
    """Pick the numeric column with the widest spread of distinct values."""
    numeric = profile.kinds("numeric")
    if not numeric:
        return None
    return max(numeric, key=lambda c: profile.columns[c].n_unique)


def scan(df: pd.DataFrame, options: ScanOptions | None = None) -> ScanResult:
    options = options or ScanOptions()
    df = df.reset_index(drop=True)  # row positions 0..n-1 become our row IDs
    prof = profile_dataframe(df)
    rng = np.random.default_rng(options.seed)
    amount_col = options.amount_col or guess_amount_col(prof)
    results: list[CheckResult] = []

    for col in prof.kinds("numeric"):
        for check in NUMERIC_CHECKS:
            results.append(check(prof.data[col], col, rng=rng) if check.__name__ == "sequence_regularity"
                           else check(prof.data[col], col, reps=options.reps, rng=rng))

    results.append(
        exact_and_near_duplicates(
            prof.data, id_cols=prof.kinds("id"), value_col=amount_col,
            group_col=options.group_col, date_col=options.date_col,
        )
    )
    return ScanResult(prof, options, results)
