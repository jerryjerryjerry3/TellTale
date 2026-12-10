"""Cross-column consistency: discover rules like total = qty x price, then
flag the rows that break them.

We don't ask the user for rules. Instead we try every combination of numeric
columns and keep a rule if it holds for most rows. A rule that
holds almost everywhere but breaks in some rows points to edited records.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

from .base import CONSISTENT, STRONGLY_UNUSUAL, WORTH_A_LOOK, CheckResult, skipped

# A rule must hold for this share of rows. That can be fairly low: an exact
# product or sum matching by coincidence is practically impossible, so even
# 60% agreement shows a real rule (and heavy tampering can break many rows).
HOLD_SHARE = 0.60
MAX_COLS = 12


def _matches(target: np.ndarray, value: np.ndarray) -> np.ndarray:
    """Equal up to rounding: within 1 cent or 0.1%, whichever is larger."""
    tol = np.maximum(0.011, 0.001 * np.abs(target))
    return np.abs(target - value) <= tol


def consistency_rules(df: pd.DataFrame, numeric_cols: list[str]) -> CheckResult:
    cid, title = "cross_column", "Cross-column consistency"
    cols = numeric_cols[:MAX_COLS]
    if len(cols) < 3:
        return skipped(cid, title, None, "Needs at least 3 numeric columns to look for rules like total = qty x price.")

    rules = []
    for a, b in combinations(cols, 2):
        for c in cols:
            if c in (a, b):
                continue
            sub = df[[a, b, c]].dropna()
            if len(sub) < 30:
                continue
            x, y, z = (sub[k].to_numpy(dtype=float) for k in (a, b, c))
            for op, value, neutral in (("x", x * y, 1.0), ("+", x + y, 0.0)):
                ok = _matches(z, value)
                share = ok.mean()
                # Ignore rules that only hold because one side is 1 (for x) or 0
                # (for +), e.g. unit_price = amount x quantity when quantity is 1.
                trivial = ((x == neutral) | (y == neutral))[ok].mean() if ok.any() else 1.0
                if share >= HOLD_SHARE and trivial < 0.5:
                    rules.append({"rule": f"{c} = {a} {op} {b}", "target": c, "holds": float(share),
                                  "broken_rows": [int(i) for i in sub.index[~ok]],
                                  "examples": [
                                      {"row": int(i), "expected": round(float(v), 2), "actual": round(float(t), 2)}
                                      for i, v, t in zip(sub.index[~ok][:5], value[~ok][:5], z[~ok][:5])
                                  ]})

    if not rules:
        return CheckResult(cid, title, None, "ran", level=CONSISTENT,
                           finding="No column was (almost) always the sum or product of two others, so there were no rules to test.",
                           caption="We look for rules like total = quantity x unit price and flag the rows that break them.")

    # Keep the best rule per target column (e.g. one rule for 'amount').
    best = {}
    for r in sorted(rules, key=lambda r: -r["holds"]):
        best.setdefault(r["target"], r)
    rules = list(best.values())
    broken = sorted({i for r in rules for i in r["broken_rows"]})
    share = len(broken) / max(len(df), 1)
    level = STRONGLY_UNUSUAL if share > 0.01 else WORTH_A_LOOK if broken else CONSISTENT
    lines = [f"'{r['rule']}' holds for {100 * r['holds']:.1f}% of rows" for r in rules]
    finding = (
        "Found " + "; ".join(lines) + f". {len(broken):,} rows break a rule that every other row follows. "
        "That often means one number was changed after the record was created."
    )
    return CheckResult(
        cid, title, None, "ran", score=min(1.0, share * 20), level=level,
        statistics={"rules": [{k: v for k, v in r.items() if k != "broken_rows"} for r in rules], "broken": len(broken)},
        finding=finding,
        caption="Rows where the numbers don't add up: for example an amount that no longer equals quantity x unit price.",
        chart={"type": "rule_examples", "rules": [{k: v for k, v in r.items() if k != "broken_rows"} for r in rules]},
        flagged_rows=broken,
    )
