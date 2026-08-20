import pandas as pd
from metrics.build_macro_cache import rebuild_all_macro_cache, rebuild_macro_summary
from storage.macro_store import upsert_macro_series


def test_summary_hides_empty_ism_and_shows_missing_other(tmp_path):
    upsert_macro_series("dgs10", pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=5, freq="B"),
        "value": [4.0, 4.1, 4.2, 4.15, 4.19],
        "source": ["fred"] * 5,
    }), tmp_path)
    upsert_macro_series("payems", pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=14, freq="MS"),
        "value": [150000 + i * 10 for i in range(14)],
        "source": ["fred"] * 14,
    }), tmp_path)
    summary = rebuild_macro_summary(tmp_path)
    by_tab = {g["id"]: g for g in summary["groups"]}
    rate_ids = [i["id"] for i in by_tab["rates"]["indicators"]]
    assert "us_10y" in rate_ids
    us10 = next(i for i in by_tab["rates"]["indicators"] if i["id"] == "us_10y")
    assert us10["missing"] is False
    assert us10["latest"] == 4.19
    growth_ids = [i["id"] for i in by_tab["growth"]["indicators"]]
    assert "ism_mfg" not in growth_ids
    infl_ids = [i["id"] for i in by_tab["inflation"]["indicators"]]
    assert "cpi_yoy" in infl_ids
    cpi = next(i for i in by_tab["inflation"]["indicators"] if i["id"] == "cpi_yoy")
    assert cpi["missing"] is True
    rebuild_all_macro_cache(tmp_path)
    assert (tmp_path / "cache" / "macro" / "summary.json").exists()
    assert (tmp_path / "cache" / "macro" / "indicators" / "us_10y.json").exists()
