"""Multiple-testing correction across all checks in one scan.

A scan runs dozens of tests. Even on perfectly natural data, about 1 in 100
tests gives p < 0.01 by chance, so with many tests a few "findings" are
expected to be false alarms. The Benjamini-Hochberg procedure turns each
p-value into a q-value: roughly, the share of findings at that level we'd
expect to be false alarms. We then only keep a rating if its q-value is
small enough too, and say so in the finding when a rating was lowered.
"""
from __future__ import annotations

import numpy as np
from scipy import stats as sps

from .checks.base import CONSISTENT, STRONGLY_UNUSUAL, WORTH_A_LOOK, CheckResult


def _p_for_correction(r: CheckResult) -> float:
    """A simulated p-value with zero hits is only an upper bound (e.g. < 0.0001).
    For those, estimate how far out the observed value is with a normal
    approximation to the simulated distribution, so one very strong finding
    isn't penalised just because we stopped simulating at 10,000."""
    p = float(r.p_value)
    if r.statistics.get("p_exact") is not None:  # some checks also know an exact formula
        return min(p, max(float(r.statistics["p_exact"]), 1e-300))
    null = (r.chart or {}).get("null") if isinstance(r.chart, dict) else None
    if r.statistics.get("hits") == 0 and null and null.get("sd", 0) > 0:
        z = (null["observed"] - null["mean"]) / null["sd"]
        p = min(p, max(float(sps.norm.sf(z)), 1e-300))
    return p


def benjamini_hochberg(p: np.ndarray) -> np.ndarray:
    m = len(p)
    order = np.argsort(p)
    ranked = p[order] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(ranked[::-1])[::-1]  # make q non-decreasing in p
    out = np.empty(m)
    out[order] = np.minimum(q, 1.0)
    return out


def apply_fdr(results: list[CheckResult]) -> None:
    tested = [r for r in results if r.status == "ran" and r.p_value is not None]
    if not tested:
        return
    q = benjamini_hochberg(np.array([_p_for_correction(r) for r in tested]))
    for r, qv in zip(tested, q):
        r.q_value = float(qv)
        before = r.level
        if r.level == STRONGLY_UNUSUAL and qv >= 0.001:
            r.level = WORTH_A_LOOK if qv < 0.01 else CONSISTENT
        elif r.level == WORTH_A_LOOK and qv >= 0.01:
            r.level = CONSISTENT
        if r.level != before:
            r.finding += (f" After adjusting for the {len(tested)} tests run on this dataset (q = {qv:.3f}), "
                          "this is rated lower, since some results this size are expected by chance alone.")
