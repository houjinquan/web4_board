/** Strategy return curve and position-change table shared by vol and options. */
import { appState } from "./state.js";
import { t, fmtNum } from "./core.js";
import { chartTheme, ensureChart, axisCommon } from "./charts.js";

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
      </div>
      <div class="return-metrics" id="strategy-return-metrics"></div>
      <div id="chart-return" class="chart chart-return"></div>
    </div>
    <div class="return-table-wrap">
      <table class="macro-table return-trades" id="strategy-return-table">
        <thead></thead>
        <tbody></tbody>
      </table>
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

function metricHtml(label, text, cls) {
  const extra = cls ? ` ${cls}` : "";
  return `<div class="return-metric"><span class="label">${esc(label)}</span><span class="value${extra}">${esc(text)}</span></div>`;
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

function paintCurve(dates, curve, buyHoldCurve, markers) {
  const el = document.getElementById("chart-return");
  if (!el) return;
  const chart = ensureChart("chart-return");
  if (!chart) return;
  const th = chartTheme();
  const n = Math.min(dates.length, (curve || []).length);
  const xs = dates.slice(0, n);
  const ys = (curve || []).slice(0, n);
  const bh = (buyHoldCurve || []).slice(0, n);
  const hasBuyHold = bh.some((v) => v != null && Number.isFinite(Number(v)));
  const markData = returnMarkerPoints(xs, ys, markers, th);
  const tipByDate = new Map(markData.map((p) => [p.date, p.tip]));
  const series = [{
    type: "line",
    name: t("returns.title"),
    data: ys,
    showSymbol: false,
    lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
    itemStyle: { color: th.linePrimary },
    markPoint: markData.length ? {
      z: 8,
      labelLayout: { hideOverlap: true },
      tooltip: { show: false },
      data: markData,
    } : undefined,
  }];
  if (hasBuyHold) {
    series.push({
      type: "line",
      name: t("returns.buyHoldCurve"),
      data: bh,
      showSymbol: false,
      lineStyle: {
        color: th.lineSecondary,
        width: th.lineWidthSecondary,
        type: "dashed",
      },
      itemStyle: { color: th.lineSecondary },
    });
  }
  chart.setOption({
    backgroundColor: th.chartBg,
    grid: { left: 64, right: 24, top: hasBuyHold ? 36 : 22, bottom: 28 },
    legend: hasBuyHold ? {
      top: 0,
      right: 8,
      textStyle: { color: th.text, fontSize: 11 },
      itemWidth: 14,
      itemHeight: 8,
    } : undefined,
    tooltip: {
      trigger: "axis",
      backgroundColor: th.surface,
      borderColor: th.border,
      textStyle: { color: th.text, fontSize: 12 },
      formatter: (params) => {
        const rows = Array.isArray(params) ? params : [params];
        if (!rows.length) return "";
        const date = rows[0].axisValueLabel ?? rows[0].axisValue ?? "";
        const lines = [`${date}`];
        for (const row of rows) {
          const val = row.value;
          lines.push(`${row.marker}${row.seriesName}: ${fmtReturnPct(val)}`);
        }
        const tip = tipByDate.get(date);
        if (tip) lines.push(tip);
        return lines.join("<br/>");
      },
    },
    xAxis: {
      type: "category",
      data: xs,
      ...axisCommon(),
      splitLine: { show: false },
    },
    yAxis: {
      type: "value",
      scale: true,
      ...axisCommon(),
      axisLabel: {
        color: th.axis,
        fontSize: 11,
        formatter: (v) => `${(Number(v) * 100).toFixed(1)}%`,
      },
    },
    series,
  }, { notMerge: true });
  requestAnimationFrame(() => chart.resize());
}

function bindTradeFilters(table, rows, columns, formatCell) {
  const allowed = {};
  const tbody = table.querySelector("tbody");
  const shown = rows.map((row) => ({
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
    tbody.innerHTML = visible.map(({ text }) => (
      `<tr>${columns.map((col) => `<td>${esc(text[col.key])}</td>`).join("")}</tr>`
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
      if (pop) pop.hidden = !pop.hidden;
    };
  });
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

export function paintStrategyReturn({ title, pack, dates, columns, formatCell, markers = [] }) {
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
  const metrics = pack.metrics || {};
  const host = document.getElementById("strategy-return-metrics");
  if (host) {
    host.innerHTML = [
      metricHtml(t("returns.total"), fmtReturnPct(metrics.total_return), signedCls(metrics.total_return)),
      metricHtml(t("returns.annualized"), fmtReturnPct(metrics.annualized_return), signedCls(metrics.annualized_return)),
      metricHtml(t("returns.sharpe"), fmtSharpe(metrics.sharpe), ""),
      metricHtml(t("returns.maxDrawdown"), fmtReturnPct(metrics.max_drawdown), signedCls(metrics.max_drawdown)),
      metricHtml(t("returns.buyHoldTotal"), fmtReturnPct(metrics.buy_hold_total_return), signedCls(metrics.buy_hold_total_return)),
      metricHtml(t("returns.buyHoldAnnualized"), fmtReturnPct(metrics.buy_hold_annualized_return), signedCls(metrics.buy_hold_annualized_return)),
      metricHtml(t("returns.buyHoldMaxDrawdown"), fmtReturnPct(metrics.buy_hold_max_drawdown), signedCls(metrics.buy_hold_max_drawdown)),
      metricHtml(t("returns.trades"), fmtTradeCount(metrics.n_trades), ""),
      metricHtml(t("returns.winRate"), fmtReturnPct(metrics.win_rate), ""),
    ].join("");
  }
  paintCurve(dates || [], pack.curve || [], pack.buy_hold_curve || [], markers || []);
  renderTradeTable(pack.trades || [], columns, formatCell);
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
  if (key === "position") return t(`returns.position.${row.position}`);
  return row[key] == null ? "" : String(row[key]);
}

export function formatOptionTrade(key, row) {
  if (key === "score") return row.score == null ? "—" : fmtNum(row.score, 1);
  return row[key] == null || row[key] === "" ? "—" : String(row[key]);
}
