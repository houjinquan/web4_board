/** Volatility board, market detail, candles, strategy overlays. */
import {
  RANGES, DEFAULT_MARKET_ID, appState, saveSessionUi,
} from "./state.js";
import {
  t, tm, api, tooltipTitle, fmtNum, fmtPct, signedClass, parseHash,
  isCnMarginMarket, syncStickyOffsets, scrollActiveSubtabIntoView,
  marketShortName, marketUnderlyingChartTitle, marketBoard, defaultMarketForBoard,
  termTenorLabel,
} from "./core.js";
import {
  disposeCharts, chartTheme, fmtChartValue, fmtCompactNumber, tooltipCommon, tooltipSeriesValue,
  overviewBarTooltip, barRadiusForValue, axisCommon,
  chartGrid, detailVolumeGrids, fitLegendRowWithHint, registerLegendFit, hintSeriesStub,
  bindLegendHintLock, resizeDetailCharts, footnote, ensureChart,
  syncSplitOverviewCharts, detailInsideDataZoom, bindDetailZoomLink, resetDetailZoom,
  showDetailRange, rangeZoomForSeries, bindDetailCursorPin, clearDetailCursorPin,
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
  boldTipLabel,
  tipChild,
  formatChangePct,
  formatChangePctHtml,
  formatCloseWithChange,
  formatTrPulseLine,
  formatPStateLine,
  formatMove5dLine,
  formatVStateLine,
  formatPPulseLine,
  formatCLine,
  formatLLine,
  formatWLine,
  candleOhlc,
  candleYForIndex,
  paintDetailCandles,
  fetchAllSeries,
  applySeriesZoom,
  refreshDetailCompare,
  rangePillsHtml,
} from "./detailBoard.js";

export {
  closeChangePct,
  boldTipLabel,
  tipChild,
  formatChangePct,
  formatChangePctHtml,
  formatCloseWithChange,
  pulseOp,
  pulseDirectionKey,
  deltaSignKey,
  formatTrPulseLine,
  formatPStateLine,
  formatMove5dLine,
  formatVStateLine,
  pulseHighestTier,
  formatPPulseLine,
  formatCLine,
  formatL1Line,
  formatL3Line,
  formatLLine,
  formatWLine,
  candleOhlc,
  hasEffectiveVolume,
  volumeSma,
  volumeSubplotSeries,
  donchianChannelSeries,
  candleYForIndex,
  rangePillsHtml,
} from "./detailBoard.js";

const echarts = window.echarts;

export function windowPct(d, key) {
  if (key === "10Y") return d.vol_percentile == null ? null : Number(d.vol_percentile);
  if (key === "5Y") return d.vol_percentile_5y == null ? null : Number(d.vol_percentile_5y);
  const s = d.stats_by_window?.[key];
  return s?.vol_percentile == null ? null : Number(s.vol_percentile);
}

export function gaugePoint(cx, cy, r, pct) {
  const clamped = Math.max(0, Math.min(100, pct));
  const rad = ((180 - clamped * 1.8) * Math.PI) / 180;
  return [cx + r * Math.cos(rad), cy - r * Math.sin(rad)];
}

export function gaugeTickPoint(cx, cy, r, rel) {
  if (rel === 0) return [cx - r, cy + 22];
  if (rel === 100) return [cx + r, cy + 22];
  return gaugePoint(cx, cy, r + 24, rel);
}

export function gaugeArcPath(cx, cy, r, fromPct, toPct) {
  const [x1, y1] = gaugePoint(cx, cy, r, fromPct);
  const [x2, y2] = gaugePoint(cx, cy, r, toPct);
  const large = toPct - fromPct > 50 ? 1 : 0;
  return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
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

export function bindHeroPctControls(d) {
  document.querySelectorAll("[data-hero-pct]").forEach((el) => {
    el.onclick = () => followSelectedRange(d, el.dataset.heroPct);
  });
  applyHeroPctWindow(d, appState.selectedRange);
}

export function percentileGaugeHtml(d) {
  const cx = 130;
  const cy = 128;
  const r = 96;
  const volLastTxt = d.vol_last == null ? "—" : fmtNum(d.vol_last);
  const stats0 = d.stats_by_window?.[appState.selectedRange];
  const volMin0 = stats0?.vol_min == null ? null : Number(stats0.vol_min);
  const volMax0 = stats0?.vol_max == null ? null : Number(stats0.vol_max);
  const ticks = [0, 30, 70, 100].map((rel) => {
    const [x, y] = gaugeTickPoint(cx, cy, r, rel);
    const has = volMin0 != null && volMax0 != null && Number.isFinite(volMin0) && Number.isFinite(volMax0) && volMax0 !== volMin0;
    const v = has ? volMin0 + (volMax0 - volMin0) * (rel / 100.0) : null;
    const label = v == null ? "—" : fmtNum(v, 1);
    const end = rel === 0 || rel === 100 ? " tick-end" : "";
    return `<text class="vol-gauge-tick${end}" data-rel="${rel}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="middle" dominant-baseline="middle">${label}</text>`;
  }).join("");
  const pills = RANGES.map((w) => (
    `<button type="button" class="vol-gauge-pill" data-hero-pct="${w}">${t(`statsWindow.${w}`)}</button>`
  )).join("");
  return `
    <div class="vol-gauge">
      <svg class="vol-gauge-svg" viewBox="0 4 260 172" role="img" aria-label="${t("detail.gaugeAria")}">
        <path class="vol-gauge-zone zone-low" d="${gaugeArcPath(cx, cy, r, 0, 30)}" />
        <path class="vol-gauge-zone zone-mid" d="${gaugeArcPath(cx, cy, r, 30, 70)}" />
        <path class="vol-gauge-zone zone-high" d="${gaugeArcPath(cx, cy, r, 70, 100)}" />
        <g class="vol-gauge-ticks">${ticks}</g>
        <g class="vol-gauge-needle" transform="rotate(-90 130 128)">
          <polygon points="130,38 135,118 125,118" />
          <circle class="vol-gauge-hub-ring" cx="130" cy="128" r="9" />
          <circle class="vol-gauge-hub-hole" cx="130" cy="128" r="4.5" />
        </g>
        <text class="vol-gauge-center" x="${cx}" y="98" text-anchor="middle" dominant-baseline="middle">${volLastTxt}</text>
      </svg>
      <div class="vol-gauge-pills" role="tablist">${pills}</div>
    </div>`;
}

export function narrativeBoardHtml(markets, focusId) {
  const rows = markets.map((m) => {
    const code = m.narrative || "";
    const narrative = code ? t(`p_v_link.narrative.${code}`) : t("p_v_link.pcl.dash");
    const name = marketShortName(m.id);
    const asOf = m.as_of || "—";
    const label = `${name}（${narrative}）`;
    const active = m.id === focusId ? " active" : "";
    const tip = `${label} ${asOf}`;
    return `<a class="hero-narrative-row${active}" href="#/m/${m.id}" title="${tip.replace(/"/g, "&quot;")}">
      <span class="hero-narrative-label">${label}</span>
      <span class="hero-narrative-date">${asOf}</span>
    </a>`;
  }).join("");
  // Column-major: fill top→bottom in the left column, then the right.
  const colRows = Math.max(1, Math.ceil(markets.length / 2));
  return `<aside class="hero-narratives">
    <h3 class="hero-narratives-title">${t("detail.narrativeBoard")}</h3>
    <div class="hero-narratives-list" style="--narrative-rows:${colRows}">${rows}</div>
  </aside>`;
}

export function isTermMarket(id) {
  return marketBoard(id) === "term";
}

function ratioWindowPct(d, key) {
  const fromWin = d.stats_by_window?.[key]?.term_ratio_percentile;
  if (fromWin != null) return Number(fromWin);
  if (key === "10Y" && d.term_ratio_percentile != null) return Number(d.term_ratio_percentile);
  return null;
}

export const TERM_CURVE_POINTS = [
  { id: "us_spx_vix1d", label: "1D" },
  { id: "us_spx_vix9d", label: "9D" },
  { id: "us_spx_vix", label: "VIX" },
  { id: "us_spx_vix3m", label: "3M" },
  { id: "us_spx_vix6m", label: "6M" },
  { id: "us_spx_vix1y", label: "1Y" },
];

export function classifyTermStructure(vix, vix3m) {
  if (vix == null || vix3m == null) return "";
  const a = Number(vix);
  const b = Number(vix3m);
  if (!Number.isFinite(a) || !Number.isFinite(b) || a <= 0 || b <= 0) return "";
  if (a < b) return "contango";
  if (a > b) return "back";
  return "flat";
}

function termStructureStripHtml(d) {
  const byId = new Map((appState.summaryCache?.markets || []).map((m) => [m.id, m]));
  const volOf = (id) => {
    if (d && d.id === id && d.vol_last != null) return Number(d.vol_last);
    const hit = byId.get(id);
    return hit?.vol_last == null ? null : Number(hit.vol_last);
  };
  const values = TERM_CURVE_POINTS.map((p) => ({ ...p, val: volOf(p.id) }));
  const vixVal = values.find((p) => p.id === "us_spx_vix")?.val ?? null;
  const vix3mVal = values.find((p) => p.id === "us_spx_vix3m")?.val ?? null;
  const state = classifyTermStructure(vixVal, vix3mVal);
  const badgeText = state === "contango"
    ? "C"
    : state === "back"
      ? "B"
      : state === "flat"
        ? "F"
        : "";
  const badgeTitle = state === "contango"
    ? t("detail.termStructureContango")
    : state === "back"
      ? t("detail.termStructureBack")
      : state === "flat"
        ? t("detail.termStructureFlat")
        : "";
  const badgeHtml = badgeText
    ? `<span class="term-structure-code is-${state}" title="${badgeTitle}">（${badgeText}）</span>`
    : "";
  const valCells = values.map((p) => {
    const active = d?.id === p.id ? " active" : "";
    return `<a class="term-curve-cell${active}" href="#/m/${p.id}">
      <span class="label">${p.label}</span>
      <span class="value">${fmtNum(p.val, 2)}</span>
    </a>`;
  }).join("");
  const ratioCells = values.map((p) => {
    const active = d?.id === p.id ? " active" : "";
    let ratio = null;
    if (p.id !== "us_spx_vix" && vixVal != null && p.val != null && p.val > 0) {
      ratio = vixVal / p.val;
    }
    const warn = ratio != null && ratio > 1 ? " is-back" : "";
    return `<a class="term-curve-cell term-curve-ratio${active}" href="#/m/${p.id}">
      <span class="value${warn}">${ratio == null ? "—" : fmtNum(ratio, 2)}</span>
    </a>`;
  }).join("");
  return `
    <aside class="term-structure-panel">
      <div class="term-structure-grid">
        <span class="term-row-tag">${t("detail.termStructureRowVal")}${badgeHtml}</span>
        ${valCells}
        <span class="term-row-tag">${t("detail.termStructureRowRatio")}</span>
        ${ratioCells}
      </div>
    </aside>`;
}

function termHeroHtml(d) {
  /** 期限板：左两行五列（当前期限值/比值 + 1Y/3Y/5Y/10Y 分位），右两行六点（1D–1Y 期限结构 + Contango/Back）。 */
  const windows = ["1Y", "3Y", "5Y", "10Y"];
  const pct = (v) => (v == null ? "—" : `${fmtNum(v, 1)}%`);
  const valWithChg = (val, chg) => {
    const base = fmtNum(val, 2);
    if (chg == null || Number.isNaN(Number(chg))) return base;
    const n = Number(chg);
    const cls = signedClass(n);
    const chgTxt = `${n >= 0 ? "+" : ""}${fmtNum(n, 2)}%`;
    return `${base}<span class="value-sub${cls ? ` ${cls}` : ""}">（${chgTxt}）</span>`;
  };
  const volWinCell = (key) => heroMetricHtml(
    t("detail.windowPct", { window: t(`statsWindow.${key}`) }),
    pct(windowPct(d, key)),
    "",
    key,
  );
  const ratioWinCell = (key) => heroMetricHtml(
    t("detail.windowPct", { window: t(`statsWindow.${key}`) }),
    pct(ratioWindowPct(d, key)),
  );
  return `
    <div class="detail-top detail-top-rich">
      <div class="hero-title-row">
        <h2>${t(`markets.${d.id}`)}</h2>
        <span class="hero-asof">${t("detail.heroAsOf", { time: d.as_of || "—" })}</span>
      </div>
      <div class="detail-hero-body hero-metrics-only has-term-structure">
        <div class="hero-metrics-panel">
          <div class="hero-metrics-grid hero-metrics-term">
            ${heroMetricHtml(t("detail.termValue"), valWithChg(d.vol_last, d.vol_change_1d_pct))}
            ${windows.map(volWinCell).join("")}
            ${heroMetricHtml(t("detail.termRatio"), valWithChg(d.term_ratio_last, d.term_ratio_change_1d_pct))}
            ${windows.map(ratioWinCell).join("")}
          </div>
        </div>
        ${termStructureStripHtml(d)}
      </div>
    </div>`;
}

export function detailHeroHtml(d) {
  if (isTermMarket(d.id)) return termHeroHtml(d);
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

export function pctForOverview(m) {
  if (appState.overviewPctWindow === "5Y") {
    return m.vol_percentile_5y == null ? null : Number(m.vol_percentile_5y);
  }
  return m.vol_percentile == null ? null : Number(m.vol_percentile);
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
  bindSubplotSelects();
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

export function paintRiskOverviewChart(markets) {
  const el = document.getElementById("risk-overview-chart");
  if (!el || typeof echarts === "undefined") return;
  const panel = el.closest(".split-panel");
  const theme = chartTheme();
  const labels = markets.map((m) => t(`markets.${m.id}`));
  const values = markets.map((m) => pctForOverview(m));
  const chart = echarts.init(el);
  appState.charts.push(chart);
  chart.setOption({
    backgroundColor: "transparent",
    grid: { left: 8, right: 36, top: 12, bottom: 4, containLabel: true },
    tooltip: overviewBarTooltip(),
    xAxis: {
      type: "value",
      max: 100,
      axisLabel: { color: theme.axis, formatter: "{value}%", fontSize: 10 },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    yAxis: {
      type: "category",
      data: labels,
      inverse: true,
      axisLabel: {
        color: theme.text,
        width: 128,
        overflow: "truncate",
        interval: 0,
        fontSize: 12,
        fontWeight: 600,
        fontFamily: 'Inter, "PingFang SC", "Microsoft YaHei", "Noto Sans SC", sans-serif',
      },
      axisTick: { show: false },
    },
    series: [{
      type: "bar",
      data: values,
      barMaxWidth: 12,
      itemStyle: {
        color: theme.linePrimary,
        borderRadius: (p) => barRadiusForValue(p.value),
      },
      label: {
        show: true,
        position: "right",
        color: theme.muted,
        fontSize: 10,
        formatter: (p) => (p.value == null ? "—" : `${Number(p.value).toFixed(1)}%`),
      },
    }],
  });
  chart.on("click", (params) => {
    const m = markets[params.dataIndex];
    if (m) location.hash = `#/m/${m.id}`;
  });
  syncSplitOverviewCharts(panel);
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
  subplot = false,
  kline = false,
  yScale = false,
  title = "",
} = {}) {
  const pills = range ? rangePillsHtml() : "";
  const titleHtml = title
    ? `<div class="chart-toolbar-title">${title}</div>`
    : "";
  const ov = showOverlay ? overlaySelectHtml() : "";
  const sub = subplot ? `<label class="toolbar-overlay">${t("detail.subplotLabel")}
    <select class="subplot-select">
      <option value="atr">${t("detail.legendRv")}</option>
      <option value="rv">${t("detail.legendRealizedVol")}</option>
    </select></label>` : "";
  const toggle = kline ? klineToggleHtml() : "";
  const scaleToggle = yScale ? yScaleToggleHtml() : "";
  const selects = subplot
    ? `<div class="toolbar-selects">${ov}${sub}</div>`
    : `${ov}${toggle}${scaleToggle}`;
  return `<div class="chart-toolbar">${pills}${titleHtml}${selects}</div>`;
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

export function bindSubplotSelects() {
  document.querySelectorAll(".subplot-select").forEach((sel) => {
    sel.value = appState.selectedSubplot;
    sel.onchange = () => {
      const allowed = new Set(["atr", "rv"]);
      appState.selectedSubplot = allowed.has(sel.value) ? sel.value : "atr";
      document.querySelectorAll(".subplot-select").forEach((s) => { s.value = appState.selectedSubplot; });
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

export function cellAction(cell) {
  if (cell === "open" || cell === "flat" || cell === "stop" || cell === "hold") return cell;
  return "none";
}

export function markerActionLines(m, overlay, pair = null) {
  if (!m) return [];
  const longS = t("p_v_link.signal.long");
  const shortS = t("p_v_link.signal.short");
  const op = (value, fallback) => t(`p_v_link.op.${cellAction(value || fallback)}`);
  const narrative = m.narrative && m.narrative !== "none"
    ? t(`p_v_link.narrative.${m.narrative}`)
    : "";
  const withNarrative = (lines) => lines.map(
    (line, i) => (i === 0 && narrative ? `${narrative} · ${line}` : line),
  );
  if (overlay === "b_v_link") {
    const line = m.side === "buy" ? t("detail.bvBuyIndex") : t("detail.bvBuyBrk");
    return withNarrative([line]);
  }
  const mainSym = pair?.mainSymbol;
  const invSym = pair?.inverseSymbol;
  if (invSym && mainSym && (overlay === "p_v_link_ls" || overlay === "p_v_link_os")) {
    if (m.kind === "reverse") {
      const line = m.side === "buy"
        ? t("detail.invSwitchLeg", { sell: invSym, buy: mainSym })
        : t("detail.invSwitchLeg", { sell: mainSym, buy: invSym });
      return withNarrative([line]);
    }
    if (m.kind === "open") {
      const sym = m.side === "buy" ? mainSym : invSym;
      return withNarrative([t("detail.invBuyLeg", { symbol: sym })]);
    }
    if (m.kind === "close") {
      const sym = m.side === "buy" ? invSym : mainSym;
      return withNarrative([t("detail.invSellLeg", { symbol: sym })]);
    }
  }
  const isLong = overlay === "p_v_link_ol";
  if (m.kind === "reverse") {
    if (m.narrative === "bottom") {
      return withNarrative([`${shortS} · ${op(m.short_op, "flat")}`, `${longS} · ${op("open")}`]);
    }
    if (m.narrative === "top" || m.narrative === "coil_build") {
      return withNarrative([`${longS} · ${op(m.long_op, "flat")}`, `${shortS} · ${op("open")}`]);
    }
    if (m.narrative === "short_slaughter" || m.narrative === "up_stable") {
      return withNarrative([`${shortS} · ${op(m.short_op, "stop")}`, `${longS} · ${op("open")}`]);
    }
    if (m.narrative === "dull_knife") {
      return withNarrative([`${longS} · ${op(m.long_op, "stop")}`, `${shortS} · ${op("open")}`]);
    }
    return [`${m.side === "buy" ? longS : shortS} · ${t("p_v_link.kind.reverse")}`];
  }
  const book = m.kind === "close"
    ? (m.side === "buy" ? shortS : longS)
    : (isLong || m.side === "buy" ? longS : shortS);
  const action = m.kind === "open"
    ? op("open")
    : op(m.side === "buy" ? m.short_op : m.long_op, "flat");
  return withNarrative([`${book} · ${action}`]);
}

export function markerKindLabel(kind) {
  if (kind === "reverse") return t("p_v_link.kind.reverse");
  if (kind === "close") return t("p_v_link.kind.close");
  return t("p_v_link.kind.open");
}

export function strategyPclHtml(date, extra, { includeSignal = false } = {}) {
  if (!extra?.daily?.narrative || !extra.dates || !date) return "";
  const i = extra.dates.indexOf(date);
  if (i < 0 || i >= extra.daily.narrative.length) return "";
  const daily = extra.daily;
  const lines = [];
  if (includeSignal) {
    const m = (extra.markers || []).find((x) => x.date === date);
    if (m) {
      lines.push(...markerActionLines(m, extra.overlay, extra));
    }
  }
  const narrative = daily.narrative[i] || "none";
  lines.push(boldTipLabel(t("p_v_link.pcl.day", {
    narrative: t(`p_v_link.narrative.${narrative}`),
  })));
  lines.push(boldTipLabel(formatPStateLine(
    daily.price_state?.[i],
    daily.price_coil?.[i],
    daily.price_state_days?.[i],
  )));
  lines.push(tipChild(formatMove5dLine(daily.price_move_5d_atr?.[i])));
  lines.push(tipChild(formatPPulseLine(
    daily.price_atr_up?.[i],
    daily.price_atr_down?.[i],
    daily.price_atr_up_l2?.[i],
    daily.price_atr_down_l2?.[i],
    daily.price_atr_up_l3?.[i],
    daily.price_atr_down_l3?.[i],
    daily.price_tr?.[i],
    daily.price_true_atr?.[i],
    daily.price_diff?.[i],
  )));
  lines.push(boldTipLabel(formatVStateLine(daily.vol_state?.[i])));
  lines.push(tipChild(formatCLine(
    daily.vol_atr_up?.[i],
    daily.vol_atr_down?.[i],
    daily.vol_atr_up_l2?.[i],
    daily.vol_atr_down_l2?.[i],
    daily.vol_atr_up_l3?.[i],
    daily.vol_atr_down_l3?.[i],
    daily.vol_tr?.[i],
    daily.vol_true_atr?.[i],
    daily.vol_diff?.[i],
  )));
  lines.push(boldTipLabel(formatLLine(daily.l1_pct?.[i], daily.l3_pct?.[i])));
  lines.push(boldTipLabel(formatWLine(daily.w_pct?.[i])));
  if (daily.donchian_upper || daily.donchian_lower) {
    const up = daily.donchian_upper?.[i];
    const lo = daily.donchian_lower?.[i];
    lines.push(boldTipLabel(t("p_v_link.pcl.box", {
      upper: up == null ? t("p_v_link.pcl.dash") : fmtChartValue(up),
      lower: lo == null ? t("p_v_link.pcl.dash") : fmtChartValue(lo),
    })));
  }
  return lines.join("<br/>");
}

function fmtTermPctNum(v) {
  if (v == null || Number.isNaN(Number(v))) return t("p_v_link.pcl.dash");
  return Number(v).toFixed(0);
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

export function overlayDisplayName(ov) {
  if (ov === "p_v_link_ls") return t("detail.overlayPVLinkLs");
  if (ov === "p_v_link_ol") return t("detail.overlayPVLinkOl");
  if (ov === "p_v_link_os") return t("detail.overlayPVLinkOs");
  if (ov === "b_v_link") return t("detail.overlayBVLink");
  return "";
}

export function renderOverlayNote(_s) {
  const note = document.getElementById("divergence-note");
  if (!note) return;
  // Strategy P_V_LINK status lines are redundant with hero narratives / return table.
  if (appState.overlay === "divergence") {
    const code = appState.detailCache?.divergence?.code || "none";
    const msg = code !== "none" ? tm(`divergence.${code}`) : "";
    note.textContent = msg;
    note.style.display = msg ? "block" : "none";
    return;
  }
  note.textContent = "";
  note.style.display = "none";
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

export function renderTermRatioChart(chart, s) {
  /** 期限板第二张图：VIX / 期限 VIX 比值（左轴，1.0 参考线）叠加比值 1 日变化率（右轴线）。 */
  if (!chart) return;
  const th = chartTheme();
  const dates = s.dates || [];
  const ratio = s.term_ratio || [];
  const ratioChg = s.term_ratio_change_pct || [];
  const ratioL1 = s.term_ratio_l1_pct || [];
  const ratioL3 = s.term_ratio_l3_pct || [];
  const chgL1 = s.term_ratio_change_l1_pct || [];
  const chgL3 = s.term_ratio_change_l3_pct || [];
  const ratioName = t("detail.legendTermRatio");
  const chgName = t("detail.legendTermRatioChange");
  const seriesNames = [ratioName, chgName];
  const width = chart.getWidth?.() || chart.getDom()?.clientWidth || 320;
  const fitted = fitLegendRowWithHint(th, "", seriesNames, width);
  const ax = axisCommon();
  const cfg = tooltipCommon(th);
  cfg.formatter = (params) => {
    const list = Array.isArray(params) ? params : [params];
    const date = list[0]?.axisValueLabel || list[0]?.axisValue || "";
    const i = dates.indexOf(date);
    const rows = [`<div>${date}</div>`];
    const r = i >= 0 ? ratio[i] : null;
    const c = i >= 0 ? ratioChg[i] : null;
    if (r != null && Number.isFinite(Number(r))) {
      rows.push(formatCloseWithChange(`${ratioName}：`, fmtNum(r, 2), c, th));
      rows.push(tipChild(boldTipLabel(t("detail.termRatioPctLine", {
        l1: fmtTermPctNum(ratioL1[i]),
        l3: fmtTermPctNum(ratioL3[i]),
      }))));
      rows.push(tipChild(boldTipLabel(t("detail.termRatioChangePctLine", {
        l1: fmtTermPctNum(chgL1[i]),
        l3: fmtTermPctNum(chgL3[i]),
      }))));
    }
    return rows.join("<br/>");
  };
  chart.setOption({
    backgroundColor: th.chartBg,
    tooltip: cfg,
    legend: fitted.legend,
    grid: { ...chartGrid(), top: fitted.gridTop },
    dataZoom: detailInsideDataZoom(0, appState.detailRangeWindow),
    xAxis: { type: "category", data: dates, ...ax, splitLine: { show: false } },
    yAxis: [
      { type: "value", scale: true, ...ax },
      {
        type: "value",
        ...ax,
        splitLine: { show: false },
        axisLabel: { ...(ax.axisLabel || {}), formatter: (v) => `${fmtNum(v, 1)}%` },
      },
    ],
    series: [
      {
        name: ratioName,
        type: "line",
        data: ratio,
        yAxisIndex: 0,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
        z: 4,
        markLine: {
          silent: true,
          symbol: "none",
          label: { show: false },
          lineStyle: { color: th.lineSecondary, type: "dashed", width: th.lineWidthSecondary },
          data: [{ yAxis: 1 }],
        },
      },
      {
        name: chgName,
        type: "line",
        data: ratioChg,
        yAxisIndex: 1,
        showSymbol: false,
        lineStyle: { color: th.lineSecondary, width: th.lineWidthSecondary, opacity: 0.85 },
        itemStyle: { color: th.lineSecondary },
        z: 3,
        markLine: {
          silent: true,
          symbol: "none",
          label: { show: false },
          lineStyle: { color: th.axis, type: "dashed", width: 1, opacity: 0.4 },
          data: [{ yAxis: 0 }],
        },
      },
    ],
  }, { notMerge: true });
  registerLegendFit(chart, th, "", seriesNames, (gridTop) => ({ ...chartGrid(), top: gridTop }));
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

export function paddedExtent(values, lo = 0.9, hi = 1.1) {
  const nums = (values || [])
    .filter((v) => v != null && Number.isFinite(Number(v)))
    .map(Number);
  if (!nums.length) return {};
  return { min: Math.min(...nums) * lo, max: Math.max(...nums) * hi };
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
      fetchAll: () => api(`/api/markets/${marketId}/series?range=ALL${qs}${bust}`),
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
  const marginChart = document.getElementById("chart-margin")
    ? ensureChart("chart-margin")
    : null;
  appState.detailChartTrio = [vChart, rChart, uChart].filter(Boolean);
  bindDetailZoomLink([...appState.detailChartTrio, marginChart].filter(Boolean));
  bindDetailCursorPin({ charts: appState.detailChartTrio, dates: s.dates });

  footnote("fn-u", s.source, s.as_of, !s.underlying_ohlc_available);
  footnote("fn-v", s.source, s.as_of, !s.vol_ohlc_available);
  if (rChart) footnote("fn-r", s.source, s.as_of, false);
  if (document.getElementById("fn-margin")) {
    footnote("fn-margin", s.margin_source || s.source, s.as_of, false);
  }

  renderOverlayNote(s);
  refreshMarketCompare(s);
  requestAnimationFrame(() => {
    resizeDetailCharts();
    requestAnimationFrame(resizeDetailCharts);
  });
}
