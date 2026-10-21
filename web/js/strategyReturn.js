/** Strategy return curve and position-change table shared by vol and options. */
import { appState, saveSessionUi } from "./state.js";
import { t, fmtNum } from "./core.js";
import { chartTheme, ensureChart, axisCommon } from "./charts.js";
import {
  BUY_HOLD_ID,
  activeOverlayIds,
  overlayMenuIds,
  sortCompareRows,
  tradeCellTone,
} from "./returnOverlay.js";

const echarts = window.echarts;

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function klineModeLabel(mode) {
  return mode === "line" ? t("detail.chartLine") : t("detail.chartCandle");
}

export function strategyReturnSectionHtml({ leading = "", trailing = "" } = {}) {
  return `<section class="strategy-return" id="strategy-return" hidden>
    <div class="chart-wrap">
      <div class="chart-toolbar">
        ${leading}
        <div class="chart-toolbar-title" id="strategy-return-title">${t("returns.title")}</div>
        ${trailing}
        <div class="return-overlay" id="return-overlay"></div>
      </div>
      <div id="chart-return" class="chart chart-return"></div>
    </div>
    <div class="return-tables${appState.returnTradesCollapsed ? " trades-collapsed" : ""}">
      <div class="return-trades-col">
        <button type="button" class="return-trades-toggle" id="return-trades-toggle" aria-expanded="${appState.returnTradesCollapsed ? "false" : "true"}" aria-label="${esc(appState.returnTradesCollapsed ? t("returns.expandTrades") : t("returns.collapseTrades"))}">${appState.returnTradesCollapsed ? "›" : "‹"}</button>
        <div class="return-trades-scroll">
          <table class="macro-table return-trades" id="strategy-return-table">
            <thead></thead>
            <tbody></tbody>
          </table>
        </div>
      </div>
      <div class="return-compare-scroll">
        <table class="macro-table return-compare" id="strategy-return-compare">
          <thead></thead>
          <tbody></tbody>
        </table>
      </div>
    </div>
  </section>`;
}

export function windowSliceDates(dates, rangeWindows, rangeKey) {
  const list = dates || [];
  const bounds = rangeWindows && rangeWindows[rangeKey];
  if (!Array.isArray(bounds) || bounds.length < 2 || !list.length) return list.slice();
  const last = list.length - 1;
  const i0 = Math.max(0, Math.min(last, Number(bounds[0]) || 0));
  const i1 = Math.max(i0, Math.min(last, Number(bounds[1])));
  return list.slice(i0, i1 + 1);
}

function fmtReturnPct(value) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  const n = Number(value) * 100;
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(2)}%`;
}

function fmtSharpe(value) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  return Number(value).toFixed(2);
}

function fmtTradeCount(value) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  return String(Math.round(Number(value)));
}

function signedCls(value) {
  const n = Number(value);
  if (!Number.isFinite(n) || n === 0) return "";
  return n > 0 ? "pos" : "neg";
}

function clearReturnChart() {
  const el = document.getElementById("chart-return");
  const inst = el && echarts?.getInstanceByDom?.(el);
  if (!inst) return;
  inst.dispose();
  appState.charts = appState.charts.filter((c) => c !== inst);
}

function markerTipText(marker) {
  const date = marker?.date || "";
  if (marker?.narrative) {
    return `${date} · ${t(`p_v_link.narrative.${marker.narrative || "none"}`)}`;
  }
  if (marker?.signal) return `${date} · ${marker.signal}`;
  if (marker?.reason) return `${date} · ${marker.reason}`;
  return date;
}

function returnMarkerPoints(dates, curve, markers, th) {
  const dense = (markers || []).length > 36;
  return (markers || []).map((m) => {
    const idx = dates.indexOf(m.date);
    if (idx < 0) return null;
    const y = curve[idx];
    if (y == null || !Number.isFinite(Number(y))) return null;
    const side = m.side;
    if (side === "wait") return null;
    const isLong = side === "buy" || side === "long";
    const isShort = side === "sell" || side === "short";
    if (!isLong && !isShort) return null;
    const tag = isLong ? "B" : "S";
    const color = isLong ? th.signalLong : th.signalShort;
    return {
      name: tag,
      date: m.date,
      tip: markerTipText(m),
      coord: [m.date, y],
      symbol: "path://M4 0 L8 6 L5.2 6 L5.2 20 L2.8 20 L2.8 6 L0 6 Z",
      symbolSize: dense ? [7 * 1.6, 16] : [8 * 1.8, 20],
      symbolOffset: isLong ? [0, dense ? 12 : 14] : [0, dense ? -12 : -14],
      symbolRotate: isLong ? 0 : 180,
      itemStyle: { color },
      label: {
        show: true,
        formatter: tag,
        position: isLong ? "bottom" : "top",
        color,
        fontSize: dense ? 9 : 10,
        fontWeight: 700,
        distance: 1,
      },
    };
  }).filter(Boolean);
}

function fmtWeightPct(value) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  return `${(Number(value) * 100).toFixed(1)}%`;
}

function lineStyleFor(th, color, dashed, primary) {
  return {
    color: color || th.linePrimary,
    width: primary ? th.lineWidthPrimary : th.lineWidthSecondary,
    type: dashed ? "dashed" : "solid",
  };
}

function paintCurve(dates, primaryLabel, curve, position, extras, markers) {
  const el = document.getElementById("chart-return");
  if (!el) return;
  const chart = ensureChart("chart-return");
  if (!chart) return;
  const th = chartTheme();
  const n = Math.min(dates.length, (curve || []).length);
  const xs = dates.slice(0, n);
  const ys = (curve || []).slice(0, n);
  const weights = (position || []).slice(0, n);
  const markData = returnMarkerPoints(xs, ys, markers, th);
  const tipByDate = new Map(markData.map((p) => [p.date, p.tip]));
  const lines = [{
    name: primaryLabel,
    data: ys,
    position: weights,
    color: th.linePrimary,
    dashed: false,
    primary: true,
  }];
  for (const extra of extras || []) {
    const data = (extra.data || []).slice(0, n);
    if (!data.some((v) => v != null && Number.isFinite(Number(v)))) continue;
    lines.push({
      name: extra.name,
      data,
      position: (extra.position || []).slice(0, n),
      color: extra.color,
      dashed: !!extra.dashed,
      primary: false,
    });
  }
  const series = [];
  for (const line of lines) {
    series.push({
      type: "line",
      name: line.name,
      data: line.data,
      xAxisIndex: 0,
      yAxisIndex: 0,
      showSymbol: false,
      lineStyle: lineStyleFor(th, line.color, line.dashed, line.primary),
      itemStyle: { color: line.color || th.linePrimary },
      markPoint: line.primary && markData.length ? {
        z: 8,
        labelLayout: { hideOverlap: true },
        tooltip: { show: false },
        data: markData,
      } : undefined,
    });
  }
  const returnCount = series.length;
  for (const line of lines) {
    series.push({
      type: "line",
      name: line.name,
      data: line.position,
      xAxisIndex: 1,
      yAxisIndex: 1,
      step: "end",
      showSymbol: false,
      lineStyle: lineStyleFor(th, line.color, line.dashed, line.primary),
      itemStyle: { color: line.color || th.linePrimary },
    });
  }
  const showLegend = new Set(lines.map((line) => line.name)).size > 1;
  const axis = {
    type: "category",
    data: xs,
    ...axisCommon(),
    splitLine: { show: false },
  };
  chart.setOption({
    backgroundColor: th.chartBg,
    grid: [
      { left: 64, right: 24, top: showLegend ? 36 : 22, height: "58%" },
      { left: 64, right: 24, top: "78%", height: "16%" },
    ],
    legend: showLegend ? {
      top: 0,
      left: "center",
      textStyle: { color: th.text, fontSize: 11 },
      itemWidth: 14,
      itemHeight: 8,
    } : undefined,
    axisPointer: { link: [{ xAxisIndex: [0, 1] }] },
    tooltip: {
      trigger: "axis",
      backgroundColor: th.surface,
      borderColor: th.border,
      textStyle: { color: th.text, fontSize: 12 },
      formatter: (params) => {
        const rows = Array.isArray(params) ? params : [params];
        if (!rows.length) return "";
        const date = rows[0].axisValueLabel ?? rows[0].axisValue ?? "";
        const linesOut = [`${date}`];
        for (const row of rows) {
          const text = row.seriesIndex >= returnCount ? fmtWeightPct(row.value) : fmtReturnPct(row.value);
          const prefix = row.seriesIndex >= returnCount ? `${t("returns.positionWeight")} ` : "";
          linesOut.push(`${row.marker}${prefix}${row.seriesName}: ${text}`);
        }
        const tip = tipByDate.get(date);
        if (tip) linesOut.push(tip);
        return linesOut.join("<br/>");
      },
    },
    xAxis: [
      { ...axis, gridIndex: 0, axisLabel: { show: false } },
      { ...axis, gridIndex: 1 },
    ],
    yAxis: [
      {
        type: "value",
        scale: true,
        gridIndex: 0,
        ...axisCommon(),
        axisLabel: {
          color: th.axis,
          fontSize: 11,
          formatter: (v) => `${(Number(v) * 100).toFixed(1)}%`,
        },
      },
      {
        type: "value",
        scale: true,
        gridIndex: 1,
        name: t("returns.positionWeight"),
        nameTextStyle: { color: th.axis, fontSize: 11 },
        ...axisCommon(),
        axisLabel: {
          color: th.axis,
          fontSize: 11,
          formatter: (v) => fmtWeightPct(v),
        },
      },
    ],
    series,
  }, { notMerge: true });
  requestAnimationFrame(() => chart.resize());
}

function tradeCellHtml(col, row, text) {
  const tone = tradeCellTone(col.key, row[col.key]);
  const cls = tone ? ` class="${tone}"` : "";
  return `<td${cls}>${esc(text)}</td>`;
}

function bindTradeFilters(table, rows, columns, formatCell) {
  const allowed = {};
  const tbody = table.querySelector("tbody");
  const shown = rows.map((row) => ({
    row,
    text: Object.fromEntries(columns.map((col) => [col.key, formatCell(col.key, row)])),
  }));

  function apply() {
    const visible = shown.filter(({ text }) => columns.every((col) => {
      const picked = allowed[col.key];
      if (!picked) return true;
      return picked.has(text[col.key]);
    }));
    if (!visible.length) {
      tbody.innerHTML = `<tr><td colspan="${columns.length}" class="muted">${esc(t("returns.empty"))}</td></tr>`;
      return;
    }
    tbody.innerHTML = visible.map(({ row, text }) => (
      `<tr>${columns.map((col) => tradeCellHtml(col, row, text[col.key])).join("")}</tr>`
    )).join("");
  }

  table.querySelectorAll(".col-filter-btn").forEach((btn) => {
    btn.onclick = (event) => {
      event.stopPropagation();
      const col = btn.dataset.col;
      table.querySelectorAll(".col-filter-pop").forEach((pop) => {
        if (pop.dataset.col !== col) pop.hidden = true;
      });
      const pop = table.querySelector(`.col-filter-pop[data-col="${CSS.escape(col)}"]`);
      if (!pop) return;
      const opening = pop.hidden;
      pop.hidden = !pop.hidden;
      if (opening) {
        const rect = btn.getBoundingClientRect();
        pop.style.position = "fixed";
        pop.style.top = `${rect.bottom + 4}px`;
        pop.style.left = `${rect.left}px`;
      }
    };
  });
  const scroller = table.closest(".return-trades-scroll");
  if (scroller) {
    scroller.onscroll = () => {
      table.querySelectorAll(".col-filter-pop").forEach((pop) => { pop.hidden = true; });
    };
  }
  table.querySelectorAll(".col-filter-pop input").forEach((input) => {
    input.onchange = () => {
      const col = input.dataset.col;
      const boxes = [...table.querySelectorAll(`.col-filter-pop[data-col="${CSS.escape(col)}"] input`)];
      const picked = boxes.filter((box) => box.checked).map((box) => box.value);
      allowed[col] = picked.length === boxes.length ? null : new Set(picked);
      apply();
    };
  });
  const closePops = (event) => {
    if (!table.isConnected) {
      document.removeEventListener("click", closePops);
      return;
    }
    if (event.target.closest(".col-filter-pop, .col-filter-btn")) return;
    table.querySelectorAll(".col-filter-pop").forEach((pop) => { pop.hidden = true; });
  };
  if (table._closePops) document.removeEventListener("click", table._closePops);
  table._closePops = closePops;
  document.addEventListener("click", closePops);
  apply();
}

function renderTradeTable(rows, columns, formatCell) {
  const table = document.getElementById("strategy-return-table");
  if (!table) return;
  const head = columns.map((col) => {
    const values = [...new Set(rows.map((row) => formatCell(col.key, row)))];
    const options = values.map((value) => (
      `<label class="col-filter-opt"><input type="checkbox" data-col="${esc(col.key)}" value="${esc(value)}" checked><span>${esc(value)}</span></label>`
    )).join("");
    return `<th><div class="col-filter-head"><span>${esc(col.label)}</span><button type="button" class="col-filter-btn" data-col="${esc(col.key)}" aria-label="${esc(col.label)}" aria-expanded="false">▾</button></div><div class="col-filter-pop" data-col="${esc(col.key)}" hidden>${options}</div></th>`;
  }).join("");
  table.querySelector("thead").innerHTML = `<tr>${head}</tr>`;
  bindTradeFilters(table, rows, columns, formatCell);
}

const COMPARE_COLOR_KEYS = new Set([
  "total_return",
  "annualized_return",
  "max_drawdown",
  "buy_hold_total_return",
  "buy_hold_annualized_return",
  "buy_hold_max_drawdown",
]);

function compareText(key, metrics) {
  if (!metrics) return "—";
  if (key === "sharpe") return fmtSharpe(metrics.sharpe);
  if (key === "n_trades") return fmtTradeCount(metrics.n_trades);
  return fmtReturnPct(metrics[key]);
}

function renderOverlayMenu({ familyIds, primaryId, overlayLabels, onOverlaysChange }) {
  const host = document.getElementById("return-overlay");
  if (!host) return;
  const wasOpen = host.querySelector(".return-overlay-pop")?.hidden === false;
  const menuIds = overlayMenuIds(familyIds || [], primaryId);
  const active = new Set(activeOverlayIds(appState.returnOverlays, familyIds || [], primaryId));
  const options = menuIds.map((id) => {
    const label = (overlayLabels && overlayLabels[id]) || id;
    const checked = active.has(id) ? " checked" : "";
    return `<label class="col-filter-opt"><input type="checkbox" data-overlay="${esc(id)}"${checked}><span>${esc(label)}</span></label>`;
  }).join("");
  host.innerHTML = `<div class="return-overlay-menu"><button type="button" class="chart-toggle return-overlay-btn">${esc(t("returns.overlay"))}</button><div class="col-filter-pop return-overlay-pop"${wasOpen ? "" : " hidden"}>${options}</div></div>`;
  const pop = host.querySelector(".return-overlay-pop");
  host.querySelector(".return-overlay-btn").onclick = (event) => {
    event.stopPropagation();
    pop.hidden = !pop.hidden;
  };
  const closeOverlay = (event) => {
    if (!host.isConnected) {
      document.removeEventListener("click", closeOverlay);
      document.removeEventListener("keydown", closeOverlay);
      return;
    }
    if (event.type === "keydown") {
      if (event.key === "Escape") pop.hidden = true;
      return;
    }
    if (event.target.closest(".return-overlay-menu")) return;
    pop.hidden = true;
  };
  if (host._closeOverlay) {
    document.removeEventListener("click", host._closeOverlay);
    document.removeEventListener("keydown", host._closeOverlay);
  }
  host._closeOverlay = closeOverlay;
  document.addEventListener("click", closeOverlay);
  document.addEventListener("keydown", closeOverlay);
  host.querySelectorAll("input[data-overlay]").forEach((input) => {
    input.onchange = () => {
      const menu = new Set(menuIds);
      const kept = (appState.returnOverlays || []).filter((id) => !menu.has(id) && id !== primaryId);
      const picked = menuIds.filter((id) => host.querySelector(`input[data-overlay="${CSS.escape(id)}"]`)?.checked);
      if (typeof onOverlaysChange === "function") onOverlaysChange([...kept, ...picked]);
    };
  });
}

function overlaySeries(pack, packsById, familyIds, primaryId, overlayLabels) {
  const th = chartTheme();
  const palette = [th.lineTertiary, th.signalLong, th.signalShort];
  let colorIndex = 0;
  const extras = [];
  for (const id of activeOverlayIds(appState.returnOverlays, familyIds, primaryId)) {
    if (id === BUY_HOLD_ID) {
      const held = pack?.buy_hold_curve || [];
      extras.push({
        name: (overlayLabels && overlayLabels[id]) || t("returns.buyHoldCurve"),
        data: held,
        position: held.map(() => 1),
        dashed: true,
        color: th.lineSecondary,
      });
      continue;
    }
    const other = packsById?.[id];
    if (!other) continue;
    extras.push({
      name: (overlayLabels && overlayLabels[id]) || id,
      data: other.curve || [],
      position: other.position || [],
      dashed: true,
      color: palette[colorIndex % palette.length],
    });
    colorIndex += 1;
  }
  return extras;
}

function applyReturnTradesCollapse() {
  const tables = document.querySelector("#strategy-return .return-tables");
  const btn = document.getElementById("return-trades-toggle");
  if (!tables || !btn) return;
  const collapsed = !!appState.returnTradesCollapsed;
  tables.classList.toggle("trades-collapsed", collapsed);
  btn.setAttribute("aria-expanded", collapsed ? "false" : "true");
  btn.setAttribute("aria-label", collapsed ? t("returns.expandTrades") : t("returns.collapseTrades"));
  btn.textContent = collapsed ? "›" : "‹";
}

function bindReturnTradesToggle() {
  const btn = document.getElementById("return-trades-toggle");
  if (!btn) return;
  if (btn.dataset.bound !== "1") {
    btn.dataset.bound = "1";
    btn.addEventListener("click", () => {
      appState.returnTradesCollapsed = !appState.returnTradesCollapsed;
      saveSessionUi();
      applyReturnTradesCollapse();
    });
  }
  applyReturnTradesCollapse();
}

export function paintStrategyReturn({
  title,
  pack,
  dates,
  columns,
  formatCell,
  markers = [],
  primaryId = "",
  primaryLabel = "",
  familyIds = [],
  overlayLabels = {},
  packsById = {},
  compareRows = [],
  onOverlaysChange,
} = {}) {
  const section = document.getElementById("strategy-return");
  if (!section) return;
  if (!pack) {
    section.hidden = true;
    clearReturnChart();
    return;
  }
  section.hidden = false;
  const titleEl = document.getElementById("strategy-return-title");
  if (titleEl) titleEl.textContent = title || t("returns.title");
  bindReturnTradesToggle();
  renderOverlayMenu({ familyIds, primaryId, overlayLabels, onOverlaysChange });
  paintCurve(
    dates || [],
    primaryLabel,
    pack.curve || [],
    pack.position || [],
    overlaySeries(pack, packsById, familyIds, primaryId, overlayLabels),
    markers || [],
  );
  renderTradeTable(pack.trades || [], columns, formatCell);
  renderCompareTable(compareRows, primaryLabel);
}

export function marketReturnColumns() {
  return [
    { key: "date", label: t("returns.colDate") },
    { key: "narrative", label: t("returns.colNarrative") },
    { key: "side", label: t("returns.colSide") },
    { key: "action", label: t("returns.colAction") },
    { key: "position", label: t("returns.colPosition") },
  ];
}

export function channelReturnColumns() {
  return [
    { key: "date", label: t("returns.colDate") },
    { key: "side", label: t("returns.colSide") },
    { key: "action", label: t("returns.colAction") },
    { key: "position", label: t("returns.colPosition") },
  ];
}

export function optionReturnColumns() {
  return [
    { key: "date", label: t("returns.colDate") },
    { key: "signal", label: t("returns.colSignal") },
    { key: "patterns", label: t("returns.colPatterns") },
    { key: "score", label: t("returns.colScore") },
    { key: "reason", label: t("returns.colReason") },
  ];
}

export function formatMarketTrade(key, row) {
  if (key === "narrative") return t(`p_v_link.narrative.${row.narrative || "none"}`);
  if (key === "side") return t(`returns.side.${row.side}`);
  if (key === "action") return t(`returns.action.${row.action}`);
  if (key === "position") {
    const units = Number(row.units);
    if (Number.isFinite(units) && units > 0) {
      const label = row.position === "short" ? "returns.unitShort" : "returns.unitLong";
      return t(label, { n: units });
    }
    return t(`returns.position.${row.position}`);
  }
  return row[key] == null ? "" : String(row[key]);
}

export function formatOptionTrade(key, row) {
  if (key === "score") return row.score == null ? "—" : fmtNum(row.score, 1);
  return row[key] == null || row[key] === "" ? "—" : String(row[key]);
}

function renderCompareTable(rows, primaryLabel) {
  const table = document.getElementById("strategy-return-compare");
  if (!table) return;
  const columns = [
    { key: "name", label: t("returns.colInstrument") },
    { key: "strategy", label: t("returns.colStrategy") },
    { key: "total_return", label: t("returns.total") },
    { key: "annualized_return", label: t("returns.colAnnualized") },
    { key: "sharpe", label: t("returns.sharpe") },
    { key: "max_drawdown", label: t("returns.maxDrawdown") },
    { key: "buy_hold_total_return", label: t("returns.buyHoldTotal") },
    { key: "buy_hold_annualized_return", label: t("returns.buyHoldAnnualized") },
    { key: "buy_hold_max_drawdown", label: t("returns.buyHoldMaxDrawdown") },
    { key: "n_trades", label: t("returns.trades") },
    { key: "win_rate", label: t("returns.winRate") },
  ];
  table.querySelector("thead").innerHTML = `<tr>${columns.map((col) => `<th>${esc(col.label)}</th>`).join("")}</tr>`;
  const ranked = sortCompareRows((rows || []).map((row, order) => {
    const raw = row.metrics ? Number(row.metrics.total_return) : NaN;
    return {
      ...row,
      totalReturn: Number.isFinite(raw) ? raw : null,
      order,
    };
  }));
  const body = ranked.map((row) => {
    const cells = columns.map((col) => {
      if (col.key === "name") {
        return `<td><a href="${esc(row.href || "")}">${esc(row.name || "")}</a></td>`;
      }
      if (col.key === "strategy") return `<td>${esc(primaryLabel || "")}</td>`;
      const text = compareText(col.key, row.metrics);
      const cls = ["num"];
      if (row.metrics && COMPARE_COLOR_KEYS.has(col.key)) {
        const tone = signedCls(row.metrics[col.key]);
        if (tone) cls.push(tone);
      }
      return `<td class="${cls.join(" ")}">${esc(text)}</td>`;
    }).join("");
    return `<tr class="${row.active ? "active" : ""}">${cells}</tr>`;
  }).join("");
  table.querySelector("tbody").innerHTML = body;
}
