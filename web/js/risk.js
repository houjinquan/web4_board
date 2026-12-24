/** Volatility board, market detail, candles, strategy overlays. */
import {
  RANGES, DEFAULT_MARKET_ID, appState, saveSessionUi,
} from "./state.js";
import {
  t, tm, api, fmtNum, fmtPct, signedClass, parseHash,
  isCnMarginMarket, syncStickyOffsets, scrollActiveSubtabIntoView,
  marketShortName, marketUnderlyingChartTitle, marketBoard, defaultMarketForBoard,
  termTenorLabel,
} from "./core.js";
import {
  disposeCharts, chartTheme, fmtChartValue, tooltipCommon,
  axisCommon, chartGrid, fitLegendRowWithHint, registerLegendFit, hintSeriesStub,
  bindLegendHintLock, resizeDetailCharts, footnote, ensureChart, getChart,
  detailInsideDataZoom, bindDetailZoomLink, resetDetailZoom,
  showDetailRange, bindDetailCursorPin, clearDetailCursorPin,
} from "./charts.js";
import {
  klineModeLabel, yScaleLabel, strategyReturnSectionHtml, windowSliceDates, paintStrategyReturn,
  marketReturnColumns, formatMarketTrade,
} from "./strategyReturn.js";
import {
  BUY_HOLD_ID,
  MARKET_STRATEGY_IDS,
  beginCompareRequest,
  handoffReturnOverlay,
  isCompareCurrent,
  marketStrategyIds,
} from "./returnOverlay.js";
import {
  closeChangePct,
  tipChild,
  formatCloseWithChange,
  strategyPclHtml,
} from "./pvLinkTooltip.js";
import {
  isTermMarket,
  termHeroHtml,
  fmtTermPctNum,
  renderTermRatioChart,
} from "./termBoard.js";
import { fetchMarketSeriesAll } from "./marketCache.js";
import {
  candleOhlc,
  paintDetailCandles,
  fetchAllSeries,
  applySeriesZoom,
  refreshDetailCompare,
  rangePillsHtml,
} from "./detailBoard.js";

const echarts = window.echarts;

export function windowPct(d, key) {
  if (key === "10Y") return d.vol_percentile == null ? null : Number(d.vol_percentile);
  if (key === "5Y") return d.vol_percentile_5y == null ? null : Number(d.vol_percentile_5y);
  const s = d.stats_by_window?.[key];
  return s?.vol_percentile == null ? null : Number(s.vol_percentile);
}

export function heroMetricHtml(label, valueHtml, valueClass = "", dataPct = "") {
  const valCls = valueClass ? ` ${valueClass}` : "";
  const inner = `<span class="label">${label}</span><span class="value${valCls}">${valueHtml}</span>`;
  if (dataPct) {
    return `<button type="button" class="hero-metric" data-hero-pct="${dataPct}">${inner}</button>`;
  }
  return `<div class="hero-metric">${inner}</div>`;
}

export function applyHeroPctWindow(d, key, { reload = false } = {}) {
  if (!RANGES.includes(key)) return;
  const rangeChanged = key !== appState.selectedRange;
  appState.selectedRange = key;
  if (rangeChanged && !appState.seriesFull) {
    appState.detailZoom = { start: 0, end: 100 };
  }
  saveSessionUi();
  const stats = d.stats_by_window?.[key];
  const volMin = stats?.vol_min == null ? null : Number(stats.vol_min);
  const volMax = stats?.vol_max == null ? null : Number(stats.vol_max);
  const volNow = d.vol_last == null ? null : Number(d.vol_last);
  const needle = document.querySelector(".vol-gauge-needle");
  const centerEl = document.querySelector(".vol-gauge-center");

  // 指针旋转基于所选窗口的“最小-最大值”区间，而不是 0-100 的分位刻度。
  const relPct = (
    volMin == null || volMax == null || volNow == null || !Number.isFinite(volMin) || !Number.isFinite(volMax) || !Number.isFinite(volNow)
      ? null
      : volMax === volMin
        ? 50
        : (volNow - volMin) / (volMax - volMin) * 100.0
  );
  const anglePct = relPct == null || Number.isNaN(relPct) ? null : Math.max(0, Math.min(100, relPct));

  if (needle) {
    const angle = anglePct == null ? -90 : -90 + anglePct * 1.8;
    needle.setAttribute("transform", `rotate(${angle} 130 128)`);
    needle.style.opacity = anglePct == null ? "0.28" : "1";
  }

  // 刻度文字显示为：所选窗口的最小/最大值（以及相对位置 30/70）。
  const tickEls = document.querySelectorAll(".vol-gauge-tick");
  if (tickEls && tickEls.length && volMin != null && volMax != null && Number.isFinite(volMin) && Number.isFinite(volMax) && volMax !== volMin) {
    const relToVal = (rel) => volMin + (volMax - volMin) * (rel / 100.0);
    tickEls.forEach((el) => {
      const rel = Number(el.dataset.rel);
      const v = relToVal(rel);
      el.textContent = Number.isFinite(v) ? fmtNum(v, 1) : "—";
    });
  }

  if (centerEl) {
    centerEl.textContent = volNow == null || Number.isNaN(volNow) ? "—" : fmtNum(volNow);
  }

  document.querySelectorAll("[data-hero-pct]").forEach((el) => {
    el.classList.toggle("active", el.dataset.heroPct === key);
  });
  syncRangePillsUI();
  if (reload) loadSeries();
}

function followSelectedRange(d, key) {
  const same = key === appState.selectedRange;
  if (same && appState.seriesFull) {
    resetDetailZoom(appState.detailChartTrio);
    return;
  }
  applyHeroPctWindow(d, key, { reload: !appState.seriesFull });
  if (appState.seriesFull) {
    showDetailRange(
      appState.detailChartTrio,
      appState.seriesDates,
      appState.seriesWindows,
      appState.selectedRange,
    );
    refreshMarketCompare();
  }
}

export function detailHeroHtml(d) {
  if (isTermMarket(d.id)) return termHeroHtml(d, { windowPct, heroMetricHtml });
  const chg5 = d.vol_change_5d;
  const ret1m = d.underlying_return_1m;
  const pctCell = (key) => {
    const v = windowPct(d, key);
    return heroMetricHtml(
      t("detail.windowPct", { window: t(`statsWindow.${key}`) }),
      v == null ? "—" : `${fmtNum(v, 1)}%`,
      "",
      key,
    );
  };
  return `
    <div class="detail-top detail-top-rich">
      <div class="hero-title-row">
        <h2>${t(`markets.${d.id}`)}</h2>
        <span class="hero-asof">${t("detail.heroAsOf", { time: d.as_of || "—" })}</span>
      </div>
      <div class="detail-hero-body hero-metrics-only">
        <div class="hero-metrics-panel">
          <div class="hero-metrics-grid">
            ${pctCell("1M")}
            ${pctCell("3M")}
            ${pctCell("6M")}
            ${pctCell("1Y")}
            ${pctCell("3Y")}
            ${pctCell("YTD")}
            ${pctCell("5Y")}
            ${pctCell("10Y")}
            ${heroMetricHtml(
              t("detail.change5d"),
              chg5 == null ? "—" : `${chg5 >= 0 ? "+" : ""}${fmtNum(chg5)}`,
              signedClass(chg5),
            )}
            ${heroMetricHtml(t("detail.return1m"), fmtPct(ret1m), signedClass(ret1m))}
          </div>
        </div>
      </div>
    </div>`;
}

export function renderRiskBoard(selectedMarketId) {
  /** 柱/表 → 合并后的市场子 tab → 宽折线图。总览只含当前情绪板。 */
  disposeCharts();
  const app = document.getElementById("app");
  const summaryMarkets = appState.summaryCache?.markets || [];
  const focusId = selectedMarketId || DEFAULT_MARKET_ID;
  const currentBoard = marketBoard(focusId);
  const markets = summaryMarkets.filter((m) => m.board === currentBoard);
  const fallbackId = defaultMarketForBoard(currentBoard);
  if (summaryMarkets.length && !markets.some((m) => m.id === focusId) && fallbackId !== focusId) {
    location.replace(`#/m/${fallbackId}`);
    return;
  }
  const detailBlock = marketDetailChartsHtml(focusId);

  app.innerHTML = `
    <section class="board-panel">
      <div class="wide-charts">${detailBlock}</div>
    </section>`;

  bindMarketDetailCharts(focusId);
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
}

export function marketDetailChartsHtml(marketId) {
  const d = appState.detailCache && appState.detailCache.id === marketId ? appState.detailCache : null;
  if (!d) {
    return `<p class="muted">${t("detail.loading")}</p>`;
  }
  const marginBlock = isCnMarginMarket(d.id) ? `
    <div class="chart-wrap">
      <div id="chart-margin" class="chart"></div>
    </div>
    <p class="footnote" id="fn-margin"></p>` : "";
  const isTerm = isTermMarket(d.id);
  const termRatioBlock = isTerm ? `
        <div class="chart-wrap">
          ${chartToolbarHtml({
            range: true,
            showOverlay: false,
            title: tm("detail.chartTermRatio"),
          })}
          <div id="chart-r" class="chart term-ratio"></div>
        </div>
        <p class="footnote" id="fn-r"></p>` : "";
  return `
    <div class="detail-inline">
      ${detailHeroHtml(d)}
      <section class="chart-section">
        <div class="chart-wrap">
          ${chartToolbarHtml({
            range: true,
            showOverlay: false,
            kline: true,
            title: tm(isTerm ? "detail.chartTermOverlayK" : "detail.chartVolK"),
          })}
          <div id="chart-v" class="chart kline detail-primary"></div>
        </div>
        <p class="footnote" id="fn-v"></p>
        ${termRatioBlock}
        <div class="chart-wrap">
          ${chartToolbarHtml({
            range: true,
            showOverlay: true,
            kline: true,
            yScale: true,
            title: marketUnderlyingChartTitle(d.id),
          })}
          <div id="chart-u" class="chart kline detail-primary"></div>
        </div>
        <p class="footnote" id="fn-u"></p>
        ${marginBlock}
        ${strategyReturnSectionHtml({
          leading: rangePillsHtml(),
          trailing: overlaySelectHtml(),
        })}
      </section>
    </div>`;
}

export function bindMarketDetailCharts(marketId) {
  if (!appState.detailCache || appState.detailCache.id !== marketId) return;
  bindOverlaySelects();
  bindRangePills();
  bindKlineModeToggle();
  bindPriceYScaleToggle();
  loadSeries();
}

function bindKlineModeToggle() {
  const buttons = [...document.querySelectorAll(".kline-mode-toggle")];
  buttons.forEach((btn) => {
    btn.onclick = () => {
      appState.klineMode = appState.klineMode === "line" ? "candle" : "line";
      saveSessionUi();
      buttons.forEach((item) => {
        item.textContent = klineModeLabel(appState.klineMode);
        item.classList.toggle("active", appState.klineMode === "line");
      });
      loadSeries();
    };
  });
}

function bindPriceYScaleToggle() {
  const buttons = [...document.querySelectorAll(".price-y-scale-toggle")];
  buttons.forEach((btn) => {
    btn.onclick = () => {
      appState.priceYScale = appState.priceYScale === "log" ? "linear" : "log";
      saveSessionUi();
      buttons.forEach((item) => {
        item.textContent = yScaleLabel(appState.priceYScale);
        item.classList.toggle("active", appState.priceYScale === "log");
      });
      loadSeries();
    };
  });
}

export function renderMarketDetail() {
  renderRiskBoard(appState.detailCache ? appState.detailCache.id : parseHash().id);
}

export function overlaySelectHtml() {
  return `<label class="toolbar-overlay">${t("detail.overlayLabel")}
    <select class="overlay-select">
      <option value="">${t("detail.overlayNone")}</option>
      <option value="p_v_link_ls">${t("detail.overlayPVLinkLs")}</option>
      <option value="p_v_link_ol">${t("detail.overlayPVLinkOl")}</option>
      ${marketStrategyIds(appState.detailCache?.id || parseHash().id).includes("b_v_link")
        ? `<option value="b_v_link">${t("detail.overlayBVLink")}</option>`
        : ""}
      <option value="p_v_link_os">${t("detail.overlayPVLinkOs")}</option>
    </select></label>`;
}

function klineToggleHtml() {
  const mode = appState.klineMode === "line" ? "line" : "candle";
  return `<button type="button" class="chart-toggle kline-mode-toggle${mode === "line" ? " active" : ""}">${klineModeLabel(mode)}</button>`;
}

function yScaleToggleHtml() {
  const scale = appState.priceYScale === "log" ? "log" : "linear";
  return `<button type="button" class="chart-toggle price-y-scale-toggle${scale === "log" ? " active" : ""}">${yScaleLabel(scale)}</button>`;
}

export function chartToolbarHtml({
  range = false,
  showOverlay = true,
  kline = false,
  yScale = false,
  title = "",
} = {}) {
  const pills = range ? rangePillsHtml() : "";
  const titleHtml = title
    ? `<div class="chart-toolbar-title">${title}</div>`
    : "";
  const ov = showOverlay ? overlaySelectHtml() : "";
  const toggle = kline ? klineToggleHtml() : "";
  const scaleToggle = yScale ? yScaleToggleHtml() : "";
  return `<div class="chart-toolbar">${pills}${titleHtml}${ov}${toggle}${scaleToggle}</div>`;
}

export function bindOverlaySelects() {
  document.querySelectorAll(".overlay-select").forEach((sel) => {
    sel.value = appState.overlay;
    sel.onchange = () => {
      const previous = appState.overlay;
      const next = sel.value;
      const strategyIds = new Set(marketStrategyIds(appState.detailCache?.id || parseHash().id));
      if (previous !== next && strategyIds.has(previous) && strategyIds.has(next)) {
        appState.returnOverlays = handoffReturnOverlay(appState.returnOverlays, previous, next);
      }
      appState.overlay = next;
      document.querySelectorAll(".overlay-select").forEach((s) => { s.value = appState.overlay; });
      saveSessionUi();
      loadSeries();
    };
  });
}

export function syncRangePillsUI() {
  document.querySelectorAll(".chart-toolbar .range-pills button[data-range]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.range === appState.selectedRange);
  });
}

export function bindRangePills() {
  syncRangePillsUI();
  document.querySelectorAll(".chart-toolbar .range-pills button[data-range]").forEach((btn) => {
    btn.onclick = () => {
      if (appState.detailCache) {
        followSelectedRange(appState.detailCache, btn.dataset.range);
      } else {
        appState.selectedRange = btn.dataset.range;
        appState.detailZoom = { start: 0, end: 100 };
        saveSessionUi();
        syncRangePillsUI();
        loadSeries();
      }
    };
  });
}

export function isStrategyOverlay(ov) {
  return ov === "b_v_link" || MARKET_STRATEGY_IDS.includes(ov);
}

export function holdMarkArea(holds) {
  const shade = "rgba(128,128,128,0.08)";
  return (holds || []).map((h) => [
    { xAxis: h.start, itemStyle: { color: shade } },
    { xAxis: h.end },
  ]);
}

export function candleAxisTooltip(th, extra, closes, dates, overlay = null) {
  const cfg = tooltipCommon(th);
  cfg.formatter = (params) => {
    const list = Array.isArray(params) ? params : [params];
    const date = list[0]?.axisValueLabel || list[0]?.axisValue || "";
    const rows = [`<div>${date}</div>`];
    const i = (dates || extra?.dates || []).indexOf(date);
    const candle = list.find((x) => x.seriesType === "candlestick");
    let closeValue = null;
    if (i >= 0) {
      const fromSeries = closes?.[i];
      if (fromSeries != null && Number.isFinite(Number(fromSeries))) closeValue = fromSeries;
    }
    if (closeValue == null && candle) {
      const ohlc = candleOhlc(candle);
      if (ohlc && ohlc.close != null && Number.isFinite(Number(ohlc.close))) {
        closeValue = ohlc.close;
      }
    }
    if (closeValue != null) {
      const closeLabel = overlay?.primaryName
        ? t("detail.termOverlayClose", { name: overlay.primaryName })
        : t("detail.candleClose");
      rows.push(formatCloseWithChange(
        closeLabel,
        fmtChartValue(closeValue),
        closeChangePct(closes, i),
        th,
      ));
      if (overlay?.primaryL1 || overlay?.primaryL3) {
        rows.push(tipChild(t("detail.termPctPair", {
          l1: fmtTermPctNum(i >= 0 ? overlay.primaryL1?.[i] : null),
          l3: fmtTermPctNum(i >= 0 ? overlay.primaryL3?.[i] : null),
        })));
      }
    }
    const overlayClose = overlay && i >= 0 ? overlay.values?.[i] : null;
    if (overlayClose != null && Number.isFinite(Number(overlayClose))) {
      rows.push(formatCloseWithChange(
        t("detail.termOverlayClose", { name: overlay.name }),
        fmtChartValue(overlayClose),
        closeChangePct(overlay.values, i),
        th,
      ));
      if (overlay.overlayL1 || overlay.overlayL3) {
        rows.push(tipChild(t("detail.termPctPair", {
          l1: fmtTermPctNum(overlay.overlayL1?.[i]),
          l3: fmtTermPctNum(overlay.overlayL3?.[i]),
        })));
      }
    }
    const pcl = extra ? strategyPclHtml(date, extra, { includeSignal: true }) : "";
    if (pcl) rows.push(pcl);
    return rows.join("<br/>");
  };
  return cfg;
}

export function markerPoints(dates, yForIndex, markers, th) {
  return (markers || []).map((m) => {
    const idx = dates.indexOf(m.date);
    if (idx < 0) return null;
    const y = yForIndex(idx, m.side);
    if (y == null || !Number.isFinite(Number(y))) return null;
    const isLong = m.side === "buy";
    return {
      name: isLong ? "long" : "short",
      date: m.date,
      kind: m.kind || "open",
      coord: [m.date, y],
      symbol: "path://M4 0 L8 6 L5.2 6 L5.2 20 L2.8 20 L2.8 6 L0 6 Z",
      symbolSize: [10, 14],
      symbolOffset: isLong ? [0, 10] : [0, -10],
      symbolRotate: isLong ? 0 : 180,
      itemStyle: { color: isLong ? th.signalLong : th.signalShort },
      label: { show: false },
    };
  }).filter(Boolean);
}

export function strategyMarkExtras(dates, yForIndex, extra, th) {
  if (!extra) return {};
  return {
    markArea: {
      silent: true,
      z: 6,
      itemStyle: { color: "rgba(128,128,128,0.08)" },
      data: holdMarkArea(extra.holds),
    },
    markPoint: {
      z: 8,
      label: { show: false },
      tooltip: { show: false },
      data: markerPoints(dates, yForIndex, extra.markers, th),
    },
  };
}

export function renderCandles(chart, dates, ohlc, available, name, extra, volume, chartType, overlay = null, yScale = "linear") {
  paintDetailCandles(chart, {
    dates,
    ohlc,
    available,
    name,
    extra,
    volume,
    chartType,
    yScale,
    overlay,
    ySideMode: "market",
    defaultHeight: 450,
    getMarkExtras: ({ dates: d, yForIndex, extra: ex, th }) => (
      strategyMarkExtras(d, yForIndex, ex, th)
    ),
    getTooltip: (th) => candleAxisTooltip(th, extra, ohlc?.close || [], dates, overlay),
  });
}

export function renderMarginChart(s) {
  /** A 股融资买入/成交额，虚线为兴奋阈值（默认 10%）。 */
  const chart = ensureChart("chart-margin");
  if (!chart) return;
  const dates = s.margin_dates || [];
  const values = s.margin_values || [];
  const line = s.margin_excited_line == null ? 10 : s.margin_excited_line;
  const th = chartTheme();
  const marginHint = t("detail.chartMarginHint");
  const legendMargin = t("detail.legendMargin");
  const legendExcited = t("detail.legendExcited");
  const seriesNames = [legendMargin, legendExcited];
  const width = chart.getWidth?.() || chart.getDom()?.clientWidth || 320;
  const fitted = fitLegendRowWithHint(th, marginHint, seriesNames, width);
  chart.setOption({
    backgroundColor: th.chartBg,
    title: {
      text: t("detail.chartMargin"),
      left: "center",
      top: 4,
      textStyle: { color: th.text, fontSize: 13, fontWeight: 600 },
    },
    tooltip: tooltipCommon(th),
    legend: fitted.legend,
    grid: { ...chartGrid(), top: fitted.gridTop },
    dataZoom: detailInsideDataZoom(0, appState.detailRangeWindow),
    xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: { type: "value", name: "%", nameLocation: "middle", nameGap: 36, scale: true, ...axisCommon() },
    series: [
      ...hintSeriesStub(marginHint),
      {
        name: legendMargin,
        type: "line",
        data: values,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
      },
      {
        name: legendExcited,
        type: "line",
        data: dates.map(() => line),
        showSymbol: false,
        lineStyle: { color: th.lineSecondary, width: th.lineWidthSecondary, type: "dashed" },
        itemStyle: { color: th.lineSecondary },
      },
    ],
  }, { notMerge: true });
  registerLegendFit(chart, th, marginHint, seriesNames, (gridTop) => ({ ...chartGrid(), top: gridTop }));
  bindLegendHintLock(chart, marginHint);
}

let marketCompareRows = null;

function marketOverlayLabels() {
  return {
    p_v_link_ls: t("detail.overlayPVLinkLs"),
    p_v_link_ol: t("detail.overlayPVLinkOl"),
    p_v_link_os: t("detail.overlayPVLinkOs"),
    b_v_link: t("detail.overlayBVLink"),
    [BUY_HOLD_ID]: t("returns.buyHoldCurve"),
  };
}

function marketComparePeers() {
  const focusId = appState.detailCache?.id || parseHash().id;
  const board = marketBoard(focusId);
  return (appState.summaryCache?.markets || [])
    .filter((item) => item.board === board)
    .map((item) => ({
      id: item.id,
      name: marketShortName(item.id),
      href: `#/m/${item.id}`,
      active: item.id === focusId,
    }));
}

function paintMarketStrategyReturn(series) {
  const s = series || appState.detailSeriesPayload;
  if (!s || !isStrategyOverlay(appState.overlay)) {
    paintStrategyReturn({ pack: null });
    return;
  }
  const focusId = appState.detailCache?.id || parseHash().id;
  const familyIds = marketStrategyIds(focusId);
  const packsById = {};
  for (const id of familyIds) {
    packsById[id] = s.strategy_windows?.[id]?.[appState.selectedRange] || null;
  }
  const labels = marketOverlayLabels();
  paintStrategyReturn({
    title: t("returns.title"),
    pack: packsById[appState.overlay],
    dates: windowSliceDates(s.dates, s.range_windows, appState.selectedRange),
    columns: marketReturnColumns(),
    formatCell: formatMarketTrade,
    markers: s.p_v_link_markers || [],
    primaryId: appState.overlay,
    primaryLabel: labels[appState.overlay] || appState.overlay,
    familyIds,
    overlayLabels: labels,
    packsById,
    compareRows: marketCompareRows || marketComparePeers().map((row) => ({ ...row, metrics: null })),
    onOverlaysChange: (next) => {
      appState.returnOverlays = next;
      saveSessionUi();
      paintMarketStrategyReturn(appState.detailSeriesPayload);
    },
  });
}

async function refreshMarketCompare(series) {
  const s = series || appState.detailSeriesPayload;
  const board = marketBoard(appState.detailCache?.id || parseHash().id);
  await refreshDetailCompare({
    series: s,
    enabled: !!(s && isStrategyOverlay(appState.overlay)),
    peers: marketComparePeers,
    url: () => `/api/boards/${encodeURIComponent(board)}/strategy-returns?overlay=${encodeURIComponent(appState.overlay)}&range=${encodeURIComponent(appState.selectedRange)}`,
    paint: paintMarketStrategyReturn,
    setRows: (rows) => { marketCompareRows = rows; },
    beginCompareRequest,
    isCompareCurrent,
    api,
  });
}

let seriesFetchGen = 0;

export async function loadSeries() {
  /** 拉当前 range 的序列并画主图、两张 K、融资 overlay（不销毁上方概览柱图）。 */
  const fetchGen = ++seriesFetchGen;
  beginCompareRequest();
  if (!appState.detailCache) return;
  const marketId = appState.detailCache.id;
  const qs = appState.overlay ? `&overlays=${appState.overlay}` : "";
  const bust = `&_=${Date.now()}`;
  const cacheKey = `${marketId}|${appState.overlay || ""}`;
  let s;
  try {
    s = await fetchAllSeries({
      getCache: () => appState.detailSeriesPayload,
      cacheOk: (c) => !!(c && appState.detailSeriesKey === cacheKey && c.range === "ALL"),
      setCache: (c) => {
        if (c) {
          appState.detailSeriesPayload = c;
          appState.detailSeriesKey = cacheKey;
        } else {
          appState.detailSeriesPayload = null;
          appState.detailSeriesKey = "";
        }
      },
      fetchAll: () => fetchMarketSeriesAll(marketId, appState.overlay),
      fetchRange: () => api(`/api/markets/${marketId}/series?range=${appState.selectedRange}${qs}${bust}`),
    });
  } catch (fallbackErr) {
    if (fetchGen !== seriesFetchGen) return;
    paintStrategyReturn({ pack: null });
    throw fallbackErr;
  }
  if (fetchGen !== seriesFetchGen) return;
  applySeriesZoom(s, { fullFlag: "seriesFull" });
  appState.seriesDates = s.dates || [];
  appState.seriesWindows = s.range_windows || {};
  const uChart = ensureChart("chart-u");
  const vChart = ensureChart("chart-v");
  const rChart = ensureChart("chart-r");
  const isTerm = isTermMarket(marketId);

  const rawMarkers = s.p_v_link_markers || [];
  const extra = isStrategyOverlay(appState.overlay)
    ? {
      overlay: appState.overlay,
      markers: rawMarkers,
      holds: s.p_v_link_holds || [],
      daily: s.p_v_link_daily || {},
      mainSymbol: s.p_v_link_status?.main_symbol || "",
      inverseSymbol: s.p_v_link_status?.inverse_symbol || "",
      dates: s.dates,
    }
    : null;

  const klineMode = appState.klineMode === "line" ? "line" : "candle";
  const termOverlay = isTerm && s.base_vol_close?.length
    ? {
      name: t("detail.legendBaseVix"),
      values: s.base_vol_close,
      primaryName: termTenorLabel(marketId),
      primaryL1: s.vol_l1_pct || [],
      primaryL3: s.vol_l3_pct || [],
      overlayL1: s.base_vol_l1_pct || [],
      overlayL3: s.base_vol_l3_pct || [],
    }
    : null;
  renderCandles(
    vChart, s.dates, s.vol_ohlc, s.vol_ohlc_available,
    tm(isTerm ? "detail.chartTermOverlayK" : "detail.chartVolK"),
    null, undefined, klineMode, termOverlay,
  );
  const priceYScale = appState.priceYScale === "log" ? "log" : "linear";
  renderCandles(uChart, s.dates, s.underlying_ohlc, s.underlying_ohlc_available, marketUnderlyingChartTitle(marketId), extra, s.underlying_volume || [], klineMode, null, priceYScale);
  if (rChart) renderTermRatioChart(rChart, s);
  renderMarginChart(s);

  clearDetailCursorPin();
  // Margin uses a different date axis — zoom/% window can follow, but cursor pin stays on K-lines only.
  const marginChart = getChart("chart-margin");
  appState.detailChartTrio = [vChart, rChart, uChart].filter(Boolean);
  bindDetailZoomLink([...appState.detailChartTrio, marginChart].filter(Boolean));
  bindDetailCursorPin({ charts: appState.detailChartTrio, dates: s.dates });

  footnote("fn-u", s.source, s.as_of, !s.underlying_ohlc_available);
  footnote("fn-v", s.source, s.as_of, !s.vol_ohlc_available);
  if (rChart) footnote("fn-r", s.source, s.as_of, false);
  if (document.getElementById("fn-margin")) {
    footnote("fn-margin", s.margin_source || s.source, s.as_of, false);
  }

  refreshMarketCompare(s);
  requestAnimationFrame(() => {
    resizeDetailCharts();
    requestAnimationFrame(resizeDetailCharts);
  });
}
