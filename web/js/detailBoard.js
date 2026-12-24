/** Shared detail-board lifecycle: candles, volume, fetch, zoom, compare. */
import { RANGES, appState } from "./state.js";
import { t } from "./core.js";
import {
  chartTheme, fmtChartValue, fmtCompactNumber, axisCommon, chartGrid,
  detailVolumeGrids, detailInsideDataZoom, rangeZoomForSeries,
} from "./charts.js";
import { closeChangePct } from "./pvLinkTooltip.js";

export {
  closeChangePct, boldTipLabel, tipChild, formatChangePct,
  formatChangePctHtml, formatCloseWithChange,
  formatPStateLine, formatMove5dLine, formatPPulseLine, formatWLine,
} from "./pvLinkTooltip.js";

export function rangePillsHtml() {
  return `<div class="range-pills chart-range-pills">${RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === appState.selectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("")}</div>`;
}

export function candleOhlc(p) {
  const raw = Array.isArray(p.data) ? p.data : p.value;
  if (!Array.isArray(raw) || raw.length < 4) return null;
  if (raw.length === 4) {
    return { open: raw[0], close: raw[1], low: raw[2], high: raw[3] };
  }
  return { open: raw[1], close: raw[2], low: raw[3], high: raw[4] };
}

export function hasEffectiveVolume(vol) {
  return (vol || []).some((v) => v != null && Number(v) > 0);
}

export function volumeSma(vol, n) {
  const out = new Array((vol || []).length).fill(null);
  for (let i = 0; i < out.length; i++) {
    if (i + 1 < n) continue;
    let sum = 0;
    let ok = true;
    for (let j = i - n + 1; j <= i; j++) {
      const v = vol[j];
      if (v == null || !(Number(v) > 0)) {
        ok = false;
        break;
      }
      sum += Number(v);
    }
    if (ok) out[i] = sum / n;
  }
  return out;
}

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

export function volumeSubplotSeries(dates, volume, ohlc, available, th, { asLine = false } = {}) {
  const legendVol = t("detail.legendVolume");
  const legendMa10 = t("detail.legendVolumeMa10");
  const legendMa20 = t("detail.legendVolumeMa20");
  const volumeMain = asLine
    ? {
        name: legendVol,
        type: "line",
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: dates.map((_, i) => {
          const v = volume[i];
          if (v == null || !(Number(v) > 0)) return null;
          return Number(v);
        }),
        showSymbol: false,
        lineStyle: { color: th.mutedLine || th.muted, width: th.lineWidthPrimary },
        itemStyle: { color: th.mutedLine || th.muted },
      }
    : {
        name: legendVol,
        type: "bar",
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: dates.map((_, i) => {
          const v = volume[i];
          if (v == null || !(Number(v) > 0)) return null;
          return { value: v, itemStyle: { color: volumeBarColor(th, ohlc, available, i) } };
        }),
      };
  return [
    volumeMain,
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
  ];
}

function toLog10(value) {
  if (value == null) return null;
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? Math.log10(n) : null;
}

function fmtLogPriceTick(logVal) {
  const raw = 10 ** Number(logVal);
  if (!Number.isFinite(raw)) return "";
  if (raw >= 1000) return Math.round(raw).toLocaleString("en-US");
  if (raw >= 100) return raw.toFixed(1).replace(/\.0$/, "");
  if (raw >= 1) return raw.toFixed(2).replace(/\.?0+$/, "");
  return raw.toPrecision(3);
}

function channelBand(dates, upperArr, lowerArr, name, stack, lineColor, fillColor, isLog = false) {
  if (!upperArr || !lowerArr) return [];
  const mapVal = (v) => (isLog ? toLog10(v) : (v == null ? null : Number(v)));
  const lower = dates.map((_, i) => {
    const u = mapVal(upperArr[i]);
    const lo = mapVal(lowerArr[i]);
    if (u == null || lo == null) return null;
    return lo;
  });
  const band = dates.map((_, i) => {
    const u = mapVal(upperArr[i]);
    const lo = mapVal(lowerArr[i]);
    if (u == null || lo == null) return null;
    return Math.max(0, u - lo);
  });
  const upper = dates.map((_, i) => {
    const u = mapVal(upperArr[i]);
    const lo = mapVal(lowerArr[i]);
    if (u == null || lo == null) return null;
    return u;
  });
  return [
    {
      name,
      type: "line",
      data: lower,
      xAxisIndex: 0,
      yAxisIndex: 0,
      showSymbol: false,
      lineStyle: { width: 1, color: lineColor },
      stack,
      z: 1,
      emphasis: { disabled: true },
    },
    {
      name,
      type: "line",
      data: band,
      xAxisIndex: 0,
      yAxisIndex: 0,
      showSymbol: false,
      lineStyle: { width: 0, opacity: 0 },
      areaStyle: { color: fillColor },
      stack,
      z: 1,
      tooltip: { show: false },
      emphasis: { disabled: true },
    },
    {
      name,
      type: "line",
      data: upper,
      xAxisIndex: 0,
      yAxisIndex: 0,
      showSymbol: false,
      lineStyle: { width: 1, color: lineColor },
      z: 2,
      emphasis: { disabled: true },
    },
  ];
}

export function donchianChannelSeries(dates, extra, th, isLog = false) {
  const upper = extra?.daily?.donchian_upper;
  const lower = extra?.daily?.donchian_lower;
  return channelBand(
    dates, upper, lower, t("detail.legendDonchian"), "donchian",
    "rgba(37,99,235,0.28)", "rgba(37,99,235,0.035)", isLog,
  );
}

/** @param {"market"|"options"} ySideMode — buy/sell vs long/short/wait marker Y placement. */
export function candleYForIndex(ohlc, available, ySideMode = "market") {
  return (idx, side) => {
    if (available && ohlc) {
      if (ySideMode === "options") {
        if (side === "long" || side === "buy" || side === "wait") {
          const prefer = ohlc.low?.[idx];
          if (prefer != null && Number.isFinite(Number(prefer))) return prefer;
        } else if (side === "short" || side === "sell") {
          const prefer = ohlc.high?.[idx];
          if (prefer != null && Number.isFinite(Number(prefer))) return prefer;
        }
      } else {
        const prefer = side === "buy" ? ohlc.low?.[idx] : ohlc.high?.[idx];
        if (prefer != null && Number.isFinite(Number(prefer))) return prefer;
      }
    }
    return ohlc?.close?.[idx];
  };
}

/**
 * Unified price/vol K-line pane (market underlying or options price).
 * opts: dates, ohlc, available, name, extra, volume, chartType, optionMissing,
 * ySideMode, defaultHeight, getMarkExtras, getTooltip.
 */
export function paintDetailCandles(chart, opts) {
  if (!chart) return;
  const {
    dates,
    ohlc,
    available,
    name,
    extra = null,
    volume,
    chartType = "candle",
    yScale = "linear",
    overlay = null,
    optionMissing = null,
    ySideMode = "market",
    defaultHeight = 450,
    getMarkExtras = null,
    getTooltip = null,
  } = opts;

  const th = chartTheme();
  const isLog = yScale === "log";
  const mapPrice = (v) => (isLog ? toLog10(v) : v);
  const asCandle = chartType !== "line" && available && ohlc;
  const rawYForIndex = candleYForIndex(ohlc, asCandle, ySideMode);
  const yForIndex = isLog
    ? (idx, side) => toLog10(rawYForIndex(idx, side))
    : rawYForIndex;
  const marks = getMarkExtras
    ? getMarkExtras({ dates, yForIndex, extra, th, ohlc, available })
    : {};
  const showVol = hasEffectiveVolume(volume);
  const missing = optionMissing || [];
  const candleData = asCandle
    ? dates.map((_, i) => {
        const row = [
          mapPrice(ohlc.open?.[i]),
          mapPrice(ohlc.close?.[i]),
          mapPrice(ohlc.low?.[i]),
          mapPrice(ohlc.high?.[i]),
        ];
        if (!missing[i]) return row;
        const gray = "#8a8a8a";
        return {
          value: row,
          itemStyle: { color: gray, color0: gray, borderColor: gray, borderColor0: gray },
        };
      })
    : (ohlc?.close || []).map((v) => mapPrice(v));
  const donchian = volume !== undefined ? donchianChannelSeries(dates, extra, th, isLog) : [];
  const mainSeries = asCandle
    ? {
        name,
        type: "candlestick",
        data: candleData,
        yAxisIndex: 0,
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
        yAxisIndex: 0,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
        z: 4,
        ...marks,
      };
  const volumeSeries = showVol
    ? volumeSubplotSeries(dates, volume, ohlc, available, th, { asLine: chartType === "line" })
    : [];
  const overlaySeries = overlay?.values
    ? [{
      name: overlay.name,
      type: "line",
      data: isLog ? overlay.values.map((v) => toLog10(v)) : overlay.values,
      yAxisIndex: 0,
      showSymbol: false,
      lineStyle: { color: th.lineSecondary, width: th.lineWidthSecondary, type: "dashed" },
      itemStyle: { color: th.lineSecondary },
      z: 5,
    }]
    : [];
  const legendData = [];
  if (overlaySeries.length) legendData.push(name, overlay.name);
  const volAxisLabel = {
    color: th.axis,
    fontSize: 11,
    formatter: (v) => fmtCompactNumber(v),
  };
  const legendTop = 8;
  const plotTop = legendData.length ? 36 : 22;
  const priceLeft = {
    type: "value",
    scale: true,
    gridIndex: 0,
    ...axisCommon(),
    ...(isLog ? {
      axisLabel: {
        color: th.axis,
        fontSize: 11,
        formatter: (v) => fmtLogPriceTick(v),
      },
    } : {}),
  };
  const volAxis = {
    type: "value",
    scale: true,
    gridIndex: 1,
    splitNumber: 2,
    ...axisCommon(),
    axisLabel: volAxisLabel,
  };
  const yAxis = showVol ? [priceLeft, volAxis] : priceLeft;
  const chartH = chart.getHeight?.() || chart.getDom()?.clientHeight || defaultHeight;
  const option = {
    backgroundColor: th.chartBg,
    legend: legendData.length
      ? {
          data: legendData,
          top: legendTop,
          textStyle: { color: th.text, fontSize: 11 },
        }
      : undefined,
    tooltip: getTooltip ? getTooltip(th) : undefined,
    dataZoom: detailInsideDataZoom(showVol ? [0, 1] : 0, appState.detailRangeWindow),
    xAxis: showVol
      ? [
          { type: "category", data: dates, gridIndex: 0, ...axisCommon(), splitLine: { show: false }, axisLabel: { show: false } },
          { type: "category", data: dates, gridIndex: 1, ...axisCommon(), splitLine: { show: false } },
        ]
      : { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
    yAxis,
    grid: showVol
      ? detailVolumeGrids({ chartHeight: chartH, plotTop })
      : { ...chartGrid(), top: plotTop },
    axisPointer: showVol ? { link: [{ xAxisIndex: [0, 1] }] } : undefined,
    series: [...donchian, mainSeries, ...overlaySeries, ...volumeSeries],
  };
  chart.setOption(option, { notMerge: true });
}

/** Fetch ALL series first; on failure fetch selected range; cache when range===ALL. */
export async function fetchAllSeries({ getCache, setCache, cacheOk, fetchAll, fetchRange }) {
  let s = getCache();
  if (cacheOk(s)) return s;
  try {
    s = await fetchAll();
  } catch (err) {
    s = await fetchRange();
  }
  if (s.range === "ALL") setCache(s);
  else setCache(null);
  return s;
}

/** Apply detail zoom window from full-series payload. */
export function applySeriesZoom(s, { fullFlag = "seriesFull" } = {}) {
  const full = s.range === "ALL";
  appState[fullFlag] = full;
  if (full) {
    rangeZoomForSeries(s.dates || [], s.range_windows || {}, appState.selectedRange);
  } else {
    appState.detailRangeWindow = { start: 0, end: 100 };
  }
}

/** Shared peer-compare refresh with beginCompareRequest token. */
export async function refreshDetailCompare({
  series,
  enabled,
  peers,
  url,
  paint,
  setRows,
  beginCompareRequest,
  isCompareCurrent,
  api,
}) {
  if (!enabled) {
    beginCompareRequest();
    setRows(null);
    paint(series);
    return;
  }
  const token = beginCompareRequest();
  const peerList = peers();
  setRows(peerList.map((row) => ({ ...row, metrics: null })));
  paint(series);
  try {
    const body = await api(url());
    if (!isCompareCurrent(token)) return;
    const byId = new Map((body.rows || []).map((row) => [row.id, row.metrics]));
    setRows(peerList.map((row) => ({
      ...row,
      metrics: byId.has(row.id) ? byId.get(row.id) : null,
    })));
    paint(series);
  } catch {
    if (!isCompareCurrent(token)) return;
  }
}