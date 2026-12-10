"""Run the whole pipeline on one DataFrame.

    profile -> pick checks per column -> run them -> collect results

Every check decides for itself whether its assumptions hold and returns a
"skipped" result with a reason if they don't.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .checks.base import LEVEL_ORDER, CheckResult
from .checks.crosscol import consistency_rules
from .checks.dates import impossible_dates, timing_clusters
from .checks.duplicates import exact_and_near_duplicates
from .checks.ids import id_integrity
from .checks.numeric import NUMERIC_CHECKS, repeated_values, sequence_regularity
from .checks.payments import bank_change_then_large, just_under_limit, new_vendor_ramp
from .checks.temporal import change_point
from .fdr import apply_fdr
from .profile import Profile, profile_dataframe


@dataclass
class ScanOptions:
    group_col: str | None = None  # e.g. vendor
    date_col: str | None = None  # e.g. payment date
    amount_col: str | None = None  # main value column; guessed if not given
    profile: str = "generic"  # "generic" or "payments"
    reps: int = 10_000  # simulations per test
    seed: int = 0  # fixed seed so every run gives the same answer
    approval_limits: list[float] = field(default_factory=lambda: [5_000.0, 10_000.0])
    bank_col: str | None = None  # payments profile; guessed from column names
    approver_col: str | None = None  # payments profile; guessed from column names


@dataclass
class ScanResult:
    profile: Profile
    options: ScanOptions
    checks: list[CheckResult] = field(default_factory=list)
    resolved: dict = field(default_factory=dict)  # columns actually used (after guessing)

    def column_levels(self) -> dict[str, str]:
        """Worst rating each column received across its checks."""
        out: dict[str, str] = {c: "consistent" for c in self.profile.columns}
        for r in self.checks:
            if r.status == "ran" and r.column in out and LEVEL_ORDER[r.level] > LEVEL_ORDER[out[r.column]]:
                out[r.column] = r.level
        return out


def guess_amount_col(profile: Profile) -> str | None:
    """Pick the numeric column with the widest spread of distinct values."""
    numeric = profile.kinds("numeric")
    if not numeric:
        return None
    return max(numeric, key=lambda c: profile.columns[c].n_unique)


def _guess_by_name(profile: Profile, pattern: str, kinds=("categorical", "id")) -> str | None:
    for c, p in profile.columns.items():
        if p.kind in kinds and re.search(pattern, c, re.I):
            return c
    return None


def scan(df: pd.DataFrame, options: ScanOptions | None = None) -> ScanResult:
    o = options or ScanOptions()
    df = df.reset_index(drop=True)  # row positions 0..n-1 become our row IDs
    prof = profile_dataframe(df)
    data = prof.data
    rng = np.random.default_rng(o.seed)
    amount = o.amount_col or guess_amount_col(prof)
    date = o.date_col or next(iter(prof.kinds("datetime")), None)
    group = o.group_col
    results: list[CheckResult] = []

    # Numeric columns
    for col in prof.kinds("numeric"):
        for check in NUMERIC_CHECKS:
            if check is sequence_regularity:
                results.append(check(data[col], col, rng=rng))
            elif check is repeated_values:
                results.append(check(data[col], col))
            else:
                results.append(check(data[col], col, reps=o.reps, rng=rng))

    # Date/time columns
    for col in prof.kinds("datetime"):
        results.append(impossible_dates(prof.raw[col], data[col], col))
        results.append(timing_clusters(data[col], col))

    # ID-like columns
    for col in prof.kinds("id"):
        results.append(id_integrity(data[col], col, data[date] if date else None))

    # Dataset-level
    results.append(exact_and_near_duplicates(data, id_cols=prof.kinds("id"), value_col=amount, group_col=group, date_col=date))
    results.append(consistency_rules(data, prof.kinds("numeric")))

    # Over time: does the digit fingerprint of each numeric column shift?
    if date:
        for col in prof.kinds("numeric"):
            results.append(change_point(data[col], data[date], col, date, rng=rng))

    # Payments profile
    bank = approver = None
    if o.profile == "payments" and amount:
        bank = o.bank_col or _guess_by_name(prof, r"bank|iban|account|acct|routing")
        approver = o.approver_col or _guess_by_name(prof, r"approv|authori[sz]")
        results.append(just_under_limit(data, amount, group, o.approval_limits, reps=o.reps, rng=rng))
        if group and date:
            results.append(new_vendor_ramp(data, amount, group, date, approver=approver, reps=o.reps, rng=rng))
            if bank:
                results.append(bank_change_then_large(data, amount, group, date, bank))

    apply_fdr(results)
    resolved = {"amount": amount, "date": date, "group": group, "bank": bank, "approver": approver}
    return ScanResult(prof, o, results, resolved)
