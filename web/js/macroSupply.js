/** Equity supply macro tab: market family and company cash/issuance families. */
import { COMPANY_FAMILY_TICKERS } from "./state.js";
import { t } from "./core.js";
import {
  indicatorLabel, unitLabel, yoySeriesName, footnoteHtml, macroChartBlockHtml,
  yoyFromSeries, comboTooltip, marketComboTheme, marketChartById,
  alignMarketCharts, signedBarData, paintMarketComboChart, paintCompanyCashFlowCombo,
} from "./macroChartKit.js";

const COMPANY_FAMILY_IDS = new Set(COMPANY_FAMILY_TICKERS);

export function isCompanyFamily(familyId) {
  return COMPANY_FAMILY_IDS.has(familyId);
}

export const MARKET_SERIES_BLOCK = {
  eq_gross: "issuance",
  eq_retire_gross: "issuance",
  eq_net: "issuance",
  eq_buyback: "buyback-ma",
  eq_ma: "buyback-ma",
  eq_ipo: "ipo",
  eq_seo: "seo",
};

export function companyFamilyChartsHtml(detail) {
  return [
    macroChartBlockHtml({
      blockId: "fam-block-cash-flow",
      chartId: "fam-chart-cash-flow",
      title: t("macro.charts.cashFlow"),
      dataAttrs: 'data-series="gap"',
    }),
    macroChartBlockHtml({
      blockId: "fam-block-net_share_issuance",
      chartId: "fam-chart-net-issuance",
      title: t("macro.indicators.net_share_issuance"),
      dataAttrs: 'data-series="net_share_issuance"',
    }),
    footnoteHtml(detail),
  ].join("\n");
}

function companyIssuanceTooltip(theme, seriesOrder, unitByName, methods, source) {
  const cfg = comboTooltip(theme, seriesOrder, unitByName);
  const inner = cfg.formatter;
  cfg.formatter = (params) => {
    let html = inner(params);
    const list = Array.isArray(params) ? params : [params];
    const idx = list[0]?.dataIndex;
    if (Array.isArray(methods)) {
      const method = methods[idx];
      if (method) html += `<br/>${t(`macro.issuanceMethod.${method}`)}`;
    } else if (source === "sec" || source === "yahoo") {
      html += `<br/>${source}`;
    }
    return html;
  };
  return cfg;
}

export function paintCompanyCashCharts(detail) {
  paintCompanyCashFlowCombo(detail, "macroSelectedRange");
  const charts = detail?.charts || [];
  const byIdMap = Object.fromEntries(charts.map((c) => [c.series_id, c]));
  const ocf = byIdMap.ocf;
  const issuance = byIdMap.net_share_issuance;
  const issEl = document.getElementById("fam-chart-net-issuance");
  if (!issEl) return;
  const issDates = issuance?.dates || [];
  const issVals = issuance?.values || [];
  if (!issuance || issuance.missing || !issDates.length) {
    issEl.textContent = t("macro.missing");
    return;
  }
  const theme = marketComboTheme();
  const bn = unitLabel((ocf && ocf.unit) || "billions");
  const pct = unitLabel("percent");
  const issName = t("macro.indicators.net_share_issuance");
  const yoyName = t("macro.charts.yoy");
  const yoy = yoyFromSeries(issDates, issVals, 4);
  const methods = Object.prototype.hasOwnProperty.call(issuance, "issuance_method")
    ? issuance.issuance_method
    : null;
  paintMarketComboChart(issEl, {
    dates: issDates,
    leftUnit: bn,
    rightUnit: pct,
    rangeKeyName: "macroSelectedRange",
    seriesOrder: [issName, yoyName],
    unitByName: { [issName]: bn, [yoyName]: pct },
    tooltip: companyIssuanceTooltip(
      theme,
      [issName, yoyName],
      { [issName]: bn, [yoyName]: pct },
      methods,
      issuance.source,
    ),
    series: [
      {
        name: issName,
        type: "bar",
        data: signedBarData(issVals, theme),
        z: 1,
        markLine: {
          silent: true,
          symbol: "none",
          label: { show: false },
          data: [{ yAxis: 0 }],
          lineStyle: { color: theme.axis, type: "dashed", width: 1, opacity: 0.85 },
        },
      },
      {
        name: yoyName,
        type: "line",
        yAxisIndex: 1,
        showSymbol: issDates.length < 40,
        data: yoy.values,
        lineStyle: { width: theme.lineWidthTertiary, color: theme.lineTertiary },
        itemStyle: { color: theme.lineTertiary },
        z: 3,
      },
    ],
  });
}

export function marketFamilyChartsHtml(detail) {
  const block = (id, title) => macroChartBlockHtml({
    blockId: `fam-block-${id}`,
    chartId: `fam-chart-${id}`,
    title,
    rangeKeyName: "supplyMarketSelectedRange",
    dataAttrs: `data-series="${id}"`,
  });
  return [
    block("issuance", t("macro.charts.issuanceCombo")),
    block("buyback-ma", t("macro.charts.buybackMaCombo")),
    block("ipo", t("macro.charts.eq_ipo")),
    block("seo", t("macro.charts.eq_seo")),
    footnoteHtml(detail),
  ].join("");
}

export function paintMarketFamilyCharts(detail) {
  const charts = detail?.charts || [];
  const theme = marketComboTheme();
  const bn = unitLabel("billions");
  const pct = unitLabel("percent");
  const gross = marketChartById(charts, "eq_gross");
  const retire = marketChartById(charts, "eq_retire_gross");
  const net = marketChartById(charts, "eq_net");
  const buyback = marketChartById(charts, "eq_buyback");
  const ma = marketChartById(charts, "eq_ma");
  const ipo = marketChartById(charts, "eq_ipo");
  const seo = marketChartById(charts, "eq_seo");

  const issuance = alignMarketCharts([gross, retire, net]);
  const grossName = indicatorLabel("eq_gross");
  const retireName = indicatorLabel("eq_retire_gross");
  const netName = indicatorLabel("eq_net");
  paintMarketComboChart(document.getElementById("fam-chart-issuance"), {
    dates: issuance.dates,
    leftUnit: bn,
    rangeKeyName: "supplyMarketSelectedRange",
    seriesOrder: [grossName, retireName, netName],
    unitByName: { [grossName]: bn, [retireName]: bn, [netName]: bn },
    series: [
      {
        name: netName,
        type: "bar",
        data: signedBarData(issuance.valuesFor(net), theme),
        z: 1,
        markLine: {
          silent: true,
          symbol: "none",
          label: { show: false },
          data: [{ yAxis: 0 }],
          lineStyle: { color: theme.axis, type: "dashed", width: 1, opacity: 0.85 },
        },
      },
      {
        name: retireName,
        type: "line",
        showSymbol: issuance.dates.length < 40,
        data: issuance.valuesFor(retire),
        lineStyle: { width: theme.lineWidthSecondary, color: theme.lineSecondary },
        itemStyle: { color: theme.lineSecondary },
        z: 3,
      },
      {
        name: grossName,
        type: "line",
        showSymbol: issuance.dates.length < 40,
        data: issuance.valuesFor(gross),
        lineStyle: { width: theme.lineWidthPrimary, color: theme.linePrimary },
        itemStyle: { color: theme.linePrimary },
        z: 4,
      },
    ],
  });

  const buy = alignMarketCharts([buyback, ma]);
  const buyName = indicatorLabel("eq_buyback");
  const maName = indicatorLabel("eq_ma");
  const buyYoyName = yoySeriesName("eq_buyback");
  const maYoyName = yoySeriesName("eq_ma");
  const buyVals = buy.valuesFor(buyback);
  const maVals = buy.valuesFor(ma);
  const buyYoy = yoyFromSeries(buy.dates, buyVals, 4);
  const maYoy = yoyFromSeries(buy.dates, maVals, 4);
  paintMarketComboChart(document.getElementById("fam-chart-buyback-ma"), {
    dates: buy.dates,
    leftUnit: bn,
    rangeKeyName: "supplyMarketSelectedRange",
    rightUnit: pct,
    seriesOrder: [buyName, maName, buyYoyName, maYoyName],
    unitByName: {
      [buyName]: bn,
      [maName]: bn,
      [buyYoyName]: pct,
      [maYoyName]: pct,
    },
    series: [
      {
        name: buyName,
        type: "bar",
        data: buyVals,
        itemStyle: { color: theme.linePrimary },
        z: 1,
      },
      {
        name: maName,
        type: "bar",
        data: maVals,
        itemStyle: { color: theme.lineSecondary },
        z: 1,
      },
      {
        name: buyYoyName,
        type: "line",
        yAxisIndex: 1,
        showSymbol: buy.dates.length < 40,
        data: buyYoy.values,
        lineStyle: { width: theme.lineWidthPrimary, color: theme.linePrimary },
        itemStyle: { color: theme.linePrimary },
        z: 3,
      },
      {
        name: maYoyName,
        type: "line",
        yAxisIndex: 1,
        showSymbol: buy.dates.length < 40,
        data: maYoy.values,
        lineStyle: { width: theme.lineWidthSecondary, color: theme.lineSecondary },
        itemStyle: { color: theme.lineSecondary },
        z: 3,
      },
    ],
  });

  const paintFlow = (elId, row, lag) => {
    const name = indicatorLabel(row?.series_id || "");
    const yoyName = t("macro.charts.yoy");
    const dates = row?.dates || [];
    const values = row?.values || [];
    const yoy = yoyFromSeries(dates, values, lag);
    paintMarketComboChart(document.getElementById(elId), {
      dates,
      leftUnit: bn,
      rangeKeyName: "supplyMarketSelectedRange",
      rightUnit: pct,
      seriesOrder: [name, yoyName],
      unitByName: { [name]: bn, [yoyName]: pct },
      series: [
        {
          name,
          type: "bar",
          data: values,
          itemStyle: { color: theme.linePrimary },
          z: 1,
        },
        {
          name: yoyName,
          type: "line",
          yAxisIndex: 1,
          showSymbol: dates.length < 40,
          data: yoy.values,
          lineStyle: { width: theme.lineWidthSecondary, color: theme.lineSecondary },
          itemStyle: { color: theme.lineSecondary },
          z: 3,
        },
      ],
    });
  };
  paintFlow("fam-chart-ipo", ipo, 12);
  paintFlow("fam-chart-seo", seo, 12);
}
