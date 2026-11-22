/** IBIT vs MSTR same-signal strategy return chart for us_ibit_bitvx. */
import { appState } from "./state.js";
import { t } from "./core.js";
import { chartTheme, ensureChart, axisCommon } from "./charts.js";

const echarts = window.echarts;

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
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

function signedCls(value) {
  const n = Number(value);
  if (!Number.isFinite(n) || n === 0) return "";
  return n > 0 ? "pos" : "neg";
}

function metricChip(label, value, kind) {
  const text = kind === "sharpe" ? fmtSharpe(value) : fmtReturnPct(value);
  const cls = kind === "sharpe" ? "" : signedCls(value);
  return `<span class="return-metric${cls ? ` ${cls}` : ""}"><span class="return-metric-label">${esc(label)}</span> ${esc(text)}</span>`;
}

function metricsRow(title, metrics) {
  const m = metrics || {};
  return `<div class="mstr-pair-metrics-leg">
    <strong>${esc(title)}</strong>
    ${metricChip(t("returns.total"), m.total_return, "pct")}
    ${metricChip(t("returns.annualized"), m.annualized_return, "pct")}
    ${metricChip(t("returns.sharpe"), m.sharpe, "sharpe")}
    ${metricChip(t("returns.maxDrawdown"), m.max_drawdown, "pct")}
  </div>`;
}

function returnMarkerPoints(dates, curve, markers, th) {
  const dense = (markers || []).length > 36;
  return (markers || []).map((m) => {
    const idx = dates.indexOf(m.date);
    if (idx < 0) return null;
    const y = curve[idx];
    if (y == null || !Number.isFinite(Number(y))) return null;
    const side = m.side;
    const isLong = side === "buy" || side === "long";
    const isShort = side === "sell" || side === "short";
    if (!isLong && !isShort) return null;
    const tag = isLong ? "B" : "S";
    const color = isLong ? th.signalLong : th.signalShort;
    return {
      name: tag,
      date: m.date,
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

export function mstrPairReturnSectionHtml() {
  return `<section class="mstr-pair-return" id="mstr-pair-return" hidden>
    <div class="chart-wrap">
      <div class="chart-toolbar">
        <div class="chart-toolbar-title" id="mstr-pair-return-title">${esc(t("returns.mstrPairTitle"))}</div>
      </div>
      <div class="mstr-pair-metrics" id="mstr-pair-metrics"></div>
      <div id="chart-mstr-pair" class="chart chart-mstr-pair"></div>
    </div>
  </section>`;
}

function clearPairChart() {
  const el = document.getElementById("chart-mstr-pair");
  const inst = el && echarts?.getInstanceByDom?.(el);
  if (!inst) return;
  inst.dispose();
  appState.charts = (appState.charts || []).filter((c) => c !== inst);
}

export function paintMstrPairReturn({ dates, pair, markers }) {
  const section = document.getElementById("mstr-pair-return");
  if (!section) return;
  const title = document.getElementById("mstr-pair-return-title");
  if (title) title.textContent = t("returns.mstrPairTitle");
  if (!pair || !dates?.length) {
    section.hidden = true;
    clearPairChart();
    const metricsHost = document.getElementById("mstr-pair-metrics");
    if (metricsHost) metricsHost.innerHTML = "";
    return;
  }
  section.hidden = false;
  const ibitLabel = "IBIT";
  const mstrLabel = "MSTR";
  const metricsHost = document.getElementById("mstr-pair-metrics");
  if (metricsHost) {
    metricsHost.innerHTML = [
      metricsRow(ibitLabel, pair.ibit_metrics),
      metricsRow(mstrLabel, pair.mstr_metrics),
    ].join("");
  }
  const chart = ensureChart("chart-mstr-pair");
  if (!chart) return;
  const th = chartTheme();
  const ibitCurve = pair.ibit_curve || [];
  const mstrCurve = pair.mstr_curve || [];
  const n = Math.min(dates.length, ibitCurve.length, mstrCurve.length);
  const xs = dates.slice(0, n);
  const ibitYs = ibitCurve.slice(0, n);
  const mstrYs = mstrCurve.slice(0, n);
  const ibitMarks = returnMarkerPoints(xs, ibitYs, markers, th);
  const mstrMarks = returnMarkerPoints(xs, mstrYs, markers, th);
  chart.setOption({
    backgroundColor: th.chartBg,
    legend: {
      top: 0,
      left: "center",
      data: [ibitLabel, mstrLabel],
      textStyle: { color: th.text, fontSize: 11 },
    },
    grid: { left: 64, right: 24, top: 36, bottom: 28 },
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
          lines.push(`${row.marker}${row.seriesName}: ${fmtReturnPct(row.value)}`);
        }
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
        formatter: (v) => `${(Number(v) * 100).toFixed(0)}%`,
      },
    },
    series: [
      {
        type: "line",
        name: ibitLabel,
        data: ibitYs,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
        markPoint: ibitMarks.length ? {
          z: 8,
          labelLayout: { hideOverlap: true },
          tooltip: { show: false },
          data: ibitMarks,
        } : undefined,
      },
      {
        type: "line",
        name: mstrLabel,
        data: mstrYs,
        showSymbol: false,
        lineStyle: { color: th.lineTertiary, width: th.lineWidthSecondary },
        itemStyle: { color: th.lineTertiary },
        markPoint: mstrMarks.length ? {
          z: 8,
          labelLayout: { hideOverlap: true },
          tooltip: { show: false },
          data: mstrMarks,
        } : undefined,
      },
    ],
  }, { notMerge: true });
  requestAnimationFrame(() => chart.resize());
}
