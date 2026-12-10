"""Scan every case study and write the JSON bundles the website reads.

    python build_cases.py            # all cases
    python build_cases.py payments   # just one

Add a case by adding an entry to CASES.
"""
from __future__ import annotations

import re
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
    {
        "id": "chicago-payments-2023",
        "name": "City of Chicago vendor payments, 2023",
        "csv": "data/real/chicago_payments_2023.csv",
        "description": "Real public data: 2023 payments from the City of Chicago, limited to the 465 recurring vendors "
                       "paid 12 or more times (one-off refunds to individuals are excluded). Payees that don't look like organizations are shown under pseudonyms. Ran with the payments "
                       "profile; the $5,000 and $10,000 limits are illustrative, not the city's actual thresholds.",
        "row_label": "payments",
        "synthetic": False,
        "source": "https://data.cityofchicago.org/Administration-Finance/Payments/s4vu-giwb",
        "min_group_rows": 12,
        "pseudonymize": "vendor_name",
        "options": dict(group_col="vendor_name", date_col="check_date", amount_col="amount", profile="payments"),
    },
]


# Words that mark a payee as an organization. Anything else is treated as a
# possible private individual and replaced with a stable pseudonym, so the
# public site never singles out a named person.
ORG_WORDS = re.compile(
    r"\b(INC|LLC|L\.L\.C|CO|CORP|CORPORATION|COMPANY|LTD|LP|LLP|PC|PLLC|ASSOC\w*|CENTER|CENTRE|BANK|TRUST|CITY|COUNTY|"
    r"STATE|DEPT|DEPARTMENT|UNIVERSITY|COLLEGE|SCHOOL|HOSPITAL|SERVICES?|GROUP|SYSTEMS?|SOLUTIONS|TECHNOLOG\w*|"
    r"ENTERPRISES?|INTERNATIONAL|NATIONAL|AMERICA\w*|CHICAGO|ILLINOIS|FOUNDATION|INSTITUTE|AUTHORITY|BOARD|"
    r"COMMISSION|OFFICE|AGENCY|PARTNERS|HOLDINGS|INDUSTRIES|SUPPLY|CONSTRUCTION|ENGINEERING|ELECTRIC|GAS|ENERGY|"
    r"WATER|INSURANCE|TITLE|AUTO|MOTORS?|FUND|CLUB|CHURCH|COUNCIL|ALLIANCE|NETWORK|MEDIA|COMMUNICATIONS?|"
    r"SECRETARY|TREASURER|CLERK|AIRPORT|LIBRARY|PARK|DISTRICT|PROGRAM|PROJECT|HOUSING|DEVELOPMENT|MANAGEMENT|"
    r"CONSULTING|LAW|LEGAL|ATTORNEYS?|MEDICAL|HEALTH|CARE|PHARMAC\w*|RENTAL|LEASING|CONTRACTORS?|PRODUCTS|"
    r"EQUIPMENT|PRINTING|SALES|MARKET\w*|FINANCIAL|CAPITAL|REALTY|PROPERTIES|APARTMENTS|ARCHITECTS?|&|AT&T|COMCAST)\b"
)


def pseudonymize(df: pd.DataFrame, col: str) -> pd.DataFrame:
    names = sorted(df[col].unique())
    people = [n for n in names if not ORG_WORDS.search(n.upper())]
    alias = {n: f"Individual payee P-{i:04d}" for i, n in enumerate(people, 1)}
    df = df.copy()
    df[col] = df[col].map(lambda n: alias.get(n, n))
    print(f"  pseudonymized {len(alias)} of {len(names)} payees that don't look like organizations")
    return df


def run(case: dict) -> dict:
    t0 = time.time()
    df = pd.read_csv(case["csv"], dtype=str, keep_default_na=False)
    if case.get("min_group_rows"):  # keep groups with enough rows to say something about
        g = case["options"]["group_col"]
        counts = df[g].value_counts()
        df = df[df[g].isin(counts[counts >= case["min_group_rows"]].index)]
    if case.get("pseudonymize"):
        df = pseudonymize(df, case["pseudonymize"])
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
