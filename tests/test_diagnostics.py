import duckdb
import pandas as pd
import pytest

from src.models.diagnostics import common_sample, leave_one_out
from src.models.local_projections import DB_FILE, build_panel, estimate, load


def test_common_dates_and_single_omissions():
    with duckdb.connect(DB_FILE, read_only=True) as con:
        panel = build_panel(*load(con), responses=["eurusd"], horizons=[5])
    paired = common_sample(panel).set_index("specification")
    assert paired.n.to_dict() == {"orth_common": 201, "raw_common": 201, "raw_all": 213}
    assert paired.loc["raw_common", "beta"] == pytest.approx(-0.391603, abs=1e-6)
    result = leave_one_out(panel).iloc[0]
    assert result.refits == 201 and result.significant_10pct == 1
    assert result.omitted_at_min_p == pd.Timestamp("2008-09-16")
    direct = estimate(panel[panel.date != result.omitted_at_min_p]).iloc[0]
    assert result.p_min == pytest.approx(direct.p_value)


def test_missing_raw_shock_excludes_same_event_from_both_paired_fits():
    with duckdb.connect(DB_FILE, read_only=True) as con:
        panel = build_panel(*load(con), responses=["bund_10y"], horizons=[1])
    panel.loc[panel.date == "2008-09-16", "mps_bp"] = float("nan")
    paired = common_sample(panel).set_index("specification")
    assert paired.loc["orth_common", "n"] == paired.loc["raw_common", "n"] == 200
