/** Overlay checklist, compare-row order, and trade-cell tone. No DOM. */

export const BUY_HOLD_ID = "buy_hold";
export const CHANNEL_STRATEGY_IDS = ["donchian_mid", "donchian_long", "turtle_mid", "turtle_long"];
export const B_V_LINK_ID = "b_v_link";
export const B_V_LINK_MARKET_IDS = [
  "us_dji_vxd",
  "us_spx_vix",
  "us_spx_vixeq",
  "us_ndx_vxn",
  "us_rut_rvx",
  "us_efa_vxefa",
  "jp_n225_jniv",
  "hk_hsi_vhsi",
  "hk_hscei_vhscei",
  "us_fxi_vxfxi",
  "us_ewz_vxewz",
  "us_eem_vxeem",
  "us_smh_vxsmh",
  "us_gdx_vxgdx",
];
export const MARKET_STRATEGY_IDS = ["p_v_link_ls", "p_v_link_ol", "p_v_link_os", ...CHANNEL_STRATEGY_IDS];

export function marketStrategyIds(marketId) {
  if (!B_V_LINK_MARKET_IDS.includes(marketId)) return MARKET_STRATEGY_IDS;
  return ["p_v_link_ls", "p_v_link_ol", "p_v_link_os", B_V_LINK_ID, ...CHANNEL_STRATEGY_IDS];
}
export const OPTION_STRATEGY_IDS = [
  "p_option_link_v1",
  "p_option_link_v2",
  "p_option_oas_ol",
  "p_option_oas_ls",
  ...CHANNEL_STRATEGY_IDS,
];

const STRATEGY_IDS = new Set([...MARKET_STRATEGY_IDS, B_V_LINK_ID, ...OPTION_STRATEGY_IDS]);
const ALLOWED = new Set([BUY_HOLD_ID, ...STRATEGY_IDS]);

let compareToken = 0;

export function normalizeReturnOverlays(raw) {
  if (!Array.isArray(raw)) return [BUY_HOLD_ID];
  return raw.filter((id) => ALLOWED.has(id));
}

export function handoffReturnOverlay(checked, previousPrimary, nextPrimary) {
  const kept = normalizeReturnOverlays(checked).filter((id) => id !== nextPrimary);
  if (
    previousPrimary
    && previousPrimary !== nextPrimary
    && STRATEGY_IDS.has(previousPrimary)
    && !kept.includes(previousPrimary)
  ) {
    kept.push(previousPrimary);
  }
  return kept;
}

export function overlayMenuIds(familyIds, primaryId) {
  return [...(familyIds || []).filter((id) => id !== primaryId), BUY_HOLD_ID];
}

export function activeOverlayIds(checked, familyIds, primaryId) {
  const menu = new Set(overlayMenuIds(familyIds, primaryId));
  const picked = new Set(normalizeReturnOverlays(checked));
  return overlayMenuIds(familyIds, primaryId).filter((id) => menu.has(id) && picked.has(id));
}

export function sortCompareRows(rows) {
  return rows
    .map((row, index) => ({ row, index }))
    .sort((a, b) => {
      const aMissing = !Number.isFinite(a.row.totalReturn);
      const bMissing = !Number.isFinite(b.row.totalReturn);
      if (aMissing && bMissing) return a.row.order - b.row.order;
      if (aMissing) return 1;
      if (bMissing) return -1;
      if (a.row.totalReturn !== b.row.totalReturn) return b.row.totalReturn - a.row.totalReturn;
      return a.row.order - b.row.order;
    })
    .map((item) => item.row);
}

const NARRATIVE_BULL = new Set(["bottom", "short_slaughter", "up_stable"]);
const NARRATIVE_BEAR = new Set(["top", "coil_build", "dull_knife"]);

export function narrativeTone(code) {
  if (!code || code === "none") return "";
  if (NARRATIVE_BULL.has(code)) return "pos";
  if (NARRATIVE_BEAR.has(code)) return "neg";
  return "";
}

export function tradeCellTone(key, raw) {
  if (key === "narrative") return narrativeTone(raw);
  if (key === "side") {
    if (raw === "buy") return "pos";
    if (raw === "sell") return "neg";
    return "";
  }
  if (key === "action") {
    if (raw === "open" || raw === "add") return "pos";
    if (raw === "close" || raw === "stop") return "neg";
    return "";
  }
  if (key === "position") {
    if (raw === "long") return "pos";
    if (raw === "short") return "neg";
    return "";
  }
  return "";
}

export function beginCompareRequest() {
  compareToken += 1;
  return compareToken;
}

export function isCompareCurrent(token) {
  return token === compareToken;
}
