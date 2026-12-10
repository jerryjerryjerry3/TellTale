import io

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from api.main import app


def test_scan_upload_returns_bundle():
    rng = np.random.default_rng(0)
    df = pd.DataFrame({
        "id": np.arange(1000),
        "date": pd.date_range("2024-01-01", periods=1000, freq="6h").strftime("%Y-%m-%d %H:%M"),
        "vendor": rng.choice(list("ABCDEFGHIJ"), 1000),
        "amount": np.round(np.exp(rng.uniform(2, 9, 1000)), 2),
    })
    client = TestClient(app)
    r = client.post("/scan", files={"file": ("t.csv", df.to_csv(index=False), "text/csv")},
                    data={"date_col": "date", "amount_col": "amount", "reps": "300"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert set(b) == {"summary", "profile", "checks", "flagged", "model", "timeline", "rows"}
    assert b["summary"]["n_rows"] == 1000
    assert b["summary"]["name"] == "t.csv"


def test_bad_column_is_rejected():
    client = TestClient(app)
    r = client.post("/scan", files={"file": ("t.csv", "a,b\n1,2\n", "text/csv")}, data={"group_col": "nope"})
    assert r.status_code == 400
