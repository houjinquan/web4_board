from config import load_macro, get_macro_indicator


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
