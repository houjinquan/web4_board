from ingest.market_labels import market_zh_underlying


def test_market_zh_underlying_short_names():
    assert market_zh_underlying("hk_hscei_vhscei") == "国企指数"
    assert market_zh_underlying("jp_n225_jniv") == "日经225"
    assert market_zh_underlying("unknown_market_xyz") == "unknown_market_xyz"
