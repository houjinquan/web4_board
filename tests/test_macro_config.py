from config import (
    get_macro_family,
    get_macro_indicator,
    load_macro,
    resolve_macro_family_id,
)


def test_load_macro_has_rates_and_ism_hide():
    cfg = load_macro()
    ids = {i.id for i in cfg.indicators}
    assert "us_10y" in ids
    assert "cpi_yoy" in ids
    assert "nfp_change" in ids
    assert "retail_mom" in ids
    assert "ism_mfg" in ids
    ism = get_macro_indicator("ism_mfg")
    assert ism.hide_if_empty is True
    assert ism.transform == "level"
    dgs = next(r for r in cfg.raw_series if r.id == "dgs10")
    assert dgs.fallbacks[0].provider == "fred"
    assert dgs.fallbacks[0].symbol == "DGS10"
    tip = get_macro_indicator("us_10y2y")
    assert tip.compute_fallback == ("dgs10", "dgs2")
    be = get_macro_indicator("us_breakeven_10y")
    assert be.compute_fallback == ("dgs10", "dfii10")
    assert be.unit == "percent"


def test_families_rates_and_inflation():
    cfg = load_macro()
    ids = {f.id for f in cfg.families}
    assert ids >= {
        "us_yields",
        "us_10y3m",
        "us_10y1y",
        "us_10y2y",
        "cpi",
        "pce",
        "labor",
        "growth",
    }
    y = get_macro_family("us_yields")
    assert y.primary == "us_breakeven_10y"
    assert y.show_subtabs is True
    assert y.summary_as_charts is True
    assert [c.series_id for c in y.charts] == [
        "us_breakeven_10y",
        "us_10y",
        "us_tips_10y",
    ]
    assert resolve_macro_family_id("us_breakeven_10y") == "us_yields"
    s = get_macro_family("us_10y1y")
    assert [c.series_id for c in s.charts] == ["us_10y", "us_1y", "us_10y1y"]
    assert get_macro_indicator("us_10y1y").compute_fallback == ("dgs10", "dgs1")
    assert get_macro_indicator("us_1y").raw == "dgs1"
    labor = get_macro_family("labor")
    assert labor.show_subtabs is False
    assert resolve_macro_family_id("cpi_yoy") == "cpi"
    assert resolve_macro_family_id("us_10y") == "us_yields"
    assert resolve_macro_family_id("nfp_change") == "labor"
    dgs1 = next(r for r in cfg.raw_series if r.id == "dgs1")
    assert dgs1.fallbacks[0].symbol == "DGS1"


def test_rates_combo_chart_flag():
    cfg = load_macro()
    for fid in ("us_yields", "us_10y3m", "us_10y2y", "us_10y1y"):
        assert get_macro_family(fid).combo_chart is True
    assert get_macro_family("cpi").combo_chart is False
    assert get_macro_family("labor").combo_chart is False


def test_polish_claims_gdp_ui_hidden():
    cfg = load_macro()
    assert get_macro_indicator("claims").transform == "level_thousands"
    gdp = get_macro_indicator("gdp_yoy")
    assert gdp.raw == "gdpc1"
    assert gdp.frequency == "quarterly"
    assert gdp.transform == "yoy"
    assert gdp.tab == "growth"
    raw_ids = {r.id for r in cfg.raw_series}
    assert "gdpc1" in raw_ids
    gdpc1 = next(r for r in cfg.raw_series if r.id == "gdpc1")
    assert gdpc1.frequency == "quarterly"
    assert gdpc1.fallbacks[0].symbol == "GDPC1"
    growth = get_macro_family("growth")
    assert growth.primary == "gdp_yoy"
    assert [c.series_id for c in growth.charts] == [
        "gdp_yoy",
        "retail_mom",
        "ism_mfg",
        "ism_services",
    ]
    hidden = get_macro_family("us_10y1y")
    assert hidden.ui_hidden is True
    assert get_macro_family("us_yields").ui_hidden is False


def test_rates_summary_order_and_family_map():
    cfg = load_macro()
    assert [(r.series_id, r.family_id) for r in cfg.rates_summary] == [
        ("us_3m", "us_10y3m"),
        ("us_2y", "us_10y2y"),
        ("us_10y", "us_yields"),
        ("us_10y3m", "us_10y3m"),
        ("us_10y2y", "us_10y2y"),
        ("us_tips_10y", "us_yields"),
        ("us_breakeven_10y", "us_yields"),
    ]
    for spec in cfg.rates_summary:
        fam = get_macro_family(spec.family_id)
        assert fam.tab == "rates"
        assert any(c.series_id == spec.series_id for c in fam.charts) or fam.primary == spec.series_id
