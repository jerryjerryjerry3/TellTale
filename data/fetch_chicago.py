"""Download one year of City of Chicago vendor payments (public open data).

    python data/fetch_chicago.py 2023

Source: https://data.cityofchicago.org/Administration-Finance/Payments/s4vu-giwb
Writes data/real/chicago_payments_<year>.csv (not committed to git).
"""
from __future__ import annotations

import csv
import io
import sys
import urllib.parse
import urllib.request
from pathlib import Path

URL = "https://data.cityofchicago.org/resource/s4vu-giwb.csv"
PAGE = 50_000
COLUMNS = ["voucher_number", "amount", "check_date", "department_name", "contract_number", "vendor_name"]


def fetch(year: int) -> Path:
    out = Path(__file__).parent / "real" / f"chicago_payments_{year}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows: list[list[str]] = []
    offset = 0
    while True:
        q = urllib.parse.urlencode({
            "$select": ",".join(COLUMNS), "$where": f"check_date like '%/{year}'",
            "$order": "voucher_number", "$limit": PAGE, "$offset": offset,
        })
        with urllib.request.urlopen(f"{URL}?{q}", timeout=120) as r:
            page = list(csv.reader(io.StringIO(r.read().decode("utf-8"))))
        body = page[1:]
        rows += body
        print(f"  fetched {len(rows):,} rows")
        if len(body) < PAGE:
            break
        offset += PAGE
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        w.writerows(rows)
    return out


if __name__ == "__main__":
    print(fetch(int(sys.argv[1]) if len(sys.argv) > 1 else 2023))
