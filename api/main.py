"""Optional upload API: POST a CSV, get back the same JSON bundle the static
case pages read. The website works fully without this server; only the
/scan page uses it.

    uvicorn api.main:app --reload            # from the repo root

Privacy: uploads are scanned in memory and a temporary folder that is
deleted before the response is sent. Nothing is stored.
"""
from __future__ import annotations

import io
import json
import os
import tempfile
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from engine import ScanOptions, scan
from engine.export import export_case

MAX_BYTES = 20 * 1024 * 1024  # 20 MB
MAX_ROWS = 200_000
FILES = ["summary", "profile", "checks", "flagged", "model", "timeline", "rows"]

app = FastAPI(title="TELLTALE API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    # Comma-separated list, e.g. "https://telltale.vercel.app,http://localhost:3000"
    allow_origins=os.environ.get("TELLTALE_ORIGINS", "http://localhost:3000,http://localhost:3123").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


def _opt(v: str | None) -> str | None:
    return v.strip() or None if v else None


@app.post("/scan")
async def scan_csv(
    file: UploadFile = File(...),
    group_col: str | None = Form(None),
    date_col: str | None = Form(None),
    amount_col: str | None = Form(None),
    profile: str = Form("generic"),
    reps: int = Form(2000),
) -> dict:
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 20 MB.")
    try:
        df = pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False)
    except Exception as e:  # noqa: BLE001 - report any parse problem to the user
        raise HTTPException(400, f"Could not read the file as CSV: {e}") from e
    if df.empty or df.shape[1] < 1:
        raise HTTPException(400, "The CSV has no rows.")
    if len(df) > MAX_ROWS:
        raise HTTPException(413, f"The CSV has {len(df):,} rows; the limit is {MAX_ROWS:,}.")
    for name, col in [("group", group_col), ("date", date_col), ("amount", amount_col)]:
        if _opt(col) and _opt(col) not in df.columns:
            raise HTTPException(400, f"The {name} column '{col}' is not in the file.")
    if profile not in ("generic", "payments"):
        raise HTTPException(400, "profile must be 'generic' or 'payments'.")

    opts = ScanOptions(_opt(group_col), _opt(date_col), _opt(amount_col), profile, max(200, min(reps, 10_000)), 0)
    res = scan(df, opts)
    name = Path(file.filename or "upload.csv").name
    with tempfile.TemporaryDirectory() as tmp:
        export_case(res, "upload", {"name": name, "description": "Your uploaded file.", "row_label": "rows",
                                    "label_col": None, "source": None}, out_root=tmp)
        return {k: json.loads((Path(tmp) / "upload" / f"{k}.json").read_text()) for k in FILES}
