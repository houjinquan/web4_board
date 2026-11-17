/** Volatility board, market detail, candles, strategy overlays. */
import {
  RANGES, DEFAULT_MARKET_ID, appState, hub, saveSessionUi,
} from "./state.js";
import {
  t, tm, api, isAdmin, tooltipTitle, fmtNum, fmtPct, signedClass, parseHash,
  isCnMarginMarket, syncStickyOffsets, scrollActiveSubtabIntoView,
  marketShortName, marketBoard, defaultMarketForBoard,
} from "./core.js";
import {
  disposeCharts, chartTheme, fmtChartValue, fmtCompactNumber, tooltipCommon, tooltipSeriesValue,
  orderedAxisTooltip, overviewBarTooltip, barRadiusForValue, axisCommon,
  chartGrid, fitLegendRowWithHint, registerLegendFit, hintSeriesStub,
  bindLegendHintLock, resizeDetailCharts, footnote, ensureChart,
  syncSplitOverviewCharts, detailInsideDataZoom, bindDetailZoomLink, resetDetailZoom,
  showDetailRange, rangeZoomForSeries, bindDetailCursorPin, clearDetailCursorPin,
} from "./charts.js";
import {
  klineModeLabel, strategyReturnSectionHtml, windowSliceDates, paintStrategyReturn,
  marketReturnColumns, channelReturnColumns, formatMarketTrade,
} from "./strategyReturn.js";
import {
  BUY_HOLD_ID,
  MARKET_STRATEGY_IDS,
  beginCompareRequest,
  handoffReturnOverlay,
  isCompareCurrent,
  marketStrategyIds,
} from "./returnOverlay.js";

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

export function detailHeroHtml(d) {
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
  return `
    <div class="detail-inline">
      ${detailHeroHtml(d)}
      <section class="chart-section">
        <div class="chart-wrap">
          ${chartToolbarHtml({
            range: true,
            showOverlay: true,
            refresh: true,
            subplot: true,
            title: tm("detail.chartMain"),
          })}
          <div id="chart-main" class="chart combined detail-primary"></div>
        </div>
        <p id="divergence-note" class="divergence-note"></p>
        <p class="footnote" id="fn-main"></p>
        <div class="chart-wrap">
          ${chartToolbarHtml({
            range: true,
            showOverlay: true,
            kline: true,
            title: tm("detail.chartUnderlyingK"),
          })}
          <div id="chart-u" class="chart kline detail-primary"></div>
        </div>
        <p class="footnote" id="fn-u"></p>
        <div class="chart-wrap">
          ${chartToolbarHtml({
            range: true,
            showOverlay: true,
            kline: true,
            title: tm("detail.chartVolK"),
          })}
          <div id="chart-v" class="chart kline"></div>
        </div>
        <p class="footnote" id="fn-v"></p>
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
  document.querySelector(".chart-refresh")?.addEventListener("click", () => {
    hub.startRefresh("market", marketId);
  });
  bindOverlaySelects();
  bindSubplotSelects();
  bindRangePills();
  bindKlineModeToggle();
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

export function rangePillsHtml() {
  return `<div class="range-pills chart-range-pills">${RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === appState.selectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("")}</div>`;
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
      <option value="donchian_mid">${t("detail.overlayDonchianMid")}</option>
      <option value="donchian_long">${t("detail.overlayDonchianLong")}</option>
      <option value="turtle_mid">${t("detail.overlayTurtleMid")}</option>
      <option value="turtle_long">${t("detail.overlayTurtleLong")}</option>
    </select></label>`;
}

function klineToggleHtml() {
  const mode = appState.klineMode === "line" ? "line" : "candle";
  return `<button type="button" class="chart-toggle kline-mode-toggle${mode === "line" ? " active" : ""}">${klineModeLabel(mode)}</button>`;
}

export function chartToolbarHtml({
  range = false,
  showOverlay = true,
  refresh = false,
  subplot = false,
  kline = false,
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
  const selects = subplot
    ? `<div class="toolbar-selects">${ov}${sub}</div>`
    : `${ov}${toggle}`;
  const ref = refresh && isAdmin() ? `<button type="button" class="btn-refresh chart-refresh"${tooltipTitle(t("refresh.market"))}>↻</button>` : "";
  return `<div class="chart-toolbar">${pills}${titleHtml}${selects}${ref}</div>`;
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
  const shade = "rgba(128,128,128,0.16)";
  return (holds || []).map((h) => [
    { xAxis: h.start, itemStyle: { color: shade } },
    { xAxis: h.end },
  ]);
}

export function cellAction(cell) {
  if (cell === "open" || cell === "flat" || cell === "stop" || cell === "hold") return cell;
  return "none";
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

export function markerActionLines(m, overlay) {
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

export function strategyPclHtml(date, extra, { includeSignal = false } = {}) {
  if (!extra?.daily?.narrative || !extra.dates || !date) return "";
  const i = extra.dates.indexOf(date);
  if (i < 0 || i >= extra.daily.narrative.length) return "";
  const daily = extra.daily;
  const lines = [];
  if (includeSignal) {
    const m = (extra.markers || []).find((x) => x.date === date);
    if (m) {
      lines.push(...markerActionLines(m, extra.overlay));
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

export function candleOhlc(p) {
  const raw = Array.isArray(p.data) ? p.data : p.value;
  if (!Array.isArray(raw) || raw.length < 4) return null;
  if (raw.length === 4) {
    return { open: raw[0], close: raw[1], low: raw[2], high: raw[3] };
  }
  return { open: raw[1], close: raw[2], low: raw[3], high: raw[4] };
}

export function candleAxisTooltip(th, extra, closes, dates) {
  const cfg = tooltipCommon(th);
  cfg.formatter = (params) => {
    const list = Array.isArray(params) ? params : [params];
    const date = list[0]?.axisValueLabel || list[0]?.axisValue || "";
    const rows = [`<div>${date}</div>`];
    const i = (dates || extra?.dates || []).indexOf(date);
    const candle = list.find((x) => x.seriesType === "candlestick");
    let closeValue = null;
    if (candle) {
      const ohlc = candleOhlc(candle);
      if (ohlc && ohlc.close != null && Number.isFinite(Number(ohlc.close))) {
        closeValue = ohlc.close;
      }
    }
    if (closeValue == null && i >= 0) {
      const fromSeries = closes?.[i];
      if (fromSeries != null && Number.isFinite(Number(fromSeries))) closeValue = fromSeries;
    }
    if (closeValue != null) {
      rows.push(formatCloseWithChange(
        t("detail.candleClose"),
        fmtChartValue(closeValue),
        closeChangePct(closes, i),
        th,
      ));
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
      itemStyle: { color: "rgba(128,128,128,0.09)" },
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

export function candleYForIndex(ohlc, available) {
  return (idx, side) => {
    if (available && ohlc) {
      const prefer = side === "buy" ? ohlc.low?.[idx] : ohlc.high?.[idx];
      if (prefer != null && Number.isFinite(Number(prefer))) return prefer;
    }
    return ohlc?.close?.[idx];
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

function channelBand(dates, upperArr, lowerArr, name, stack, lineColor, fillColor) {
  if (!upperArr || !lowerArr) return [];
  const lower = dates.map((_, i) => {
    const u = upperArr[i];
    const lo = lowerArr[i];
    if (u == null || lo == null) return null;
    return Number(lo);
  });
  const band = dates.map((_, i) => {
    const u = upperArr[i];
    const lo = lowerArr[i];
    if (u == null || lo == null) return null;
    return Number(u) - Number(lo);
  });
  const upper = dates.map((_, i) => {
    const u = upperArr[i];
    const lo = lowerArr[i];
    if (u == null || lo == null) return null;
    return Number(u);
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

export function donchianChannelSeries(dates, extra, th) {
  const chart = extra?.strategyChart || extra?.strategy_chart || {};
  if (extra?.chartKind === "turtle") {
    return [
      ...channelBand(
        dates, chart.entry_upper, chart.entry_lower,
        t("detail.legendEntry"), "turtle-entry",
        "rgba(37,99,235,0.7)", "rgba(37,99,235,0.06)",
      ),
      ...channelBand(
        dates, chart.exit_upper, chart.exit_lower,
        t("detail.legendExit"), "turtle-exit",
        "rgba(217,119,6,0.75)", "rgba(217,119,6,0.05)",
      ),
      stopLineSeries(dates, chart.stop),
    ];
  }
  const upper = extra?.chartKind === "donchian" ? chart.upper : extra?.daily?.donchian_upper;
  const lower = extra?.chartKind === "donchian" ? chart.lower : extra?.daily?.donchian_lower;
  return channelBand(
    dates, upper, lower, t("detail.legendDonchian"), "donchian",
    "rgba(37,99,235,0.55)", "rgba(37,99,235,0.08)",
  );
}

export function renderCandles(chart, dates, ohlc, available, name, extra, volume, chartType) {
  if (!chart) return;
  const th = chartTheme();
  const asCandle = chartType !== "line" && available && ohlc;
  const marks = strategyMarkExtras(dates, candleYForIndex(ohlc, asCandle), extra, th);
  const showVol = hasEffectiveVolume(volume);
  const candleData = asCandle
    ? dates.map((_, i) => [ohlc.open?.[i], ohlc.close?.[i], ohlc.low?.[i], ohlc.high?.[i]])
    : (ohlc?.close || []);
  const donchian = volume !== undefined ? donchianChannelSeries(dates, extra, th) : [];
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
  const volumeSeries = showVol
    ? volumeSubplotSeries(dates, volume, ohlc, available, th, { asLine: chartType === "line" })
    : [];
  // Keep overlay markers in legend; omit volume subplot series (副图).
  const legendData = [];
  if (extra?.chartKind === "turtle") {
    legendData.push(t("detail.legendEntry"), t("detail.legendExit"), t("detail.legendStop"));
  } else if (donchian.length) legendData.push(t("detail.legendDonchian"));
  const volAxisLabel = {
    color: th.axis,
    fontSize: 11,
    formatter: (v) => fmtCompactNumber(v),
  };
  const legendTop = 8;
  const plotTop = legendData.length ? 36 : 22;
  const option = {
    backgroundColor: th.chartBg,
    legend: legendData.length
      ? {
          data: legendData,
          top: legendTop,
          textStyle: { color: th.text, fontSize: 11 },
        }
      : undefined,
    tooltip: candleAxisTooltip(th, extra, ohlc?.close || [], dates),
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
            axisLabel: volAxisLabel,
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
  };
  chart.setOption(option, { notMerge: true });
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
    donchian_mid: t("detail.overlayDonchianMid"),
    donchian_long: t("detail.overlayDonchianLong"),
    turtle_mid: t("detail.overlayTurtleMid"),
    turtle_long: t("detail.overlayTurtleLong"),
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
    columns: String(appState.overlay || "").startsWith("donchian_") || String(appState.overlay || "").startsWith("turtle_")
      ? channelReturnColumns()
      : marketReturnColumns(),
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
  if (!s || !isStrategyOverlay(appState.overlay)) {
    beginCompareRequest();
    marketCompareRows = null;
    paintMarketStrategyReturn(s);
    return;
  }
  const token = beginCompareRequest();
  const peers = marketComparePeers();
  marketCompareRows = peers.map((row) => ({ ...row, metrics: null }));
  paintMarketStrategyReturn(s);
  const board = marketBoard(appState.detailCache?.id || parseHash().id);
  try {
    const body = await api(
      `/api/boards/${encodeURIComponent(board)}/strategy-returns?overlay=${encodeURIComponent(appState.overlay)}&range=${encodeURIComponent(appState.selectedRange)}`,
    );
    if (!isCompareCurrent(token)) return;
    const byId = new Map((body.rows || []).map((row) => [row.id, row.metrics]));
    marketCompareRows = peers.map((row) => ({
      ...row,
      metrics: byId.has(row.id) ? byId.get(row.id) : null,
    }));
    paintMarketStrategyReturn(s);
  } catch {
    if (!isCompareCurrent(token)) return;
  }
}

export async function loadSeries() {
  /** 拉当前 range 的序列并画主图、两张 K、融资 overlay（不销毁上方概览柱图）。 */
  beginCompareRequest();
  if (!appState.detailCache) return;
  const marketId = appState.detailCache.id;
  const qs = appState.overlay ? `&overlays=${appState.overlay}` : "";
  const bust = `&_=${Date.now()}`;
  const cacheKey = `${marketId}|${appState.overlay || ""}`;
  let s = appState.detailSeriesPayload;
  if (!s || appState.detailSeriesKey !== cacheKey || s.range !== "ALL") {
    try {
      s = await api(`/api/markets/${marketId}/series?range=ALL${qs}${bust}`);
    } catch (err) {
      try {
        s = await api(`/api/markets/${marketId}/series?range=${appState.selectedRange}${qs}${bust}`);
      } catch (fallbackErr) {
        paintStrategyReturn({ pack: null });
        throw fallbackErr;
      }
    }
    if (s.range === "ALL") {
      appState.detailSeriesPayload = s;
      appState.detailSeriesKey = cacheKey;
    } else {
      appState.detailSeriesPayload = null;
      appState.detailSeriesKey = "";
    }
  }
  appState.seriesFull = s.range === "ALL";
  appState.seriesDates = s.dates || [];
  appState.seriesWindows = s.range_windows || {};
  if (appState.seriesFull) rangeZoomForSeries(s.dates, s.range_windows, appState.selectedRange);
  else appState.detailRangeWindow = { start: 0, end: 100 };
  const main = ensureChart("chart-main");
  const uChart = ensureChart("chart-u");
  const vChart = ensureChart("chart-v");

  const th = chartTheme();
  const legendVol = tm("detail.legendVol");
  const legendRet = tm("detail.legendRet");
  let legendSub = t("detail.legendRv");
  let subSeries = s.atr || [];
  let subAxisName = "ATR";
  if (appState.selectedSubplot === "rv") {
    legendSub = t("detail.legendRealizedVol");
    subSeries = s.realized_vol_pct || [];
    subAxisName = "%";
  }
  const mainHint = tm("detail.chartMainHint");
  // Legend shows main-grid series only; subplot ATR/RV stays off the legend.
  const seriesNames = [legendVol, legendRet];
  const width = main?.getWidth?.() || main?.getDom()?.clientWidth || 320;
  const fitted = fitLegendRowWithHint(th, mainHint, seriesNames, width);
  const chartKind = String(appState.overlay || "").startsWith("turtle_")
    ? "turtle"
    : String(appState.overlay || "").startsWith("donchian_")
      ? "donchian"
      : "";
  const extra = isStrategyOverlay(appState.overlay)
    ? {
      overlay: appState.overlay,
      markers: s.p_v_link_markers || [],
      holds: chartKind ? [] : (s.p_v_link_holds || []),
      daily: chartKind ? {} : (s.p_v_link_daily || {}),
      chartKind,
      strategy_chart: s.strategy_chart || {},
      strategyChart: s.strategy_chart || {},
      dates: s.dates,
    }
    : null;
  const divSeries = appState.overlay === "divergence" && (s.divergence_markers || []).length
    ? [{
        name: t("detail.overlayDiv"),
        type: "scatter",
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: s.divergence_markers.map((m) => {
          const idx = s.dates.indexOf(m.date);
          return idx >= 0 ? [idx, s.vol[idx]] : null;
        }).filter(Boolean),
        symbolSize: 11,
        itemStyle: { color: th.lineSecondary, borderColor: th.chartBg, borderWidth: 1 },
      }]
    : [];

  const underlyingCloses = s.underlying_ohlc?.close || [];
  const mainCloseHeader = (date) => {
    const i = s.dates.indexOf(date);
    if (i < 0) return "";
    const closeValue = underlyingCloses[i];
    if (closeValue == null || !Number.isFinite(Number(closeValue))) return "";
    return formatCloseWithChange(
      t("detail.candleClose"),
      fmtChartValue(closeValue),
      closeChangePct(underlyingCloses, i),
      th,
    );
  };
  main?.setOption({
    backgroundColor: th.chartBg,
    tooltip: orderedAxisTooltip(
      th,
      [legendVol, legendRet, t("detail.overlayDiv"), legendSub],
      [mainHint],
      extra
        ? (date) => strategyPclHtml(date, extra, { includeSignal: true })
        : "",
      mainCloseHeader,
    ),
    legend: fitted.legend,
    dataZoom: detailInsideDataZoom([0, 1], appState.detailRangeWindow),
    axisPointer: {
      link: [{ xAxisIndex: [0, 1] }],
      label: {
        backgroundColor: th.axis,
        formatter: (p) => (typeof p.value === "number" ? fmtChartValue(p.value) : p.value),
      },
    },
    grid: [
      { top: fitted.gridTop, left: 56, right: 56, height: "56%" },
      { top: "74%", left: 56, right: 56, height: "18%" },
    ],
    xAxis: [
      {
        type: "category",
        data: s.dates,
        gridIndex: 0,
        ...axisCommon(),
        splitLine: { show: false },
        axisLabel: { show: false },
      },
      {
        type: "category",
        data: s.dates,
        gridIndex: 1,
        ...axisCommon(),
        splitLine: { show: false },
      },
    ],
    yAxis: [
      {
        type: "value",
        name: "Vol",
        nameLocation: "middle",
        nameGap: 36,
        gridIndex: 0,
        ...axisCommon(),
        splitNumber: 3,
        splitLine: { show: true, lineStyle: { color: th.grid, width: 1, type: "solid" } },
      },
      {
        type: "value",
        name: "%",
        nameLocation: "middle",
        nameGap: 36,
        gridIndex: 0,
        ...axisCommon(),
        splitLine: { show: false },
      },
      { type: "value", name: subAxisName, gridIndex: 1, ...axisCommon(), ...paddedExtent(subSeries) },
    ],
    series: [
      ...hintSeriesStub(mainHint),
      {
        name: legendVol,
        type: "line",
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: s.vol,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
        z: 3,
      },
      {
        name: legendRet,
        type: "line",
        xAxisIndex: 0,
        yAxisIndex: 1,
        data: s.underlying_return_pct,
        showSymbol: false,
        lineStyle: { color: th.lineSecondary, width: th.lineWidthSecondary },
        itemStyle: { color: th.lineSecondary },
        z: 2,
        ...(extra ? strategyMarkExtras(
          s.dates,
          (idx) => s.underlying_return_pct[idx],
          extra,
          th,
        ) : {}),
      },
      ...divSeries,
      {
        name: legendSub,
        type: "line",
        xAxisIndex: 1,
        yAxisIndex: 2,
        data: subSeries,
        showSymbol: false,
        lineStyle: { color: th.lineTertiary, width: th.lineWidthTertiary },
        itemStyle: { color: th.lineTertiary },
        areaStyle: { color: th.accentSoft },
        z: 1,
      },
    ],
  }, { notMerge: true });
  if (main) {
    registerLegendFit(main, th, mainHint, seriesNames, (gridTop) => [
      { top: gridTop, left: 56, right: 56, height: "56%" },
      { top: "74%", left: 56, right: 56, height: "18%" },
    ]);
  }
  bindLegendHintLock(main, mainHint);

  const klineMode = appState.klineMode === "line" ? "line" : "candle";
  renderCandles(uChart, s.dates, s.underlying_ohlc, s.underlying_ohlc_available, tm("detail.chartUnderlyingK"), extra, s.underlying_volume || [], klineMode);
  renderCandles(vChart, s.dates, s.vol_ohlc, s.vol_ohlc_available, tm("detail.chartVolK"), extra, undefined, klineMode);
  renderMarginChart(s);

  clearDetailCursorPin();
  appState.detailChartTrio = [main, uChart, vChart].filter(Boolean);
  bindDetailZoomLink(appState.detailChartTrio);
  bindDetailCursorPin({ charts: appState.detailChartTrio, dates: s.dates });

  footnote("fn-main", s.source, s.as_of, false);
  footnote("fn-u", s.source, s.as_of, !s.underlying_ohlc_available);
  footnote("fn-v", s.source, s.as_of, !s.vol_ohlc_available);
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
