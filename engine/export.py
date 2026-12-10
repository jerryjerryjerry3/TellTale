"""Turn a scan + anomaly model into the JSON bundle the website reads.

    web/public/data/<case-id>/
        summary.json   headline numbers, ratings, written summary
        profile.json   column profiles + histograms
        checks.json    every check result (including skipped ones and why)
        flagged.json   ranked flagged items with reasons and charts
        model.json     anomaly score distribution and threshold
        timeline.json  records over time + detected change points
        rows.json      raw data for the explorer (sampled if large)
    web/public/data/index.json   list of all cases (home page cards)

The website never runs Python; it only reads these files.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .checks.base import CONSISTENT, LEVEL_ORDER, STRONGLY_UNUSUAL, WORTH_A_LOOK, _jsonable
from .checks.numeric import BENFORD, first_digits
from .model import ModelResult, fit_model, group_features, row_features
from .scan import ScanResult

LEVEL_TEXT = {CONSISTENT: "Consistent", WORTH_A_LOOK: "Worth a look", STRONGLY_UNUSUAL: "Strongly unusual"}
MAX_ITEMS = 500
MAX_ROWS = 5_000
DISCLAIMER = ("TELLTALE flags records that are statistically unusual and worth reviewing. An unusual pattern is not "
              "proof of fraud or fabrication: most have ordinary explanations.")


# --------------------------------------------------------------------------
# model
# --------------------------------------------------------------------------
def _flags(res: ScanResult) -> dict[str, set[int]]:
    """Collect row-level flags from the rule-based checks, by kind."""
    kinds = {"duplicates": "duplicate", "cross_column": "rule_break", "timing_clusters": "timing",
             "impossible_dates": "date"}
    out: dict[str, set[int]] = {}
    for r in res.checks:
        if r.status != "ran" or not r.flagged_rows:
            continue
        if r.check_id == "id_integrity":
            out.setdefault("id", set()).update(r.flagged_rows)
            out.setdefault("duplicate", set()).update(r.flagged_rows)
        elif r.check_id in kinds:
            out.setdefault(kinds[r.check_id], set()).update(r.flagged_rows)
    return out


def run_model(res: ScanResult, contamination: float | None = None) -> ModelResult | None:
    o, rv, data = res.options, res.resolved, res.profile.data
    flags = _flags(res)
    if rv["group"] and rv["amount"]:
        bank = next((r for r in res.checks if r.check_id == "bank_change_large"), None)
        bank_events = {g["group"]: g["ratio"] for g in bank.flagged_groups} if bank else None
        limits = o.approval_limits if o.profile == "payments" else []
        table, feats, extra = group_features(data, rv["group"], rv["amount"], rv["date"], flags, limits,
                                             approver=rv.get("approver"), bank_events=bank_events,
                                             rng=np.random.default_rng(o.seed))
        table.index = table.index.astype(str)
        extra.index = extra.index.astype(str)
        return fit_model(table, feats, "group", rv["group"], contamination or 0.05, o.seed, extra)
    numeric = res.profile.kinds("numeric")
    if not numeric:
        return None
    table, feats, extra = row_features(data, numeric, rv["amount"], rv["date"], flags)
    return fit_model(table, feats, "row", None, contamination or 0.02, o.seed, extra)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _write(path: Path, obj) -> None:
    path.write_text(json.dumps(_jsonable(obj), separators=(",", ":"), default=str))


def _cell(v):
    if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NaT:
        return None
    if isinstance(v, pd.Timestamp):
        return v.isoformat(sep=" ")
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return round(float(v), 4)
    return str(v) if not isinstance(v, (int, str, bool)) else v


def histogram(x: pd.Series, bins: int = 40) -> dict | None:
    x = x.dropna().to_numpy(dtype=float)
    if len(x) < 5:
        return None
    lo, hi = np.percentile(x, [0.5, 99.5])
    if hi <= lo:
        lo, hi = x.min(), x.max() + 1e-9
    counts, edges = np.histogram(np.clip(x, lo, hi), bins=bins, range=(lo, hi))
    out = {"linear": {"edges": edges.round(4).tolist(), "counts": counts.tolist()}, "clipped": True}
    pos = x[x > 0]
    if len(pos) > 5 and np.log10(pos.max() / pos.min()) > 1:
        le = np.logspace(np.log10(np.percentile(pos, 0.5)), np.log10(np.percentile(pos, 99.5)), bins + 1)
        lc, _ = np.histogram(np.clip(pos, le[0], le[-1]), bins=le)
        out["log"] = {"edges": le.round(4).tolist(), "counts": lc.tolist()}
    return out


def digit_chart(x: np.ndarray) -> dict | None:
    x = x[x > 0]
    if len(x) == 0:
        return None
    counts = np.bincount(first_digits(x), minlength=10)[1:]
    return {"labels": [str(i) for i in range(1, 10)], "observed": (counts / counts.sum()).round(4).tolist(),
            "expected": BENFORD.round(4).tolist(), "n": int(counts.sum())}


# --------------------------------------------------------------------------
# bundle pieces
# --------------------------------------------------------------------------
def build_items(res: ScanResult, model: ModelResult | None, label_col: str | None = None) -> list[dict]:
    data = res.profile.data
    amount = res.resolved["amount"]
    if model is None:
        return []
    pct_rank = model.scores.rank(pct=True)
    # Show raw (unshrunk) values where the model used a shrunk version, so the
    # chart and the reason text quote the same numbers.
    display = model.table.copy()
    if model.extra is not None:
        for col in display.columns:
            if f"raw_{col}" in model.extra.columns:
                display[col] = model.extra[f"raw_{col}"].reindex(display.index)
    q05, q50, q95 = display.quantile(0.05), display.median(), display.quantile(0.95)

    # Which checks single out each item?
    hits: dict[str, list[dict]] = {}
    for r in res.checks:
        if r.status != "ran":
            continue
        if model.mode == "group":
            for g in r.flagged_groups:
                hits.setdefault(str(g["group"]), []).append({"check": r.check_id, "title": r.title, "level": r.level, "text": g["reason"]})
        else:
            for i in r.flagged_rows:
                hits.setdefault(str(i), []).append({"check": r.check_id, "title": r.title, "level": r.level, "text": f"flagged by {r.title.lower()}"})

    index = model.scores.index.astype(str)
    candidates = set(index[model.flagged.to_numpy()]) | set(hits)
    items = []
    for item in candidates:
        key = item if model.mode == "group" else int(item)
        if key not in model.scores.index:
            continue
        reasons = model.reasons.get(key)
        if reasons is None:
            from .model import explain
            reasons = explain(model, key)
        check_hits = hits.get(item, [])
        strong = sum(1 for h in check_hits if h["level"] == STRONGLY_UNUSUAL)
        priority = float(pct_rank[key]) + 0.5 * min(len(check_hits), 2) + 0.25 * min(strong, 2)
        if model.mode == "group":
            rows = data.index[data[model.key].astype(str) == item]
            n = int(len(rows))
            label = str(item)
            if label_col and n:
                label = f"{data.at[rows[0], label_col]} ({item})"
        else:
            rows = pd.Index([key])
            n = 1
            label = f"Row {key}"
        features = [{
            "name": ft.name, "label": ft.label, "unit": ft.unit, "value": float(display.at[key, ft.name]),
            "typical": float(q50[ft.name]), "low": float(q05[ft.name]), "high": float(q95[ft.name]),
            "z": float(model.z.at[key, ft.name]), "direction": ft.direction,
        } for ft in model.features]
        entry = {
            "id": item, "label": label, "kind": model.mode, "n_rows": n,
            "anomaly_score": float(model.scores[key]), "score_percentile": float(pct_rank[key]),
            "flagged_by_model": bool(model.flagged[key]), "priority": priority,
            "checks": check_hits, "reasons": reasons, "features": features,
            "row_ids": [int(i) for i in rows[:500]],
        }
        if model.mode == "group" and amount:
            entry["benford"] = digit_chart(data.loc[rows, amount].dropna().to_numpy(dtype=float))
            entry["total"] = float(data.loc[rows, amount].sum())
        items.append(entry)
    items.sort(key=lambda e: -e["priority"])
    for i, e in enumerate(items, 1):
        e["rank"] = i
    return items[:MAX_ITEMS]


def column_ratings(res: ScanResult) -> dict[str, str]:
    levels = res.column_levels()

    def bump(col, level):
        if col in levels and LEVEL_ORDER[level] > LEVEL_ORDER[levels[col]]:
            levels[col] = level

    for r in res.checks:
        if r.status != "ran" or r.column is not None:
            continue
        if r.check_id == "cross_column":
            for rule in r.statistics.get("rules", []):
                bump(rule["target"], r.level)
        if r.check_id == "new_vendor_ramp" and res.resolved["group"]:
            bump(res.resolved["group"], r.level)
    return levels


def overall_level(res: ScanResult) -> str:
    worst = CONSISTENT
    for r in res.checks:
        if r.status == "ran" and LEVEL_ORDER[r.level] > LEVEL_ORDER[worst]:
            worst = r.level
    return worst


def timeline(res: ScanResult) -> dict | None:
    date = res.resolved["date"]
    if not date:
        return None
    d = res.profile.data
    t = d[date].dropna()
    span = (t.max() - t.min()).days
    freq = "M" if span >= 180 else "W" if span >= 21 else "D"
    period = t.dt.to_period(freq)
    counts = period.value_counts().sort_index()
    out = {"freq": freq, "periods": [str(p) for p in counts.index], "counts": counts.tolist()}
    amount = res.resolved["amount"]
    if amount:
        sums = d.loc[t.index, amount].groupby(period).sum().reindex(counts.index).fillna(0)
        out["amount_sum"] = sums.round(2).tolist()
    out["change_points"] = [
        {"column": r.column, "period": r.statistics["change_period"], "date": r.statistics["change_date"],
         "level": r.level, "p_value": r.p_value, "tvd": r.statistics["tvd"]}
        for r in res.checks if r.check_id == "change_point" and r.status == "ran"
    ]
    return out


def rows_payload(res: ScanResult, items: list[dict], seed: int = 0) -> dict:
    d = res.profile.data
    row_flags: dict[int, list[str]] = {}
    for r in res.checks:
        if r.status == "ran":
            for i in r.flagged_rows:
                row_flags.setdefault(int(i), []).append(r.check_id)
    item_rows: dict[int, str] = {}
    for e in items[:50]:
        for i in e["row_ids"]:
            item_rows.setdefault(i, e["id"])
    keep = sorted(set(row_flags) | set(item_rows))[: MAX_ROWS // 2]
    rest = d.index.difference(keep)
    n_sample = min(len(rest), MAX_ROWS - len(keep))
    sample = np.random.default_rng(seed).choice(rest, n_sample, replace=False) if n_sample else []
    idx = sorted(set(keep) | set(int(i) for i in sample))
    cols = list(d.columns)
    return {
        "columns": cols,
        "kinds": {c: res.profile.columns[c].kind for c in cols},
        "row_index": idx,
        "rows": [[_cell(d.at[i, c]) for c in cols] for i in idx],
        "flags": {str(i): row_flags[i] for i in idx if i in row_flags},
        "items": {str(i): item_rows[i] for i in idx if i in item_rows},
        "total_rows": int(len(d)),
        "sampled": len(idx) < len(d),
    }


def written_summary(res: ScanResult, items: list[dict], model: ModelResult | None, n_label: str) -> str:
    ran = [r for r in res.checks if r.status == "ran"]
    skipped = [r for r in res.checks if r.status == "skipped"]
    strong = [r for r in ran if r.level == STRONGLY_UNUSUAL]
    look = [r for r in ran if r.level == WORTH_A_LOOK]
    parts = [f"TELLTALE ran {len(ran)} checks on {res.profile.n_rows:,} {n_label} and skipped {len(skipped)} whose assumptions didn't hold."]
    if strong:
        parts.append(f"{len(strong)} found something strongly unusual: " + "; ".join(
            f"{r.title.lower()}{' (' + r.column + ')' if r.column else ''}" for r in strong[:4]) + ".")
    if look:
        parts.append(f"{len(look)} more are worth a look.")
    if not strong and not look:
        parts.append("None found anything beyond what chance would explain.")
    if items:
        top = items[0]
        why = top["checks"][0]["text"] if top["checks"] else (top["reasons"][0]["text"] if top["reasons"] else "")
        parts.append(f"The top-ranked item is {top['label']}: {why}.")
    if model is not None:
        parts.append(f"The anomaly model singled out {int(model.flagged.sum())} of {len(model.scores):,} "
                     f"{'groups' if model.mode == 'group' else 'rows'} as the least typical.")
    return " ".join(parts)


# --------------------------------------------------------------------------
# main entry
# --------------------------------------------------------------------------
def export_case(res: ScanResult, case_id: str, meta: dict, out_root: str | Path = "web/public/data",
                contamination: float | None = None) -> dict:
    out = Path(out_root) / case_id
    out.mkdir(parents=True, exist_ok=True)
    model = run_model(res, contamination)
    items = build_items(res, model, meta.get("label_col"))
    level = overall_level(res)
    prof = res.profile
    ran = [r for r in res.checks if r.status == "ran"]
    n_label = meta.get("row_label", "rows")

    summary = {
        "id": case_id,
        "name": meta["name"],
        "description": meta.get("description", ""),
        "source": meta.get("source"),
        "synthetic": meta.get("synthetic", False),
        "row_label": n_label,
        "n_rows": prof.n_rows,
        "n_cols": prof.n_cols,
        "n_groups": int(prof.data[res.resolved["group"]].nunique()) if res.resolved["group"] else None,
        "options": {k: v for k, v in vars(res.options).items()},
        "resolved": res.resolved,
        "rating": level,
        "rating_text": LEVEL_TEXT[level],
        "column_ratings": column_ratings(res),
        "counts": {
            "checks_ran": len(ran),
            "checks_skipped": len(res.checks) - len(ran),
            "strongly_unusual": sum(r.level == STRONGLY_UNUSUAL for r in ran),
            "worth_a_look": sum(r.level == WORTH_A_LOOK for r in ran),
            "flagged_items": len(items),
            "model_flagged": int(model.flagged.sum()) if model is not None else 0,
            "flagged_rows": len({i for r in ran for i in r.flagged_rows}),
        },
        "top_findings": [
            {"check": r.check_id, "title": r.title, "column": r.column, "level": r.level, "finding": r.finding}
            for r in sorted(ran, key=lambda r: (-LEVEL_ORDER[r.level], -r.score))[:5] if r.level != CONSISTENT
        ],
        "summary": written_summary(res, items, model, n_label),
        "disclaimer": DISCLAIMER,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    profile = prof.to_dict()
    for col in profile["columns"]:
        if col["kind"] == "numeric":
            col["histogram"] = histogram(prof.data[col["name"]])
    checks = [r.to_dict() for r in res.checks]
    for c in checks:  # rows are in flagged.json / rows.json; keep checks.json small
        c["n_flagged_rows"] = len(c["flagged_rows"])
        c["flagged_rows"] = c["flagged_rows"][:200]
    model_json = None
    if model is not None:
        counts, edges = np.histogram(model.scores, bins=40)
        model_json = {
            "mode": model.mode, "key": model.key, "n_items": int(len(model.scores)),
            "n_flagged": int(model.flagged.sum()), "threshold": model.threshold,
            "contamination": contamination or (0.05 if model.mode == "group" else 0.02),
            "histogram": {"edges": edges.round(5).tolist(), "counts": counts.tolist()},
            "features": [{"name": f.name, "label": f.label, "direction": f.direction} for f in model.features],
            "caption": ("Each bar counts how many " + ("groups" if model.mode == "group" else "rows") +
                        " got that anomaly score. Everything right of the dashed line is flagged as among the least typical; "
                        "a high score means the item is easy to separate from the rest, not that anything is wrong."),
        }
    _write(out / "summary.json", summary)
    _write(out / "profile.json", profile)
    _write(out / "checks.json", checks)
    _write(out / "flagged.json", items)
    _write(out / "model.json", model_json)
    _write(out / "timeline.json", timeline(res))
    _write(out / "rows.json", rows_payload(res, items, res.options.seed))
    return summary


def write_index(summaries: list[dict], out_root: str | Path = "web/public/data") -> None:
    keys = ["id", "name", "description", "synthetic", "n_rows", "n_cols", "n_groups", "row_label", "rating",
            "rating_text", "counts", "source"]
    _write(Path(out_root) / "index.json", [{k: s.get(k) for k in keys} for s in summaries])
