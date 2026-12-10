"""Command line: python -m engine scan data.csv [--group vendor_id --date date]"""
from __future__ import annotations

import argparse
import textwrap

import pandas as pd

from .scan import ScanOptions, scan

LEVEL_LABEL = {"consistent": "consistent", "worth_a_look": "WORTH A LOOK", "strongly_unusual": "STRONGLY UNUSUAL"}


def main() -> None:
    ap = argparse.ArgumentParser(prog="engine", description="TELLTALE data integrity scanner")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="scan a CSV and print a summary")
    s.add_argument("csv")
    s.add_argument("--group")
    s.add_argument("--date")
    s.add_argument("--amount")
    s.add_argument("--profile", choices=["generic", "payments"], default="generic")
    s.add_argument("--reps", type=int, default=10_000)
    s.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    df = pd.read_csv(a.csv, dtype=str, keep_default_na=False)  # read raw strings; profiling does the typing
    res = scan(df, ScanOptions(a.group, a.date, a.amount, a.profile, a.reps, a.seed))

    p = res.profile
    print(f"\n{a.csv}: {p.n_rows:,} rows x {p.n_cols} columns\n")
    print(f"{'column':<16}{'kind':<13}{'missing':>8}  {'unique':>8}  notes")
    for c in p.columns.values():
        print(f"{c.name:<16}{c.kind:<13}{c.pct_missing:>7.1f}%  {c.n_unique:>8,}  {' '.join(c.cleaning)[:60]}")

    print("\nChecks")
    for r in res.checks:
        where = r.column or "(dataset)"
        if r.status == "skipped":
            print(f"  - {r.title:<42}{where:<14} skipped: {r.skip_reason}")
        else:
            print(f"  * {r.title:<42}{where:<14} {LEVEL_LABEL[r.level]}")
            for line in textwrap.wrap(r.finding, 100):
                print(f"      {line}")


if __name__ == "__main__":
    main()
