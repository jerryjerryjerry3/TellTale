"""The single result shape every check returns.

Keeping one shape means the website can render any check, including ones
added later, without new frontend code.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

# Three-level rating used everywhere. These describe how unusual the data is,
# never whether anything is fraudulent.
CONSISTENT = "consistent"
WORTH_A_LOOK = "worth_a_look"
STRONGLY_UNUSUAL = "strongly_unusual"
LEVEL_ORDER = {CONSISTENT: 0, WORTH_A_LOOK: 1, STRONGLY_UNUSUAL: 2}


@dataclass
class CheckResult:
    check_id: str  # machine name, e.g. "benford_first_digit"
    title: str  # human name, e.g. "Benford's Law (first digit)"
    column: str | None  # None for dataset-level checks
    status: str  # "ran" or "skipped"
    skip_reason: str | None = None
    p_value: float | None = None
    q_value: float | None = None  # p-value adjusted for running many tests (Benjamini-Hochberg)
    score: float = 0.0  # 0..1, used to rank findings
    level: str = CONSISTENT
    statistics: dict = field(default_factory=dict)
    finding: str = ""  # one or two plain-English sentences
    caption: str = ""  # caption for the chart, aimed at non-statisticians
    chart: dict | None = None
    flagged_rows: list[int] = field(default_factory=list)  # row positions in the dataset
    # Groups (e.g. vendors) this check singles out: [{"group": ..., "reason": ..., ...}]
    flagged_groups: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return _jsonable(asdict(self))


def skipped(check_id: str, title: str, column: str | None, reason: str) -> CheckResult:
    return CheckResult(check_id, title, column, "skipped", skip_reason=reason)


def rate(p: float | None, big_effect: bool, medium_effect: bool) -> str:
    """Turn a p-value plus an effect size into a rating.

    We need BOTH. With 100,000 rows, a tiny, harmless deviation can have a
    p-value near 0, so a small p-value alone is not enough; the deviation
    must also be big enough to matter.
    """
    if p is None:
        return CONSISTENT
    if p < 0.001 and big_effect:
        return STRONGLY_UNUSUAL
    if p < 0.01 and medium_effect:
        return WORTH_A_LOOK
    return CONSISTENT


def score_from_p(p: float | None, reps: int) -> float:
    """Map a p-value to 0..1: 1 means as extreme as the simulation can measure."""
    if p is None:
        return 0.0
    floor = 1 / (reps + 1)
    return float(min(1.0, -np.log10(max(p, floor)) / -np.log10(floor)))


def _jsonable(obj):
    """Recursively convert numpy types so json.dump works."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return None if np.isnan(obj) else float(obj)
    if isinstance(obj, float) and np.isnan(obj):
        return None
    if isinstance(obj, np.ndarray):
        return _jsonable(obj.tolist())
    return obj
