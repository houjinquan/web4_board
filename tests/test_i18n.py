import json
from pathlib import Path

I18N = Path(__file__).resolve().parents[1] / "web" / "i18n"
LANGS = ["zh-CN", "zh-TW", "en", "ja", "ko"]


def _flatten(obj, prefix=""):
    items = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            items.extend(_flatten(v, f"{prefix}.{k}" if prefix else k))
    else:
        items.append(prefix)
    return items


MARKET_IDS = [
    "us_spx_vix",
    "us_ndx_vxn",
    "jp_n225_jniv",
    "hk_hsi_vhsi",
    "hk_hscei_vhscei",
    "cn_50etf_qvix",
    "cn_300etf_qvix",
]


def test_i18n_files_share_keys():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    base = set(_flatten(packs["zh-CN"]))
    assert "markets.us_spx_vix" in base
    assert "regime.low_vol" in base
    assert "theme.light" in base
    assert "theme.dark" in base
    assert "nav.skip" in base
    assert "detail.overlayStrategy1Ls" in base
    assert "strategy1.action.none" in base
    assert "strategy1.signal.long" in base
    assert "strategy1.signal.short" in base
    for lang in LANGS[1:]:
        assert set(_flatten(packs[lang])) == base, lang


def test_i18n_chart_templates_use_pair_names():
    zh = json.loads((I18N / "zh-CN.json").read_text(encoding="utf-8"))
    assert zh["marketNames"]["us_spx_vix"]["underlying"] == "标普500"
    assert zh["marketNames"]["us_spx_vix"]["vol"] == "VIX"
    for key in (
        "chartMain",
        "chartMainHint",
        "legendVol",
        "legendRet",
        "colRet",
        "return1mHint",
        "chartUnderlyingK",
        "chartVolK",
    ):
        text = zh["detail"][key]
        assert "{underlying}" in text or "{vol}" in text, key
    assert "{underlying}" in zh["divergence"]["down_no_panic"]
    assert "{vol}" in zh["marketRegime"]["vol_5d.up"]
    for market_id in MARKET_IDS:
        names = zh["marketNames"][market_id]
        assert names["underlying"]
        assert names["vol"]


def test_app_js_default_range_and_no_stats_table():
    app_js = Path(__file__).resolve().parents[1] / "web" / "app.js"
    text = app_js.read_text(encoding="utf-8")
    assert 'let selectedRange = "6M"' in text
    assert "renderStatsTable" not in text
    assert "stats-wrap" not in text
    assert 'value="strategy1_ls"' in text
    assert "function isStrategyOverlay" in text
    assert "rgba(128,128,128,0.16)" in text
    assert "renderOverlayNote" in text
    assert "chart-margin" in text
    assert "strategy1.signal." in text
    assert "label: { show: false }" in text
    assert "symbolSize: [8, 20]" in text
    assert "symbolOffset" in text
