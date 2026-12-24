import json
import re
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
    "us_ewz_vxewz",
    "us_eem_vxeem",
    "us_aapl_vxapl",
    "us_amzn_vxazn",
    "us_googl_vxgog",
    "us_gs_vxgs",
    "us_ibm_vxibm",
    "us_yinn_vhscei",
    "us_upro_vix",
    "us_tqqq_vix",
    "us_mstr_bitvx",
    "us_gld_gvz",
    "us_uso_ovx",
    "us_dji_vxd",
    "us_spx_vixeq",
    "us_rut_rvx",
    "us_efa_vxefa",
    "us_fxi_vxfxi",
    "us_smh_vxsmh",
    "us_vix_vvix",
    "us_spx_vix1d",
    "us_spx_vix9d",
    "us_spx_vix3m",
    "us_spx_vix6m",
    "us_spx_vix1y",
    "us_spx_vixmo",
    "us_gdx_vxgdx",
    "us_slv_vxslv",
    "us_ung_vxung",
    "us_ibit_bitvx",
    "us_tlt_vxtlt",
    "us_ief_vxief",
    "us_hyg_vxhyg",
    "us_lqd_vxlqd",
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
    assert "detail.overlayPVLinkLs" in base
    assert "detail.overlayPVLinkLsA" not in base
    assert "detail.overlayPVLinkOlA" not in base
    assert "detail.overlayPVLinkOsA" not in base
    assert "detail.legendCloseAtr" not in base
    assert "detail.subplotLabel" in base
    assert "detail.legendRealizedVol" in base
    assert "detail.candleClose" in base
    assert "detail.candleChange" in base
    assert "detail.legendVolume" in base
    assert "tabs.index" in base
    assert "tabs.us_equity" in base
    assert "tabs.asset" in base
    assert "tabs.risk" not in base
    assert "tabs.options" in base
    assert "tabs.supply" in base
    assert "tabs.capex" in base
    assert "macro.families.market" in base
    assert "macro.families.six" in base
    assert "macro.charts.capexActual" in base
    assert "macro.charts.capexRemainder" in base
    assert "macro.charts.capexForecast" in base
    assert "macro.charts.capexCompare" in base
    assert "macro.charts.capexAnnual" in base
    assert "macro.footnotes.orclFyCompare" in base
    assert "macro.footnotes.spcxQuarterGuide" in base
    assert "macro.footnotes.capexForecastSource" in base
    assert "macro.footnotes.capexMidpointExceeded" in base
    assert "home.macroSupply" in base
    zh = packs["zh-CN"]
    assert zh["tabs"]["supply"] == "股权供应"
    assert packs["en"]["tabs"]["supply"] == "Equity supply"
    assert zh["tabs"]["capex"] == "资本开支"
    assert packs["en"]["tabs"]["capex"] == "Capex"
    assert packs["zh-TW"]["tabs"]["capex"] == "資本開支"
    assert packs["ja"]["tabs"]["capex"] == "設備投資"
    assert packs["ko"]["tabs"]["capex"] == "자본지출"
    assert zh["macro"]["families"]["six"] == "六家"
    assert packs["en"]["macro"]["families"]["six"] == "Six"
    assert "{date}" in zh["macro"]["footnotes"]["capexForecastSource"]
    assert "预测" in zh["macro"]["charts"]["capexForecast"]
    assert "指引" not in zh["macro"]["charts"]["capexForecast"]
    assert "guidance" not in packs["en"]["macro"]["charts"]["capexForecast"].lower()
    assert "forecast" in packs["en"]["macro"]["charts"]["capexForecast"].lower()
    assert zh["macro"]["families"]["market"] == "全市场"
    assert packs["en"]["macro"]["families"]["market"] == "Market"
    assert zh["tabs"]["index"] == "指数情绪"
    assert zh["tabs"]["us_equity"] == "美国个股情绪"
    assert zh["tabs"]["asset"] == "大类资产情绪"
    assert zh["tabs"]["term"] == "标普期限"
    assert zh["tabs"]["bond"] == "债券情绪"
    assert zh["markets"]["us_gdx_vxgdx"] == "金矿股 / VXGDX"
    assert zh["marketNames"]["us_spx_vix1d"]["underlying"] == "1日"
    assert zh["marketNames"]["us_spx_vixeq"]["underlying"] == "标普成分股"
    assert zh["markets"]["us_spx_vixeq"] == "标普500成分股 / VIXEQ"
    assert packs["zh-TW"]["marketNames"]["us_spx_vixeq"]["underlying"] == "標普成分股"
    assert packs["en"]["marketNames"]["us_spx_vixeq"]["underlying"] == "S&P constituents"
    assert packs["ja"]["marketNames"]["us_spx_vixeq"]["underlying"] == "S&P構成銘柄"
    assert packs["ko"]["marketNames"]["us_spx_vixeq"]["underlying"] == "S&P 구성종목"
    assert zh["tune"]["switchLose"] == "当前修改尚未保留，切换后会丢失。"
    assert zh["tune"]["cancel"] == "取消"
    assert zh["tune"]["rangeError"] == "须在 {min}–{max}"
    assert zh["tune"]["keeping"] == "正在保留 {page}…（{done}/{total}）· {item}"
    assert zh["markets"]["us_aapl_vxapl"] == "苹果 / VXAPL"
    assert zh["marketNames"]["us_aapl_vxapl"]["underlying"] == "苹果"
    assert zh["marketNames"]["us_aapl_vxapl"]["vol"] == "VXAPL"
    assert zh["markets"]["us_amzn_vxazn"] == "亚马逊 / VXAZN"
    assert zh["marketNames"]["us_amzn_vxazn"]["underlying"] == "亚马逊"
    assert zh["markets"]["us_googl_vxgog"] == "谷歌 / VXGOG"
    assert zh["marketNames"]["us_googl_vxgog"]["underlying"] == "谷歌"
    assert zh["markets"]["us_gs_vxgs"] == "高盛 / VXGS"
    assert zh["marketNames"]["us_gs_vxgs"]["underlying"] == "高盛"
    assert zh["markets"]["us_ibm_vxibm"] == "IBM / VXIBM"
    assert zh["marketNames"]["us_ibm_vxibm"]["underlying"] == "IBM"
    assert zh["markets"]["us_yinn_vhscei"] == "YINN / VHSCEI"
    assert zh["markets"]["us_mstr_bitvx"] == "MSTR / BITVX"
    assert zh["marketNames"]["us_yinn_vhscei"]["vol"] == "VHSCEI"
    assert zh["marketNames"]["us_mstr_bitvx"]["vol"] == "BITVX"
    assert zh["markets"]["us_gld_gvz"] == "黄金 / GVZ"
    assert zh["marketNames"]["us_gld_gvz"]["underlying"] == "黄金"
    assert zh["markets"]["us_uso_ovx"] == "原油 / OVX"
    assert zh["marketNames"]["us_uso_ovx"]["underlying"] == "原油"
    assert zh["markets"]["us_ewz_vxewz"] == "巴西 / VXEWZ"
    assert zh["marketNames"]["us_ewz_vxewz"]["underlying"] == "巴西"
    assert zh["markets"]["us_eem_vxeem"] == "新兴市场 / VXEEM"
    assert zh["marketNames"]["us_eem_vxeem"]["underlying"] == "新兴市场"
    assert "options.chartPrice" in base
    assert "options.legendOiPcr" in base
    assert "options.strategyLabel" in base
    assert "options.pOptionLinkV1" in base
    assert "options.pOptionLinkV2" in base
    assert "options.cacheGenerated" in base
    assert "options.priceOnly" in base
    assert "refresh.optionsPrices" in base
    assert "refresh.page.options_prices" in base
    assert packs["zh-CN"]["refresh"]["optionsPrices"] == "刷新期权价格"
    assert "options.feat.VolPCR" in base
    assert "options.feat.CallOI_ChgMean3" in base
    assert "options.tip.narrative" in base
    assert "options.tip.pcrPair" in base
    assert "options.tip.ret20Line" in base
    for narrative in (
        "bottom",
        "top",
        "short_slaughter",
        "up_stable",
        "coil_build",
        "dull_knife",
        "none",
    ):
        assert f"p_v_link.narrative.{narrative}" in base
    for op in ("open", "flat", "stop", "hold", "none"):
        assert f"p_v_link.op.{op}" in base
    assert "p_v_link.signal.long" in base
    assert "p_v_link.signal.short" in base
    assert "p_v_link.kind.open" in base
    assert "p_v_link.pcl.day" in base
    assert "p_v_link.pcl.pStateLine" in base
    assert "p_v_link.pcl.stateWithDays" in base
    assert "p_v_link.pcl.pStateDays" in base
    assert "p_v_link.pcl.pStateMissing" in base
    assert "p_v_link.pcl.move5dLine" in base
    assert "p_v_link.pcl.move5dMissing" in base
    assert "p_v_link.pcl.rangeCoil" in base
    assert "p_v_link.pcl.rangeNotCoil" in base
    assert "p_v_link.pcl.rangeCoilUnknown" in base
    assert "p_v_link.pcl.rangeCoilWithDays" in base
    assert "p_v_link.pcl.lLine" in base
    assert "p_v_link.pcl.pulseParen" in base
    assert "p_v_link.pcl.pulseDash" in base
    for lang in LANGS[1:]:
        assert set(_flatten(packs[lang])) == base, lang


def test_p_state_line_copy():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    zh = packs["zh-CN"]["p_v_link"]["pcl"]
    assert zh["pStateLine"] == "P：statu {body}"
    assert zh["stateWithDays"] == "{state}（{days}）"
    assert zh["pStateDays"] == "{n}日"
    assert zh["pStateMissing"] == "P：statu —"
    assert zh["move5dLine"] == "5日涨幅（{n} ATR）"
    assert zh["move5dMissing"] == "5日涨幅：—"
    assert zh["rangeCoil"] == "range（收敛）"
    assert zh["rangeNotCoil"] == "range（未收敛）"
    assert zh["rangeCoilUnknown"] == "range（收敛未知）"
    assert zh["rangeCoilWithDays"] == "range（收敛 {n} 日）"
    assert zh["lLine"] == "L：L1={l1} L3={l3}"
    en = packs["en"]["p_v_link"]["pcl"]
    assert en["pStateLine"] == "P：statu {body}"
    assert en["stateWithDays"] == "{state} ({days})"
    assert en["pStateDays"] == "{n}d"
    assert en["move5dLine"] == "5d move ({n} ATR)"
    assert en["move5dMissing"] == "5d move: —"
    assert en["rangeCoil"] == "range (coiling)"
    assert en["rangeNotCoil"] == "range (not coiled)"
    assert en["rangeCoilUnknown"] == "range (coil unknown)"
    assert en["rangeCoilWithDays"] == "range (coiling {n}d)"
    for lang, pack in packs.items():
        assert pack["p_v_link"]["pcl"]["pStateLine"] == "P：statu {body}"
        assert "{state}" in pack["p_v_link"]["pcl"]["stateWithDays"]
        assert "{n}" in pack["p_v_link"]["pcl"]["pStateDays"]
        assert "{l1}" in pack["p_v_link"]["pcl"]["lLine"]
        assert "{l3}" in pack["p_v_link"]["pcl"]["lLine"]
    assert packs["ko"]["p_v_link"]["pcl"]["pStateDays"] == "{n}일"


def test_i18n_capex_tab_and_six_family():
    zh = json.loads((I18N / "zh-CN.json").read_text(encoding="utf-8"))
    en = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    assert zh["tabs"]["capex"] == "资本开支"
    assert en["tabs"]["capex"] == "Capex"
    assert zh["macro"]["families"]["six"] == "六家"
    assert en["macro"]["families"]["six"] == "Six"


def test_strategy1_day_and_note_use_narrative_placeholder():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    for lang, pack in packs.items():
        day = pack["p_v_link"]["pcl"]["day"]
        note = pack["p_v_link"]["note"]
        assert "{action}" not in day, lang
        assert "{action}" not in note, lang
        assert "{cell}" not in day and "{cell}" not in note
        assert "{narrative}" in day and "{narrative}" in note
    assert packs["zh-CN"]["p_v_link"]["pcl"]["day"] == "叙事：{narrative}"
    assert (
        packs["zh-CN"]["p_v_link"]["note"]
        == "{name} · {position} · 叙事：{narrative}"
    )
    assert packs["zh-CN"]["p_v_link"]["pcl"]["dayNone"] == "叙事：无名"
    assert packs["zh-CN"]["p_v_link"]["pcl"]["dayNonePrev"] == "（{prev}）"
    for lang, pack in packs.items():
        assert "{prev}" in pack["p_v_link"]["pcl"]["dayNonePrev"], lang
    assert packs["zh-CN"]["p_v_link"]["narrative"] == {
        "bottom": "经典大底",
        "top": "经典大顶",
        "short_slaughter": "空头屠宰场",
        "up_stable": "市场稳定向上",
        "coil_build": "暗度陈仓",
        "dull_knife": "钝刀割肉",
        "none": "无名",
    }
    assert packs["zh-CN"]["p_v_link"]["op"] == {
        "open": "开",
        "flat": "平",
        "stop": "损",
        "hold": "持",
        "none": "",
    }
    assert packs["zh-CN"]["p_v_link"]["pcl"]["lLine"] == "L：L1={l1} L3={l3}"
    assert packs["zh-CN"]["detail"]["candleClose"] == "收盘："
    assert packs["zh-CN"]["detail"]["candleChange"] == "涨幅："
    assert packs["zh-CN"]["detail"]["legendVolume"] == "成交量"
    for lang, pack in packs.items():
        assert pack["detail"]["candleClose"][-1] in ":："
        assert pack["detail"]["candleChange"][-1] in ":："


def test_detail_ui_polish_i18n_keys():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    for lang, pack in packs.items():
        d = pack["detail"]
        assert "legendVolumeMa10" in d, lang
        assert "legendVolumeMa20" in d, lang
        assert "legendDonchian" in d, lang
        pcl = pack["p_v_link"]["pcl"]
        assert "pStateLine" in pcl, lang
        assert "vStateLine" in pcl, lang
        assert "vStateMissing" in pcl, lang
        assert "{body}" in pcl["vStateLine"]
        assert "{n}" in pcl["pricePulseUp"]
        assert "{n}" in pcl["volPulseUp"]
        assert "pulseTr" in pcl, lang
        assert "pulseTrVol" in pcl, lang
        assert "pulseClose" not in pcl, lang
        assert "pulseCloseVol" not in pcl, lang
        assert "box" in pcl, lang
        assert "{left}" in pcl["pulseTr"] and "{right}" in pcl["pulseTr"]
        assert "{op}" in pcl["pulseTr"]
        assert "{upper}" in pcl["box"] and "{lower}" in pcl["box"]


def test_pulse_direction_i18n_keys():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    need = (
        "pricePulseUp",
        "pricePulseDown",
        "pricePulseNone",
        "volPulseUp",
        "volPulseDown",
        "volPulseNone",
        "vStateLine",
        "vStateMissing",
        "pulseTr",
        "pulseTrVol",
        "pulseDeltaPos",
        "pulseDeltaNeg",
        "pulseDeltaZero",
        "pulseDeltaPosVol",
        "pulseDeltaNegVol",
        "pulseDeltaZeroVol",
    )
    for lang, pack in packs.items():
        pcl = pack["p_v_link"]["pcl"]
        for k in need:
            assert k in pcl, (lang, k)
        assert "pricePulse" not in pcl, lang
        assert "noPricePulse" not in pcl, lang
        assert "volPulse" not in pcl, lang
        assert "noVolPulse" not in pcl, lang
        assert "pulseClose" not in pcl, lang
        assert "pulseCloseVol" not in pcl, lang
        assert "{left}" in pcl["pulseTr"] and "{op}" in pcl["pulseTr"]
        assert "AC" in pcl["pulseDeltaPos"]
        assert "{n}" in pcl["pricePulseUp"]
        assert "{n}" in pcl["volPulseUp"]
    zh = packs["zh-CN"]["p_v_link"]["pcl"]
    assert zh["pricePulseUp"] == "价格脉冲=上{n}"
    assert zh["pricePulseDown"] == "价格脉冲=下{n}"
    assert zh["pricePulseNone"] == "价格脉冲=无"
    assert zh["volPulseUp"] == "波动率脉冲=上{n}"
    assert zh["volPulseDown"] == "波动率脉冲=下{n}"
    assert zh["volPulseNone"] == "波动率脉冲=无"
    assert zh["vStateLine"] == "V：statu {body}"
    assert zh["pulseDeltaPos"] == "AC>0"
    assert zh["pulseDeltaNeg"] == "AC<0"
    assert zh["pulseDeltaZero"] == "AC=0"
    assert zh["pulseDeltaPosVol"] == "AV>0"
    assert zh["pulseDeltaNegVol"] == "AV<0"
    assert zh["pulseDeltaZeroVol"] == "AV=0"
    assert zh["pulseParen"] == "（{body}）"
    assert zh["pulseDash"] == "- {body}"
    for lang, pack in packs.items():
        pcl = pack["p_v_link"]["pcl"]
        assert "AC" in pcl["pulseDeltaPos"], lang
        assert "AV" in pcl["pulseDeltaPosVol"], lang
        assert "{body}" in pcl["pulseParen"], lang
        assert pcl["pulseDash"].startswith("- "), lang
        assert "{body}" in pcl["pulseDash"], lang



def test_overlay_codes_are_identical_across_langs():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    expected = {
        "overlayPVLinkLs": "P_V_LINK_LS",
        "overlayPVLinkOl": "P_V_LINK_OL",
        "overlayPVLinkOs": "P_V_LINK_OS",
    }
    for lang in LANGS:
        for key, label in expected.items():
            assert packs[lang]["detail"][key] == label, (lang, key)
        assert not any(key.endswith("A") for key in packs[lang]["detail"]), lang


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


WEB = Path(__file__).resolve().parents[1] / "web"
JS_DIR = WEB / "js"
FRONTEND_MODULES = [
    "state.js",
    "auth.js",
    "nav.js",
    "core.js",
    "cursorPin.js",
    "charts.js",
    "pvLinkTooltip.js",
    "termBoard.js",
    "detailBoard.js",
    "risk.js",
    "macroChartKit.js",
    "macroSupply.js",
    "macroCapex.js",
    "macro.js",
    "multiSeriesPanel.js",
    "options.js",
    "refresh.js",
    "app.js",
]


def _frontend_js():
    return "\n".join(
        (JS_DIR / name).read_text(encoding="utf-8") for name in FRONTEND_MODULES
    )


def test_frontend_is_es_modules():
    for name in FRONTEND_MODULES:
        assert (JS_DIR / name).is_file(), name
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'type="module"' in html
    assert 'src="/js/app.js"' in html
    assert 'src="/app.js"' not in html


def test_frontend_sentiment_board_tabs_contract():
    """Three sentiment tabs, board-scoped refresh, short chip names."""
    js = _frontend_js()
    assert "tabs.index" in js or "SENTIMENT_BOARDS" in js
    assert "tabs.risk" not in js
    assert "us_equity" in js and "asset" in js
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert 'hub.startRefresh("all"' not in risk
    assert "chart-refresh" not in risk
    assert "marketShortName" in risk or "marketNames." in risk
    assert "macro.summaryTitle" not in risk
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'SENTIMENT_BOARDS = ["index", "term", "us_equity", "asset", "bond"]' in state
    assert 'index: "us_spx_vix"' in state
    assert 'term: "us_spx_vix1d"' in state
    assert 'bond: "us_tlt_vxtlt"' in state
    assert 'us_equity: "us_aapl_vxapl"' in state
    assert 'asset: "us_gld_gvz"' in state
    assert "HOME_MARKET_IDS" in state
    assert "refreshLane" in state
    assert "refreshFamily" not in state
    assert "startRefresh()" not in state
    nav = (JS_DIR / "nav.js").read_text(encoding="utf-8")
    assert "function marketBoard" in nav
    assert "function defaultMarketForBoard" in nav
    assert 'parts[0] === "m"' in nav
    assert "hubs.home" in nav or "renderHubNav" in nav
    assert "auth.insufficientPermission" in (JS_DIR / "tune.js").read_text(encoding="utf-8")
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    refresh = (JS_DIR / "refresh.js").read_text(encoding="utf-8")
    assert 'from "./refresh.js"' in app
    assert 'scope: "all"' in refresh
    assert 'kind: "vol"' in refresh
    assert 'scope: "board"' not in app
    assert "sentiment:" in app
    assert 'data-action="tab"' not in (WEB / "index.html").read_text(encoding="utf-8")
    assert 'data-action="symbol"' in (WEB / "index.html").read_text(encoding="utf-8")
    assert "intentForCurrentTab" not in app
    assert "intentForCurrentSymbol" in app
    assert "attachRefresh" in app
    assert "resumeRunning" in app
    assert 'scope === "market" || scope === "asia" ? true : force' in refresh
    assert "export async function start" in refresh
    assert "t(`markets.${d.id}`)" in risk
    assert 'from "./home.js"' in app
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'class="brand"' in html
    assert "data-header-search" in html
    zh = json.loads((WEB / "i18n" / "zh-CN.json").read_text(encoding="utf-8"))
    assert zh["hubs"]["data"] == "数据中心"
    assert zh["auth"]["insufficientPermission"] == "权限不足"
    assert zh["refresh"]["symbol"] == "刷新本标的"


def test_asia_refresh_menu_contract():
    """刷新亚盘：本标的后、本 tab 前；一键刷新在最后；始终强制。"""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    refresh = (JS_DIR / "refresh.js").read_text(encoding="utf-8")
    assert 'data-action="asia"' in html
    assert html.index('data-action="symbol"') < html.index('data-action="asia"') < html.index(
        'data-action="vol"'
    )
    assert html.index('data-action="macro"') < html.index('data-action="combined"')
    assert 'scope: "asia"' in refresh
    assert 'scope === "asia"' in refresh
    assert 'data-action="asia"' in refresh or "refresh.asia" in refresh
    zh = json.loads((WEB / "i18n" / "zh-CN.json").read_text(encoding="utf-8"))
    assert zh["refresh"]["asia"] == "刷新亚盘"
    assert zh["refresh"]["page"]["asia"] == "亚盘"


def test_lagging_refresh_menu_contract():
    """刷新迟滞数据：紧挨波动率刷新之下；空名单 toast。"""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    refresh = (JS_DIR / "refresh.js").read_text(encoding="utf-8")
    assert 'data-action="lagging"' in html
    assert html.index('data-action="vol"') < html.index('data-action="lagging"') < html.index(
        'data-action="options-prices"'
    )
    assert 'scope: "lagging"' in refresh
    assert 'scope === "lagging"' in refresh
    assert "refresh.noLagging" in refresh
    assert "refresh.lagging" in refresh
    for lang in ("zh-CN", "zh-TW", "en", "ja", "ko"):
        pack = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert pack["refresh"]["lagging"]
        assert pack["refresh"]["noLagging"]
    zh = json.loads((WEB / "i18n" / "zh-CN.json").read_text(encoding="utf-8"))
    assert zh["refresh"]["lagging"] == "刷新迟滞数据"
    assert zh["refresh"]["noLagging"] == "没有迟滞数据"


def test_all_refresh_reloads_macro_cache():
    """Only the all-scope refresh reloads the macro cache; term/asset refreshes do not."""
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    fn = re.search(
        r"async function reloadAfterRefresh[\s\S]*?(?=\nasync function )",
        app,
    )
    assert fn
    body = fn.group(0)
    assert 'const reloadMacro = scope === "all";' in body
    assert "if (reloadMacro)" in body
    assert "/api/macro/summary" in body
    assert "macroFamilyCache = {}" in body
    assert "await routeTo()" in body
    assert "detailCache = null" in body
    assert 'scope === "asia"' in body
    assert "us_equity" not in body
    assert "asset" not in body
    assert 'scope === "board"' not in body
    assert "reloadAfterRefresh(scope, marketId)" in app
    assert "afterRefreshLane" in app
    assert "resumeRunning" in app


def test_fastapi_serves_frontend_modules(tmp_path):
    from fastapi.testclient import TestClient

    from api.main import create_app

    client = TestClient(create_app(data_dir=tmp_path))
    html = client.get("/")
    assert html.status_code == 200
    assert 'type="module"' in html.text
    assert 'src="/js/app.js"' in html.text
    for name in FRONTEND_MODULES:
        r = client.get(f"/js/{name}")
        assert r.status_code == 200, name
        assert "javascript" in r.headers.get("content-type", "").lower()
    entry = client.get("/js/app.js")
    assert 'from "./state.js"' in entry.text
    assert 'from "./core.js"' in entry.text
    assert 'from "./risk.js"' in entry.text
    assert 'from "./macro.js"' in entry.text
    assert 'from "./options.js"' in entry.text
    assert 'from "./refresh.js"' in entry.text


def test_app_js_default_range_and_no_stats_table():
    text = _frontend_js()
    assert 'selectedRange: "1Y"' in text or 'selectedRange = "1Y"' in text
    assert "renderStatsTable" not in text
    assert "stats-wrap" not in text
    assert 'value="p_v_link_ls"' in text
    assert 'value="p_v_link_ol"' in text
    assert 'value="p_v_link_os"' in text
    assert 'value="p_v_link_ls_a"' not in text
    assert 'value="p_v_link_ol_a"' not in text
    assert 'value="p_v_link_os_a"' not in text
    assert 'value="atr_close"' not in text
    assert "function isStrategyOverlay" in text
    assert "rgba(128,128,128,0.08)" in text
    assert "chart-margin" in text
    assert "p_v_link.signal." in text
    assert "function strategyPclHtml" in text
    assert "function candleAxisTooltip" in text
    assert "label: { show: false }" in text
    assert text.count("symbolSize: [8 * 1.8, 20]") == 2
    assert "symbolOffset" in text
    assert "th.signalLong" in text
    assert "th.signalShort" in text
    assert 'color0: "transparent"' in text


def test_channel_strategy_labels_drop_divergence_menu():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    retired = (
        "overlayDonchianMid",
        "overlayDonchianLong",
        "overlayTurtleMid",
        "overlayTurtleLong",
    )
    for lang in LANGS:
        for key in retired:
            assert key not in packs[lang]["detail"]
        for key in ("invBuyLeg", "invSellLeg", "invSwitchLeg"):
            assert packs[lang]["detail"][key]
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    menu = risk.split("export function overlaySelectHtml", 1)[1].split("function klineToggleHtml", 1)[0]
    assert "overlayDiv" not in menu
    assert 'value="divergence"' not in menu
    assert 'value="donchian_mid"' not in menu
    assert 'value="turtle_long"' not in menu


def test_return_chart_has_single_curve_without_position_grid():
    text = (JS_DIR / "strategyReturn.js").read_text(encoding="utf-8")
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "gridIndex: 1" not in text
    assert 'step: "end"' not in text
    assert "positionWeight" not in text
    assert ".chart.chart-return { height: 320px; }" in css
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    for lang in LANGS:
        assert "positionWeight" not in packs[lang]["returns"]
        assert packs[lang]["returns"]["position"]["long"]
        assert packs[lang]["p_v_link"]["kind"]["add"]
        assert packs[lang]["returns"]["action"]["add"]
    assert packs["zh-CN"]["returns"]["unitLong"] == "多 {n}"
    assert packs["zh-CN"]["returns"]["unitShort"] == "空 {n}"


def test_options_keeps_internal_donchian_feature_without_channel_strategies():
    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    assert "turtle_mid" not in options
    assert "donchian_mid" not in options
    assert "donchian_upper" in options


def test_retired_overlay_and_subplot_restore_contracts():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert '"strategy1_ls_a"' in state
    assert '"strategy1_long_a"' in state
    assert '"strategy1_short_a"' in state
    assert '"p_v_link_ls_a"' in state
    assert 'RETIRED_PV_LINK_OVERLAYS.has(saved.overlay)' in state
    assert 'LEGACY_OVERLAYS.has(saved.overlay)' in state
    assert 'appState.overlay = "p_v_link_ls"' in state


def test_strategy1_align_ui_frontend_contracts():
    text = _frontend_js()
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    pv_tip = (JS_DIR / "pvLinkTooltip.js").read_text(encoding="utf-8")
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "--signal-long: #e11d48" in css
    assert "--signal-short: #0891b2" in css
    assert "--signal-long: #fb7185" in css
    assert "--signal-short: #22d3ee" in css
    assert "function markerActionLines" in text
    assert 'cell === "open"' in pv_tip
    assert 'cell === "flat"' in pv_tip
    assert "p_v_link.narrative." in pv_tip
    assert "p_v_link.op." in pv_tip
    assert "p_v_link.cell." not in pv_tip
    assert 'm.cell === "cover"' not in pv_tip
    assert 'm.cell === "build"' not in pv_tip
    assert "function closeChangePct" in text
    assert "detail.candleClose" in text
    assert "formatCloseWithChange" in text
    assert "formatChangePctHtml" in text
    assert "open ${" not in text
    assert "lowest ${" not in text
    assert "highest ${" not in text
    assert "underlying_return_pct[idx]" in text
    assert "tooltip: { show: false }" in text
    assert "closeChangePct(extra?.closes" not in risk
    assert "candleAxisTooltip(" in risk
    assert "ohlc?.close || []" in risk
    mark_extras = re.search(
        r"export function strategyMarkExtras[\s\S]*?(?=\nexport function candleYForIndex)",
        risk,
    )
    assert mark_extras
    assert 'trigger: "item"' not in mark_extras.group(0)


def test_volume_subplot_only_on_underlying_chart():
    detail = (JS_DIR / "detailBoard.js").read_text(encoding="utf-8")
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "function hasEffectiveVolume" in detail
    assert "detail.legendVolume" in detail
    assert "renderCandles(uChart" in risk
    assert "underlying_volume" in risk
    assert "renderCandles(\n    vChart" in risk or "renderCandles(vChart" in risk
    # 波动率 K 调用不得把 volume 数组当作第 7 参
    vcall = re.search(r"renderCandles\(\s*vChart[\s\S]*?\);", risk)
    assert vcall
    assert "underlying_volume" not in vcall.group(0)


def test_detail_ui_polish_pcl_contracts():
    combined = (
        (JS_DIR / "pvLinkTooltip.js").read_text(encoding="utf-8")
        + "\n"
        + (JS_DIR / "detailBoard.js").read_text(encoding="utf-8")
        + "\n"
        + (JS_DIR / "risk.js").read_text(encoding="utf-8")
    )
    assert "function formatClosePulseLine" not in combined
    assert "function formatTrPulseLine" in combined
    assert "p_v_link.pcl.pulseTr" in combined
    assert "p_v_link.pcl.pulseClose" not in combined
    assert "p_v_link.pcl.box" in combined
    assert "price_diff" in combined
    assert "donchian_upper" in combined


def test_risk_js_pulse_direction_helpers():
    combined = (
        (JS_DIR / "pvLinkTooltip.js").read_text(encoding="utf-8")
        + "\n"
        + (JS_DIR / "detailBoard.js").read_text(encoding="utf-8")
        + "\n"
        + (JS_DIR / "risk.js").read_text(encoding="utf-8")
    )
    assert "function closePulseOp" not in combined
    assert "pricePulseUp" in combined
    assert "volPulseDown" in combined
    assert "pulseDeltaNegVol" in combined
    assert "noPricePulse" not in combined
    assert "price_atr_down" in combined
    assert "vol_diff" in combined


def test_strategy1_w_pct_i18n_keys():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    assert packs["zh-CN"]["p_v_link"]["pcl"]["wCoil"] == "W: {n}（≤70 可收敛建）"
    assert packs["zh-CN"]["p_v_link"]["pcl"]["wWide"] == "W: {n}（>70 未收敛）"
    assert packs["zh-CN"]["p_v_link"]["pcl"]["wMissing"] == "W: —"
    for lang, pack in packs.items():
        pcl = pack["p_v_link"]["pcl"]
        assert "wCoil" in pcl and "{n}" in pcl["wCoil"], lang
        assert "wWide" in pcl and "{n}" in pcl["wWide"], lang
        assert "≤70" in pcl["wCoil"], lang
        assert ">70" in pcl["wWide"], lang
        assert pcl["wMissing"].startswith("W:"), lang


def test_strategy1_l1_l3_pcl_keys():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    for lang, pack in packs.items():
        pcl = pack["p_v_link"]["pcl"]
        for key in ("lLine", "l1Line", "l3Line", "l1Missing", "l3Missing"):
            assert key in pcl, (lang, key)
        assert "{l1}" in pcl["lLine"] and "{l3}" in pcl["lLine"], lang
    assert packs["zh-CN"]["p_v_link"]["pcl"]["lLine"] == "L：L1={l1} L3={l3}"
    assert packs["zh-CN"]["p_v_link"]["pcl"]["l1Line"] == "L1: {n}"
    assert packs["zh-CN"]["p_v_link"]["pcl"]["l3Line"] == "L3: {n}"


def test_risk_js_uses_l1_l3():
    pv_tip = (JS_DIR / "pvLinkTooltip.js").read_text(encoding="utf-8")
    assert "formatLLine" in pv_tip
    assert "daily.l1_pct" in pv_tip
    assert "daily.l3_pct" in pv_tip
    assert "formatLLine(daily.l1_pct" in pv_tip


def test_strategy1_w_line_frontend_contracts():
    pv_tip = (JS_DIR / "pvLinkTooltip.js").read_text(encoding="utf-8")
    assert "function formatWLine" in pv_tip
    assert "p_v_link.pcl.wCoil" in pv_tip
    assert "p_v_link.pcl.wWide" in pv_tip
    assert "p_v_link.pcl.wMissing" in pv_tip
    assert "formatLLine(daily.l1_pct" in pv_tip
    assert "formatWLine(daily.w_pct" in pv_tip
    assert "Number(w) <= 70" in pv_tip
    i_l = pv_tip.index("formatLLine(daily.l1_pct")
    i_w = pv_tip.index("formatWLine(daily.w_pct")
    assert i_l < i_w


def test_volume_ma_and_compact_contracts():
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    detail = (JS_DIR / "detailBoard.js").read_text(encoding="utf-8")
    assert "export function fmtCompactNumber" in charts
    assert "1e6" in charts and "1e9" in charts
    assert "function volumeSma" in detail
    assert "detail.legendVolumeMa10" in detail
    assert "detail.legendVolumeMa20" in detail
    assert "fmtCompactNumber" in detail


def test_candle_tooltip_omits_donchian_and_volume_rows():
    """K 线 tooltip 只留收盘(+涨幅) + PCL；Donchian 盒与量/均线不进 tooltip。"""
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    m = re.search(
        r"export function candleAxisTooltip[\s\S]*?(?=\nexport function )",
        risk,
    )
    assert m
    body = m.group(0)
    assert "detail.candleClose" in body
    assert "formatCloseWithChange" in body
    assert "detail.candleChange" not in body
    assert "strategyPclHtml" in body
    assert "compactNames" not in body
    assert "fmtCompactNumber" not in body
    assert 'p.seriesType === "candlestick") continue' not in body
    assert "seriesName" not in body
    # line 模式无 candlestick 时仍用 closes[i] 补收盘行
    assert "closes?.[i]" in body or "closes[i]" in body


def test_main_chart_tooltip_includes_underlying_close():
    """主图 tooltip：日期后、序列/PCL 前显示标的收盘(+涨幅)。"""
    detail = (JS_DIR / "detailBoard.js").read_text(encoding="utf-8")
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "formatCloseWithChange" in detail
    assert "detail.candleClose" in risk


def test_p_state_and_pulse_are_separate_lines():
    pv_tip = (JS_DIR / "pvLinkTooltip.js").read_text(encoding="utf-8")
    assert "function formatPStateLine" in pv_tip
    assert "function formatVStateLine" in pv_tip
    assert "function formatPPulseLine" in pv_tip
    assert "function pulseHighestTier" in pv_tip
    assert "function formatCloseWithChange" in pv_tip
    assert "function boldTipLabel" in pv_tip
    assert "function tipChild" in pv_tip
    assert "font-weight:600" in pv_tip
    assert "padding-left:1.75em" in pv_tip
    pcl = re.search(
        r"export function strategyPclHtml[\s\S]*",
        pv_tip,
    )
    assert pcl
    body = pcl.group(0)
    assert "boldTipLabel" in body
    assert "tipChild" in body
    assert body.index("formatPStateLine") < body.index("formatMove5dLine") < body.index(
        "formatPPulseLine"
    ) < body.index("formatVStateLine") < body.index("formatCLine") < body.index(
        "formatLLine"
    )
    assert "tipChild(formatMove5dLine" in body
    assert "tipChild(formatPPulseLine" in body
    assert "tipChild(formatCLine" in body
    assert "boldTipLabel(formatPStateLine" in body
    assert "boldTipLabel(formatVStateLine" in body
    assert "boldTipLabel(formatMove5dLine" not in body
    assert "boldTipLabel(formatPPulseLine" not in body
    assert "boldTipLabel(formatCLine" not in body

    assert "price_move_5d_atr" in pv_tip
    assert "p_v_link.pcl.move5dLine" in pv_tip
    assert "p_v_link.pcl.move5dMissing" in pv_tip
    pulse_fn = re.search(
        r"export function formatPPulseLine[\s\S]*?(?=\nexport function )",
        pv_tip,
    )
    assert pulse_fn
    assert "p_v_link.pcl.pricePulseUp" in pulse_fn.group(0)
    assert "p_v_link.pcl.pulseTr" in pulse_fn.group(0)
    assert "p_v_link.pcl.pulseDash" in pv_tip
    assert "<br/>" in pulse_fn.group(0)
    assert "pulseHighestTier" in pulse_fn.group(0)
    assert "p_v_link.pcl.pLine" not in pulse_fn.group(0)
    state_fn = re.search(
        r"export function formatPStateLine[\s\S]*?(?=\nexport function )",
        pv_tip,
    )
    assert state_fn
    body = state_fn.group(0)
    assert "p_v_link.pcl.pStateLine" in body
    assert "p_v_link.pcl.stateWithDays" in body
    assert "p_v_link.pcl.pStateDays" in body
    assert "p_v_link.pcl.rangeCoilWithDays" in body
    assert "price_state_days" in pv_tip
    assert "p_v_link.pcl.rangeCoilUnknown" in body
    assert '"up"' in body and '"down"' in body and '"range"' in body
    assert "p_v_link.pcl.notCoil" not in body
    assert "pricePulseUp" not in body


def test_donchian_channel_contracts():
    detail = (JS_DIR / "detailBoard.js").read_text(encoding="utf-8")
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    pv_tip = (JS_DIR / "pvLinkTooltip.js").read_text(encoding="utf-8")
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    assert "detail.legendDonchian" in detail
    assert "donchian_upper" in pv_tip
    assert "rgba(37,99,235" in detail
    assert "holdMarkArea" in risk
    assert "function donchianChannelSeries" in detail
    assert "volume !== undefined ? donchianChannelSeries" in detail
    # Donchian series keep the name, but legend is omitted so plotTop can shrink.
    assert 'legendData.push(t("detail.legendDonchian"))' not in risk
    assert 'legendData.push(t("detail.legendDonchian"))' not in options
    assert "export function detailVolumeGrids" in charts
    assert "detailVolumeGrids({ chartHeight:" in detail
    assert "paintDetailCandles" in options


def test_detail_zoom_link_contracts():
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "export function detailInsideDataZoom" in charts
    assert "export function bindDetailZoomLink" in charts
    assert "export function resetDetailZoom" in charts
    assert "minValueSpan" in charts
    assert "moveOnMouseMove: true" in charts
    assert "moveOnMouseWheel: false" in charts
    assert "zoomOnMouseWheel: true" in charts
    assert "bindDetailZoomLink" in risk
    assert "dblclick" in charts
    assert "detailChartTrio" in risk
    assert "detailInsideDataZoom" in risk
    margin_fn = re.search(
        r"export function renderMarginChart[\s\S]*?(?=\nexport function |\nlet )",
        risk,
    )
    assert margin_fn
    assert "detailInsideDataZoom" in margin_fn.group(0)
    assert "detailInsideDataZoom" in macro
    assert "paintLineChart" in macro


def test_detail_cursor_pin_contracts():
    pin = (JS_DIR / "cursorPin.js").read_text(encoding="utf-8")
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "export function bindDetailCursorPin" in pin
    assert "export function clearDetailCursorPin" in pin
    assert "ArrowLeft" in pin
    assert "ArrowRight" in pin
    assert "Escape" in pin
    assert "showTip" in pin
    assert "hovering" in pin
    assert "activeIndex" in pin
    assert "indexFromPixel" in pin
    assert "pinState.index == null && !pinState.hovering" in pin
    assert "bindDetailCursorPin" in risk
    assert "clearDetailCursorPin" in risk
    margin_fn = re.search(
        r"export function renderMarginChart[\s\S]*?(?=\nexport function |\nlet )",
        risk,
    )
    assert margin_fn
    assert "bindDetailCursorPin" not in margin_fn.group(0)


SHARED_STATE_NAMES = [
    "i18n",
    "lang",
    "summaryCache",
    "detailCache",
    "macroSummaryCache",
    "macroDetailCache",
    "selectedRange",
    "macroSelectedRange",
    "overlay",
    "selectedSubplot",
    "charts",
    "currentUser",
    "riskChartCollapsed",
    "macroChartCollapsed",
    "macroFocusId",
    "overviewPctWindow",
    "optionStrategyProfile",
]


def test_shared_state_not_left_bare_in_ternaries():
    """Ternary `cond ? detailCache : null` was skipped as an object key during the split."""
    text = _frontend_js()
    for name in SHARED_STATE_NAMES:
        assert f"? {name} :" not in text, name
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "appState.detailCache.id === marketId ? appState.detailCache" in risk


def test_options_tab_contracts():
    nav = (JS_DIR / "nav.js").read_text(encoding="utf-8")
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'parts[0] === "options"' in nav
    assert 'megaRow("options"' in nav or 'id: "options"' in nav
    assert "DEFAULT_OPTION_TICKER" in state
    assert "renderOptionsBoard" in app
    assert "opt-chart-price" in options
    assert "oasHistorySectionHtml" in options
    assert "loadAndPaintOasHistory" in options
    assert 'id="opt-chart-oi"' not in options
    assert 'id="opt-chart-vol"' not in options
    assert 'symbol: "diamond"' in options
    assert "optionMarkerPoints" in options
    assert "optionFeatureFooter" in options
    assert "bindDetailCursorPin" in options
    assert "paintDetailCandles" in options
    assert 'from "./detailBoard.js"' in options
    assert 'from "./risk.js"' not in options
    assert "rangePillsHtml" in options
    assert "options-tab-refresh" not in options
    assert "hero-narrative-row" not in options
    refresh = (JS_DIR / "refresh.js").read_text(encoding="utf-8")
    assert 'kind: "options_prices"' in refresh
    assert '"/api/options/refresh/prices"' in refresh
    assert '"/api/options/refresh/history"' not in refresh
    assert "options_prices" in refresh
    assert "CallOI_ChgMean3" in options
    assert 'optionStrategyProfile: "p_option_link_v1"' in state
    assert "option-strategy-select" in options
    assert "bindOptionStrategySelect" in options
    assert "appState.optionStrategyProfile" in options
    assert "options.tip.narrative" in options
    assert "options.tip.pcrPair" in options
    assert "options.tip.ret20Line" in options
    assert 'id="option-price-refresh"' not in options
    assert "bindOptionPriceRefresh" not in options
    assert "option-history-refresh" not in options
    assert "coloredPctPoints" in options
    assert "shortPatternLabel" in options
    assert "shortReason" in options
    assert 'name === "distribution"' in options
    assert 'variant === "true"' in options
    assert "optionFeatureFooter(date, daily, dates, th)" in options
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    assert "max-width: 16.5rem" in charts


def test_option_tooltip_shows_board_p_geometry_on_every_bar():
    """V2 gate geometry follows the board P rows on every hovered date."""
    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    assert "formatMove5dLine" in options
    assert "formatPPulseLine" in options
    assert "price_move_5d_atr" in options
    assert "price_atr_down" in options
    assert 'state === "range"' in options
    assert "rangeCoilUnknown" not in options
    assert "formatVStateLine" not in options
    assert "formatLLine" not in options
    footer = re.search(
        r"function optionFeatureFooter[\s\S]*?(?=\nfunction )",
        options,
    )
    assert footer
    body = footer.group(0)
    assert "optionPriceGeometryRows" in body
    assert body.index("options.tip.narrative") < body.index("optionPriceGeometryRows")
    geom = re.search(
        r"function optionPriceGeometryRows[\s\S]*?(?=\nfunction )",
        options,
    )
    assert geom
    g = geom.group(0)
    assert g.index("p_v_link.pcl.day") < g.index("formatWLine") < g.index(
        "formatMove5dLine"
    ) < g.index("formatPPulseLine")
    assert "tipChild(formatWLine" in g
    assert "tipChild(formatMove5dLine" in g
    assert "tipChild(formatPPulseLine" in g
    assert "boldTipLabel(formatMove5dLine" not in g
    assert "boldTipLabel(formatPPulseLine" not in g


def test_tooltip_viewer_and_option_ticker_strip():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert 'const TOOLTIP_VIEWER_EMAIL = "13127891253@163.com"' in core
    assert "function canSeeTooltips" in core
    assert "show: canSeeTooltips()" in charts
    assert "subtabEqualHtml" not in options
    assert "subtab-scroll-row" not in css


def test_return_metric_copy_and_strip_order():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    zh = packs["zh-CN"]["returns"]
    assert zh["buyHoldTotal"] == "买入持有总收益"
    assert zh["buyHoldAnnualized"] == "买入持有年化"
    assert zh["buyHoldMaxDrawdown"] == "买入持有最大回撤"
    assert zh["trades"] == "交易次数"
    assert zh["winRate"] == "胜率"
    assert packs["zh-CN"]["tune"]["delta"] == "前后差"
    assert packs["zh-TW"]["tune"]["delta"] == "前後差"
    assert packs["ja"]["tune"]["delta"] == "前後差"
    assert packs["ko"]["tune"]["delta"] == "전후 차"
    assert packs["en"]["tune"]["delta"] == "Delta"
    strip = (JS_DIR / "strategyReturn.js").read_text(encoding="utf-8")
    assert "strategy-return-metrics" not in strip
    assert "return-metrics" not in strip


def test_tune_buy_hold_is_a_single_benchmark():
    tune = (JS_DIR / "tune.js").read_text(encoding="utf-8")
    assert "function benchmarkHtml" in tune
    body = tune.split("function benchmarkHtml", 1)[1].split("function ", 1)[0]
    assert "tune.delta" not in body
    assert "before" in body
    compared = tune.split("const COMPARED", 1)[1].split("];", 1)[0]
    assert '["n_trades", "returns.trades", "count", false]' in compared
    assert '["win_rate", "returns.winRate", "pct", true]' in compared
    assert '["max_drawdown", "returns.maxDrawdown", "pct", true]' in compared
    assert "buy_hold_total_return" not in compared


def test_sentiment_chips_scroll_without_summary_split():
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "subtabEqualHtml(marketChips" not in risk
    assert "data-board" not in macro
    assert 'class="split-panel" data-board="${currentBoard}"' not in risk
    assert "--summary-split-height: 16rem" in css
    assert "--summary-split-height-index" not in css
    assert '[data-board="index"]' not in css


def test_option_tooltip_copy():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    zh = packs["zh-CN"]["options"]["tip"]
    assert zh["narrative"] == "叙事:{signal}-{pattern}({score})【{reason}】"
    assert zh["pcrPair"] == "{pcrLabel}: {pcr}（L1 {l1} / L3 {l3}）"
    assert zh["volPcr"] == "Vol PCR"
    assert zh["oiPcr"] == "OI PCR"
    assert zh["volMedWindow"] == "Vol中位 L1 {l1} / L3 {l3}"
    assert zh["pcrAbsWindow"] == "PCR差 L1 {l1} / L3 {l3}"
    assert zh["ret20Line"] == "20日收益率:{ret}（距20日高点：{dist}）"
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'optionStrategyProfile: "p_option_link_v1"' in state
    assert "optionStrategyProfile: appState.optionStrategyProfile" in state
    assert (
        'saved.optionStrategyProfile === "p_option_link_v2"' in state
        or 'saved.optionStrategyProfile === "p_option_link_v1"' in state
    )


def test_return_panel_copy_and_layout():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    copy = {
        "zh-CN": ("指数名称", "策略", "年化收益", "叠加"),
        "zh-TW": ("指數名稱", "策略", "年化收益", "疊加"),
        "en": ("Instrument", "Strategy", "Ann. return", "Overlay"),
        "ja": ("銘柄", "戦略", "年率収益", "重ね表示"),
        "ko": ("종목", "전략", "연환산 수익", "겹쳐 보기"),
    }
    keys = ("colInstrument", "colStrategy", "colAnnualized", "overlay")
    for lang, values in copy.items():
        block = packs[lang]["returns"]
        for key, value in zip(keys, values):
            assert block[key] == value
    strip = (JS_DIR / "strategyReturn.js").read_text(encoding="utf-8")
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    for token in (
        "return-tables",
        "return-trades-scroll",
        "return-compare",
        "return-overlay",
        "primaryLabel",
        "sortCompareRows",
        "tradeCellTone",
        'pop.style.position = "fixed"',
    ):
        assert token in strip
    assert "max-height: 320px" in css
    assert "max-width: 800px" in css
    assert "return-trades-toggle" in strip
    assert "trades-collapsed" in css
    assert 'left: "center"' in strip
    assert "return-metrics" not in strip
    assert "returnTradesCollapsed" in (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'name: t("returns.title")' not in strip
    assert "returns.title" in strip
    compare = strip.split("function renderCompareTable", 1)[1]
    order = [
        "returns.colInstrument",
        "returns.colStrategy",
        "returns.total",
        "returns.colAnnualized",
        "returns.sharpe",
        "returns.maxDrawdown",
        "returns.buyHoldTotal",
        "returns.buyHoldAnnualized",
        "returns.buyHoldMaxDrawdown",
        "returns.trades",
        "returns.winRate",
    ]
    positions = [compare.index(key) for key in order]
    assert positions == sorted(positions)
    assert strip.count("markPoint") == 1
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    for token in ("handoffReturnOverlay", "beginCompareRequest", "isCompareCurrent", "strategy-returns"):
        assert token in risk
        assert token in options
    assert "/api/boards/" in risk
    assert "/api/options/strategy-returns" in options
    assert "strategyReturnSectionHtml" not in macro
    assert "isStrategyOverlay" in risk
    assert "paintStrategyReturn({ pack: null })" in risk


def test_market_cache_prefetches_detail_and_series_in_parallel():
    cache = (JS_DIR / "marketCache.js").read_text(encoding="utf-8")
    assert "MARKET_CACHE_SIZE = 2" in cache
    assert "overlays=${key}" in cache
    assert "series?range=ALL" in cache
    assert "entry.detailP" in cache and "entry.seriesP" in cache
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    route = app.split('} else if (route.view === "market") {', 1)[1].split("} else if", 1)[0]
    prefetch_at = route.index("prefetchMarket(route.id")
    await_at = route.index("await prefetched.detail")
    assert prefetch_at < await_at
    assert "clearMarketCache();" in app.split("async function reloadAfterRefresh", 1)[1].split("const route", 1)[0]
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "fetchMarketSeriesAll(marketId, appState.overlay)" in risk
    assert "/api/markets/${marketId}/series?range=ALL${qs}${bust}" not in risk


def test_overlay_menu_stays_open_and_compare_token_leads_fetch():
    panel = (JS_DIR / "strategyReturn.js").read_text(encoding="utf-8")
    menu = panel.split("function renderOverlayMenu", 1)[1].split("function overlaySeries", 1)[0]
    assert '".return-overlay-pop")?.hidden === false' in menu
    assert 'event.key === "Escape"' in menu

    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    load = risk.split("export async function loadSeries()", 1)[1]
    assert load.index("beginCompareRequest()") < load.index("await ")
    refresh = risk.split("async function refreshMarketCompare", 1)[1].split("export async function loadSeries", 1)[0]
    assert "refreshDetailCompare" in refresh
    assert "beginCompareRequest" in refresh
    fallback = load.split("catch (fallbackErr)", 1)[1].split("throw fallbackErr", 1)[0]
    assert "paintStrategyReturn({ pack: null })" in fallback

    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    load_opt = options.split("export async function loadOptionsSeries()", 1)[1].split("function resizeOptCharts", 1)[0]
    assert load_opt.index("beginCompareRequest()") < load_opt.index("await ")
    refresh_opt = options.split("async function refreshOptionCompare", 1)[1].split("export async function loadOptionsSeries", 1)[0]
    assert "refreshDetailCompare" in refresh_opt
    assert "beginCompareRequest" in refresh_opt
    caught = load_opt.split("catch (err)", 1)[1].split("if (s.missing)", 1)[0]
    assert "optionsSeriesCache = null" in caught
    assert "paintOptionStrategyReturn(null)" in caught


def test_oas_history_still_loads_when_price_cache_missing():
    """Price-series 404 must not skip the OAS Daily chart."""
    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    load_opt = options.split("export async function loadOptionsSeries()", 1)[1].split("function resizeOptCharts", 1)[0]
    missing_branch = load_opt.split('t("options.errorMissing")', 1)[1].split("return;", 1)[0]
    assert "loadAndPaintOasHistory(ticker)" in missing_branch


def test_unified_sentiment_overview_and_vol_without_indicators():
    """One sentiment overview lists every board; vol charts do not take overlays."""
    overview = (JS_DIR / "overview.js").read_text(encoding="utf-8")
    board_fn = overview.split("export function renderBoardOverview", 1)[1].split(
        "export async function renderOptionsOverview", 1
    )[0]
    assert "SENTIMENT_BOARDS.map" in board_fn
    assert "sentiment-board-" in board_fn
    assert "BOARD_TAB_HIDDEN_MARKETS" in board_fn
    assert "sortBoardMarkets(" in board_fn
    assert "scrollIntoView" in board_fn
    assert "window.scrollTo(0, 0)" in board_fn

    nav = (JS_DIR / "nav.js").read_text(encoding="utf-8")
    sort_fn = nav.split("export function sortBoardMarkets", 1)[1].split("function isDataCenterRoute", 1)[0]
    assert "OVERVIEW_BOARD_ORDER" in sort_fn
    assert "DATA_GAP_MARKETS.has" in sort_fn
    mega_fn = nav.split("function boardMarketsHtml", 1)[1].split("function megaSentimentLinksHtml", 1)[0]
    assert "sortBoardMarkets(" in mega_fn
    assert 'return { view: "board-overview", board: "index" }' in nav
    assert "boardInvalid: true" in nav
    href = nav.split("export function boardOverviewHref", 1)[1].split("export function", 1)[0]
    assert 'return `#/m/b/${board}`' in href
    assert 'board === "index"' not in href
    assert 'megaRow("sentiment", boardOverviewHref("index"' in nav
    assert "boardOverviewHref(\"index\")" in nav.split("function dataHubHref", 1)[1].split(
        "function sentimentTabHref", 1
    )[0]
    sub = nav.split("function renderSentimentSubtabs", 1)[1].split(
        "function renderOptionsSubtabs", 1
    )[0]
    overview_branch, market_branch = sub.split("return;", 1)
    assert 't("tabs.overview")' not in overview_branch
    assert "SENTIMENT_BOARDS.map" in overview_branch
    assert 't("tabs.overview")' not in market_branch
    assert "sortBoardMarkets(" in market_branch

    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    hidden = state.split("export const BOARD_TAB_HIDDEN_MARKETS", 1)[1].split("]);", 1)[0]
    assert "cn_50etf_qvix" in hidden
    assert "cn_300etf_qvix" in hidden
    assert "us_vix_vvix" not in hidden
    assert "ADMIN_HIGHLIGHT_MARKETS" in state
    assert "DATA_GAP_MARKETS" in state
    gap = state.split("export const DATA_GAP_MARKETS", 1)[1].split("]);", 1)[0]
    assert "us_hyg_vxhyg" in gap
    assert "OVERVIEW_BOARD_ORDER" in state
    overview_order = state.split("export const OVERVIEW_BOARD_ORDER", 1)[1].split("};", 1)[0]
    assert "us_smh_vxsmh" in overview_order
    assert overview_order.index("us_smh_vxsmh") < overview_order.index("jp_n225_jniv")
    assert overview_order.index("us_yinn_vhscei") < overview_order.index("us_mstr_bitvx")
    assert overview_order.index("us_mstr_bitvx") < overview_order.index("us_aapl_vxapl")
    assert overview_order.index("us_ibit_bitvx") < overview_order.index("us_gld_gvz")

    home = (JS_DIR / "home.js").read_text(encoding="utf-8")
    assert "pill-admin-highlight" in home
    assert "pill-data-gap" in home
    assert "ADMIN_HIGHLIGHT_MARKETS" in home
    assert "DATA_GAP_MARKETS" in home

    styles_text = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "#f59e0b" in styles_text
    highlight = styles_text.split(".pill-admin-highlight", 1)[1].split("}", 1)[0]
    assert "1px" in highlight
    assert "#f59e0b" in highlight

    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    assert 'renderBoardOverview(route.board || "")' in app
    assert 'location.replace("#/m/b/index")' in app

    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    detail = risk.split("export function marketDetailChartsHtml", 1)[1].split(
        "export function bindMarketDetailCharts", 1
    )[0]
    vol_toolbar = detail.split('id="chart-v"', 1)[0]
    price_toolbar = detail.split('id="chart-v"', 1)[1].split('id="chart-u"', 1)[0]
    assert "showOverlay: false" in vol_toolbar
    assert "showOverlay: true" in price_toolbar
    series = risk.split("export async function loadSeries", 1)[1]
    vcall = re.search(r"renderCandles\(\s*vChart[\s\S]*?\);", series)
    ucall = re.search(r"renderCandles\(\s*uChart[\s\S]*?\);", series)
    assert vcall and ucall
    assert ", null," in vcall.group(0)
    assert ", extra," in ucall.group(0)
    assert "mstrClose" not in ucall.group(0)
    assert "mstr_close" not in series

    css = (WEB / "styles.css").read_bytes()
    assert b".sentiment-board-section" in css
    block = css.split(b".sentiment-board-section", 1)[1].split(b"}", 1)[0]
    assert b"scroll-margin-top" in block


def test_options_price_only_footnote_branch():
    """Yahoo-only series should annotate the price footnote, not chipMissing."""
    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    load_opt = options.split("export async function loadOptionsSeries()", 1)[1].split("function resizeOptCharts", 1)[0]
    assert 't("options.priceOnly")' in load_opt
    assert load_opt.index('footnote("fn-opt-price"') < load_opt.index('t("options.priceOnly")')
    assert 't("options.chipMissing")' not in load_opt.split('footnote("fn-opt-price"', 1)[1].split("refreshOptionCompare", 1)[0]


def test_hub_overview_cards_use_auto_fill():
    """Sentiment and options hub overview cards keep fixed track width via auto-fill."""
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "\n.hub-overview-cards {" in css
    block = css.split("\n.hub-overview-cards {", 1)[1].split("}", 1)[0]
    assert "auto-fill" in block
    assert "minmax(200px, 1fr)" in block
    assert css.index(".home-cards {") < css.index("\n.hub-overview-cards {")


def test_price_and_return_y_axis_log_toggle_contracts():
    """Price and strategy return charts have independent linear/log Y-axis toggles; hold shade is 0.08; admin border is #f59e0b."""
    for lang in LANGS:
        pack = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        assert pack["detail"]["axisLinear"]
        assert pack["detail"]["axisLog"]
    zh = json.loads((I18N / "zh-CN.json").read_text(encoding="utf-8"))
    assert zh["detail"]["axisLinear"] == "线性"
    assert zh["detail"]["axisLog"] == "对数"

    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'priceYScale: "linear"' in state
    assert 'returnYScale: "linear"' in state

    detail_board = (JS_DIR / "detailBoard.js").read_text(encoding="utf-8")
    assert "function toLog10(" in detail_board
    assert "function fmtLogPriceTick(" in detail_board
    assert '"rgba(37,99,235,0.28)", "rgba(37,99,235,0.035)"' in detail_board

    strategy_return = (JS_DIR / "strategyReturn.js").read_text(encoding="utf-8")
    assert 'id="return-y-scale-toggle"' in strategy_return
    assert "function toReturnPlotY(" in strategy_return
    assert "function fromReturnPlotY(" in strategy_return
    assert "Math.log10(equity)" in strategy_return
    assert "(10 ** n) - 1" in strategy_return

    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "rgba(128,128,128,0.08)" in risk
    assert "rgba(128,128,128,0.16)" not in risk
    assert "price-y-scale-toggle" in risk
    detail = risk.split("export function marketDetailChartsHtml", 1)[1].split(
        "export function bindMarketDetailCharts", 1
    )[0]
    vol_toolbar = detail.split('id="chart-v"', 1)[0]
    price_toolbar = detail.split('id="chart-v"', 1)[1].split('id="chart-u"', 1)[0]
    assert "yScale: true" not in vol_toolbar
    assert "yScale: true" in price_toolbar

    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    assert 'id="option-y-scale-toggle"' in options
    assert "yScale: true" in options
    assert 'yScale: appState.priceYScale === "log" ? "log" : "linear"' in options

    css = (WEB / "styles.css").read_text(encoding="utf-8")
    highlight = css.split(".pill-admin-highlight", 1)[1].split("}", 1)[0]
    assert "#f59e0b" in highlight
    assert "border-width: 1px" in highlight



