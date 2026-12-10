"""Payments profile: checks specific to accounts-payable data.

1. Just under approval limits (split payments to dodge a second approval)
2. New vendor with a fast ramp-up (possible shell vendor)
3. Bank detail change followed by unusually large payments (possible
   business email compromise, where a fraudster asks to "update" a vendor's
   bank account and then intercepts payments)

These describe patterns worth reviewing; each has innocent explanations too.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as sps

from .. import stats
from .base import CONSISTENT, STRONGLY_UNUSUAL, WORTH_A_LOOK, CheckResult, rate, score_from_p, skipped


def robust_z(x: pd.Series) -> pd.Series:
    """Like a z-score, but built from the median and MAD so outliers can't hide themselves."""
    med = x.median()
    mad = (x - med).abs().median() * 1.4826  # 1.4826 makes MAD match the SD for normal data
    return (x - med) / (mad if mad > 0 else (x.std() or 1.0))


# --------------------------------------------------------------------------
# 1. Just under approval limits
# --------------------------------------------------------------------------
def just_under_limit(
    df: pd.DataFrame, amount: str, group: str | None, limits: list[float], band: float = 0.10,
    reps: int = stats.DEFAULT_REPS, rng: np.random.Generator | None = None,
) -> CheckResult:
    """Are there too many payments in the 10% band just below a limit?

    Null model: near the limit, amounts are spread smoothly on a log scale,
    so three neighbouring bands of equal log-width (below, just-under, just-
    over) should each get about 1/3 of the payments that land in any of them.
    """
    cid, title = "just_under_limit", "Payments just under approval limits"
    rng = rng or np.random.default_rng(0)
    x = df[amount]
    r = 1 - band
    results, flagged_rows, flagged_groups = [], set(), []
    best_p, best = 1.0, None
    for L in limits:
        under = (x >= L * r) & (x < L)
        below = (x >= L * r * r) & (x < L * r)
        over = (x >= L) & (x < L / r)
        k, m = int(under.sum()), int(under.sum() + below.sum() + over.sum())
        if m < 30:
            results.append({"limit": L, "skipped": f"only {m} payments near ${L:,.0f}"})
            continue
        sims = rng.binomial(m, 1 / 3, size=reps)
        p, hits = stats.empirical_p_value(sims, k)
        share = k / m
        results.append({"limit": L, "under": k, "neighbourhood": m, "share": share, "p_value": p,
                        "below": int(below.sum()), "over": int(over.sum()), "hits": hits})
        if p < best_p:
            best_p, best = p, results[-1]

        # Which groups put an unusual share of their payments in the band?
        # Same three-band idea, applied to each group on its own: a vendor
        # whose normal bills are around $5,000 also fills the bands around it,
        # so it is not flagged; one that piles up only just under the limit is.
        if group:
            base_rate = max(under.mean(), 1e-4)
            g = pd.DataFrame({"g": df[group], "u": under, "near": under | below | over}).groupby("g")[["u", "near"]].sum()
            g["count"] = df.groupby(group).size()
            g = g[g["near"] >= 5]
            # Binomial tail: chance of at least this many in the middle band if each
            # nearby payment had a 1/3 chance; Bonferroni-adjusted for the number of groups.
            g["p"] = np.minimum(1, sps.binom.sf(g["u"] - 1, g["near"], 1 / 3) * max(len(g), 1))
            hit = g[(g["p"] < 0.001) & (g["u"] >= 3)]
            for name, row in hit.iterrows():
                rows = df.index[(df[group] == name) & under]
                flagged_rows.update(int(i) for i in rows)
                flagged_groups.append({
                    "group": str(name), "limit": L, "in_band": int(row["u"]), "payments": int(row["count"]),
                    "share": float(row["u"] / row["count"]), "typical_share": float(base_rate), "p_value": float(row["p"]),
                    "reason": f"{100 * row['u'] / row['count']:.0f}% of payments are just under ${L:,.0f} "
                              f"(typical vendor: {100 * base_rate:.1f}%), with few in the price bands around it",
                })

    if best is None:
        return skipped(cid, title, amount, "Too few payments near any approval limit to test.")
    # A group can stand out under several limits; keep only its strongest result.
    strongest: dict[str, dict] = {}
    for g in sorted(flagged_groups, key=lambda g: g["p_value"]):
        strongest.setdefault(g["group"], g)
    flagged_groups = list(strongest.values())
    big = best["share"] > 0.45
    level = rate(best_p, big_effect=big, medium_effect=best["share"] > 0.40)
    if flagged_groups and level == CONSISTENT:
        level = WORTH_A_LOOK
    if any(g["p_value"] < 1e-6 for g in flagged_groups):
        level = STRONGLY_UNUSUAL
    L = best["limit"]
    finding = (
        f"{best['under']:,} payments fall in ${L * r:,.0f}-${L:,.0f}, just under the ${L:,.0f} limit, vs "
        f"{best['below']:,} in the band below and {best['over']:,} just over it (about equal counts expected). "
        f"{stats.describe_p(best['p_value'], best['hits'], reps)}"
    )
    if flagged_groups:
        top = max(flagged_groups, key=lambda g: g["share"])
        finding += f" {len(flagged_groups)} {group} value(s) stand out; e.g. {top['group']}: {top['reason']}."
    return CheckResult(
        cid, title, amount, "ran", p_value=best_p, score=score_from_p(best_p, reps), level=level,
        statistics={"limits": results, "p_exact": float(sps.binom.sf(best["under"] - 1, best["neighbourhood"], 1 / 3))},
        finding=finding,
        caption="Payments just under an approval limit can mean a large bill was split to avoid a second sign-off. "
                "Bars compare three equal-width price bands around the limit.",
        chart={"type": "limit_bands", "limits": results},
        flagged_rows=sorted(flagged_rows), flagged_groups=flagged_groups,
    )


# --------------------------------------------------------------------------
# 2. New vendor with fast ramp-up
# --------------------------------------------------------------------------
def trend_permutation_p(amounts: np.ndarray, reps: int, rng: np.random.Generator) -> tuple[float, float]:
    """Rank correlation between payment order and amount, with a permutation p-value.

    Null hypothesis: the order of payments is unrelated to their size. We
    shuffle the amounts many times and see how often a trend at least this
    strong appears by chance.
    """
    ranks = sps.rankdata(amounts)
    order = np.arange(len(ranks))
    if np.ptp(ranks) == 0:  # every amount identical: no trend to test
        return 0.0, 1.0

    def rho(r: np.ndarray) -> float:
        return float(np.corrcoef(order, r)[0, 1])

    obs = rho(ranks)
    sims = np.array([rho(rng.permutation(ranks)) for _ in range(reps)])
    return obs, stats.empirical_p_value(sims, obs)[0]


def trend_exact_p(amounts: np.ndarray) -> float:
    """One-sided p-value from the textbook Spearman test (used only to refine
    p-values smaller than the permutation test can resolve)."""
    if np.ptp(amounts) == 0:
        return 1.0
    res = sps.spearmanr(np.arange(len(amounts)), amounts, alternative="greater")
    return float(res.pvalue) if not np.isnan(res.pvalue) else 1.0


def new_vendor_ramp(
    df: pd.DataFrame, amount: str, group: str, date: str, window_days: int = 90, grace_days: int = 60,
    approver: str | None = None, reps: int = 2_000, rng: np.random.Generator | None = None,
) -> CheckResult:
    """Shell-vendor pattern: a vendor that is new, busier than typical right
    away, and whose payment amounts climb steadily.

    - New: first payment comes `grace_days` after the data starts (earlier
      vendors may simply predate the data).
    - Busy: its first `window_days` days rank above typical on number and
      total of payments (robust z-scores vs all vendors' first 90 days).
    - Climbing: payment amounts trend upward more than chance allows
      (permutation test on the rank correlation, Bonferroni-adjusted).
    """
    cid, title = "new_vendor_ramp", "New vendor with fast ramp-up"
    rng = rng or np.random.default_rng(0)
    d = df[[group, amount, date] + ([approver] if approver else [])].dropna(subset=[group, amount, date])
    start = d[date].min()
    first = d.groupby(group)[date].transform("min")
    early = d[d[date] <= first + pd.Timedelta(days=window_days)].sort_values(date)

    feats = early.groupby(group).agg(n=(amount, "size"), total=(amount, "sum"), first=(date, "min"))
    if approver:
        feats["top_approver_share"] = early.groupby(group)[approver].agg(lambda a: a.value_counts(normalize=True).iloc[0])
    feats["is_new"] = feats["first"] >= start + pd.Timedelta(days=grace_days)
    feats["ramp_score"] = (robust_z(np.log1p(feats["n"])) + robust_z(np.log1p(feats["total"].clip(lower=0)))) / 2

    candidates = feats[feats["is_new"] & (feats["n"] >= 8) & (feats["ramp_score"] > 1.0)]
    feats["growth"], feats["growth_p"], feats["growth_p_exact"] = 0.0, 1.0, 1.0
    for name in candidates.index:
        amts = early.loc[early[group] == name, amount].to_numpy()
        rho, p = trend_permutation_p(amts, reps, rng)
        k = max(len(candidates), 1)  # Bonferroni: we tested k vendors
        feats.loc[name, ["growth", "growth_p", "growth_p_exact"]] = rho, min(1.0, p * k), min(1.0, trend_exact_p(amts) * k)
    hit = feats.loc[candidates.index]
    hit = hit[(hit["growth"] > 0) & (hit["growth_p"] < 0.01)]

    med_n, med_total = feats["n"].median(), feats["total"].median()
    flagged_groups, flagged_rows = [], set()
    for name, f in hit.sort_values("ramp_score", ascending=False).iterrows():
        reason = (f"new vendor (first paid {f['first'].date()}) received {int(f['n'])} payments totalling "
                  f"${f['total']:,.0f} in its first {window_days} days (typical vendor: {med_n:.0f} payments, "
                  f"${med_total:,.0f}); amounts climb steadily (rank correlation {f['growth']:.2f})")
        if approver and f.get("top_approver_share", 0) >= 0.8:
            reason += f"; {100 * f['top_approver_share']:.0f}% approved by one person"
        flagged_groups.append({"group": str(name), "reason": reason, "ramp_score": float(f["ramp_score"]),
                               "payments": int(f["n"]), "total": float(f["total"]), "growth": float(f["growth"]),
                               "p_value": float(f["growth_p"])})
        flagged_rows.update(int(i) for i in early.index[early[group] == name])

    # Strongly unusual: the climb is far beyond chance AND another warning sign
    # (one approver, or a very busy start) shows up alongside it.
    strong = hit["growth_p"] < 0.001
    extra = hit["ramp_score"] > 2.0
    if approver:
        extra |= hit["top_approver_share"] >= 0.8
    level = STRONGLY_UNUSUAL if (strong & extra).any() else WORTH_A_LOOK if len(hit) else CONSISTENT
    n_new = int(feats["is_new"].sum())
    finding = f"{n_new} of {len(feats)} vendors first appear after the data begins. "
    finding += (f"{len(hit)} of them ramped up unusually fast: " + "; ".join(g["group"] + ": " + g["reason"] for g in flagged_groups[:2]) + "."
                if len(hit) else "None of them ramped up unusually fast.")
    best_p = float(hit["growth_p"].min()) if len(hit) else None
    return CheckResult(
        cid, title, None, "ran", p_value=best_p, score=score_from_p(best_p, reps) if best_p else 0.0, level=level,
        statistics={"new_vendors": n_new, "vendors": len(feats), "candidates": len(candidates), "flagged": len(hit),
                    "p_exact": float(hit["growth_p_exact"].min()) if len(hit) else None},
        finding=finding,
        caption="Each dot is a vendor's first 90 days: how many payments it got and how much money. "
                "A brand-new vendor far to the upper right, with amounts that keep climbing, ramped up much faster than usual.",
        chart={"type": "scatter", "x_label": f"payments in first {window_days} days", "y_label": f"total paid in first {window_days} days",
               "points": [{"group": str(i), "x": int(r["n"]), "y": round(float(r["total"]), 2), "new": bool(r["is_new"]),
                           "flagged": i in hit.index} for i, r in feats.iterrows()]},
        flagged_rows=sorted(flagged_rows), flagged_groups=flagged_groups,
    )


# --------------------------------------------------------------------------
# 3. Bank detail change followed by large payments
# --------------------------------------------------------------------------
def bank_change_then_large(
    df: pd.DataFrame, amount: str, group: str, date: str, bank: str, window_days: int = 30, factor: float = 3.0,
) -> CheckResult:
    cid, title = "bank_change_large", "Bank change followed by large payments"
    d = df[[group, amount, date, bank]].dropna().sort_values(date)
    events, flagged_rows, flagged_groups = [], set(), []
    n_changes = 0
    for name, g in d.groupby(group, sort=False):
        acct = g[bank]
        changed = acct.ne(acct.shift()) & acct.shift().notna()
        for idx in g.index[changed.to_numpy()]:
            n_changes += 1
            t0 = g.at[idx, date]
            new_acct = g.at[idx, bank]
            prior = g.loc[g[date] < t0, amount]
            if len(prior) < 5:
                continue
            med, p95 = prior.median(), prior.quantile(0.95)
            win = g[(g[date] >= t0) & (g[date] <= t0 + pd.Timedelta(days=window_days)) & (g[bank] == new_acct)]
            big = win[(win[amount] > factor * med) & (win[amount] > p95)]
            later = g[g[date] > t0 + pd.Timedelta(days=window_days)][bank]
            reverted = bool(len(later)) and acct.loc[g[date] < t0].iloc[-1] in set(later)
            if big.empty:
                continue
            ratio = float(big[amount].max() / med)
            events.append({"group": str(name), "change_date": t0.isoformat(), "large_payments": len(big),
                           "max_ratio": ratio, "reverted": reverted})
            flagged_rows.update(int(i) for i in big.index)
            reason = (f"bank account changed on {t0.date()}; the next {window_days} days include {len(big)} payment(s) "
                      f"up to {ratio:.1f}x this vendor's usual ${med:,.0f}")
            if reverted:
                reason += "; the account later switched back"
            flagged_groups.append({"group": str(name), "reason": reason, "ratio": ratio, "reverted": reverted})

    if not n_changes:
        return CheckResult(cid, title, bank, "ran", level=CONSISTENT, statistics={"changes": 0},
                           finding=f"No {group} changed its {bank} during this period.")
    strong = any(e["max_ratio"] > 5 and (e["reverted"] or e["large_payments"] >= 2) for e in events)
    level = STRONGLY_UNUSUAL if strong else WORTH_A_LOOK if events else CONSISTENT
    finding = f"{n_changes} bank-detail changes found. "
    finding += (f"{len(events)} were followed by unusually large payments: " + "; ".join(g["group"] + ": " + g["reason"] for g in flagged_groups[:2]) + "."
                if events else "None were followed by unusually large payments.")
    return CheckResult(
        cid, title, bank, "ran", score=min(1.0, max((e["max_ratio"] for e in events), default=0) / 10), level=level,
        statistics={"changes": n_changes, "events": events}, finding=finding,
        caption="Fraudsters sometimes pose as a vendor, ask for a bank-detail update, then redirect a few large payments. "
                "We look for unusually large payments right after a change.",
        chart={"type": "events", "events": events},
        flagged_rows=sorted(flagged_rows), flagged_groups=flagged_groups,
    )
