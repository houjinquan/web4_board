/** Capital expenditure macro tab: compare stack, company annual guidance/forecast, cash combo. */
import { CAPEX_TICKERS, RANGE_MONTHS, appState } from "./state.js";
import { t, echartsTooltipsEnabled } from "./core.js";
import { chartTheme, fmtChartValue, detailInsideDataZoom } from "./charts.js";
import {
  unitLabel, footnoteHtml, macroChartBlockHtml, registerMacroZoomer,
  bindMacroChartZoom, comboTooltip, marketComboTheme, paintCompanyCashFlowCombo,
} from "./macroChartKit.js";

const echarts = window.echarts;

export function capexCacheId(familyId) {
  return familyId === "six" ? "six" : `capex_${familyId}`;
}

export function capexAnnualZoomWindow(years, rangeKey, anchorYear) {
  const n = (years || []).length;
  if (!n) return { startValue: 0, endValue: 0 };
  const last = n - 1;
  const months = RANGE_MONTHS[rangeKey];
  if (!months) return { startValue: 0, endValue: last };
  const span = Math.max(1, Math.ceil(months / 12));
  let anchor = years.findIndex((y) => Number(y) >= Number(anchorYear));
  if (anchor < 0) anchor = last;
  const anchorValue = Number(years[anchor]);
  let start = years.findIndex((y) => Number(y) > anchorValue - span);
  if (start < 0 || start > anchor) start = anchor;
  return { startValue: start, endValue: last };
}

function capexStackPoint(value, ticker) {
  if (value == null || Number.isNaN(Number(value))) return null;
  return { value: Number(value), ticker };
}

function capexPeriodLabel(kind, year, quarter) {
  if (kind === "fiscal") return t("macro.charts.capexFiscalYear", { year });
  if (kind === "quarter") return t("macro.charts.capexQuarter", { year, q: quarter });
  return t("macro.charts.capexCalendarYear", { year });
}

function capexNum(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(1).replace(/\.0$/, "");
}

function capexRangeText(guide, unit) {
  const body = guide.low != null && guide.high != null
    ? `${capexNum(guide.low)}–${capexNum(guide.high)}`
    : capexNum(guide.point ?? guide.midpoint);
  return unit ? `${body} ${unit}` : body;
}

function capexYearRanges(years, fmt) {
  const sorted = Array.from(new Set(years)).filter((y) => Number.isFinite(y)).sort((a, b) => a - b);
  const parts = [];
  let i = 0;
  while (i < sorted.length) {
    let j = i;
    while (j + 1 < sorted.length && sorted[j + 1] === sorted[j] + 1) j += 1;
    parts.push(j > i ? `${fmt(sorted[i])}–${fmt(sorted[j])}` : fmt(sorted[i]));
    i = j + 1;
  }
  return parts.join(", ");
}

function capexShade(hex, idx, count) {
  const mix = count > 1 ? (idx / (count - 1)) * 0.55 : 0;
  const rgb = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return `#${rgb.map((v) => Math.round(v + (255 - v) * mix).toString(16).padStart(2, "0")).join("")}`;
}

function capexLeftYAxis(unit, theme) {
  return {
    type: "value",
    name: unit,
    nameLocation: "middle",
    nameGap: unit ? 42 : 28,
    nameTextStyle: { color: theme.axis, fontSize: 11, align: "center" },
    axisLabel: { color: theme.axis },
    splitLine: { lineStyle: { color: theme.grid } },
  };
}

function initCapexBarChart(el, categories, series, extra = {}) {
  if (!el || typeof echarts === "undefined") return;
  el.textContent = "";
  if (!categories.length) {
    el.textContent = t("macro.missing");
    return;
  }
  const theme = chartTheme();
  const unit = extra.unit || unitLabel("billions");
  const rightUnit = extra.rightUnit || "";
  const years = extra.years || categories;
  const windowFor = (rangeKey) => capexAnnualZoomWindow(years, rangeKey, extra.anchorYear);
  const initial = windowFor(appState.capexSelectedRange);
  const zoom = {
    ...detailInsideDataZoom(0)[0],
    minValueSpan: 0,
    startValue: initial.startValue,
    endValue: initial.endValue,
  };
  delete zoom.start;
  delete zoom.end;
  const chart = echarts.init(el);
  appState.charts.push(chart);
  chart.setOption({
    backgroundColor: "transparent",
    legend: {
      top: 0,
      left: "center",
      data: extra.legend || [],
      textStyle: { color: theme.text, fontSize: 11 },
      inactiveColor: theme.muted,
    },
    grid: { left: unit ? 56 : 48, right: rightUnit ? 56 : 16, top: 36, bottom: 36 },
    tooltip: extra.tooltip || {
      trigger: "axis",
      confine: true,
      show: true,
      showContent: echartsTooltipsEnabled(),
      valueFormatter: fmtChartValue,
    },
    dataZoom: [zoom],
    xAxis: {
      type: "category",
      data: categories,
      axisLabel: { color: theme.axis },
      axisLine: { lineStyle: { color: theme.axis } },
    },
    yAxis: rightUnit
      ? [
        capexLeftYAxis(unit, theme),
        {
          type: "value",
          name: rightUnit,
          nameLocation: "middle",
          nameGap: 42,
          nameTextStyle: { color: theme.axis, fontSize: 11 },
          scale: true,
          axisLabel: { color: theme.axis },
          splitLine: { show: false },
          axisLine: { show: false },
        },
      ]
      : capexLeftYAxis(unit, theme),
    series,
  });
  registerMacroZoomer(chart, (rangeKey) => {
    const w = windowFor(rangeKey);
    chart.dispatchAction({ type: "dataZoom", startValue: w.startValue, endValue: w.endValue });
  });
  bindMacroChartZoom(chart, "capexSelectedRange");
}

export function paintCapexCompareChart(detail) {
  const panel = detail?.capex_panel;
  const el = document.getElementById("fam-chart-capex-compare");
  if (!el) return;
  if (!panel || panel.kind !== "compare" || !(panel.years || []).length) {
    el.textContent = t("macro.missing");
    return;
  }
  const years = panel.years.map(String);
  const tickers = panel.tickers || CAPEX_TICKERS;
  const actualName = t("macro.charts.capexActual");
  const remainderName = t("macro.charts.capexRemainder");
  const forecastName = t("macro.charts.capexForecast");
  const border = chartTheme().chartBg;
  const series = [];
  tickers.forEach((ticker, idx) => {
    const segment = (name, values, base) => ({
      name,
      type: "bar",
      stack: "capex",
      data: (values || []).map((v) => capexStackPoint(v, ticker)),
      itemStyle: { color: capexShade(base, idx, tickers.length), borderColor: border, borderWidth: 1 },
    });
    series.push(segment(actualName, panel.actual?.[ticker], "#1d4ed8"));
    series.push(segment(remainderName, panel.remainder?.[ticker], "#b45309"));
    series.push(segment(forecastName, panel.forecast?.[ticker], "#0f766e"));
  });
  initCapexBarChart(el, years, series, {
    years,
    anchorYear: panel.current_year,
    legend: [actualName, remainderName, forecastName],
    tooltip: {
      trigger: "axis",
      confine: true,
      show: true,
      showContent: echartsTooltipsEnabled(),
      formatter: (params) => {
        const list = Array.isArray(params) ? params : [params];
        const axis = String(list[0]?.axisValueLabel || list[0]?.axisValue || "");
        const rows = list.filter((p) => p.data != null && p.data.value != null).map((p) => {
          const ticker = p.data.ticker || "";
          return `${p.marker} ${ticker} ${p.seriesName}&nbsp;&nbsp;<b>${fmtChartValue(p.data.value)}</b>`;
        });
        return `<div>${axis}</div>${rows.join("<br/>")}`;
      },
    },
  });
  const note = document.getElementById("fam-capex-compare-footnote");
  if (note) {
    const unit = unitLabel("billions");
    const bits = [];
    (panel.guide_notes || []).forEach((g) => {
      const params = {
        ticker: g.ticker,
        period: capexPeriodLabel(g.kind, g.period_year, g.period_quarter),
        range: capexRangeText(g, unit),
      };
      if (g.kind === "fiscal") bits.push(t("macro.footnotes.orclFyCompare", params));
      else if (g.kind === "quarter") bits.push(t("macro.footnotes.spcxQuarterGuide", params));
    });
    const gaps = Object.entries(panel.missing || {})
      .filter(([, list]) => (list || []).length)
      .map(([ticker, list]) => `${ticker} ${capexYearRanges(list.map(Number), String)}`);
    if (gaps.length) {
      bits.push(t("macro.footnotes.capexMissingActuals", { list: gaps.join("; ") }));
    }
    bits.push(t("macro.footnotes.capexStackOrder", { list: tickers.join(", ") }));
    if (panel.source_date) {
      bits.push(t("macro.footnotes.capexForecastSource", { date: panel.source_date }));
    }
    note.textContent = bits.join(" · ");
  }
}

export function paintCapexCompanyAnnualChart(detail) {
  const panel = detail?.capex_panel;
  const el = document.getElementById("fam-chart-capex-annual");
  if (!el) return;
  const periods = panel?.periods || [];
  if (!panel || panel.kind !== "company_annual" || !periods.length) {
    el.textContent = t("macro.missing");
    return;
  }
  const labels = periods.map((p) => capexPeriodLabel(p.period_kind, p.period_year));
  const years = periods.map((p) => String(p.period_year));
  const actualName = t("macro.charts.capexActual");
  const remainderName = t("macro.charts.capexRemainder");
  const forecastName = t("macro.charts.capexForecast");
  const yoyName = t("macro.charts.yoy");
  const hasForecast = periods.some((p) => p.forecast != null);
  const hasYoy = periods.some((p) => p.yoy_pct != null);
  const ticker = panel.ticker;
  const unit = unitLabel("billions");
  const pct = unitLabel("percent");
  const guide = panel.guide;
  const current = periods.find((p) => p.current);
  const quarterMark = guide && guide.kind === "quarter"
    ? t("macro.charts.capexQuarterGuideMark", {
      period: capexPeriodLabel("quarter", guide.period_year, guide.period_quarter),
      range: capexRangeText(guide, unit),
    })
    : "";
  const actualData = periods.map((p) => {
    const point = capexStackPoint(p.actual, ticker);
    if (point && p.current && quarterMark) {
      point.label = { show: true, position: "top", formatter: quarterMark, fontSize: 11 };
    }
    return point;
  });
  const series = [
    {
      name: actualName,
      type: "bar",
      stack: "capex",
      data: actualData,
      itemStyle: { color: "#1d4ed8" },
    },
    {
      name: remainderName,
      type: "bar",
      stack: "capex",
      data: periods.map((p) => capexStackPoint(p.remainder, ticker)),
      itemStyle: { color: "#b45309" },
    },
  ];
  const legend = [actualName, remainderName];
  const unitByName = { [actualName]: unit, [remainderName]: unit };
  if (hasForecast) {
    series.push({
      name: forecastName,
      type: "bar",
      stack: "capex",
      data: periods.map((p) => (p.forecast != null ? capexStackPoint(p.forecast, ticker) : null)),
      itemStyle: { color: "#0f766e" },
    });
    legend.push(forecastName);
    unitByName[forecastName] = unit;
  }
  if (hasYoy) {
    series.push({
      name: yoyName,
      type: "line",
      yAxisIndex: 1,
      connectNulls: false,
      showSymbol: periods.length < 40,
      data: periods.map((p) => (p.yoy_pct != null ? Number(p.yoy_pct) : null)),
      lineStyle: { width: 2, color: "#7c3aed" },
      itemStyle: { color: "#7c3aed" },
      z: 3,
    });
    legend.push(yoyName);
    unitByName[yoyName] = pct;
  }
  const seriesOrder = legend;
  initCapexBarChart(el, labels, series, {
    years,
    anchorYear: current ? current.period_year : years[years.length - 1],
    legend,
    rightUnit: hasYoy ? pct : "",
    tooltip: hasYoy ? comboTooltip(marketComboTheme(), seriesOrder, unitByName) : undefined,
  });
  const note = document.getElementById("fam-capex-annual-footnote");
  if (note) {
    const bits = [];
    if (guide) {
      const params = {
        period: capexPeriodLabel(guide.kind, guide.period_year, guide.period_quarter),
        low: capexNum(guide.low),
        high: capexNum(guide.high),
        mid: capexNum(guide.midpoint),
        basis: guide.basis || "",
        unit,
      };
      bits.push(guide.low != null && guide.high != null
        ? t("macro.footnotes.capexGuideRange", params)
        : t("macro.footnotes.capexGuidePoint", params));
      if (guide.kind === "quarter") {
        bits.push(t("macro.footnotes.spcxQuarterGuide", {
          ticker, period: params.period, range: capexRangeText(guide, unit),
        }));
      }
      if (guide.exceeded) bits.push(t("macro.footnotes.capexMidpointExceeded"));
    } else if (current) {
      bits.push(t("macro.footnotes.capexNoGuide"));
    }
    const gaps = panel.missing || [];
    if (gaps.length) {
      const kind = gaps[0].period_kind;
      const list = capexYearRanges(gaps.map((g) => Number(g.period_year)), (y) => capexPeriodLabel(kind, y));
      bits.push(t("macro.footnotes.capexMissingActuals", { list }));
    }
    if (hasForecast && panel.forecast_source_date) {
      bits.push(t("macro.footnotes.capexForecastSource", { date: panel.forecast_source_date }));
    }
    if (hasForecast && guide && guide.kind === "fiscal") {
      bits.push(t("macro.footnotes.capexForecastBasisSwitch"));
    }
    if (hasYoy) {
      bits.push(t("macro.footnotes.capexYoyNote"));
    }
    note.textContent = bits.join(" · ");
  }
}

export function paintCapexCompanyCashCombo(detail) {
  paintCompanyCashFlowCombo(detail, "capexSelectedRange");
}

export function capexCompareChartsHtml() {
  return macroChartBlockHtml({
    blockId: "fam-block-capex-compare",
    chartId: "fam-chart-capex-compare",
    title: t("macro.charts.capexCompare"),
    rangeKeyName: "capexSelectedRange",
    dataAttrs: 'data-series="capex"',
    footnoteId: "fam-capex-compare-footnote",
  });
}

export function capexCompanyChartsHtml(detail) {
  return [
    macroChartBlockHtml({
      blockId: "fam-block-cash-flow",
      chartId: "fam-chart-cash-flow",
      title: t("macro.charts.cashFlow"),
      rangeKeyName: "capexSelectedRange",
      dataAttrs: 'data-series="gap"',
    }),
    macroChartBlockHtml({
      blockId: "fam-block-capex-annual",
      chartId: "fam-chart-capex-annual",
      title: t("macro.charts.capexAnnual"),
      rangeKeyName: "capexSelectedRange",
      dataAttrs: 'data-series="capex"',
      footnoteId: "fam-capex-annual-footnote",
    }),
    footnoteHtml(detail),
  ].join("\n");
}
