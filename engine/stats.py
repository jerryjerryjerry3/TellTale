"""Shared statistics helpers: TVD, simulated null distributions, bootstrap CIs.

Everything here is simulation-based (no closed-form formulas), so it matches
the way the tests are taught in an intro data science course:

1. Pick a test statistic (usually the total variation distance, TVD).
2. Simulate that statistic many times under the null hypothesis.
3. The p-value is the share of simulated values at least as extreme as the
   observed one.
"""
from __future__ import annotations

import numpy as np

DEFAULT_REPS = 10_000


def tvd(p: np.ndarray, q: np.ndarray) -> float:
    """Total variation distance between two distributions: half the sum of |p - q|."""
    p = np.asarray(p, dtype=float)
    q = np.asarray(q, dtype=float)
    return float(0.5 * np.abs(p - q).sum())


def simulate_null_tvds(
    expected: np.ndarray, n: int, reps: int = DEFAULT_REPS, rng: np.random.Generator | None = None
) -> np.ndarray:
    """Simulate `reps` TVDs between a random sample of size n and `expected`.

    Drawing n categorical values from `expected` and counting them is exactly
    a multinomial draw, so numpy can do all `reps` simulations at once.
    """
    rng = rng or np.random.default_rng(0)
    expected = np.asarray(expected, dtype=float)
    counts = rng.multinomial(n, expected, size=reps)  # shape (reps, k)
    props = counts / n
    return 0.5 * np.abs(props - expected).sum(axis=1)


def empirical_p_value(simulated: np.ndarray, observed: float) -> tuple[float, int]:
    """Return (p_value, hits): the share of simulations >= observed.

    We use (hits + 1) / (reps + 1) instead of hits / reps. It counts the
    observed data as one more simulation, so the p-value is never exactly 0;
    with 10,000 reps the smallest p-value we can report is about 0.0001.
    """
    hits = int(np.sum(simulated >= observed - 1e-12))
    return (hits + 1) / (len(simulated) + 1), hits


def bootstrap_proportion_ci(
    counts: np.ndarray, reps: int = 2_000, level: float = 0.95, rng: np.random.Generator | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """Bootstrap confidence intervals for each category's proportion.

    Resampling n rows with replacement from categorical data and recounting
    is the same as a multinomial draw with the observed proportions, so we
    simulate it that way (much faster than resampling the rows themselves).
    """
    rng = rng or np.random.default_rng(0)
    counts = np.asarray(counts, dtype=float)
    n = int(counts.sum())
    observed = counts / n
    boot = rng.multinomial(n, observed, size=reps) / n
    tail = (1 - level) / 2 * 100
    low = np.percentile(boot, tail, axis=0)
    high = np.percentile(boot, 100 - tail, axis=0)
    return low, high


def histogram_payload(simulated: np.ndarray, observed: float, bins: int = 40) -> dict:
    """Pack a simulated null distribution into JSON-friendly histogram data.

    The bins stretch to include the observed value so the chart can always
    mark it, even when it lies far outside every simulation.
    """
    hi = max(float(simulated.max()), observed) * 1.05
    lo = float(simulated.min())
    counts, edges = np.histogram(simulated, bins=bins, range=(lo, hi if hi > lo else lo + 1e-9))
    return {
        "bin_edges": [round(float(e), 6) for e in edges],
        "counts": [int(c) for c in counts],
        "observed": round(float(observed), 6),
        "reps": int(len(simulated)),
        "mean": float(simulated.mean()),
        "sd": float(simulated.std()),
    }


def describe_p(p: float, hits: int, reps: int) -> str:
    """Plain-English sentence for a simulated p-value."""
    if hits == 0:
        return (
            f"In {reps:,} simulations of natural data, not one produced a result this extreme "
            f"(p < {1 / reps:.4f})."
        )
    pct = 100 * hits / reps
    if pct < 1:
        freq = f"about {pct:.1f}% of the time"
    else:
        freq = f"about {pct:.0f}% of the time"
    return f"If this data were natural, a result this extreme would happen {freq} (p = {p:.4f})."
