/** Term structure board: VIX 1D–1Y curve strip, term hero, and VIX / tenor ratio chart. */
import { appState } from "./state.js";
import { t, fmtNum, signedClass, marketBoard } from "./core.js";
import {
  chartTheme, tooltipCommon, axisCommon, chartGrid, fitLegendRowWithHint,
  registerLegendFit, detailInsideDataZoom,
} from "./charts.js";
import { boldTipLabel, tipChild, formatCloseWithChange } from "./pvLinkTooltip.js";

export const TERM_CURVE_POINTS = [
  { id: "us_spx_vix1d", label: "1D" },
  { id: "us_spx_vix9d", label: "9D" },
  { id: "us_spx_vix", label: "VIX" },
  { id: "us_spx_vix3m", label: "3M" },
  { id: "us_spx_vix6m", label: "6M" },
  { id: "us_spx_vix1y", label: "1Y" },
];

export function isTermMarket(id) {
  return marketBoard(id) === "term";
}

function ratioWindowPct(d, key) {
  const fromWin = d.stats_by_window?.[key]?.term_ratio_percentile;
  if (fromWin != null) return Number(fromWin);
  if (key === "10Y" && d.term_ratio_percentile != null) return Number(d.term_ratio_percentile);
  return null;
}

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

export function termHeroHtml(d, { windowPct, heroMetricHtml }) {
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

export function fmtTermPctNum(v) {
  if (v == null || Number.isNaN(Number(v))) return t("p_v_link.pcl.dash");
  return Number(v).toFixed(0);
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
