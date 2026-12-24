import json

import pytest

from config import CONFIG_DIR, _bottom_move_atr_mult, _min_trend_days, load_markets, load_settings


def test_load_markets_boards_and_ids():
    markets = load_markets()
    ids = [m.id for m in markets]
    assert ids == [
        "us_dji_vxd", "us_spx_vix", "us_spx_vixeq", "us_ndx_vxn",
        "us_rut_rvx", "us_efa_vxefa", "jp_n225_jniv", "hk_hsi_vhsi",
        "hk_hscei_vhscei", "us_fxi_vxfxi", "cn_50etf_qvix", "cn_300etf_qvix",
        "us_ewz_vxewz", "us_eem_vxeem", "us_smh_vxsmh", "us_gdx_vxgdx", "us_vix_vvix",
        "us_spx_vix1d", "us_spx_vix9d", "us_spx_vix3m", "us_spx_vix6m",
        "us_spx_vix1y", "us_spx_vixmo",
        "us_aapl_vxapl", "us_amzn_vxazn", "us_googl_vxgog",
        "us_gs_vxgs", "us_ibm_vxibm", "us_yinn_vhscei", "us_mstr_bitvx",
        "us_gld_gvz", "us_slv_vxslv", "us_uso_ovx",
        "us_ung_vxung", "us_ibit_bitvx",
        "us_tlt_vxtlt", "us_ief_vxief", "us_hyg_vxhyg", "us_lqd_vxlqd",
    ]
    by_id = {m.id: m for m in markets}
    assert by_id["us_spx_vix"].board == "index"
    assert by_id["us_ewz_vxewz"].board == "index"
    assert by_id["us_aapl_vxapl"].board == "us_equity"
    assert by_id["us_gld_gvz"].board == "asset"
    assert by_id["us_aapl_vxapl"].underlying.symbol == "AAPL"
    assert by_id["us_aapl_vxapl"].underlying.provider == "yahoo"
    assert by_id["us_aapl_vxapl"].vol.provider == "cboe"
    assert by_id["us_aapl_vxapl"].vol.symbol == "VXAPL"
    assert by_id["us_aapl_vxapl"].vol_fallbacks[0].symbol == "^VXAPL"
    assert by_id["us_spx_vixeq"].vol.provider == "cboe"
    assert by_id["us_spx_vixeq"].vol_fallbacks[0].symbol == "^VIXEQ"
    assert by_id["us_ewz_vxewz"].underlying.provider == "yahoo"
    assert by_id["us_ewz_vxewz"].underlying.symbol == "EWZ"
    assert by_id["us_ewz_vxewz"].vol.provider == "cboe"
    assert by_id["us_ewz_vxewz"].vol.symbol == "VXEWZ"
    assert by_id["us_eem_vxeem"].underlying.provider == "yahoo"
    assert by_id["us_eem_vxeem"].underlying.symbol == "EEM"
    assert by_id["us_eem_vxeem"].vol.provider == "cboe"
    assert by_id["us_eem_vxeem"].vol.symbol == "VXEEM"
    for mid, vol_symbol in (
        ("us_amzn_vxazn", "VXAZN"),
        ("us_googl_vxgog", "VXGOG"),
        ("us_gs_vxgs", "VXGS"),
        ("us_ibm_vxibm", "VXIBM"),
    ):
        assert by_id[mid].vol.provider == "cboe"
        assert by_id[mid].vol.symbol == vol_symbol
        assert by_id[mid].underlying.provider == "yahoo"
    assert by_id["us_yinn_vhscei"].board == "us_equity"
    assert by_id["us_yinn_vhscei"].underlying.symbol == "YINN"
    assert by_id["us_yinn_vhscei"].vol.provider == "market_ref"
    assert by_id["us_yinn_vhscei"].vol.symbol == "hk_hscei_vhscei"
    assert by_id["us_mstr_bitvx"].board == "us_equity"
    assert by_id["us_mstr_bitvx"].underlying.symbol == "MSTR"
    assert by_id["us_mstr_bitvx"].vol.provider == "market_ref"
    assert by_id["us_mstr_bitvx"].vol.symbol == "us_ibit_bitvx"
    assert by_id["us_gld_gvz"].vol.provider == "cboe"
    assert by_id["us_gld_gvz"].vol.symbol == "GVZ"
    assert by_id["us_gld_gvz"].vol_fallbacks[0].symbol == "^GVZ"
    assert by_id["us_uso_ovx"].vol.provider == "cboe"
    assert by_id["us_uso_ovx"].vol.symbol == "OVX"
    assert by_id["us_uso_ovx"].vol_fallbacks[0].symbol == "^OVX"
    assert by_id["us_spx_vix1d"].board == "term"
    assert by_id["us_spx_vix1d"].vol.provider == "cboe"
    assert by_id["us_spx_vix1d"].vol.symbol == "VIX1D"
    assert by_id["us_spx_vix1d"].vol_fallbacks[0].symbol == "^VIX1D"
    assert by_id["us_spx_vix1y"].vol.provider == "cboe"
    assert by_id["us_spx_vix1y"].vol.symbol == "VIX1Y"
    assert by_id["us_rut_rvx"].vol.provider == "cboe"
    assert by_id["us_rut_rvx"].vol.symbol == "RVX"
    assert by_id["us_rut_rvx"].vol_fallbacks == ()
    assert by_id["us_gdx_vxgdx"].board == "index"
    assert by_id["us_gdx_vxgdx"].underlying.symbol == "GDX"
    assert by_id["us_gdx_vxgdx"].vol.provider == "cboe"
    assert by_id["us_gdx_vxgdx"].vol.symbol == "VXGDX"
    assert by_id["us_tlt_vxtlt"].board == "bond"
    assert by_id["us_tlt_vxtlt"].vol.provider == "cboe"
    assert by_id["us_tlt_vxtlt"].vol.symbol == "VXTLT"
    assert by_id["us_vix_vvix"].underlying.symbol == "^VIX"
    assert by_id["us_vix_vvix"].vol.provider == "cboe"
    assert by_id["us_vix_vvix"].vol.symbol == "VVIX"
    assert by_id["us_vix_vvix"].vol_fallbacks[0].provider == "yahoo"
    assert by_id["us_vix_vvix"].vol_fallbacks[0].symbol == "^VVIX"
    assert by_id["jp_n225_jniv"].underlying.symbol == "^N225"
    assert by_id["jp_n225_jniv"].vol.symbol == "^NKVI.OS"
    assert by_id["hk_hsi_vhsi"].vol.provider == "yahoo"
    assert by_id["hk_hsi_vhsi"].vol.symbol == "^HSIL"
    assert by_id["hk_hsi_vhsi"].vol_fallbacks[0].provider == "investing"
    assert by_id["hk_hscei_vhscei"].vol.provider == "investing"
    assert by_id["hk_hscei_vhscei"].vol.slug == "hscei-volatility"
    assert by_id["us_spx_vix"].vol.provider == "cboe"
    assert by_id["us_spx_vix"].vol.symbol == "VIX"
    assert by_id["us_spx_vix"].vol_fallbacks[0].provider == "yahoo"
    assert by_id["us_spx_vix"].vol_fallbacks[0].symbol == "^VIX"
    assert by_id["us_dji_vxd"].vol.provider == "cboe"
    assert by_id["us_dji_vxd"].vol.symbol == "VXD"
    assert by_id["us_dji_vxd"].vol_fallbacks[0].symbol == "^VXD"
    assert by_id["us_ndx_vxn"].vol.provider == "cboe"
    assert by_id["us_ndx_vxn"].vol.symbol == "VXN"
    assert by_id["us_ndx_vxn"].vol_fallbacks[0].symbol == "^VXN"
    assert all(by_id[i].job_group == "us" for i in (
        "us_ewz_vxewz", "us_eem_vxeem", "us_aapl_vxapl", "us_amzn_vxazn",
        "us_googl_vxgog", "us_gs_vxgs", "us_ibm_vxibm",
        "us_yinn_vhscei", "us_mstr_bitvx",
        "us_gld_gvz", "us_uso_ovx",
    ))


def test_divergence_thresholds_in_settings():
    s = load_settings()
    assert s.divergence.down_no_panic_ret_5d == -0.03
    assert s.realized_vol_window == 20
    assert not hasattr(s, "asia_refresh_minutes")
    assert not hasattr(s, "us_refresh_minutes")
    raw = json.loads((CONFIG_DIR / "settings.json").read_text(encoding="utf-8"))
    assert "asia_refresh_minutes" not in raw
    assert "us_refresh_minutes" not in raw


def test_stats_windows_and_extended_ranges():
    s = load_settings()
    assert s.range_trading_days["6M"] == 126
    assert s.range_trading_days["10Y"] == 2520
    assert list(s.stats_windows) == ["10Y", "5Y", "3Y", "1Y", "6M", "3M", "1M", "YTD"]
    assert s.stats_windows["10Y"] == {"years": 10}
    assert s.stats_windows["6M"] == {"months": 6}
    assert s.stats_windows["YTD"] == {"ytd": True}


def test_ingest_overlap_days_in_settings():
    s = load_settings()
    assert s.ingest_overlap_days == 5
    assert s.backfill_years == 20


def test_vix_and_vixmo_history_start():
    by_id = {m.id: m for m in load_markets()}
    assert by_id["us_spx_vix"].history_start == "1990-01-02"
    assert by_id["us_spx_vixmo"].history_start == "1990-01-02"
    assert by_id["us_dji_vxd"].history_start is None
    assert by_id["us_spx_vix3m"].history_start is None


def test_p_v_link_settings():
    s = load_settings()
    st = s.p_v_link
    assert st.donchian_n == 22
    assert st.atr_n == 20
    assert st.percentile_years == 3
    assert st.percentile_years_l1 == 1
    assert st.min_percentile_samples == 252
    assert st.min_percentile_samples_l1 == 200
    assert st.warmup_bars == 252
    assert st.min_trend_days == 5
    assert st.bottom_move_atr_mult == 4
    assert st.width_pct_max == 70
    assert st.l1_climax == 90
    assert st.l3_climax == 80
    assert st.l1_build_max == 80
    assert st.l3_build_max == 70
    assert st.l1_hold_max == 70
    assert st.l3_hold_max == 60
    assert st.l1_stop_suppress_max == 10
    assert st.l3_stop_suppress_max == 20
    assert st.l1_stable_max == 70
    assert st.l3_stable_max == 60
    assert st.ls_reverse_short_slaughter is False
    assert st.ls_reverse_up_stable is True
    assert st.ls_reverse_dull_knife is True
    assert not hasattr(st, "l_climax")
    assert not hasattr(st, "l_hold_max")
    assert s.percentile_years == 10


def test_p_v_link_groups_share_index_for_term(tmp_path):
    from config import PV_LINK_GROUPS, group_for_board, load_p_v_link, settings_for_market

    assert PV_LINK_GROUPS == ("index", "us_equity", "asset", "bond")
    assert group_for_board("term") == "index"
    assert group_for_board("us_equity") == "us_equity"
    equity = load_p_v_link("us_equity")
    assert equity.atr_n == load_settings().p_v_link.atr_n
    for group in PV_LINK_GROUPS:
        assert load_p_v_link(group).bottom_move_atr_mult == 4
    bound = settings_for_market(load_settings(), "us_spx_vix1d")
    assert bound.p_v_link == load_p_v_link("index")
    assert "p_v_link" not in json.loads((CONFIG_DIR / "settings.json").read_text(encoding="utf-8"))


def test_load_p_v_link_rejects_unknown_group_and_missing_key(tmp_path):
    from config import load_p_v_link

    dest = tmp_path / "p_v_link"
    dest.mkdir()
    (dest / "index.json").write_text("{}", encoding="utf-8")
    with pytest.raises(KeyError):
        load_p_v_link("nope", tmp_path)
    with pytest.raises(KeyError):
        load_p_v_link("index", tmp_path)


def test_donchian_and_turtle_defaults():
    from config import group_for_board, load_donchian, load_turtle

    for group in ("index", "us_equity", "asset", "bond"):
        donchian = load_donchian(group)
        assert donchian.mid.n == 20
        assert donchian.long.n == 50
        turtle = load_turtle(group)
        assert turtle.atr_n == 20
        assert turtle.risk_pct == 0.01
        assert turtle.add_n == 0.5
        assert turtle.stop_n == 2
        assert turtle.max_units == 4
        assert turtle.mid.entry_n == 20
        assert turtle.mid.exit_n == 10
        assert turtle.mid.skip_winner is True
        assert turtle.long.entry_n == 55
        assert turtle.long.exit_n == 20
        assert turtle.long.skip_winner is False
    assert load_donchian(group_for_board("term")) == load_donchian("index")
    assert load_turtle(group_for_board("term")) == load_turtle("index")


def test_turtle_rejects_exit_not_shorter_than_entry(tmp_path):
    from config import load_turtle

    dest = tmp_path / "turtle"
    dest.mkdir()
    (dest / "index.json").write_text(
        json.dumps({
            "atr_n": 20,
            "risk_pct": 0.01,
            "add_n": 0.5,
            "stop_n": 2,
            "max_units": 4,
            "mid": {"entry_n": 20, "exit_n": 20, "skip_winner": True},
            "long": {"entry_n": 55, "exit_n": 20, "skip_winner": False},
        }),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_turtle("index", tmp_path)


def test_min_trend_days_rejects_below_one():
    with pytest.raises(ValueError, match="min_trend_days"):
        _min_trend_days(0)
    with pytest.raises(ValueError, match="min_trend_days"):
        _min_trend_days(-1)
    assert _min_trend_days(1) == 1
    assert _min_trend_days(5) == 5


def test_bottom_move_atr_mult_is_int_from_1_to_20():
    assert _bottom_move_atr_mult(1) == 1
    assert _bottom_move_atr_mult(4) == 4
    assert _bottom_move_atr_mult(20) == 20
    with pytest.raises(ValueError, match="bottom_move_atr_mult"):
        _bottom_move_atr_mult(0)
    with pytest.raises(ValueError, match="bottom_move_atr_mult"):
        _bottom_move_atr_mult(21)
    with pytest.raises(ValueError, match="bottom_move_atr_mult"):
        _bottom_move_atr_mult(4.0)
    with pytest.raises(ValueError, match="bottom_move_atr_mult"):
        _bottom_move_atr_mult(True)
