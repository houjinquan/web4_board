/** Shared detail-board lifecycle: tooltips, candles, fetch, zoom, compare. */
import { RANGES, appState } from "./state.js";
import { t } from "./core.js";
import {
  chartTheme, fmtChartValue, fmtCompactNumber, axisCommon, chartGrid,
  detailVolumeGrids, detailInsideDataZoom, rangeZoomForSeries,
} from "./charts.js";

export function rangePillsHtml() {
  return `<div class="range-pills chart-range-pills">${RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === appState.selectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("")}</div>`;
}

export function closeChangePct(closes, i) {
  if (!closes || i < 0) return null;
  const cur = closes[i];
  if (cur == null || !Number.isFinite(Number(cur))) return null;
  for (let j = i - 1; j >= 0; j--) {
    const prev = closes[j];
    if (prev == null || !Number.isFinite(Number(prev)) || Number(prev) === 0) continue;
    return (Number(cur) / Number(prev) - 1) * 100;
  }
  return null;
}

/** Slightly bold tooltip field labels (prefix before ： / : / =). */
export function boldTipLabel(line) {
  if (line == null || line === "") return line;
  if (line.includes("<br/>")) {
    return line.split("<br/>").map(boldTipLabel).join("<br/>");
  }
  if (line.startsWith("- ") || line.startsWith("<")) return line;
  const keyed = line.match(/^(.+?[：:=])/);
  if (keyed) {
    return `<span style="font-weight:600">${keyed[1]}</span>${line.slice(keyed[1].length)}`;
  }
  return line;
}

/** Indent P/V child rows so text lines up under "statu". */
export function tipChild(line) {
  if (line == null || line === "") return line;
  if (line.includes("<br/>")) {
    return line.split("<br/>").map(tipChild).join("<br/>");
  }
  return `<span style="display:inline-block;padding-left:1.75em">${line}</span>`;
}

export function formatChangePct(pct) {
  if (pct == null || Number.isNaN(Number(pct))) return t("p_v_link.pcl.dash");
  const n = Number(pct);
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(2)}%`;
}

/** Colored close-change for tooltips; null when pct missing. */
export function formatChangePctHtml(pct, th) {
  if (pct == null || Number.isNaN(Number(pct))) return null;
  const n = Number(pct);
  const text = formatChangePct(n);
  let color = th?.muted || "";
  if (n > 0) color = th?.up || color;
  else if (n < 0) color = th?.down || color;
  if (!color) return text;
  return `<span style="color:${color}">${text}</span>`;
}

export function formatCloseWithChange(closeLabel, closeValue, pct, th) {
  const label = boldTipLabel(closeLabel);
  const pctHtml = formatChangePctHtml(pct, th);
  if (pctHtml == null) return `${label}${closeValue}`;
  return `${label}${closeValue}${t("p_v_link.pcl.pulseParen", { body: pctHtml })}`;
}

export function pulseOp(left, right) {
  if (left == null || right == null || Number.isNaN(Number(left)) || Number.isNaN(Number(right))) {
    return null;
  }
  return Number(left) > Number(right) ? ">" : "≤";
}

export function pulseDirectionKey(up, down, upKey, downKey, noneKey) {
  if (up === true) return upKey;
  if (down === true) return downKey;
  if (up == null && down == null) return null;
  return noneKey;
}

export function deltaSignKey(diff, posKey, negKey, zeroKey) {
  if (diff == null || Number.isNaN(Number(diff))) return null;
  const d = Number(diff);
  if (d > 0) return posKey;
  if (d < 0) return negKey;
  return zeroKey;
}

export function formatTrPulseLine(tr, atr, diff, trTplKey, posKey, negKey, zeroKey) {
  const op = pulseOp(tr, atr);
  const trPart = op == null
    ? null
    : t(trTplKey, { left: fmtChartValue(tr), right: fmtChartValue(atr), op });
  const dKey = deltaSignKey(diff, posKey, negKey, zeroKey);
  const deltaPart = dKey == null ? null : t(dKey);
  if (trPart == null && deltaPart == null) return "";
  const body = trPart == null
    ? deltaPart
    : (deltaPart == null ? trPart : `${trPart} · ${deltaPart}`);
  return t("p_v_link.pcl.pulseDash", { body });
}

export function formatPStateLine(state, coil, days) {
  if (state == null) return t("p_v_link.pcl.pStateMissing");
  const hasDays = days != null && !Number.isNaN(Number(days));
  const n = hasDays ? Number(days) : null;
  let body = t("p_v_link.pcl.dash");
  if (state === "up" || state === "down") {
    body = hasDays
      ? t("p_v_link.pcl.stateWithDays", {
        state,
        days: t("p_v_link.pcl.pStateDays", { n }),
      })
      : state;
  } else if (state === "range") {
    if (coil === true) {
      body = hasDays
        ? t("p_v_link.pcl.rangeCoilWithDays", { n })
        : t("p_v_link.pcl.rangeCoil");
    } else if (coil === false) {
      body = hasDays
        ? t("p_v_link.pcl.rangeNotCoilWithDays", { n })
        : t("p_v_link.pcl.rangeNotCoil");
    } else {
      body = hasDays
        ? t("p_v_link.pcl.rangeCoilUnknownWithDays", { n })
        : t("p_v_link.pcl.rangeCoilUnknown");
    }
  }
  return t("p_v_link.pcl.pStateLine", { body });
}

export function formatMove5dLine(ratio) {
  if (ratio == null || Number.isNaN(Number(ratio))) {
    return t("p_v_link.pcl.move5dMissing");
  }
  return t("p_v_link.pcl.move5dLine", { n: Number(ratio).toFixed(1) });
}

export function formatVStateLine(state) {
  if (state == null) return t("p_v_link.pcl.vStateMissing");
  let body = t("p_v_link.pcl.dash");
  if (state === "up" || state === "down" || state === "range") body = state;
  return t("p_v_link.pcl.vStateLine", { body });
}

/** Highest nested pulse tier (1/2/3) and direction; null = missing, level 0 = none. */
export function pulseHighestTier(up, down, up2, down2, up3, down3) {
  const allNull = [up, down, up2, down2, up3, down3].every((v) => v == null);
  if (allNull) return null;
  let level = 0;
  if (up3 === true || down3 === true) level = 3;
  else if (up2 === true || down2 === true) level = 2;
  else if (up === true || down === true) level = 1;
  if (level === 0) return { dir: null, level: 0 };
  if (up === true || up2 === true || up3 === true) return { dir: "up", level };
  return { dir: "down", level };
}

function pulseHead(tier, upKey, downKey, noneKey) {
  if (tier == null) {
    const none = t(noneKey);
    const i = none.lastIndexOf("=");
    const prefix = i >= 0 ? none.slice(0, i + 1) : `${none}=`;
    return `${prefix}${t("p_v_link.pcl.dash")}`;
  }
  if (tier.level === 0) return t(noneKey);
  const key = tier.dir === "up" ? upKey : downKey;
  return t(key, { n: tier.level });
}

export function formatPPulseLine(up, down, up2, down2, up3, down3, tr, atr, diff) {
  const tier = pulseHighestTier(up, down, up2, down2, up3, down3);
  const head = pulseHead(
    tier,
    "p_v_link.pcl.pricePulseUp",
    "p_v_link.pcl.pricePulseDown",
    "p_v_link.pcl.pricePulseNone",
  );
  const tail = formatTrPulseLine(
    tr, atr, diff,
    "p_v_link.pcl.pulseTr",
    "p_v_link.pcl.pulseDeltaPos",
    "p_v_link.pcl.pulseDeltaNeg",
    "p_v_link.pcl.pulseDeltaZero",
  );
  return tail ? `${head}<br/>${tail}` : head;
}

export function formatCLine(up, down, up2, down2, up3, down3, tr, atr, diff) {
  const tier = pulseHighestTier(up, down, up2, down2, up3, down3);
  const head = pulseHead(
    tier,
    "p_v_link.pcl.volPulseUp",
    "p_v_link.pcl.volPulseDown",
    "p_v_link.pcl.volPulseNone",
  );
  const tail = formatTrPulseLine(
    tr, atr, diff,
    "p_v_link.pcl.pulseTrVol",
    "p_v_link.pcl.pulseDeltaPosVol",
    "p_v_link.pcl.pulseDeltaNegVol",
    "p_v_link.pcl.pulseDeltaZeroVol",
  );
  return tail ? `${head}<br/>${tail}` : head;
}

export function formatL1Line(l) {
  if (l == null || Number.isNaN(Number(l))) return t("p_v_link.pcl.l1Missing");
  return t("p_v_link.pcl.l1Line", { n: Number(l).toFixed(0) });
}

export function formatL3Line(l) {
  if (l == null || Number.isNaN(Number(l))) return t("p_v_link.pcl.l3Missing");
  return t("p_v_link.pcl.l3Line", { n: Number(l).toFixed(0) });
}

export function formatLLine(l1, l3) {
  const a = (l1 == null || Number.isNaN(Number(l1)))
    ? t("p_v_link.pcl.dash")
    : Number(l1).toFixed(0);
  const b = (l3 == null || Number.isNaN(Number(l3)))
    ? t("p_v_link.pcl.dash")
    : Number(l3).toFixed(0);
  return t("p_v_link.pcl.lLine", { l1: a, l3: b });
}

export function formatWLine(w) {
  if (w == null || Number.isNaN(Number(w))) return t("p_v_link.pcl.wMissing");
  const n = Number(w).toFixed(0);
  if (Number(w) <= 70) return t("p_v_link.pcl.wCoil", { n });
  return t("p_v_link.pcl.wWide", { n });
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

function stopLineSeries(dates, values) {
  const data = dates.map((_, i) => (values?.[i] == null ? null : Number(values[i])));
  return {
    name: t("detail.legendStop"),
    type: "line",
    data,
    connectNulls: false,
    showSymbol: false,
    xAxisIndex: 0,
    yAxisIndex: 0,
    lineStyle: { width: 1, type: "dashed", color: "rgba(220,38,38,0.9)" },
    itemStyle: { color: "rgba(220,38,38,0.9)" },
    z: 3,
    emphasis: { disabled: true },
  };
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