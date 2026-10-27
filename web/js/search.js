/** Header global search (markets / macro / options). */
import { api, t } from "./core.js";

function escapeHtml(value) {
  const node = document.createElement("span");
  node.textContent = value ?? "";
  return node.innerHTML;
}

function renderSearchResults(container, result) {
  const markets = result.markets || [];
  const macro = result.macro || [];
  const options = result.options || [];
  if (!markets.length && !macro.length && !options.length) {
    container.innerHTML = `<div class="empty-result">${escapeHtml(t("search.empty"))}</div>`;
    return;
  }
  const group = (label, rows) => (rows.length ? `
    <section class="result-group"><span class="result-label">${escapeHtml(label)}</span>
    ${rows.map((row) => `<a class="result-item" href="${escapeHtml(row.href)}">${escapeHtml(row.label)}<span class="result-meta">${escapeHtml(row.id || "")}</span></a>`).join("")}
    </section>` : "");
  container.innerHTML = group(t("search.groupMarkets"), markets)
    + group(t("search.groupMacro"), macro)
    + group(t("search.groupOptions"), options);
}

function attachLiveSearch(input, results) {
  if (!input || !results) return;
  let timer = null;
  let requestId = 0;
  const onInput = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const query = input.value.trim();
      if (!query) {
        results.hidden = true;
        results.innerHTML = "";
        return;
      }
      const activeRequest = ++requestId;
      results.hidden = false;
      results.innerHTML = `<div class="empty-result">${escapeHtml(t("search.loading"))}</div>`;
      try {
        const data = await api(`/api/search?q=${encodeURIComponent(query)}`);
        if (activeRequest !== requestId) return;
        renderSearchResults(results, data);
      } catch {
        if (activeRequest === requestId) {
          results.innerHTML = `<div class="empty-result">${escapeHtml(t("search.error"))}</div>`;
        }
      }
    }, 180);
  };
  input.addEventListener("input", onInput);
  document.addEventListener("click", (event) => {
    const wrap = input.closest(".header-search");
    if (!wrap?.contains(event.target) && !results.contains(event.target)) {
      results.hidden = true;
    }
  });
  results.addEventListener("click", (event) => {
    const link = event.target.closest("a.result-item");
    if (!link) return;
    results.hidden = true;
  });
}

function isCompactSearch() {
  return window.matchMedia("(max-width: 768px)").matches;
}

export function initGlobalSearch() {
  const wrap = document.querySelector("[data-header-search]");
  const input = wrap?.querySelector("[data-global-search-input]");
  const results = wrap?.querySelector("[data-global-search-results]");
  const toggle = wrap?.querySelector("[data-search-toggle]");
  if (!wrap || !input || !results || wrap.dataset.bound) return;
  wrap.dataset.bound = "1";

  const setExpanded = (expanded) => {
    wrap.classList.toggle("is-expanded", expanded);
    toggle?.setAttribute("aria-expanded", expanded ? "true" : "false");
  };

  attachLiveSearch(input, results);

  toggle?.addEventListener("click", (event) => {
    event.stopPropagation();
    const next = !wrap.classList.contains("is-expanded");
    setExpanded(next);
    if (next) {
      requestAnimationFrame(() => {
        input.focus();
        input.select();
      });
    } else {
      results.hidden = true;
      results.innerHTML = "";
    }
  });

  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      if (isCompactSearch()) setExpanded(true);
      input.focus();
      input.select();
      return;
    }
    if (event.key !== "Escape") return;
    if (document.activeElement !== input && results.hidden && !wrap.classList.contains("is-expanded")) return;
    if (!results.hidden) {
      results.hidden = true;
      results.innerHTML = "";
      event.preventDefault();
      return;
    }
    input.value = "";
    input.blur();
    if (isCompactSearch()) setExpanded(false);
  });
}
