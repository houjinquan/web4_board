from config import load_markets, load_settings


def test_load_seven_markets():
    markets = load_markets()
    ids = {m.id for m in markets}
    assert ids == {
        "us_spx_vix",
        "us_ndx_vxn",
        "jp_n225_jniv",
        "hk_hsi_vhsi",
        "hk_hscei_vhscei",
        "cn_50etf_qvix",
        "cn_300etf_qvix",
    }


def test_divergence_thresholds_in_settings():
    s = load_settings()
    assert s.divergence.down_no_panic_ret_5d == -0.03
    assert s.realized_vol_window == 20
    assert s.asia_refresh_minutes == 5
    assert s.us_refresh_minutes == 30
