import json

import pandas as pd

from metrics.build_macro_cache import (
    rebuild_all_macro_cache,
    rebuild_macro_family,
    rebuild_macro_summary,
    rebuild_macro_tab_cache,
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
        "dfii10",
        pd.DataFrame(
            {
                "date": pd.date_range("2026-01-01", periods=5, freq="B"),
                "value": [1.5] * 5,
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
    assert abs(yields["latest"] - (4.19 - 1.5)) < 1e-9
    assert yields["primary_series_id"] == "us_breakeven_10y"
    rows = by_tab["rates"]["summary_rows"]
    assert [r["series_id"] for r in rows] == [
        "us_3m",
        "us_2y",
        "us_10y",
        "us_10y3m",
        "us_10y2y",
        "us_tips_10y",
        "us_breakeven_10y",
    ]
    by_sid = {r["series_id"]: r for r in rows}
    assert by_sid["us_10y"]["missing"] is False
    assert abs(by_sid["us_10y"]["latest"] - 4.19) < 1e-9
    assert by_sid["us_tips_10y"]["missing"] is False
    assert abs(by_sid["us_tips_10y"]["latest"] - 1.5) < 1e-9
    assert by_sid["us_breakeven_10y"]["missing"] is False
    assert abs(by_sid["us_breakeven_10y"]["latest"] - (4.19 - 1.5)) < 1e-9
    assert by_sid["us_3m"]["family_id"] == "us_10y3m"
    assert by_sid["us_10y"]["family_id"] == "us_yields"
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


def test_spread_family_chart_order(tmp_path):
    _seed_rates(tmp_path)
    fam = rebuild_macro_family("us_10y3m", tmp_path)
    assert [c["series_id"] for c in fam["charts"]] == ["us_10y3m", "us_10y", "us_3m"]
    fam2 = rebuild_macro_family("us_10y2y", tmp_path)
    assert [c["series_id"] for c in fam2["charts"]] == ["us_10y2y", "us_10y", "us_2y"]


def test_summary_uses_families(tmp_path):
    _seed_rates(tmp_path)
    summary = rebuild_macro_summary(tmp_path)
    rates = next(g for g in summary["groups"] if g["id"] == "rates")
    assert "families" in rates
    ids = {f["id"] for f in rates["families"]}
    assert "us_yields" in ids and "us_10y1y" in ids
    yields = next(f for f in rates["families"] if f["id"] == "us_yields")
    assert yields["primary_series_id"] == "us_breakeven_10y"
    assert abs(yields["latest"] - (4.4 - 1.5)) < 1e-9
    assert "summary_rows" in rates
    assert len(rates["summary_rows"]) == 7
    assert [r["series_id"] for r in rates["summary_rows"]] == [
        "us_3m",
        "us_2y",
        "us_10y",
        "us_10y3m",
        "us_10y2y",
        "us_tips_10y",
        "us_breakeven_10y",
    ]


def test_rebuild_macro_tab_cache_updates_rates_summary_rows(tmp_path):
    _seed_rates(tmp_path)
    rebuild_all_macro_cache(tmp_path)
    path = tmp_path / "cache" / "macro" / "summary.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    rates = next(g for g in payload["groups"] if g["id"] == "rates")
    rates.pop("summary_rows", None)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    summary = rebuild_macro_tab_cache("rates", tmp_path)
    rows = next(g for g in summary["groups"] if g["id"] == "rates")["summary_rows"]
    assert len(rows) == 7
    assert rows[0]["series_id"] == "us_3m"
    assert rows[-1]["series_id"] == "us_breakeven_10y"


def test_family_breakeven_chart_order(tmp_path):
    _seed_rates(tmp_path)
    fam = rebuild_macro_family("us_yields", tmp_path)
    assert fam["combo_chart"] is True
    assert [c["series_id"] for c in fam["charts"]] == [
        "us_breakeven_10y",
        "us_10y",
        "us_tips_10y",
    ]
    be = next(c for c in fam["charts"] if c["series_id"] == "us_breakeven_10y")
    assert abs(be["latest"] - (4.4 - 1.5)) < 1e-9


def test_summary_ui_hidden_and_claims_thousands_and_gdp(tmp_path):
    _seed_rates(tmp_path)
    upsert_macro_series(
        "icsa",
        pd.DataFrame({
            "date": pd.date_range("2026-01-01", periods=3, freq="W-THU"),
            "value": [209000.0, 210000.0, 208000.0],
            "source": ["fred"] * 3,
        }),
        tmp_path,
    )
    upsert_macro_series(
        "gdpc1",
        pd.DataFrame({
            "date": pd.date_range("2020-01-01", periods=8, freq="QS"),
            "value": [100 + i for i in range(8)],
            "source": ["fred"] * 8,
        }),
        tmp_path,
    )
    upsert_macro_series(
        "payems",
        pd.DataFrame({
            "date": pd.date_range("2025-01-01", periods=14, freq="MS"),
            "value": [150000 + i * 10 for i in range(14)],
            "source": ["fred"] * 14,
        }),
        tmp_path,
    )
    summary = rebuild_macro_summary(tmp_path)
    rates = next(g for g in summary["groups"] if g["id"] == "rates")
    row_10y1y = next(f for f in rates["families"] if f["id"] == "us_10y1y")
    assert row_10y1y["ui_hidden"] is True
    yields = next(f for f in rates["families"] if f["id"] == "us_yields")
    assert yields.get("ui_hidden", False) is False

    from metrics.build_macro_cache import rebuild_macro_indicator

    claims = rebuild_macro_indicator("claims", tmp_path)
    assert claims is not None
    assert abs(claims["latest"] - 208.0) < 1e-9

    growth = next(g for g in summary["groups"] if g["id"] == "growth")
    gf = growth["families"][0]
    assert gf["primary_series_id"] == "gdp_yoy"
    assert gf["charts"][0]["series_id"] == "gdp_yoy"
    gdp = rebuild_macro_indicator("gdp_yoy", tmp_path)
    assert gdp is not None and gdp["missing"] is False
    assert len(gdp["values"]) >= 1
