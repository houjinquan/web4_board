/** Memory cache for market detail + ALL series: last few markets, in-flight dedupe, parallel prefetch. */
import { api } from "./core.js";

const MARKET_CACHE_SIZE = 2;
const MARKET_CACHE_TTL_MS = 5 * 60 * 1000;

/** marketId -> { at, detailP, seriesKey, seriesP }; Map order = recency (oldest first). */
const entries = new Map();

function touch(marketId) {
  let entry = entries.get(marketId);
  if (entry) {
    entries.delete(marketId);
  } else {
    entry = { at: 0, detailP: null, seriesKey: "", seriesP: null };
  }
  if (entry.at && Date.now() - entry.at > MARKET_CACHE_TTL_MS) {
    entry.detailP = null;
    entry.seriesP = null;
    entry.seriesKey = "";
  }
  entries.set(marketId, entry);
  while (entries.size > MARKET_CACHE_SIZE) {
    entries.delete(entries.keys().next().value);
  }
  return entry;
}

/** GET /api/markets/{id}, reusing the in-memory copy or an in-flight request. */
export function fetchMarketDetail(marketId) {
  const entry = touch(marketId);
  if (!entry.detailP) {
    const promise = api(`/api/markets/${marketId}`);
    entry.detailP = promise;
    entry.at = Date.now();
    promise.catch(() => {
      if (entry.detailP === promise) entry.detailP = null;
    });
  }
  return entry.detailP;
}

/** GET /api/markets/{id}/series?range=ALL for one overlay, reusing memory or in-flight. */
export function fetchMarketSeriesAll(marketId, overlay) {
  const entry = touch(marketId);
  const key = overlay || "";
  if (!entry.seriesP || entry.seriesKey !== key) {
    const qs = key ? `&overlays=${key}` : "";
    const promise = api(`/api/markets/${marketId}/series?range=ALL${qs}`);
    entry.seriesKey = key;
    entry.seriesP = promise;
    entry.at = Date.now();
    promise.catch(() => {
      if (entry.seriesP === promise) {
        entry.seriesP = null;
        entry.seriesKey = "";
      }
    });
  }
  return entry.seriesP;
}

/** Start detail and ALL series together so switching markets waits for the slower one, not both. */
export function prefetchMarket(marketId, overlay) {
  return {
    detail: fetchMarketDetail(marketId),
    series: fetchMarketSeriesAll(marketId, overlay),
  };
}

/** Drop cached data after a refresh; no id clears every market. */
export function clearMarketCache(marketId = null) {
  if (marketId) entries.delete(marketId);
  else entries.clear();
}
