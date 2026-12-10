"""Step 1 of the pipeline: profile and clean every column.

For each column we decide its kind (numeric, categorical, datetime or
id-like), count missing values and record every cleaning step we take, so
the report can say exactly what was changed.
"""
from __future__ import annotations

import re
import warnings
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "--", "?"}
# Column names that usually hold identifiers (invoice_no, payment_id, ...).
ID_NAME = re.compile(r"(^id$|_id$|^id_|number$|_no$|^no$|_num$|invoice|record_id|txn)", re.I)
NUMERIC_SHARE = 0.95  # share of values that must parse as numbers
DATE_SHARE = 0.90  # share of values that must parse as dates
# A date must look like one: 2024-03-01, 3/1/24, or a 4-digit year next to a
# month name. Without this, pandas happily reads codes like "APR-03" as April 3.
DATE_SHAPE = re.compile(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|[A-Za-z]{3,9}\.? \d{1,2},? \d{4}|\d{1,2} [A-Za-z]{3,9} \d{4}")


@dataclass
class ColumnProfile:
    name: str
    kind: str  # "numeric" | "categorical" | "datetime" | "id"
    n: int
    n_missing: int
    pct_missing: float
    n_unique: int
    examples: list
    summary: dict = field(default_factory=dict)
    cleaning: list[str] = field(default_factory=list)


@dataclass
class Profile:
    n_rows: int
    n_cols: int
    columns: dict[str, ColumnProfile]
    data: pd.DataFrame  # cleaned data, one typed column per original column
    raw: pd.DataFrame  # original strings, kept for checks like "impossible dates"

    def kinds(self, kind: str) -> list[str]:
        return [c for c, p in self.columns.items() if p.kind == kind]

    def to_dict(self) -> dict:
        return {
            "n_rows": self.n_rows,
            "n_cols": self.n_cols,
            "columns": [asdict(c) for c in self.columns.values()],
        }


def _parse_numbers(s: pd.Series) -> pd.Series:
    """Parse strings like "$1,234.50" or "(12.00)" (accounting negative) as floats."""
    t = s.astype("string").str.strip()
    negative = t.str.match(r"^\(.*\)$", na=False)
    t = t.str.replace(r"[\$,€£\s()]", "", regex=True)
    out = pd.to_numeric(t, errors="coerce")
    return out.where(~negative, -out)


def _parse_dates(s: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(s, errors="coerce", format="mixed")


def _looks_like_sequence(x: pd.Series) -> bool:
    """True for mostly-unique integers packed tightly together (1, 2, 3, ...)."""
    x = x.dropna()
    if len(x) < 20 or not np.allclose(x, np.round(x)):
        return False
    unique_ratio = x.nunique() / len(x)
    span = x.max() - x.min() + 1
    return unique_ratio > 0.95 and span <= 3 * len(x)


def profile_dataframe(df: pd.DataFrame) -> Profile:
    raw = df.copy()
    cleaned = {}
    columns: dict[str, ColumnProfile] = {}

    for name in df.columns:
        notes: list[str] = []
        s = df[name]

        # 1) Normalize missing values: blanks, "N/A", "null", ... all become NaN.
        if not pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_datetime64_any_dtype(s):
            s = s.astype("string").str.strip()
            is_token = s.str.lower().isin(MISSING_TOKENS)
            n_tokens = int((is_token & s.notna()).sum())
            if n_tokens:
                notes.append(f"Treated {n_tokens:,} placeholder values (blank, 'N/A', ...) as missing.")
            s = s.mask(is_token)

        present = s.dropna()
        n_present = len(present)
        kind = "categorical"
        typed = s

        # 2) Numeric? Either already numbers, or strings that almost all parse.
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            kind, typed = "numeric", s.astype(float)
        elif pd.api.types.is_datetime64_any_dtype(s):
            kind, typed = "datetime", s
        elif n_present:
            nums = _parse_numbers(present)
            if nums.notna().mean() >= NUMERIC_SHARE:
                kind = "numeric"
                typed = _parse_numbers(s)
                if present.str.contains(r"[\$,€£()]", regex=True).any():
                    notes.append("Removed currency symbols and thousands separators.")
                bad = int(nums.isna().sum())
                if bad:
                    notes.append(f"{bad:,} values could not be read as numbers and were set to missing.")
            else:
                dates = _parse_dates(present)
                shaped = present.str.contains(DATE_SHAPE, na=False).mean()
                if dates.notna().mean() >= DATE_SHARE and shaped >= DATE_SHARE:
                    kind = "datetime"
                    typed = _parse_dates(s)
                    bad = int(dates.isna().sum())
                    if bad:
                        notes.append(f"{bad:,} values could not be read as dates and were set to missing.")

        # 3) ID-like? A name such as invoice_no plus mostly-unique values,
        #    or integers that count up 1, 2, 3, ... like a row number.
        unique_ratio = typed.nunique() / max(n_present, 1)
        if kind in ("numeric", "categorical") and n_present:
            named_id = bool(ID_NAME.search(str(name)))
            if (named_id and unique_ratio > 0.9) or (kind == "numeric" and _looks_like_sequence(typed)):
                kind = "id"
            elif named_id and kind == "numeric":
                # e.g. a repeated vendor_id like 17, 17, 42: a label, not a quantity.
                kind = "categorical"
                typed = s.astype("string")
                notes.append("Numbers in this column look like codes, so they are treated as categories.")

        n_missing = int(typed.isna().sum())
        summary = _summarize(typed, kind)
        examples = [str(v) for v in present.head(3).tolist()]
        columns[name] = ColumnProfile(
            name=str(name),
            kind=kind,
            n=int(len(s)),
            n_missing=n_missing,
            pct_missing=round(100 * n_missing / max(len(s), 1), 2),
            n_unique=int(typed.nunique()),
            examples=examples,
            summary=summary,
            cleaning=notes,
        )
        cleaned[name] = typed

    data = pd.DataFrame(cleaned, index=df.index)
    return Profile(len(df), df.shape[1], columns, data, raw)


def _summarize(s: pd.Series, kind: str) -> dict:
    x = s.dropna()
    if not len(x):
        return {}
    if kind == "numeric":
        q = x.quantile([0.01, 0.25, 0.5, 0.75, 0.99])
        return {
            "min": float(x.min()),
            "p01": float(q[0.01]),
            "q1": float(q[0.25]),
            "median": float(q[0.5]),
            "q3": float(q[0.75]),
            "p99": float(q[0.99]),
            "max": float(x.max()),
            "mean": float(x.mean()),
            "std": float(x.std()) if len(x) > 1 else 0.0,
            "share_negative": float((x < 0).mean()),
            "share_zero": float((x == 0).mean()),
        }
    if kind == "datetime":
        return {"min": x.min().isoformat(), "max": x.max().isoformat()}
    if kind == "id":
        return {"share_unique": float(x.nunique() / len(x))}
    top = x.astype(str).value_counts().head(5)
    return {"top": [{"value": k, "count": int(v)} for k, v in top.items()]}
