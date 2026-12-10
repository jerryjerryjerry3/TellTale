import pandas as pd

from engine.profile import profile_dataframe


def test_column_kinds_and_cleaning():
    df = pd.DataFrame({
        "payment_id": [str(i) for i in range(1, 41)],
        "date": ["2024-01-%02d" % (i % 28 + 1) for i in range(40)],
        "vendor_id": ["17", "42"] * 20,
        "approver": ["APR-01", "APR-03"] * 20,  # looks like a date to pandas; must stay categorical
        "amount": ["$1,234.50", "(12.00)", "N/A", "99"] * 10,
    })
    p = profile_dataframe(df)
    kinds = {c: p.columns[c].kind for c in df.columns}
    assert kinds == {"payment_id": "id", "date": "datetime", "vendor_id": "categorical",
                     "approver": "categorical", "amount": "numeric"}
    amt = p.data["amount"]
    assert amt.iloc[0] == 1234.5 and amt.iloc[1] == -12.0 and pd.isna(amt.iloc[2])
    assert p.columns["amount"].n_missing == 10
    assert any("currency" in n for n in p.columns["amount"].cleaning)
