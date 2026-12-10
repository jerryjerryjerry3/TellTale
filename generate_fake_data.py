"""Generate synthetic datasets with planted problems, plus an answer key.

    python generate_fake_data.py --seed 0 --out data/synthetic

Writes:
  payments.csv / payments_truth.json  vendor payments with 6 planted problems
  sales.csv    / sales_truth.json     store sales tampered partway through

The answer keys ("truth" files) let validate.py measure how well the engine
finds what we planted. The engine never sees them.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

START, END = pd.Timestamp("2023-01-01"), pd.Timestamp("2024-12-31")
APPROVAL_LIMIT = 5_000
APPROVERS = [f"APR-{i:02d}" for i in range(1, 9)]
DEPARTMENTS = ["Facilities", "IT", "Operations", "Marketing", "Finance", "HR"]
WORDS = ["Summit", "Harbor", "Pinecrest", "Atlas", "Bluewater", "Granite", "Redwood", "Lumen", "Keystone",
         "Meridian", "Copper", "Silverline", "Oakridge", "Northwind", "Brightpath", "Ironbridge", "Clearview",
         "Riverside", "Evergreen", "Sterling"]
TRADES = ["Supply", "Logistics", "Consulting", "Electric", "Printing", "Janitorial", "Software", "Catering",
          "Engineering", "Security", "Freight", "Media", "Office Products", "Plumbing", "Analytics"]


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def business_times(rng: np.random.Generator, n: int, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """Random weekday timestamps between 8:00 and 18:00."""
    days = pd.bdate_range(start, end)
    picked = days[rng.integers(0, len(days), n)]
    seconds = rng.integers(8 * 3600, 18 * 3600, n)
    return pd.Series(picked + pd.to_timedelta(seconds, unit="s"))


def with_qty_price(rng: np.random.Generator, amounts: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Split each amount into quantity x unit price so amount = qty * price holds."""
    qty = rng.integers(1, 21, len(amounts))
    price = np.round(amounts / qty, 2)
    price = np.maximum(price, 0.01)
    return qty, price, np.round(qty * price, 2)


def account(rng: np.random.Generator) -> str:
    return f"ACCT-{rng.integers(10_000_000, 99_999_999)}"


# --------------------------------------------------------------------------
# payments dataset
# --------------------------------------------------------------------------
def make_payments(rng: np.random.Generator, n_vendors: int = 150) -> tuple[pd.DataFrame, dict]:
    rows: list[pd.DataFrame] = []
    names = rng.permutation([f"{w} {t}" for w in WORDS for t in TRADES])
    vendors = []

    # ---- normal vendors ----------------------------------------------------
    for i in range(n_vendors):
        vid = f"V{i + 1:03d}"
        mu = rng.normal(6.8, 1.1)  # log-scale typical amount (exp(6.8) ~ $900)
        sigma = rng.uniform(0.4, 0.9)
        whole_dollars = rng.random() < 0.2  # some vendors bill in whole dollars
        n = int(np.clip(rng.lognormal(np.log(30), 0.8), 5, 200))
        start = START
        if rng.random() < 0.2:  # some vendors legitimately join later
            start = START + pd.Timedelta(days=int(rng.integers(60, 600)))
        amounts = np.exp(rng.normal(mu, sigma, n))
        amounts = np.round(amounts, 0 if whole_dollars else 2)
        amounts = np.maximum(amounts, 1.0)
        qty, price, amounts = with_qty_price(rng, amounts)
        when = business_times(rng, n, start, END)
        v = dict(vendor_id=vid, vendor_name=names[i], mu=mu, bank=account(rng), dept=rng.choice(DEPARTMENTS))
        vendors.append(v)
        rows.append(pd.DataFrame({
            "date": when, "vendor_id": vid, "vendor_name": v["vendor_name"], "amount": amounts,
            "quantity": qty, "unit_price": price, "bank_account": v["bank"],
            "approver": rng.choice(APPROVERS, n), "department": v["dept"], "planted": "",
        }))
    pay = pd.concat(rows, ignore_index=True)

    # Legitimate bank changes (should NOT be flagged): account switches once, amounts stay normal.
    for vi in rng.choice(len(vendors), 3, replace=False):
        v = vendors[vi]
        m = pay.vendor_id == v["vendor_id"]
        cut = pay.loc[m, "date"].quantile(0.5)
        pay.loc[m & (pay.date > cut), "bank_account"] = account(rng)

    truth: dict = {"approval_limit": APPROVAL_LIMIT, "vendors": {}, "rows": {}}
    next_vendor = n_vendors + 1

    def new_vendor(name: str) -> dict:
        nonlocal next_vendor
        v = dict(vendor_id=f"V{next_vendor:03d}", vendor_name=name, bank=account(rng), dept=rng.choice(DEPARTMENTS))
        next_vendor += 1
        return v

    extra: list[pd.DataFrame] = []

    # ---- 1. split payments just under the approval limit -------------------
    v = new_vendor("Northgate Facility Services")
    n_normal, clusters = 25, 12
    norm_amt = np.round(np.exp(rng.normal(np.log(2200), 0.6, n_normal)), 2)
    split_amt, split_dates = [], []
    for d in business_times(rng, clusters, START, END):
        k = int(rng.integers(2, 5))  # one big bill split into 2-4 payments
        split_amt += list(np.round(rng.uniform(4_550, APPROVAL_LIMIT - 0.01, k), 2))
        split_dates += [d + pd.Timedelta(hours=int(h)) for h in rng.integers(0, 48, k)]
    amt = np.concatenate([norm_amt, split_amt])
    q, pr, amt = with_qty_price(rng, amt)
    extra.append(pd.DataFrame({
        "date": list(business_times(rng, n_normal, START, END)) + split_dates, "vendor_id": v["vendor_id"],
        "vendor_name": v["vendor_name"], "amount": amt, "quantity": q, "unit_price": pr, "bank_account": v["bank"],
        "approver": rng.choice(APPROVERS, len(amt)), "department": v["dept"],
        "planted": ["" ] * n_normal + ["split_payment"] * len(split_amt),
    }))
    truth["vendors"][v["vendor_id"]] = "split_payments"

    # ---- 2. made-up amounts with uniform digits ----------------------------
    v = new_vendor("Crestline Advisory Group")
    n = 120
    first = rng.integers(1, 10, n)  # first digit uniform 1-9 (not Benford)
    rest = rng.integers(0, 1000, n)  # remaining digits uniform
    amt = (first * 1000 + rest).astype(float)
    human = rng.random(n) < 0.45  # people favour endings of 0 and 5
    amt[human] = np.floor(amt[human] / 10) * 10 + rng.choice([0, 5], human.sum())
    extra.append(pd.DataFrame({
        "date": business_times(rng, n, START, END), "vendor_id": v["vendor_id"], "vendor_name": v["vendor_name"],
        "amount": amt, "quantity": 1, "unit_price": amt, "bank_account": v["bank"],
        "approver": rng.choice(APPROVERS, n), "department": v["dept"], "planted": "made_up_amounts",
    }))
    truth["vendors"][v["vendor_id"]] = "made_up_amounts"

    # ---- 3. shell vendor: new, ramps up fast, one approver -----------------
    v = new_vendor("Brightline Solutions LLC")
    n = 28
    first_day = pd.Timestamp("2024-06-03")
    when = business_times(rng, n, first_day, first_day + pd.Timedelta(days=70)).sort_values().reset_index(drop=True)
    amt = np.round(2_000 * 1.09 ** np.arange(n) * rng.uniform(0.9, 1.1, n), -1)  # growing, round-ish
    q, pr, amt = with_qty_price(rng, amt)
    extra.append(pd.DataFrame({
        "date": when, "vendor_id": v["vendor_id"], "vendor_name": v["vendor_name"], "amount": amt,
        "quantity": q, "unit_price": pr, "bank_account": v["bank"], "approver": "APR-07",
        "department": v["dept"], "planted": "shell_vendor",
    }))
    truth["vendors"][v["vendor_id"]] = "shell_vendor"

    pay = pd.concat([pay] + extra, ignore_index=True)

    # ---- 4. business email compromise: bank change then large payments -----
    counts = pay[pay.planted == ""].groupby("vendor_id").size()
    candidates = [x for x in vendors if counts.get(x["vendor_id"], 0) >= 40]
    v = candidates[int(rng.integers(len(candidates)))]
    m = pay.vendor_id == v["vendor_id"]
    median = pay.loc[m, "amount"].median()
    change_day = pd.Timestamp("2024-09-16")
    bec_acct = account(rng)
    n = 4
    amt = np.round(median * rng.uniform(6, 10, n), 2)
    q, pr, amt = with_qty_price(rng, amt)
    bec = pd.DataFrame({
        "date": business_times(rng, n, change_day + pd.Timedelta(days=2), change_day + pd.Timedelta(days=20)),
        "vendor_id": v["vendor_id"], "vendor_name": v["vendor_name"], "amount": amt, "quantity": q,
        "unit_price": pr, "bank_account": bec_acct, "approver": rng.choice(APPROVERS, n),
        "department": pay.loc[m, "department"].iloc[0], "planted": "bec_payment",
    })
    # The vendor's own payments during the 3-week window also go to the new account.
    window = m & pay.date.between(change_day, change_day + pd.Timedelta(days=21))
    pay.loc[window, "bank_account"] = bec_acct
    pay = pd.concat([pay, bec], ignore_index=True)
    truth["vendors"][v["vendor_id"]] = "bec"
    truth["bec_change_date"] = change_day.date().isoformat()

    # ---- 5. edited amounts: amount no longer equals qty x unit price --------
    normal_idx = pay.index[(pay.planted == "") & (pay.quantity > 1)]
    edit = rng.choice(normal_idx, 12, replace=False)
    pay.loc[edit, "amount"] = np.round(pay.loc[edit, "amount"] * rng.uniform(1.15, 3, len(edit)), 2)
    pay.loc[edit, "planted"] = "edited_amount"

    # ---- invoice numbers, then 6. duplicate invoices ------------------------
    pay = pay.sort_values("date", kind="stable").reset_index(drop=True)
    seq = pay.groupby("vendor_id").cumcount() + 1
    pay["invoice_no"] = "INV-" + pay.vendor_id.str[1:] + "-" + seq.astype(str).str.zfill(4)

    normal_idx = pay.index[pay.planted == ""]
    dup_src = rng.choice(normal_idx, 15, replace=False)
    dups = pay.loc[dup_src].copy()
    dups["date"] = dups["date"] + pd.to_timedelta(rng.integers(2, 25, len(dups)), unit="D")
    dups["planted"] = "duplicate_invoice"
    pay = pd.concat([pay, dups], ignore_index=True)

    # ---- final ordering and payment IDs -------------------------------------
    pay = pay.sort_values("date", kind="stable").reset_index(drop=True)
    pay.insert(0, "payment_id", np.arange(100_001, 100_001 + len(pay)))
    pay["date"] = pay["date"].dt.strftime("%Y-%m-%d %H:%M:%S")

    for kind, g in pay[pay.planted != ""].groupby("planted"):
        truth["rows"][kind] = g.payment_id.tolist()
    out = pay.drop(columns="planted")[
        ["payment_id", "date", "vendor_id", "vendor_name", "invoice_no", "amount", "quantity", "unit_price",
         "bank_account", "approver", "department"]
    ]
    return out, truth


# --------------------------------------------------------------------------
# generic dataset: store sales, tampered from a change point onward
# --------------------------------------------------------------------------
def make_sales(rng: np.random.Generator) -> tuple[pd.DataFrame, dict]:
    stores = [f"S{i:02d}" for i in range(1, 9)]
    cats = {"Grocery": 4.5, "Household": 12.0, "Electronics": 85.0}
    days = pd.date_range(START, END, freq="D")
    rows = []
    store_size = dict(zip(stores, rng.uniform(0.5, 2.0, len(stores))))
    for day in days:
        weekend = 1.3 if day.day_of_week >= 5 else 1.0
        for st in stores:
            for cat, base_price in cats.items():
                lam = {"Grocery": 220, "Household": 60, "Electronics": 9}[cat] * store_size[st] * weekend
                units = int(rng.poisson(lam))
                price = round(base_price * rng.uniform(0.85, 1.15), 2)
                rows.append((day, st, cat, units, price))
    df = pd.DataFrame(rows, columns=["date", "store", "category", "units", "unit_price"])
    df["revenue"] = (df.units * df.unit_price).round(2)
    # Records are uploaded each night between 21:00 and 23:00.
    df["recorded_at"] = df.date + pd.to_timedelta(rng.integers(21 * 3600, 23 * 3600, len(df)), unit="s")

    change = pd.Timestamp("2024-05-01")
    after = df.index[(df.date >= change)]
    tampered = rng.choice(after, int(0.5 * len(after)), replace=False)
    # Fabricated revenue: a rough guess rounded to the nearest 5 or 10,
    # no longer equal to units x unit price, then bulk-loaded at 2am one night.
    guess = df.loc[tampered, "revenue"] * rng.uniform(0.85, 1.25, len(tampered))
    step = rng.choice([5, 10], len(tampered))
    df.loc[tampered, "revenue"] = np.round(guess / step) * step
    df.loc[tampered, "recorded_at"] = pd.Timestamp("2024-11-20 02:13:00") + pd.to_timedelta(
        rng.integers(0, 600, len(tampered)), unit="s"
    )

    df.insert(0, "record_id", np.arange(1, len(df) + 1))
    df["date"] = df.date.dt.strftime("%Y-%m-%d")
    df["recorded_at"] = df.recorded_at.dt.strftime("%Y-%m-%d %H:%M:%S")
    truth = {
        "change_point": change.date().isoformat(),
        "tampered_record_ids": sorted(df.loc[tampered, "record_id"].tolist()),
        "tampered_share_after_change": 0.5,
    }
    return df, truth


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/synthetic")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(a.seed)
    pay, pay_truth = make_payments(rng)
    sales, sales_truth = make_sales(rng)
    pay.to_csv(out / "payments.csv", index=False)
    sales.to_csv(out / "sales.csv", index=False)
    (out / "payments_truth.json").write_text(json.dumps(pay_truth, indent=2))
    (out / "sales_truth.json").write_text(json.dumps(sales_truth, indent=2))
    print(f"payments.csv: {len(pay):,} rows, {pay.vendor_id.nunique()} vendors; planted: "
          + ", ".join(f"{k}={len(v)}" for k, v in pay_truth["rows"].items()))
    print(f"sales.csv:    {len(sales):,} rows; change point {sales_truth['change_point']}, "
          f"{len(sales_truth['tampered_record_ids']):,} tampered rows")


if __name__ == "__main__":
    main()
