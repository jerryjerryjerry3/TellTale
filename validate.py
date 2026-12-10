"""Methods Lab: measure how well TELLTALE finds problems we planted ourselves.

    python validate.py --seeds 10

For each random seed we generate fresh synthetic data (generate_fake_data.py),
scan it, and compare what the engine flags with the answer key. We also scan
a "clean" copy with every planted problem removed, to measure false alarms.
Results are written to web/public/data/validation.json for the website.
"""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from engine import ScanOptions, scan
from engine.checks.base import CONSISTENT, _jsonable
from engine.export import build_items, run_model
from generate_fake_data import make_payments, make_sales

PAY_OPTS = dict(group_col="vendor_id", date_col="date", amount_col="amount", profile="payments")
SALES_OPTS = dict(date_col="date", amount_col="revenue")
EXPECTED_KINDS = {
    "payments": {"payment_id": "id", "date": "datetime", "vendor_id": "categorical", "vendor_name": "categorical",
                 "invoice_no": "id", "amount": "numeric", "quantity": "numeric", "unit_price": "numeric",
                 "bank_account": "categorical", "approver": "categorical", "department": "categorical"},
    "sales": {"record_id": "id", "date": "datetime", "store": "categorical", "category": "categorical",
              "units": "numeric", "unit_price": "numeric", "revenue": "numeric", "recorded_at": "datetime"},
}
# Which planted problem each check is meant to catch, and at what level (rows or groups).
ROW_TARGETS = {
    ("duplicates", None): "duplicate_invoice",
    ("id_integrity", "invoice_no"): "duplicate_invoice",
    ("cross_column", None): "edited_amount",
    ("just_under_limit", "amount"): "split_payment",
    ("bank_change_large", "bank_account"): "bec_payment",
}
GROUP_TARGETS = {"just_under_limit": "split_payments", "new_vendor_ramp": "shell_vendor", "bank_change_large": "bec"}
# Features we'd expect among the top-3 reasons for each planted vendor.
EXPECTED_REASONS = {
    "split_payments": {"just_under_share"},
    "made_up_amounts": {"benford_z", "end05_z", "round100_share"},
    "shell_vendor": {"growth_z", "new_early_z", "one_approver_share"},
    "bec": {"bank_change_spike", "max_vs_median"},
}
LABELS = {"split_payments": "Split payments", "made_up_amounts": "Made-up amounts", "shell_vendor": "Shell vendor",
          "bec": "Bank-detail change (BEC)", "duplicate_invoice": "Duplicate invoices", "edited_amount": "Edited amounts",
          "split_payment": "Split payments (rows)", "bec_payment": "BEC payments (rows)"}


def prf(found: set, truth: set) -> dict:
    tp = len(found & truth)
    return {"tp": tp, "fp": len(found - truth), "fn": len(truth - found),
            "precision": tp / len(found) if found else None, "recall": tp / len(truth) if truth else None}


def summarize(values: list[float | None]) -> dict:
    v = np.array([x for x in values if x is not None], dtype=float)
    if not len(v):
        return {"mean": None, "min": None, "max": None, "n": 0}
    return {"mean": float(v.mean()), "min": float(v.min()), "max": float(v.max()), "n": int(len(v))}


def run_seed(seed: int, tmp: Path) -> dict:
    rng = np.random.default_rng(seed)
    pay, pay_truth = make_payments(rng)
    sales, sales_truth = make_sales(rng)
    out: dict = {"seed": seed}

    # ---------------- payments ----------------
    res = scan(pay.astype(str), ScanOptions(**PAY_OPTS, seed=seed))
    pid = pay["payment_id"].to_numpy()
    model = run_model(res)
    items = build_items(res, model)
    planted_vendors = pay_truth["vendors"]  # vendor -> kind
    kinds = {c: p.kind for c, p in res.profile.columns.items()}
    out["profile_correct"] = sum(kinds[c] == k for c, k in EXPECTED_KINDS["payments"].items())
    out["profile_total"] = len(EXPECTED_KINDS["payments"])

    checks = {}
    for r in res.checks:
        if r.status != "ran":
            continue
        key = (r.check_id, r.column)
        if key in ROW_TARGETS:
            truth = set(pay_truth["rows"][ROW_TARGETS[key]])
            checks[f"{r.check_id}:{r.column or ''}:rows"] = {"target": ROW_TARGETS[key], "level": r.level,
                                                             **prf(set(pid[r.flagged_rows]), truth)}
        if r.check_id in GROUP_TARGETS:
            want = {v for v, k in planted_vendors.items() if k == GROUP_TARGETS[r.check_id]}
            got = {g["group"] for g in r.flagged_groups}
            checks[f"{r.check_id}::groups"] = {"target": GROUP_TARGETS[r.check_id], "level": r.level, **prf(got, want)}
    out["checks"] = checks

    # Model + final ranked list, at the vendor level
    vendors = set(pay["vendor_id"])
    planted = set(planted_vendors)
    model_flagged = set(model.scores.index[model.flagged.to_numpy()])
    final = {e["id"] for e in items}
    out["model"] = prf(model_flagged, planted)
    out["final"] = prf(final, planted)
    top5 = {e["id"] for e in items[:5]}
    out["precision_at_5"] = len(top5 & planted) / 5
    out["confusion"] = {"tp": len(final & planted), "fp": len(final - planted),
                        "fn": len(planted - final), "tn": len(vendors - final - planted)}
    rank = {e["id"]: e["rank"] for e in items}
    order = model.scores.rank(ascending=False)
    out["planted"] = {}
    for v, kind in planted_vendors.items():
        reasons = {r["feature"] for r in (model.reasons.get(v) or [])}
        if not reasons:
            from engine.model import explain
            reasons = {r["feature"] for r in explain(model, v)}
        out["planted"][kind] = {
            "vendor": v, "rank": rank.get(v), "model_rank": int(order[v]), "in_top10": rank.get(v, 999) <= 10,
            "model_flagged": v in model_flagged, "reason_match": bool(reasons & EXPECTED_REASONS[kind]),
        }

    # Clean copy: drop planted vendors and planted rows, then count false alarms.
    planted_rows = {i for rows in pay_truth["rows"].values() for i in rows}
    clean = pay[~pay["vendor_id"].isin(planted) & ~pay["payment_id"].isin(planted_rows)]
    cres = scan(clean.astype(str), ScanOptions(**PAY_OPTS, seed=seed))
    ran = [r for r in cres.checks if r.status == "ran"]
    tested = [r for r in ran if r.p_value is not None]
    out["clean"] = {
        "checks_ran": len(ran), "false_alarms": sum(r.level != CONSISTENT for r in ran),
        "tests_with_p": len(tested), "tests_p_below_001": sum(r.p_value < 0.01 for r in tested),
        "alarms": [f"{r.title}{' (' + r.column + ')' if r.column else ''}" for r in ran if r.level != CONSISTENT],
    }

    # ---------------- sales (tampered partway) ----------------
    sres = scan(sales.astype(str), ScanOptions(**SALES_OPTS, seed=seed))
    rid = sales["record_id"].to_numpy()
    tampered = set(sales_truth["tampered_record_ids"])
    truth_date = pd.Timestamp(sales_truth["change_point"])
    cp = next(r for r in sres.checks if r.check_id == "change_point" and r.column == "revenue")
    found_date = pd.Timestamp(cp.statistics["change_date"]) if cp.status == "ran" else None
    kinds = {c: p.kind for c, p in sres.profile.columns.items()}
    out["profile_correct"] += sum(kinds[c] == k for c, k in EXPECTED_KINDS["sales"].items())
    out["profile_total"] += len(EXPECTED_KINDS["sales"])
    sales_checks = {}
    for r in sres.checks:
        if r.status == "ran" and r.check_id in ("timing_clusters", "cross_column") and r.flagged_rows:
            sales_checks[r.check_id] = {"level": r.level, **prf(set(rid[r.flagged_rows]), tampered)}
    smodel = run_model(sres)
    top = smodel.scores.sort_values(ascending=False).index[:500]
    out["sales"] = {
        "change_point_true": truth_date.date().isoformat(),
        "change_point_found": found_date.date().isoformat() if found_date is not None else None,
        "change_point_months_off": None if found_date is None else
            abs((found_date.year - truth_date.year) * 12 + found_date.month - truth_date.month),
        "change_point_p": cp.p_value, "change_point_level": cp.level,
        "checks": sales_checks,
        "model_top500_precision": float(np.mean([rid[i] in tampered for i in top])),
        "column_levels": {r.check_id: r.level for r in sres.checks if r.column == "revenue" and r.status == "ran"},
    }
    return out


def aggregate(runs: list[dict]) -> dict:
    agg: dict = {"seeds": [r["seed"] for r in runs]}
    # per-check precision/recall
    keys = sorted({k for r in runs for k in r["checks"]})
    agg["checks"] = []
    for k in keys:
        rows = [r["checks"][k] for r in runs if k in r["checks"]]
        check_id, column, level = k.split(":")
        agg["checks"].append({
            "check": check_id, "column": column or None, "unit": level, "target": rows[0]["target"],
            "target_label": LABELS[rows[0]["target"]],
            "precision": summarize([x["precision"] for x in rows]), "recall": summarize([x["recall"] for x in rows]),
            "detected_rate": float(np.mean([(x["recall"] or 0) > 0 for x in rows])),
        })
    for k in ("timing_clusters", "cross_column"):
        rows = [r["sales"]["checks"][k] for r in runs if k in r["sales"]["checks"]]
        agg["checks"].append({
            "check": k, "column": None, "unit": "rows", "target": "tampered_sales", "target_label": "Tampered sales rows",
            "precision": summarize([x["precision"] for x in rows]), "recall": summarize([x["recall"] for x in rows]),
            "detected_rate": float(np.mean([(x["recall"] or 0) > 0 for x in rows])) if rows else 0.0,
        })
    # planted vendors
    agg["planted"] = []
    for kind in EXPECTED_REASONS:
        rows = [r["planted"][kind] for r in runs]
        ranks = [x["rank"] for x in rows if x["rank"]]
        agg["planted"].append({
            "kind": kind, "label": LABELS[kind],
            "found_rate": float(np.mean([x["rank"] is not None for x in rows])),
            "top10_rate": float(np.mean([x["in_top10"] for x in rows])),
            "model_rate": float(np.mean([x["model_flagged"] for x in rows])),
            "median_rank": float(np.median(ranks)) if ranks else None,
            "ranks": [x["rank"] for x in rows],
            "reason_match_rate": float(np.mean([x["reason_match"] for x in rows])),
        })
    conf = {k: int(sum(r["confusion"][k] for r in runs)) for k in ("tp", "fp", "fn", "tn")}
    agg["confusion"] = conf
    agg["final"] = {"precision": conf["tp"] / max(conf["tp"] + conf["fp"], 1),
                    "recall": conf["tp"] / max(conf["tp"] + conf["fn"], 1)}
    agg["precision_at_5"] = summarize([r["precision_at_5"] for r in runs])
    agg["model"] = {"precision": summarize([r["model"]["precision"] for r in runs]),
                    "recall": summarize([r["model"]["recall"] for r in runs])}
    clean_ran = sum(r["clean"]["checks_ran"] for r in runs)
    clean_alarm = sum(r["clean"]["false_alarms"] for r in runs)
    alarms: dict[str, int] = {}
    for r in runs:
        for a in r["clean"]["alarms"]:
            alarms[a] = alarms.get(a, 0) + 1
    agg["clean"] = {"checks_ran": clean_ran, "false_alarms": clean_alarm,
                    "false_alarm_rate": clean_alarm / max(clean_ran, 1),
                    "raw_p_below_001": sum(r["clean"]["tests_p_below_001"] for r in runs),
                    "tests_with_p": sum(r["clean"]["tests_with_p"] for r in runs),
                    "alarms_by_check": alarms}
    sales = [r["sales"] for r in runs]
    agg["change_point"] = {
        "exact_month_rate": float(np.mean([s["change_point_months_off"] == 0 for s in sales])),
        "within_1_month_rate": float(np.mean([(s["change_point_months_off"] or 99) <= 1 for s in sales])),
        "per_seed": [{"seed": r["seed"], "true": r["sales"]["change_point_true"], "found": r["sales"]["change_point_found"],
                      "months_off": r["sales"]["change_point_months_off"], "p_value": r["sales"]["change_point_p"]} for r in runs],
    }
    agg["sales_model_top500_precision"] = summarize([s["model_top500_precision"] for s in sales])
    agg["profile_accuracy"] = sum(r["profile_correct"] for r in runs) / sum(r["profile_total"] for r in runs)
    reason = [p["reason_match_rate"] for p in agg["planted"]]
    row_recalls = [c["recall"]["mean"] for c in agg["checks"] if c["unit"] == "rows" and c["recall"]["mean"] is not None]
    row_prec = [c["precision"]["mean"] for c in agg["checks"] if c["unit"] == "rows" and c["precision"]["mean"] is not None]
    # Headline numbers for the six pipeline cards on the home page.
    agg["headline"] = {
        "profile": {"metric": "Column types", "value": agg["profile_accuracy"], "format": "pct",
                    "support": f"{len(EXPECTED_KINDS['payments']) + len(EXPECTED_KINDS['sales'])} columns x {len(runs)} seeds typed correctly"},
        "checks": {"metric": "Row recall", "value": float(np.mean(row_recalls)), "format": "pct",
                   "support": f"precision {np.mean(row_prec):.0%} on planted duplicate, edited, split and BEC rows"},
        "tests": {"metric": "False alarms", "value": agg["clean"]["false_alarm_rate"], "format": "pct",
                  "support": f"of checks on clean data; change point exact month in {agg['change_point']['exact_month_rate']:.0%} of seeds"},
        "model": {"metric": "Recall", "value": agg["final"]["recall"], "format": "pct",
                  "support": f"of planted vendors; {agg['precision_at_5']['mean']:.0%} of each top-5 list is planted"},
        "explanations": {"metric": "Right reason", "value": float(np.mean(reason)), "format": "pct",
                         "support": "of planted vendors have the planted mechanism among their top-3 reasons"},
        "report": {"metric": "In top 10", "value": float(np.mean([p["top10_rate"] for p in agg["planted"]])), "format": "pct",
                   "support": "of planted vendors appear in the first 10 rows of the ranked list"},
    }
    return agg


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--out", default="web/public/data/validation.json")
    a = ap.parse_args()
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        for seed in range(a.seeds):
            t0 = time.time()
            runs.append(run_seed(seed, Path(tmp)))
            r = runs[-1]
            print(f"seed {seed}: final P={r['final']['precision']:.2f} R={r['final']['recall']:.2f}  "
                  f"clean alarms={r['clean']['false_alarms']}/{r['clean']['checks_ran']}  "
                  f"change point {r['sales']['change_point_found']}  ({time.time() - t0:.1f}s)")
    agg = aggregate(runs)
    agg["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    agg["runs"] = runs
    Path(a.out).write_text(json.dumps(_jsonable(agg), indent=1))
    print(json.dumps(_jsonable({k: agg[k] for k in ("headline", "confusion", "final")}), indent=1))
    print("clean false alarms:", agg["clean"]["alarms_by_check"])
    for c in agg["checks"]:
        print(f"  {c['check']:<20}{c['unit']:<7}{c['target_label']:<26} P={c['precision']['mean']}  R={c['recall']['mean']}")
    for p in agg["planted"]:
        print(f"  {p['label']:<26} found {p['found_rate']:.0%}  top10 {p['top10_rate']:.0%}  ranks {p['ranks']}  reason {p['reason_match_rate']:.0%}")


if __name__ == "__main__":
    main()
