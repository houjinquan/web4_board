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


def test_macro_config_has_supply_market_family():
    cfg = load_macro()
    fam = next(f for f in cfg.families if f.id == "market")
    assert fam.tab == "supply"
    assert fam.show_subtabs is True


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


def test_us_debt_and_fed_treasuries_families():
    cfg = load_macro()
    raw_ids = {r.id for r in cfg.raw_series}
    assert raw_ids >= {"gfdebtn", "fygfdpun", "gfdegdq188s", "treast"}
    debt_total = get_macro_indicator("us_debt_total")
    assert debt_total.transform == "level_trillions"
    assert debt_total.unit == "trillions"
    assert debt_total.frequency == "quarterly"
    assert debt_total.raw == "gfdebtn"
    public = get_macro_indicator("us_debt_public")
    assert public.raw == "fygfdpun"
    assert public.transform == "level_trillions"
    gdp = get_macro_indicator("us_debt_gdp")
    assert gdp.raw == "gfdegdq188s"
    assert gdp.unit == "percent"
    assert gdp.transform == "level"
    fed = get_macro_indicator("us_fed_treasuries")
    assert fed.raw == "treast"
    assert fed.frequency == "weekly"
    assert fed.transform == "level_trillions"
    debt = get_macro_family("us_debt")
    assert debt.tab == "rates"
    assert debt.primary == "us_debt_total"
    assert debt.show_subtabs is True
    assert debt.combo_chart is False
    assert [c.series_id for c in debt.charts] == [
        "us_debt_total",
        "us_debt_public",
        "us_debt_gdp",
    ]
    fed_fam = get_macro_family("us_fed_treasuries")
    assert fed_fam.primary == "us_fed_treasuries"
    assert [c.series_id for c in fed_fam.charts] == ["us_fed_treasuries"]
    assert resolve_macro_family_id("us_debt_total") == "us_debt"
    assert resolve_macro_family_id("us_fed_treasuries") == "us_fed_treasuries"
    rates_fams = [f.id for f in cfg.families if f.tab == "rates" and not f.ui_hidden]
    assert rates_fams.index("us_debt") > rates_fams.index("us_10y2y")
    assert rates_fams.index("us_fed_treasuries") > rates_fams.index("us_debt")
    summary_ids = {r.series_id for r in cfg.rates_summary}
    assert "us_debt_total" not in summary_ids
    assert "us_fed_treasuries" not in summary_ids
