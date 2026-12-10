"""Anomaly model: which groups (or rows) look least like the others?

1. Build a feature table: one row per group (e.g. vendor), or per record
   when there's no group column. Features are things like "share of
   payments just under $5,000" or "how far first digits are from Benford".
2. Put every feature on a common "how unusual" scale: a robust z-score
   (distance from the median in units of MAD). For features where only one
   direction is suspicious (a HIGH share of round numbers is odd, a low one
   isn't), negative z-scores are set to 0, so the model only reacts to the
   suspicious direction.
3. Isolation Forest: builds many random trees that split the data at random
   cut points. Unusual items get isolated in few splits, so a short average
   path means a high anomaly score. `contamination` sets what share of items
   get flagged. random_state is fixed so results are reproducible.
4. Explain: for each flagged item, the 3 features with the largest z-scores
   become plain-English reasons, each compared with the typical value.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd
from scipy import stats as sps
from sklearn.ensemble import IsolationForest

from .checks.numeric import BENFORD, first_digits
from .checks.payments import robust_z

MIN_DIGITS = 20  # minimum values before a group's digit tests count as evidence
SHRINK = 20  # pseudo-count for shrinking small groups' shares toward the overall share


@dataclass
class Feature:
    name: str
    label: str  # short label for tables and charts
    direction: int  # +1: high is suspicious, -1: low is suspicious, 0: either way
    describe: Callable[[float, float], str]  # (value, typical) -> plain-English reason
    unit: str = ""  # "%", "$", "x", "" (for display)


def pct(x: float) -> str:
    return f"{100 * x:.0f}%" if x >= 0.01 or x == 0 else f"{100 * x:.1f}%"


def money(x: float) -> str:
    return f"${x:,.0f}"


def shrink(k: np.ndarray | pd.Series, n: np.ndarray | pd.Series, prior: float, a: float = SHRINK):
    """Pull small groups' shares toward the overall share.

    A vendor with 2 of 3 payments ending in 0 shows 67%, but that's weak
    evidence. Adding `a` imaginary payments at the overall rate makes small
    groups look typical unless they have lots of evidence (an empirical-Bayes
    style estimate).
    """
    return (k + a * prior) / (n + a)


def z_from_p(p: float) -> float:
    """Convert a one-sided p-value to "how many standard deviations" (0..8)."""
    return float(np.clip(sps.norm.isf(max(p, 1e-300)), 0, 8))


# --------------------------------------------------------------------------
# group features
# --------------------------------------------------------------------------
def _benford_p(x: np.ndarray, rng: np.random.Generator, reps: int = 2_000) -> float:
    x = x[x > 0]
    if len(x) < MIN_DIGITS:
        return 1.0
    counts = np.bincount(first_digits(x), minlength=10)[1:]
    n = counts.sum()
    obs = 0.5 * np.abs(counts / n - BENFORD).sum()
    sims = 0.5 * np.abs(rng.multinomial(n, BENFORD, size=reps) / n - BENFORD).sum(axis=1)
    hits = int((sims >= obs).sum())
    if hits == 0:  # beyond simulation resolution: normal approximation of the tail
        return float(min(1 / reps, sps.norm.sf((obs - sims.mean()) / sims.std())))
    return (hits + 1) / (reps + 1)


def group_features(
    data: pd.DataFrame, group: str, amount: str, date: str | None, flags: dict[str, set[int]],
    limits: list[float], approver: str | None = None, bank_events: dict | None = None,
    rng: np.random.Generator | None = None,
) -> tuple[pd.DataFrame, list[Feature], pd.DataFrame]:
    """Returns (feature table, feature definitions, extra display columns)."""
    rng = rng or np.random.default_rng(0)
    d = data[[group, amount] + ([date] if date else []) + ([approver] if approver else [])].dropna(subset=[group, amount])
    x = d[amount].abs()
    g = d[group]
    ints = np.floor(x).astype(np.int64)
    big = x >= 100

    f = pd.DataFrame(index=pd.Index(sorted(g.unique()), name=group))
    n = g.value_counts().reindex(f.index)
    f["n"] = n

    raw = pd.DataFrame(index=f.index)  # unshrunk values, used only in the reason text
    current: list[str] = []

    def share(mask: pd.Series, prior: float | None = None) -> pd.Series:
        k = mask.groupby(g).sum().reindex(f.index).fillna(0)
        current.append(k / n)
        return shrink(k, n, mask.mean() if prior is None else prior)

    def remember(name: str) -> None:
        raw[name] = current.pop()

    # Digit evidence, as z-scores from per-group tests (sample-size aware).
    benford_p = {k: _benford_p(v.to_numpy(), rng) for k, v in x.groupby(g)}
    f["benford_p"] = pd.Series(benford_p).reindex(f.index)
    f["benford_z"] = f["benford_p"].map(z_from_p)
    end05 = big & ints.mod(5).eq(0)
    k05 = end05.groupby(g).sum().reindex(f.index).fillna(0)
    nbig = big.groupby(g).sum().reindex(f.index).fillna(0)
    p05 = sps.binom.sf(k05 - 1, nbig, 0.2)
    f["end05_share"] = (k05 / nbig.replace(0, np.nan)).fillna(0.2)
    f["end05_z"] = np.where(nbig >= MIN_DIGITS, [z_from_p(p) for p in p05], 0.0)
    f["round100_share"] = share(big & (np.round(x * 100).astype(np.int64) % 10_000 == 0)); remember("round100_share")
    under = pd.Series(False, index=d.index)
    for L in limits:
        under |= (x >= 0.9 * L) & (x < L)
    f["just_under_share"] = share(under); remember("just_under_share")

    # Spread: unusually uniform amounts can mean the same bill over and over.
    f["cv"] = (x.groupby(g).std() / x.groupby(g).mean()).reindex(f.index).fillna(0)
    f["max_vs_median"] = (x.groupby(g).max() / x.groupby(g).median()).reindex(f.index)

    # Flags from the rule-based checks, as shares of each group's rows.
    for key in ("duplicate", "rule_break", "timing"):
        mask = pd.Series(d.index.isin(list(flags.get(key, set()))), index=d.index)
        if mask.any():
            f[f"{key}_share"] = share(mask, prior=0.0); remember(f"{key}_share")
        else:
            f[f"{key}_share"] = 0.0

    if date:
        t = d[date]
        f["offhours_share"] = share((t.dt.day_of_week >= 5) | (t.dt.hour < 7) | (t.dt.hour >= 20)); remember("offhours_share")
        # Ramp-up: is the group new, and is its early activity unusually heavy?
        start = t.min()
        first = t.groupby(g).transform("min")
        early = (t <= first + pd.Timedelta(days=90))
        early_n = early.groupby(g).sum().reindex(f.index)
        is_new = (t.groupby(g).min().reindex(f.index) >= start + pd.Timedelta(days=60))
        f["early_payments"] = early_n
        f["new_early_z"] = np.where(is_new, robust_z(np.log1p(early_n)).clip(lower=0), 0.0)
        # Trend: do amounts climb over time? (Spearman, then as a z-score)
        def trend(v: pd.DataFrame) -> float:
            if len(v) < 8 or v[amount].nunique() < 2:
                return 0.0
            r = sps.spearmanr(np.arange(len(v)), v.sort_values(date)[amount], alternative="greater")
            return z_from_p(r.pvalue) if not np.isnan(r.pvalue) else 0.0
        f["growth_z"] = d.groupby(g)[[date, amount]].apply(trend).reindex(f.index)
    if approver:
        top = d.groupby(g)[approver].agg(lambda a: a.value_counts().iloc[0]).reindex(f.index)
        overall_top = 1 / max(d[approver].nunique(), 1)
        f["one_approver_share"] = shrink(top, n, overall_top, a=10)
        raw["one_approver_share"] = top / n
    if bank_events:
        f["bank_change_spike"] = pd.Series(bank_events).reindex(f.index).fillna(0)

    typical_share = lambda v, t: f"(typical: {pct(t)})"
    feats = [
        Feature("benford_z", "First-digit gap (z)", +1,
                lambda v, t: f"first digits differ from Benford's Law more than chance allows (z = {v:.1f}; typical: {t:.1f})"),
        Feature("end05_z", "Ends in 0/5 (z)", +1,
                lambda v, t: f"too many amounts end in 0 or 5 for chance (z = {v:.1f}; typical: {t:.1f})"),
        Feature("round100_share", "Round hundreds", +1,
                lambda v, t: f"{pct(v)} of amounts are exact multiples of $100 {typical_share(v, t)}", "%"),
        Feature("just_under_share", "Just under limit", +1,
                lambda v, t: f"{pct(v)} of payments are just under an approval limit ({', '.join(money(L) for L in limits)}) {typical_share(v, t)}", "%"),
        Feature("cv", "Variation (CV)", -1,
                lambda v, t: f"amounts barely vary (coefficient of variation {v:.2f}; typical: {t:.2f})"),
        Feature("max_vs_median", "Largest vs median", +1,
                lambda v, t: f"its largest payment is {v:.1f}x its median (typical: {t:.1f}x)", "x"),
        Feature("duplicate_share", "Repeat records", +1,
                lambda v, t: f"{pct(v)} of its records repeat an earlier invoice or amount {typical_share(v, t)}", "%"),
        Feature("rule_break_share", "Broken rules", +1,
                lambda v, t: f"{pct(v)} of its records break a rule like amount = quantity x unit price {typical_share(v, t)}", "%"),
        Feature("timing_share", "Bulk-insert timing", +1,
                lambda v, t: f"{pct(v)} of its records arrived in a bulk insert {typical_share(v, t)}", "%"),
    ]
    if date:
        feats += [
            Feature("offhours_share", "Off-hours", +1,
                    lambda v, t: f"{pct(v)} of payments are on weekends or outside 7am-8pm {typical_share(v, t)}", "%"),
            Feature("new_early_z", "New & busy (z)", +1,
                    lambda v, t: f"a new vendor with an unusually busy first 90 days (z = {v:.1f})"),
            Feature("growth_z", "Climbing amounts (z)", +1,
                    lambda v, t: f"payment amounts climb steadily over time (z = {v:.1f}; typical: {t:.1f})"),
        ]
    if approver:
        feats.append(Feature("one_approver_share", "One approver", +1,
                             lambda v, t: f"{pct(v)} of its payments were approved by the same person {typical_share(v, t)}", "%"))
    if bank_events:
        feats.append(Feature("bank_change_spike", "Bank change spike", +1,
                             lambda v, t: f"right after a bank-detail change it received a payment {v:.1f}x its usual size", "x"))
    extra = pd.concat([f[["n"] + (["early_payments"] if date else [])], raw.add_prefix("raw_")], axis=1)
    return f[[ft.name for ft in feats]].astype(float), feats, extra


# --------------------------------------------------------------------------
# row features (no group column)
# --------------------------------------------------------------------------
def row_features(
    data: pd.DataFrame, numeric: list[str], amount: str | None, date: str | None, flags: dict[str, set[int]],
) -> tuple[pd.DataFrame, list[Feature], pd.DataFrame]:
    f = pd.DataFrame(index=data.index)
    feats: list[Feature] = []
    # Size alone isn't an integrity signal (a big order is just a big order),
    # so row mode only uses integrity flags and digit habits.
    if amount:
        x = data[amount].abs()
        f["ends_0_5"] = ((x >= 100) & (np.floor(x).astype("Int64") % 5 == 0)).astype(float).fillna(0)
        feats.append(Feature("ends_0_5", "Ends in 0/5", +1, lambda v, t: f"{amount} is a whole number ending in 0 or 5"))
    labels = {"duplicate": "repeats an earlier record", "rule_break": "breaks a rule that the other rows follow (e.g. total = qty x price)",
              "timing": "was created in a bulk insert", "id": "has a reused or out-of-order ID", "date": "has an impossible date"}
    for key, text in labels.items():
        if flags.get(key):
            f[f"flag_{key}"] = data.index.isin(list(flags[key])).astype(float)
            feats.append(Feature(f"flag_{key}", key.replace("_", " "), +1, lambda v, t, text=text: f"this record {text}"))
    if date:
        t = data[date]
        f["offhours"] = ((t.dt.day_of_week >= 5) | (t.dt.hour < 7) | (t.dt.hour >= 20)).astype(float).fillna(0)
        if f["offhours"].mean() < 0.5:  # only informative if most records are in business hours
            feats.append(Feature("offhours", "Off-hours", +1, lambda v, t: "it was dated on a weekend or outside business hours"))
        else:
            f = f.drop(columns="offhours")
    return f.astype(float), feats, pd.DataFrame(index=data.index)


# --------------------------------------------------------------------------
# model + explanations
# --------------------------------------------------------------------------
@dataclass
class ModelResult:
    mode: str  # "group" or "row"
    key: str | None  # group column name, or None for rows
    table: pd.DataFrame  # raw feature values
    z: pd.DataFrame  # one-sided robust z-scores fed to the model
    features: list[Feature]
    scores: pd.Series  # anomaly score, higher = more unusual
    threshold: float
    flagged: pd.Series  # bool
    reasons: dict = field(default_factory=dict)  # item -> list of reasons
    extra: pd.DataFrame | None = None


def directional_z(table: pd.DataFrame, features: list[Feature]) -> pd.DataFrame:
    z = pd.DataFrame(index=table.index)
    for ft in features:
        col = table[ft.name]
        if col.nunique() <= 1:
            z[ft.name] = 0.0
            continue
        if set(col.unique()) <= {0.0, 1.0}:
            # Binary flag: rarer flags are more surprising (-log of how common it is).
            p = col.mean()
            z[ft.name] = col * min(8.0, -np.log2(max(p, 1e-6)))
            continue
        r = robust_z(col)
        z[ft.name] = r.clip(lower=0) if ft.direction > 0 else (-r).clip(lower=0) if ft.direction < 0 else r.abs()
    return z.fillna(0).clip(upper=20)


def fit_model(
    table: pd.DataFrame, features: list[Feature], mode: str, key: str | None, contamination: float = 0.05,
    seed: int = 0, extra: pd.DataFrame | None = None,
) -> ModelResult:
    z = directional_z(table, features)
    iso = IsolationForest(n_estimators=300, contamination=contamination, random_state=seed)
    iso.fit(z.to_numpy())
    scores = pd.Series(-iso.score_samples(z.to_numpy()), index=table.index)  # higher = more unusual
    threshold = float(-iso.offset_)
    flagged = scores > threshold
    res = ModelResult(mode, key, table, z, features, scores, threshold, flagged, extra=extra)
    for item in scores.index[flagged]:
        res.reasons[item] = explain(res, item)
    return res


def explain(res: ModelResult, item, k: int = 3, min_z: float = 1.5) -> list[dict]:
    """Top-k features that make this item unusual, as plain-English reasons."""
    zrow = res.z.loc[item].sort_values(ascending=False)
    out = []
    for name in zrow.index[:k]:
        if zrow[name] < min_z and out:
            break
        ft = next(f for f in res.features if f.name == name)
        src = res.table[name]
        if res.extra is not None and f"raw_{name}" in res.extra.columns:
            src = res.extra[f"raw_{name}"]
        value = float(src.loc[item])
        typical = float(src.median())
        out.append({"feature": name, "label": ft.label, "z": round(float(zrow[name]), 2), "value": value,
                    "typical": typical, "text": ft.describe(value, typical)})
    return out
