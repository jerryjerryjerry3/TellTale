import json

import numpy as np
import pandas as pd

from engine import ScanOptions, scan
from engine.export import export_case, write_index
from engine.fdr import benjamini_hochberg
from engine.model import Feature, directional_z, fit_model, shrink


def test_shrink_pulls_small_groups_toward_prior():
    assert shrink(2, 3, 0.1, a=20) < 0.2  # 2/3 = 67% but weak evidence
    assert abs(shrink(600, 1000, 0.1, a=20) - 0.6) < 0.02  # lots of evidence stays put


def test_benjamini_hochberg_matches_hand_calculation():
    q = benjamini_hochberg(np.array([0.01, 0.04, 0.03, 0.5]))
    # sorted p: .01 .03 .04 .5 -> p*m/rank: .04 .06 .0533 .5 -> running min from the top: .04 .0533 .0533 .5
    assert np.allclose(q, [0.04, 0.16 / 3, 0.16 / 3, 0.5])


def test_directional_z_ignores_the_harmless_direction():
    t = pd.DataFrame({"a": [0.1, 0.1, 0.11, 0.09, 0.9, 0.0]})
    z = directional_z(t, [Feature("a", "a", +1, lambda v, t: "")])
    assert z["a"].iloc[4] > 5 and z["a"].iloc[5] == 0  # only the high value counts


def test_isolation_forest_flags_and_explains_the_odd_group():
    r = np.random.default_rng(0)
    t = pd.DataFrame({"a": r.normal(0.02, 0.005, 100).clip(0), "b": r.normal(1, 0.1, 100)}, index=[f"G{i}" for i in range(100)])
    t.loc["G7", "a"] = 0.6
    feats = [Feature("a", "Share A", +1, lambda v, t: f"{v:.0%} A (typical {t:.0%})"), Feature("b", "B", 0, lambda v, t: "b")]
    m = fit_model(t, feats, "group", "g", contamination=0.02, seed=0)
    assert m.flagged["G7"]
    assert m.reasons["G7"][0]["feature"] == "a" and "60% A" in m.reasons["G7"][0]["text"]


def test_export_writes_bundle(tmp_path):
    r = np.random.default_rng(1)
    n = 800
    df = pd.DataFrame({
        "id": np.arange(n), "vendor": r.choice([f"V{i}" for i in range(30)], n),
        "date": pd.date_range("2023-01-01", periods=n, freq="D").strftime("%Y-%m-%d"),
        "amount": np.round(np.exp(r.normal(6, 1.2, n)), 2),
    })
    res = scan(df.astype(str), ScanOptions(group_col="vendor", date_col="date", amount_col="amount", reps=500))
    s = export_case(res, "t", {"name": "Test"}, out_root=tmp_path)
    write_index([s], tmp_path)
    for f in ["summary", "profile", "checks", "flagged", "model", "timeline", "rows"]:
        assert (tmp_path / "t" / f"{f}.json").exists()
    summary = json.loads((tmp_path / "t" / "summary.json").read_text())
    assert summary["rating"] in {"consistent", "worth_a_look", "strongly_unusual"}
    assert json.loads((tmp_path / "index.json").read_text())[0]["id"] == "t"
