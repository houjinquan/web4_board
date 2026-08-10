let selectedMarket = null;
let mainChart = null;
let subChart = null;

async function api(path) {
  const res = await fetch(path, { credentials: "include" });
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
  return res.json();
}

function fmtPct(v) {
  if (v == null) return "—";
  return `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`;
}

function renderCards(markets) {
  const root = document.getElementById("cards");
  root.innerHTML = "";
  markets.forEach((m) => {
    const el = document.createElement("div");
    el.className = "card" + (m.stale ? " stale" : "");
    el.dataset.id = m.id;
    el.innerHTML = `
      <h3>${m.display_name || m.id}</h3>
      <div class="vol">${m.vol_last != null ? m.vol_last.toFixed(2) : "—"}</div>
      <div class="meta">分位 ${m.vol_percentile != null ? m.vol_percentile.toFixed(1) : "—"}% · 5日 ${m.vol_change_5d != null ? (m.vol_change_5d >= 0 ? "+" : "") + m.vol_change_5d.toFixed(2) : "—"}</div>
      <div class="meta">as-of ${m.as_of || "—"} (${m.timezone || ""})</div>
    `;
    el.onclick = () => selectMarket(m.id);
    root.appendChild(el);
  });
}

function highlightCard(id) {
  document.querySelectorAll(".card").forEach((c) => {
    c.classList.toggle("active", c.dataset.id === id);
  });
}

async function selectMarket(id) {
  selectedMarket = id;
  highlightCard(id);
  await loadSeries();
  const detail = await api(`/api/markets/${id}`);
  const note = document.getElementById("divergence-note");
  if (!note) {
    const p = document.createElement("p");
    p.id = "divergence-note";
    p.className = "divergence-note";
    document.querySelector(".controls").after(p);
  }
  const dn = document.getElementById("divergence-note");
  const overlay = document.getElementById("overlay-select").value;
  if (overlay === "divergence" && detail.divergence?.message) {
    dn.textContent = detail.divergence.message;
    dn.style.display = "block";
  } else {
    dn.style.display = "none";
  }
}

async function loadSeries() {
  if (!selectedMarket) return;
  const range = document.getElementById("range-select").value;
  const overlay = document.getElementById("overlay-select").value;
  const qs = overlay ? `&overlays=${overlay}` : "";
  const s = await api(`/api/markets/${selectedMarket}/series?range=${range}${qs}`);

  if (!mainChart) mainChart = echarts.init(document.getElementById("chart-main"));
  if (!subChart) subChart = echarts.init(document.getElementById("chart-sub"));

  mainChart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    legend: { data: ["恐慌指数", "标的累计涨跌%"], textStyle: { color: "#ccc" } },
    xAxis: { type: "category", data: s.dates, axisLabel: { color: "#93a1b5" } },
    yAxis: [
      { type: "value", name: "Vol", axisLabel: { color: "#93a1b5" } },
      { type: "value", name: "Return %", axisLabel: { color: "#93a1b5" } },
    ],
    series: [
      { name: "恐慌指数", type: "line", data: s.vol, yAxisIndex: 0, smooth: true },
      { name: "标的累计涨跌%", type: "line", data: s.underlying_return_pct, yAxisIndex: 1, smooth: true },
      ...(s.divergence_markers?.length
        ? [{
            name: "背离",
            type: "scatter",
            yAxisIndex: 0,
            data: s.divergence_markers.map((m) => {
              const idx = s.dates.indexOf(m.date);
              return idx >= 0 ? [idx, s.vol[idx]] : null;
            }).filter(Boolean),
            symbolSize: 10,
            itemStyle: { color: "#ffb020" },
          }]
        : []),
    ],
  });

  subChart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    legend: { data: ["20日已实现波动率%"], textStyle: { color: "#ccc" } },
    xAxis: { type: "category", data: s.dates, axisLabel: { color: "#93a1b5" } },
    yAxis: { type: "value", name: "%", axisLabel: { color: "#93a1b5" } },
    series: [
      { name: "20日已实现波动率%", type: "line", data: s.realized_vol_pct, smooth: true, areaStyle: { opacity: 0.15 } },
    ],
  });
}

async function init() {
  const summary = await api("/api/summary");
  document.getElementById("regime-text").textContent = summary.regime_text;
  document.getElementById("cache-time").textContent =
    `缓存生成（北京时间）${summary.generated_at_bj}`;
  renderCards(summary.markets);
  if (summary.markets.length) {
    await selectMarket(summary.markets[0].id);
  }
}

document.getElementById("range-select").addEventListener("change", loadSeries);
document.getElementById("overlay-select").addEventListener("change", () => {
  if (selectedMarket) selectMarket(selectedMarket);
});

init().catch((err) => {
  document.getElementById("regime-text").textContent =
    "加载失败，请先运行 backfill 并配置 Basic 认证。";
  console.error(err);
});

window.addEventListener("resize", () => {
  mainChart?.resize();
  subChart?.resize();
});
