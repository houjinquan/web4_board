/** US equity options tab: price K + OAS History + strategy returns. */
import {
  DEFAULT_OPTION_TICKER, appState, hub, saveSessionUi,
} from "./state.js";
import {
  t, api, parseHash, syncStickyOffsets, scrollActiveSubtabIntoView,
  fmtNum, fmtPct,
} from "./core.js";
import {
  chartTheme, fmtChartValue, fmtCompactNumber, tooltipCommon, tooltipSeriesValue,
  axisCommon, chartGrid, ensureChart, detailInsideDataZoom, bindDetailZoomLink,
  showDetailRange, rangeZoomForSeries, bindDetailCursorPin, clearDetailCursorPin, resetDetailZoom, footnote,
  resizeDetailCharts,
} from "./charts.js";
import {
  donchianChannelSeries, volumeSma, hasEffectiveVolume, closeChangePct, rangePillsHtml,
  formatCloseWithChange, boldTipLabel, tipChild,   formatPStateLine, formatMove5dLine,
  formatPPulseLine, formatWLine,
} from "./risk.js";
import {
  klineModeLabel, strategyReturnSectionHtml, windowSliceDates, paintStrategyReturn,
  optionReturnColumns, channelReturnColumns, marketReturnColumns,
  formatOptionTrade, formatMarketTrade,
} from "./strategyReturn.js";
import {
  BUY_HOLD_ID,
  OPTION_STRATEGY_IDS,
  beginCompareRequest,
  handoffReturnOverlay,
  isCompareCurrent,
} from "./returnOverlay.js";
import {
  oasHistorySectionHtml, bindOasHistoryControls, loadAndPaintOasHistory, oasGateLines,
} from "./oasHistory.js";

const OPT_CHART_IDS = ["opt-chart-price", "opt-chart-oas"];

const FEATURE_KEYS = [
  "VolPCR",
  "OIPCR",
  "OI_Vol_Div5_Rel",
  "OIPCR_JumpPct",
  "Vol_OI_GapPct",
  "PCRAbs_L1",
  "Ret20",
  "DownDays5",
  "DistFrom20HighPct",
  "BothOI_UpDays5",
  "CallOI_UpDays3",
  "CallOI_ChgMean3",
];

function volumeBarColor(th, ohlc, available, i) {
  if (available && ohlc?.close && ohlc?.open
      && ohlc.close[i] != null && ohlc.open[i] != null) {
    return Number(ohlc.close[i]) >= Number(ohlc.open[i]) ? th.up : th.down;
  }
  const closes = ohlc?.close || [];
  const pct = closeChangePct(closes, i);
  if (pct == null) return th.muted;
  return pct >= 0 ? th.up : th.down;
}

function candleYForIndex(ohlc, available) {
  return (idx, side) => {
    if (available && ohlc) {
      if (side === "long" || side === "buy" || side === "wait") {
        const prefer = ohlc.low?.[idx];
        if (prefer != null && Number.isFinite(Number(prefer))) return prefer;
      } else if (side === "short" || side === "sell") {
        const prefer = ohlc.high?.[idx];
        if (prefer != null && Number.isFinite(Number(prefer))) return prefer;
      }
    }
    return ohlc?.close?.[idx];
  };
}

export function optionMarkerPoints(dates, yForIndex, markers, th) {
  const waitColor = th.muted || "#9ca3af";
    const arrowOffset = 10;
  return (markers || []).map((m) => {
    const idx = dates.indexOf(m.date);
    if (idx < 0) return null;
    const side = m.side;
    const y = yForIndex(idx, side);
    if (y == null || !Number.isFinite(Number(y))) return null;
    if (side === "wait") {
      return {
        name: "wait",
        date: m.date,
        coord: [m.date, y],
        symbol: "diamond",
        symbolSize: 8,
        symbolOffset: [0, arrowOffset],
        itemStyle: { color: waitColor, borderColor: waitColor },
        label: { show: false },
      };
    }
    const isLong = side === "long" || side === "buy";
    return {
      name: isLong ? "long" : "short",
      date: m.date,
      coord: [m.date, y],
      symbol: "path://M4 0 L8 6 L5.2 6 L5.2 20 L2.8 20 L2.8 6 L0 6 Z",
      symbolSize: [10, 14],
      symbolOffset: isLong ? [0, arrowOffset] : [0, -arrowOffset],
      symbolRotate: isLong ? 0 : 180,
      itemStyle: { color: isLong ? th.signalLong : th.signalShort },
      label: { show: false },
    };
  }).filter(Boolean);
}

function optionMarkExtras(dates, yForIndex, markers, th) {
  return {
    markPoint: {
      z: 8,
      label: { show: false },
      tooltip: { show: false },
      data: optionMarkerPoints(dates, yForIndex, markers, th),
    },
  };
}

function featureNumber(daily, key, i) {
  const raw = daily?.[key]?.[i];
  if (raw == null || raw === "") return null;
  const n = Number(raw);
  return Number.isNaN(n) ? null : n;
}

/** Percent-points already scaled. Positive green, negative red, zero muted. */
function coloredPctPoints(points, th) {
  if (points == null || Number.isNaN(Number(points))) return "—";
  const n = Number(points);
  const text = `${n > 0 ? "+" : ""}${n.toFixed(1)}%`;
  let color = th?.muted || "";
  if (n > 0) color = th?.up || color;
  else if (n < 0) color = th?.down || color;
  if (!color) return text;
  return `<span style="color:${color}">${text}</span>`;
}

const REASON_PREFIXES = [
  "做多偏好·恐慌：",
  "做空偏好·派发：",
  "观望等波动·压缩：",
];
const REASON_SUFFIXES = [
  "，恐慌抛压后易反弹",
  "，主力派发特征",
  "，跳升式派发",
  "，持续派发",
  "，等待方向选择",
];

/** Cached reason_cn still carries labels the narrative line already shows. */
function shortReason(reason) {
  if (!reason) return "—";
  let text = String(reason);
  for (const prefix of REASON_PREFIXES) {
    if (text.startsWith(prefix)) text = text.slice(prefix.length);
  }
  for (const suffix of REASON_SUFFIXES) {
    if (text.endsWith(suffix)) text = text.slice(0, -suffix.length);
  }
  return text || "—";
}

/** Drop redundant family names: distribution:div → div, panic:true → panic. */
function shortPatternLabel(patterns) {
  if (!patterns) return "—";
  return String(patterns).split(",").map((part) => {
    const raw = part.trim();
    const colon = raw.indexOf(":");
    if (colon < 0) return raw;
    const name = raw.slice(0, colon);
    const variant = raw.slice(colon + 1);
    if (name === "distribution") return variant || name;
    if (name === "panic" && variant === "true") return "panic";
    return raw;
  }).filter(Boolean).join(",");
}

function fmtPctile(value) {
  return value == null || Number.isNaN(Number(value)) ? "—" : fmtNum(Number(value), 1);
}

function pcrPairRow(pcrLabel, pcr, l1, l3) {
  return t("options.tip.pcrPair", {
    pcrLabel,
    pcr: pcr == null ? "—" : fmtNum(pcr, 2),
    l1: fmtPctile(l1),
    l3: fmtPctile(l3),
  });
}

function windowPair(key, l1, l3) {
  return t(key, { l1: fmtPctile(l1), l3: fmtPctile(l3) });
}

/** Range has no price_coil in the options cache; do not invent a coil reading. */
function optionPriceStateLine(state, days) {
  if (state === "range") {
    const hasDays = days != null && !Number.isNaN(Number(days));
    const body = hasDays
      ? t("p_v_link.pcl.stateWithDays", {
        state: "range",
        days: t("p_v_link.pcl.pStateDays", { n: Number(days) }),
      })
      : "range";
    return t("p_v_link.pcl.pStateLine", { body });
  }
  return formatPStateLine(state, null, days);
}

/** Board P rows for the V2 price gates, on every hovered bar. */
function optionPriceGeometryRows(daily, i) {
  const narrative = daily.narrative?.[i] || "none";
  return [
    boldTipLabel(t("p_v_link.pcl.day", {
      narrative: t(`p_v_link.narrative.${narrative}`),
    })),
    boldTipLabel(optionPriceStateLine(
      daily.price_state?.[i],
      daily.price_state_days?.[i],
    )),
    tipChild(formatWLine(daily.w_pct?.[i])),
    tipChild(formatMove5dLine(daily.price_move_5d_atr?.[i])),
    tipChild(formatPPulseLine(
      daily.price_atr_up?.[i],
      daily.price_atr_down?.[i],
      null,
      null,
      null,
      null,
      null,
      null,
      null,
    )),
  ];
}

function oasProfile(profile) {
  return profile === "p_option_oas_ol" || profile === "p_option_oas_ls";
}

function formatOasTrade(key, row) {
  if (key === "narrative") return t(`options.oasNarrativeName.${row.narrative || "none"}`);
  return formatMarketTrade(key, row);
}

function optionFeatureFooter(date, daily, dates, th) {
  if (!daily || !dates?.length) return "";
  const i = dates.indexOf(date);
  if (i < 0) return "";
  const rows = [];
  const profile = appState.optionStrategyProfile || "p_option_link_v1";
  if (oasProfile(profile)) {
    const targetKey = profile === "p_option_oas_ls" ? "target_ls" : "target_ol";
    return oasGateLines(daily.oas_gates, i, th, { targetKey }).join("<br/>");
  }
  const strat = daily[profile] || (daily.signal ? daily : {});
  const signal = strat.signal?.[i];
  const patterns = strat.patterns?.[i];
  const score = strat.score?.[i];
  const reason = strat.reason_cn?.[i];
  const scoreText = score == null || score === "" || Number.isNaN(Number(score))
    ? "—"
    : fmtNum(Number(score), 1);
  rows.push(t("options.tip.narrative", {
    signal: signal || "—",
    pattern: shortPatternLabel(patterns),
    score: scoreText,
    reason: shortReason(reason),
  }));
  rows.push(...optionPriceGeometryRows(daily, i));
  for (const key of FEATURE_KEYS) {
    if (key === "VolPCR") {
      rows.push(pcrPairRow(
        t("options.tip.volPcr"),
        featureNumber(daily, "VolPCR", i),
        featureNumber(daily, "VolPCR_L1", i),
        featureNumber(daily, "VolPCR_L3", i),
      ));
      rows.push(windowPair(
        "options.tip.volMedWindow",
        featureNumber(daily, "VolMed5_L1", i),
        featureNumber(daily, "VolMed5_L3", i),
      ));
      continue;
    }
    if (key === "OIPCR") {
      rows.push(pcrPairRow(
        t("options.tip.oiPcr"),
        featureNumber(daily, "OIPCR", i),
        featureNumber(daily, "OIMed5_L1", i),
        featureNumber(daily, "OIMed5_L3", i),
      ));
      continue;
    }
    if (key === "PCRAbs_L1") {
      rows.push(windowPair(
        "options.tip.pcrAbsWindow",
        featureNumber(daily, "PCRAbs_L1", i),
        featureNumber(daily, "PCRAbs_L3", i),
      ));
      continue;
    }
    if (key === "DistFrom20HighPct") {
      continue;
    }
    if (key === "Ret20") {
      const ret = featureNumber(daily, "Ret20", i);
      const dist = featureNumber(daily, "DistFrom20HighPct", i);
      rows.push(t("options.tip.ret20Line", {
        ret: coloredPctPoints(ret == null ? null : ret * 100, th),
        dist: coloredPctPoints(dist, th),
      }));
      continue;
    }
    const label = t(`options.feat.${key}`);
    let raw = daily[key]?.[i];
    let display;
    if (raw == null || raw === "") {
      display = "—";
    } else if (key === "OI_Vol_Div5_Rel" || key === "OIPCR_JumpPct" || key === "Vol_OI_GapPct") {
      display = fmtPct(Number(raw) * 100);
    } else if (key.endsWith("Pctile") || key === "CallOI_ChgMean3") {
      display = fmtNum(Number(raw), 1);
    } else if (
      key === "DownDays5"
      || key === "BothOI_UpDays5"
      || key === "CallOI_UpDays3"
    ) {
      display = fmtNum(Number(raw), 0);
    } else {
      display = fmtNum(Number(raw), 3);
    }
    rows.push(`${label}: ${display}`);
  }
  return rows.join("<br/>");
}

function optionAxisTooltip(th, dates, daily, seriesFormatter) {
  const cfg = tooltipCommon(th);
  cfg.formatter = (params) => {
    const list = Array.isArray(params) ? params : [params];
    const date = list[0]?.axisValueLabel || list[0]?.axisValue || "";
    const rows = [date];
    if (seriesFormatter) {
      const extra = seriesFormatter(list, date);
      if (extra) rows.push(...(Array.isArray(extra) ? extra : [extra]));
    } else {
      list.forEach((p) => {
        if (p.seriesType === "candlestick") return;
        if (p.componentType === "markPoint") return;
        const name = p.seriesName || "";
        if (!name) return;
        rows.push(`${p.marker} ${name}&nbsp;&nbsp;<b>${tooltipSeriesValue(p)}</b>`);
      });
    }
    const footer = optionFeatureFooter(date, daily, dates, th);
    if (footer) rows.push(footer);
    return rows.join("<br/>");
  };
  return cfg;
}

function candleSeriesFormatter(th, ohlc, closes) {
  return (list, date) => {
    const idx = list[0]?.dataIndex;
    const close = closes?.[idx];
    const pct = closeChangePct(closes || [], idx);
    const rows = [];
    if (close != null) {
      rows.push(formatCloseWithChange(
        `${t("options.tip.close")}：`,
        `<b>${fmtNum(Number(close), 2)}</b>`,
        pct,
        th,
      ));
    }
    return rows;
  };
}

function syncOptRangePillsUI() {
  document.querySelectorAll(".options-panel .range-pills button[data-range]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.range === appState.selectedRange);
  });
}

function bindOptRangePills() {
  syncOptRangePillsUI();
  document.querySelectorAll(".options-panel .range-pills button[data-range]").forEach((btn) => {
    btn.onclick = () => {
      if (btn.dataset.range === appState.selectedRange) {
        resetDetailZoom(appState.detailChartTrio);
        return;
      }
      appState.selectedRange = btn.dataset.range;
      saveSessionUi();
      syncOptRangePillsUI();
      if (appState.optionsSeriesFull && appState.optionsSeriesCache) {
        showDetailRange(
          appState.detailChartTrio,
          appState.optionsSeriesCache.dates,
          appState.optionsSeriesCache.range_windows,
          appState.selectedRange,
        );
        refreshOptionCompare(appState.optionsSeriesCache);
        return;
      }
      appState.detailZoom = { start: 0, end: 100 };
      loadOptionsSeries();
    };
  });
}

export function syncOptionStrategySelectUI() {
  const profile = appState.optionStrategyProfile || "p_option_link_v1";
  document.querySelectorAll(".option-strategy-select").forEach((sel) => {
    sel.value = profile;
  });
}

export function bindOptionStrategySelect() {
  syncOptionStrategySelectUI();
  document.querySelectorAll(".option-strategy-select").forEach((sel) => {
    sel.onchange = () => {
      const allowed = new Set(OPTION_STRATEGY_IDS);
      const previous = appState.optionStrategyProfile;
      const next = allowed.has(sel.value) ? sel.value : "p_option_link_v1";
      if (previous !== next && allowed.has(previous) && allowed.has(next)) {
        appState.returnOverlays = handoffReturnOverlay(appState.returnOverlays, previous, next);
      }
      appState.optionStrategyProfile = next;
      syncOptionStrategySelectUI();
      saveSessionUi();
      loadOptionsSeries();
    };
  });
}

function optionStrategySelectHtml() {
  return `<label class="toolbar-overlay">${t("options.strategyLabel")}
    <select class="option-strategy-select">
      <option value="p_option_link_v1">${t("options.pOptionLinkV1")}</option>
      <option value="p_option_link_v2">${t("options.pOptionLinkV2")}</option>
      <option value="p_option_oas_ol">${t("options.pOptionOasOl")}</option>
      <option value="p_option_oas_ls">${t("options.pOptionOasLs")}</option>
      <option value="donchian_mid">${t("detail.overlayDonchianMid")}</option>
      <option value="donchian_long">${t("detail.overlayDonchianLong")}</option>
      <option value="turtle_mid">${t("detail.overlayTurtleMid")}</option>
      <option value="turtle_long">${t("detail.overlayTurtleLong")}</option>
    </select></label>`;
}

function optionsToolbarHtml(title, { kline = false } = {}) {
  const mode = appState.optionKlineMode === "line" ? "line" : "candle";
  const toggle = kline
    ? `<button type="button" id="option-kline-mode-toggle" class="chart-toggle${mode === "line" ? " active" : ""}">${klineModeLabel(mode)}</button>`
    : "";
  const refresh = `<button type="button" id="option-price-refresh" class="chart-refresh">${t("refresh.priceButton")}</button>`;
  return `<div class="chart-toolbar">${rangePillsHtml()}<div class="chart-toolbar-title">${title}</div>${optionStrategySelectHtml()}${toggle}${refresh}</div>`;
}

export function renderOptionsBoard(ticker) {
  const focus = (ticker || DEFAULT_OPTION_TICKER).toUpperCase();
  const app = document.getElementById("app");
  if (!app) return;
  app.innerHTML = `
    <section class="board-panel options-panel">
      <div class="detail-inline">
        <section class="chart-section wide-charts">
          <div class="chart-wrap">
            ${optionsToolbarHtml(t("options.chartPrice", { ticker: focus }), { kline: true })}
            <div id="opt-chart-price" class="chart kline detail-primary"></div>
          </div>
          <p class="footnote" id="fn-opt-price"></p>
          ${oasHistorySectionHtml()}
          ${strategyReturnSectionHtml({
            leading: rangePillsHtml(),
            trailing: optionStrategySelectHtml(),
          })}
        </section>
      </div>
    </section>`;
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
  bindOptRangePills();
  bindOptionStrategySelect();
  bindOptionKlineToggle();
  bindOptionPriceRefresh();
  bindOasHistoryControls(() => {
    loadAndPaintOasHistory(appState.optionsFocusTicker || focus);
  });
  loadOptionsSeries();
}

function bindOptionPriceRefresh() {
  const btn = document.getElementById("option-price-refresh");
  if (!btn) return;
  btn.onclick = () => hub.startOptionsPricesRefresh(
    appState.optionsFocusTicker || DEFAULT_OPTION_TICKER,
    { force: true },
  );
}

function bindOptionKlineToggle() {
  const btn = document.getElementById("option-kline-mode-toggle");
  if (!btn) return;
  btn.onclick = () => {
    appState.optionKlineMode = appState.optionKlineMode === "line" ? "candle" : "line";
    saveSessionUi();
    btn.textContent = klineModeLabel(appState.optionKlineMode);
    btn.classList.toggle("active", appState.optionKlineMode === "line");
    loadOptionsSeries();
  };
}

let optionCompareRows = null;

function optionOverlayLabels() {
  return {
    p_option_link_v1: t("options.pOptionLinkV1"),
    p_option_link_v2: t("options.pOptionLinkV2"),
    p_option_oas_ol: t("options.pOptionOasOl"),
    p_option_oas_ls: t("options.pOptionOasLs"),
    donchian_mid: t("detail.overlayDonchianMid"),
    donchian_long: t("detail.overlayDonchianLong"),
    turtle_mid: t("detail.overlayTurtleMid"),
    turtle_long: t("detail.overlayTurtleLong"),
    [BUY_HOLD_ID]: t("returns.buyHoldCurve"),
  };
}

function optionComparePeers() {
  const focus = (appState.optionsFocusTicker || DEFAULT_OPTION_TICKER).toUpperCase();
  return (appState.optionsSummaryCache?.tickers || []).map((id) => ({
    id,
    name: id,
    href: `#/options/${id}`,
    active: id.toUpperCase() === focus,
  }));
}

function paintOptionStrategyReturn(series) {
  const s = series || appState.optionsSeriesCache;
  const profile = appState.optionStrategyProfile || "p_option_link_v1";
  const packsById = {};
  for (const id of OPTION_STRATEGY_IDS) {
    packsById[id] = s?.strategy_windows?.[id]?.[appState.selectedRange] || null;
  }
  const oas = oasProfile(profile);
  const channel = profile.startsWith("donchian_") || profile.startsWith("turtle_");
  const channelBook = channel
    ? ((profile.endsWith("_long") ? s?.[profile.startsWith("turtle_") ? "turtle" : "donchian"]?.long : s?.[profile.startsWith("turtle_") ? "turtle" : "donchian"]?.mid) || s?.strategy_chart || {})
    : null;
  const rawMarkers = s?.markers;
  const markers = channelBook
    ? (channelBook.markers || channelBook.fills || [])
    : Array.isArray(rawMarkers)
      ? rawMarkers
      : (rawMarkers?.[profile] || []);
  const labels = optionOverlayLabels();
  paintStrategyReturn({
    title: t("returns.title"),
    pack: packsById[profile],
    dates: s ? windowSliceDates(s.dates, s.range_windows, appState.selectedRange) : [],
    columns: channel ? channelReturnColumns() : oas ? marketReturnColumns() : optionReturnColumns(),
    formatCell: channel ? formatMarketTrade : oas ? formatOasTrade : formatOptionTrade,
    markers,
    primaryId: profile,
    primaryLabel: labels[profile] || profile,
    familyIds: OPTION_STRATEGY_IDS,
    overlayLabels: labels,
    packsById,
    compareRows: optionCompareRows || optionComparePeers().map((row) => ({ ...row, metrics: null })),
    onOverlaysChange: (next) => {
      appState.returnOverlays = next;
      saveSessionUi();
      paintOptionStrategyReturn(appState.optionsSeriesCache);
    },
  });
}

async function refreshOptionCompare(series) {
  const s = series || appState.optionsSeriesCache;
  const profile = appState.optionStrategyProfile || "p_option_link_v1";
  if (!s) {
    beginCompareRequest();
    optionCompareRows = null;
    paintOptionStrategyReturn(s);
    return;
  }
  const token = beginCompareRequest();
  const peers = optionComparePeers();
  optionCompareRows = peers.map((row) => ({ ...row, metrics: null }));
  paintOptionStrategyReturn(s);
  try {
    const body = await api(
      `/api/options/strategy-returns?profile=${encodeURIComponent(profile)}&range=${encodeURIComponent(appState.selectedRange)}`,
    );
    if (!isCompareCurrent(token)) return;
    const byId = new Map((body.rows || []).map((row) => [row.id, row.metrics]));
    optionCompareRows = peers.map((row) => ({
      ...row,
      metrics: byId.has(row.id) ? byId.get(row.id) : null,
    }));
    paintOptionStrategyReturn(s);
  } catch {
    if (!isCompareCurrent(token)) return;
  }
}

export async function loadOptionsSeries() {
  beginCompareRequest();
  clearDetailCursorPin();
  syncOptionStrategySelectUI();
  const route = parseHash();
  const ticker = (route.ticker || appState.optionsFocusTicker || DEFAULT_OPTION_TICKER).toUpperCase();
  appState.optionsFocusTicker = ticker;
  let s;
  const cached = appState.optionsSeriesCache;
  try {
    if (cached && cached.ticker === ticker && cached.range === "ALL") {
      s = cached;
    } else {
      try {
        s = await api(`/api/options/${ticker}?range=ALL`);
      } catch (err) {
        s = await api(`/api/options/${ticker}?range=${encodeURIComponent(appState.selectedRange)}`);
      }
      if (s.range === "ALL") appState.optionsSeriesCache = s;
      else appState.optionsSeriesCache = null;
    }
  } catch (err) {
    console.error(err);
    appState.optionsSeriesCache = null;
    paintOptionStrategyReturn(null);
    const meta = document.getElementById("page-meta");
    if (meta) meta.textContent = t("options.errorMissing");
    loadAndPaintOasHistory(ticker);
    return;
  }
  if (s.missing) {
    ["fn-opt-price", "fn-opt-oi", "fn-opt-vol"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.textContent = t("options.chipMissing");
    });
  }

  const profile = appState.optionStrategyProfile || "p_option_link_v1";
  const dates = s.dates || [];
  const ohlc = s.ohlc || {};
  const available = !!s.ohlc_available;
  const volume = s.volume || [];
  const daily = s.daily || {};
  const channelFamily = profile.startsWith("turtle_")
    ? "turtle"
    : profile.startsWith("donchian_")
      ? "donchian"
      : "";
  const channelBook = channelFamily
    ? ((profile === "turtle_mid" || profile === "donchian_mid"
      ? s[channelFamily]?.mid
      : s[channelFamily]?.long) || s.strategy_chart || {})
    : null;
  const rawMarkers = s.markers;
  const markers = channelBook
    ? (channelBook.markers || channelBook.fills || [])
    : Array.isArray(rawMarkers)
      ? rawMarkers
      : (rawMarkers?.[profile] || []);
  const th = chartTheme();
  const extra = channelFamily
    ? { chartKind: channelFamily, strategy_chart: channelBook, strategyChart: channelBook }
    : {
      daily: {
        donchian_upper: s.donchian_upper,
        donchian_lower: s.donchian_lower,
      },
    };

  const price = ensureChart("opt-chart-price");

  appState.optionsSeriesFull = s.range === "ALL";
  if (appState.optionsSeriesFull) {
    rangeZoomForSeries(dates, s.range_windows, appState.selectedRange);
  } else {
    appState.detailRangeWindow = { start: 0, end: 100 };
  }

  const optionMissing = s.option_missing || [];
  paintPriceChart(price, dates, ohlc, available, volume, markers, daily, extra, th, ticker, optionMissing);

  footnote("fn-opt-price", s.source, s.as_of, !available);
  const priceOnly = available
    && Array.isArray(optionMissing)
    && optionMissing.length > 0
    && optionMissing.every(Boolean);
  if (priceOnly) {
    const el = document.getElementById("fn-opt-price");
    if (el) el.textContent = `${el.textContent} · ${t("options.priceOnly")}`;
  }
  refreshOptionCompare(s);
  loadAndPaintOasHistory(ticker);

  const trio = [price].filter(Boolean);
  appState.detailChartTrio = trio;
  bindDetailZoomLink(trio);
  bindDetailCursorPin({ charts: trio, dates });
  requestAnimationFrame(() => {
    resizeOptCharts();
  });
}

function resizeOptCharts() {
  OPT_CHART_IDS.forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const inst = window.echarts?.getInstanceByDom?.(el);
    if (inst) inst.resize();
  });
  resizeDetailCharts();
}

function paintPriceChart(chart, dates, ohlc, available, volume, markers, daily, extra, th, ticker, optionMissing) {
  if (!chart) return;
  const asCandle = appState.optionKlineMode !== "line" && available;
  const marks = optionMarkExtras(dates, candleYForIndex(ohlc, asCandle), markers, th);
  const showVol = hasEffectiveVolume(volume);
  const name = ticker;
  const missing = optionMissing || [];
  const candleData = asCandle
    ? dates.map((_, i) => {
        const row = [ohlc.open?.[i], ohlc.close?.[i], ohlc.low?.[i], ohlc.high?.[i]];
        if (!missing[i]) return row;
        const gray = "#8a8a8a";
        return {
          value: row,
          itemStyle: { color: gray, color0: gray, borderColor: gray, borderColor0: gray },
        };
      })
    : (ohlc.close || []);
  const donchian = donchianChannelSeries(dates, extra, th);
  const mainSeries = asCandle
    ? {
        name,
        type: "candlestick",
        data: candleData,
        itemStyle: {
          color: th.up,
          color0: "transparent",
          borderColor: th.up,
          borderColor0: th.down,
          borderWidth: 1.5,
        },
        z: 4,
        ...marks,
      }
    : {
        name,
        type: "line",
        data: candleData,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
        z: 4,
        ...marks,
      };
  const legendVol = t("detail.legendVolume");
  const legendMa10 = t("detail.legendVolumeMa10");
  const legendMa20 = t("detail.legendVolumeMa20");
  const volumeSeries = showVol
    ? [
        {
          name: legendVol,
          type: "bar",
          xAxisIndex: 1,
          yAxisIndex: 1,
          data: dates.map((_, i) => {
            const v = volume[i];
            if (v == null || !(Number(v) > 0)) return null;
            return { value: v, itemStyle: { color: volumeBarColor(th, ohlc, available, i) } };
          }),
        },
        {
          name: legendMa10,
          type: "line",
          xAxisIndex: 1,
          yAxisIndex: 1,
          data: volumeSma(volume, 10),
          showSymbol: false,
          lineStyle: { color: th.lineSecondary, width: th.lineWidthSecondary },
          itemStyle: { color: th.lineSecondary },
        },
        {
          name: legendMa20,
          type: "line",
          xAxisIndex: 1,
          yAxisIndex: 1,
          data: volumeSma(volume, 20),
          showSymbol: false,
          lineStyle: { color: th.lineTertiary, width: th.lineWidthTertiary },
          itemStyle: { color: th.lineTertiary },
        },
      ]
    : [];
  // Overlay markers only; omit volume subplot series from legend.
  const legendData = [];
  if (extra?.chartKind === "turtle") {
    legendData.push(t("detail.legendEntry"), t("detail.legendExit"), t("detail.legendStop"));
  } else if (donchian.length) legendData.push(t("detail.legendDonchian"));
  const plotTop = legendData.length ? 36 : 22;
  chart.setOption({
    backgroundColor: th.chartBg,
    legend: legendData.length
      ? { data: legendData, top: 8, textStyle: { color: th.text, fontSize: 11 } }
      : undefined,
    tooltip: optionAxisTooltip(th, dates, daily, candleSeriesFormatter(th, ohlc, ohlc.close || [])),
    dataZoom: detailInsideDataZoom(showVol ? [0, 1] : 0, appState.detailRangeWindow),
    xAxis: showVol
      ? [
          { type: "category", data: dates, gridIndex: 0, ...axisCommon(), splitLine: { show: false }, axisLabel: { show: false } },
          { type: "category", data: dates, gridIndex: 1, ...axisCommon(), splitLine: { show: false } },
        ]
      : { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: showVol
      ? [
          { type: "value", scale: true, gridIndex: 0, ...axisCommon() },
          {
            type: "value",
            scale: true,
            gridIndex: 1,
            splitNumber: 2,
            ...axisCommon(),
            axisLabel: { color: th.axis, fontSize: 11, formatter: (v) => fmtCompactNumber(v) },
          },
        ]
      : { type: "value", scale: true, ...axisCommon() },
    grid: showVol
      ? [
          { top: plotTop, left: 56, right: 56, height: "56%" },
          { top: "74%", left: 56, right: 56, height: "18%" },
        ]
      : { ...chartGrid(), top: plotTop },
    axisPointer: showVol ? { link: [{ xAxisIndex: [0, 1] }] } : undefined,
    series: [...donchian, mainSeries, ...volumeSeries],
  }, { notMerge: true });
}

hub.loadOptionsSeries = loadOptionsSeries;
