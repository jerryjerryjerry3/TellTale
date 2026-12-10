"""Scan every case study and write the JSON bundles the website reads.

    python build_cases.py            # all cases
    python build_cases.py payments   # just one

Add a case by adding an entry to CASES.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd

from engine import ScanOptions, scan
from engine.export import export_case, write_index

CASES = [
    {
        "id": "synthetic-payments",
        "name": "Vendor payments (synthetic)",
        "csv": "data/synthetic/payments.csv",
        "description": "Two years of accounts-payable data for 153 vendors with six planted problems: split payments, "
                       "made-up amounts, duplicate invoices, edited amounts, a shell vendor and a business email compromise.",
        "row_label": "payments",
        "label_col": "vendor_name",
        "synthetic": True,
        "source": "generate_fake_data.py (seed 0)",
        "options": dict(group_col="vendor_id", date_col="date", amount_col="amount", profile="payments"),
    },
    {
        "id": "synthetic-sales",
        "name": "Store sales, tampered (synthetic)",
        "csv": "data/synthetic/sales.csv",
        "description": "Daily sales for 8 stores and 3 categories. From May 2024, half of all revenue figures were "
                       "replaced with rounded guesses and bulk-loaded one night.",
        "row_label": "records",
        "synthetic": True,
        "source": "generate_fake_data.py (seed 0)",
        "options": dict(date_col="date", amount_col="revenue"),
    },
]


def run(case: dict) -> dict:
    t0 = time.time()
    df = pd.read_csv(case["csv"], dtype=str, keep_default_na=False)
    res = scan(df, ScanOptions(**case["options"]))
    summary = export_case(res, case["id"], case)
    print(f"{case['id']:<22} {len(df):>8,} rows  {summary['rating_text']:<17} "
          f"{summary['counts']['flagged_items']:>4} items  {time.time() - t0:5.1f}s")
    return summary


def main() -> None:
    wanted = sys.argv[1:]
    cases = [c for c in CASES if Path(c["csv"]).exists()]
    summaries = [run(c) for c in cases if not wanted or any(w in c["id"] for w in wanted)]
    if not wanted:
        write_index(summaries)


if __name__ == "__main__":
    main()
