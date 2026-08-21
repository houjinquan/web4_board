import pandas as pd

from metrics.build_macro_cache import (
    rebuild_all_macro_cache,
    rebuild_macro_family,
    rebuild_macro_summary,
)
from storage.macro_store import upsert_macro_series


def _seed_rates(tmp_path):
    dates = pd.date_range("2024-01-01", periods=5, freq="B")
    upsert_macro_series(
        "dgs10",
        pd.DataFrame({"date": dates, "value": [4.0, 4.1, 4.2, 4.3, 4.4], "source": ["fred"] * 5}),
        tmp_path,
    )
    upsert_macro_series(
        "dgs1",
        pd.DataFrame({"date": dates, "value": [3.0, 3.0, 3.1, 3.1, 3.2], "source": ["fred"] * 5}),
        tmp_path,
    )
    upsert_macro_series(
        "dfii10",
        pd.DataFrame({"date": dates, "value": [1.5] * 5, "source": ["fred"] * 5}),
        tmp_path,
    )


def test_summary_hides_empty_ism_and_shows_missing_other(tmp_path):
    upsert_macro_series(
        "dgs10",
        pd.DataFrame(
            {
                "date": pd.date_range("2026-01-01", periods=5, freq="B"),
                "value": [4.0, 4.1, 4.2, 4.15, 4.19],
                "source": ["fred"] * 5,
            }
        ),
        tmp_path,
    )
    upsert_macro_series(
        "payems",
        pd.DataFrame(
            {
                "date": pd.date_range("2025-01-01", periods=14, freq="MS"),
                "value": [150000 + i * 10 for i in range(14)],
                "source": ["fred"] * 14,
            }
        ),
        tmp_path,
    )
    summary = rebuild_macro_summary(tmp_path)
    by_tab = {g["id"]: g for g in summary["groups"]}
    rate_ids = [f["id"] for f in by_tab["rates"]["families"]]
    assert "us_yields" in rate_ids
    yields = next(f for f in by_tab["rates"]["families"] if f["id"] == "us_yields")
    assert yields["missing"] is False
    assert yields["latest"] == 4.19
    growth_ids = [f["id"] for f in by_tab["growth"]["families"]]
    assert "growth" in growth_ids
    growth = next(f for f in by_tab["growth"]["families"] if f["id"] == "growth")
    chart_ids = {c["series_id"] for c in growth["charts"]}
    assert "ism_mfg" not in chart_ids
    assert "retail_mom" in chart_ids or growth["missing"] is True
    infl = next(f for f in by_tab["inflation"]["families"] if f["id"] == "cpi")
    assert infl["missing"] is True
    rebuild_all_macro_cache(tmp_path)
    assert (tmp_path / "cache" / "macro" / "summary.json").exists()
    assert (tmp_path / "cache" / "macro" / "indicators" / "us_10y.json").exists()
    assert (tmp_path / "cache" / "macro" / "families" / "us_yields.json").exists()


def test_family_us_10y1y_spread(tmp_path):
    _seed_rates(tmp_path)
    fam = rebuild_macro_family("us_10y1y", tmp_path)
    assert fam is not None
    spread = next(c for c in fam["charts"] if c["series_id"] == "us_10y1y")
    assert spread["missing"] is False
    assert abs(spread["latest"] - (4.4 - 3.2)) < 1e-9


def test_summary_uses_families(tmp_path):
    _seed_rates(tmp_path)
    summary = rebuild_macro_summary(tmp_path)
    rates = next(g for g in summary["groups"] if g["id"] == "rates")
    assert "families" in rates
    ids = {f["id"] for f in rates["families"]}
    assert "us_yields" in ids and "us_10y1y" in ids
    yields = next(f for f in rates["families"] if f["id"] == "us_yields")
    assert yields["primary_series_id"] == "us_10y"
    assert abs(yields["latest"] - 4.4) < 1e-9
