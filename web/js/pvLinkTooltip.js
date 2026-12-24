/** P_V_LINK / detail-board tooltip formatting and signal narrative helpers. */
import { t } from "./core.js";
import { fmtChartValue } from "./charts.js";

export function closeChangePct(closes, i) {
  if (!closes || i < 0) return null;
  const cur = closes[i];
  if (cur == null || !Number.isFinite(Number(cur))) return null;
  for (let j = i - 1; j >= 0; j--) {
    const prev = closes[j];
    if (prev == null || !Number.isFinite(Number(prev)) || Number(prev) === 0) continue;
    return (Number(cur) / Number(prev) - 1) * 100;
  }
  return null;
}

/** Slightly bold tooltip field labels (prefix before ： / : / =). */
export function boldTipLabel(line) {
  if (line == null || line === "") return line;
  if (line.includes("<br/>")) {
    return line.split("<br/>").map(boldTipLabel).join("<br/>");
  }
  if (line.startsWith("- ") || line.startsWith("<")) return line;
  const keyed = line.match(/^(.+?[：:=])/);
  if (keyed) {
    return `<span style="font-weight:600">${keyed[1]}</span>${line.slice(keyed[1].length)}`;
  }
  return line;
}

/** Indent P/V child rows so text lines up under "statu". */
export function tipChild(line) {
  if (line == null || line === "") return line;
  if (line.includes("<br/>")) {
    return line.split("<br/>").map(tipChild).join("<br/>");
  }
  return `<span style="display:inline-block;padding-left:1.75em">${line}</span>`;
}

export function formatChangePct(pct) {
  if (pct == null || Number.isNaN(Number(pct))) return t("p_v_link.pcl.dash");
  const n = Number(pct);
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(2)}%`;
}

/** Colored close-change for tooltips; null when pct missing. */
export function formatChangePctHtml(pct, th) {
  if (pct == null || Number.isNaN(Number(pct))) return null;
  const n = Number(pct);
  const text = formatChangePct(n);
  let color = th?.muted || "";
  if (n > 0) color = th?.up || color;
  else if (n < 0) color = th?.down || color;
  if (!color) return text;
  return `<span style="color:${color}">${text}</span>`;
}

export function formatCloseWithChange(closeLabel, closeValue, pct, th) {
  const label = boldTipLabel(closeLabel);
  const pctHtml = formatChangePctHtml(pct, th);
  if (pctHtml == null) return `${label}${closeValue}`;
  return `${label}${closeValue}${t("p_v_link.pcl.pulseParen", { body: pctHtml })}`;
}

export function pulseOp(left, right) {
  if (left == null || right == null || Number.isNaN(Number(left)) || Number.isNaN(Number(right))) {
    return null;
  }
  return Number(left) > Number(right) ? ">" : "≤";
}

export function deltaSignKey(diff, posKey, negKey, zeroKey) {
  if (diff == null || Number.isNaN(Number(diff))) return null;
  const d = Number(diff);
  if (d > 0) return posKey;
  if (d < 0) return negKey;
  return zeroKey;
}

export function formatTrPulseLine(tr, atr, diff, trTplKey, posKey, negKey, zeroKey) {
  const op = pulseOp(tr, atr);
  const trPart = op == null
    ? null
    : t(trTplKey, { left: fmtChartValue(tr), right: fmtChartValue(atr), op });
  const dKey = deltaSignKey(diff, posKey, negKey, zeroKey);
  const deltaPart = dKey == null ? null : t(dKey);
  if (trPart == null && deltaPart == null) return "";
  const body = trPart == null
    ? deltaPart
    : (deltaPart == null ? trPart : `${trPart} · ${deltaPart}`);
  return t("p_v_link.pcl.pulseDash", { body });
}

export function formatPStateLine(state, coil, days) {
  if (state == null) return t("p_v_link.pcl.pStateMissing");
  const hasDays = days != null && !Number.isNaN(Number(days));
  const n = hasDays ? Number(days) : null;
  let body = t("p_v_link.pcl.dash");
  if (state === "up" || state === "down") {
    body = hasDays
      ? t("p_v_link.pcl.stateWithDays", {
        state,
        days: t("p_v_link.pcl.pStateDays", { n }),
      })
      : state;
  } else if (state === "range") {
    if (coil === true) {
      body = hasDays
        ? t("p_v_link.pcl.rangeCoilWithDays", { n })
        : t("p_v_link.pcl.rangeCoil");
    } else if (coil === false) {
      body = hasDays
        ? t("p_v_link.pcl.rangeNotCoilWithDays", { n })
        : t("p_v_link.pcl.rangeNotCoil");
    } else {
      body = hasDays
        ? t("p_v_link.pcl.rangeCoilUnknownWithDays", { n })
        : t("p_v_link.pcl.rangeCoilUnknown");
    }
  }
  return t("p_v_link.pcl.pStateLine", { body });
}

export function formatMove5dLine(ratio) {
  if (ratio == null || Number.isNaN(Number(ratio))) {
    return t("p_v_link.pcl.move5dMissing");
  }
  return t("p_v_link.pcl.move5dLine", { n: Number(ratio).toFixed(1) });
}

export function formatVStateLine(state) {
  if (state == null) return t("p_v_link.pcl.vStateMissing");
  let body = t("p_v_link.pcl.dash");
  if (state === "up" || state === "down" || state === "range") body = state;
  return t("p_v_link.pcl.vStateLine", { body });
}

/** Highest nested pulse tier (1/2/3) and direction; null = missing, level 0 = none. */
export function pulseHighestTier(up, down, up2, down2, up3, down3) {
  const allNull = [up, down, up2, down2, up3, down3].every((v) => v == null);
  if (allNull) return null;
  let level = 0;
  if (up3 === true || down3 === true) level = 3;
  else if (up2 === true || down2 === true) level = 2;
  else if (up === true || down === true) level = 1;
  if (level === 0) return { dir: null, level: 0 };
  if (up === true || up2 === true || up3 === true) return { dir: "up", level };
  return { dir: "down", level };
}

function pulseHead(tier, upKey, downKey, noneKey) {
  if (tier == null) {
    const none = t(noneKey);
    const i = none.lastIndexOf("=");
    const prefix = i >= 0 ? none.slice(0, i + 1) : `${none}=`;
    return `${prefix}${t("p_v_link.pcl.dash")}`;
  }
  if (tier.level === 0) return t(noneKey);
  const key = tier.dir === "up" ? upKey : downKey;
  return t(key, { n: tier.level });
}

export function formatPPulseLine(up, down, up2, down2, up3, down3, tr, atr, diff) {
  const tier = pulseHighestTier(up, down, up2, down2, up3, down3);
  const head = pulseHead(
    tier,
    "p_v_link.pcl.pricePulseUp",
    "p_v_link.pcl.pricePulseDown",
    "p_v_link.pcl.pricePulseNone",
  );
  const tail = formatTrPulseLine(
    tr, atr, diff,
    "p_v_link.pcl.pulseTr",
    "p_v_link.pcl.pulseDeltaPos",
    "p_v_link.pcl.pulseDeltaNeg",
    "p_v_link.pcl.pulseDeltaZero",
  );
  return tail ? `${head}<br/>${tail}` : head;
}

export function formatCLine(up, down, up2, down2, up3, down3, tr, atr, diff) {
  const tier = pulseHighestTier(up, down, up2, down2, up3, down3);
  const head = pulseHead(
    tier,
    "p_v_link.pcl.volPulseUp",
    "p_v_link.pcl.volPulseDown",
    "p_v_link.pcl.volPulseNone",
  );
  const tail = formatTrPulseLine(
    tr, atr, diff,
    "p_v_link.pcl.pulseTrVol",
    "p_v_link.pcl.pulseDeltaPosVol",
    "p_v_link.pcl.pulseDeltaNegVol",
    "p_v_link.pcl.pulseDeltaZeroVol",
  );
  return tail ? `${head}<br/>${tail}` : head;
}

export function formatLLine(l1, l3) {
  const a = (l1 == null || Number.isNaN(Number(l1)))
    ? t("p_v_link.pcl.dash")
    : Number(l1).toFixed(0);
  const b = (l3 == null || Number.isNaN(Number(l3)))
    ? t("p_v_link.pcl.dash")
    : Number(l3).toFixed(0);
  return t("p_v_link.pcl.lLine", { l1: a, l3: b });
}

export function formatWLine(w) {
  if (w == null || Number.isNaN(Number(w))) return t("p_v_link.pcl.wMissing");
  const n = Number(w).toFixed(0);
  if (Number(w) <= 70) return t("p_v_link.pcl.wCoil", { n });
  return t("p_v_link.pcl.wWide", { n });
}

export function cellAction(cell) {
  if (cell === "open" || cell === "flat" || cell === "stop" || cell === "hold") return cell;
  return "none";
}

export function markerActionLines(m, overlay, pair = null) {
  if (!m) return [];
  const longS = t("p_v_link.signal.long");
  const shortS = t("p_v_link.signal.short");
  const op = (value, fallback) => t(`p_v_link.op.${cellAction(value || fallback)}`);
  const narrative = m.narrative && m.narrative !== "none"
    ? t(`p_v_link.narrative.${m.narrative}`)
    : "";
  const withNarrative = (lines) => lines.map(
    (line, i) => (i === 0 && narrative ? `${narrative} · ${line}` : line),
  );
  if (overlay === "b_v_link") {
    const line = m.side === "buy" ? t("detail.bvBuyIndex") : t("detail.bvBuyBrk");
    return withNarrative([line]);
  }
  const mainSym = pair?.mainSymbol;
  const invSym = pair?.inverseSymbol;
  if (invSym && mainSym && (overlay === "p_v_link_ls" || overlay === "p_v_link_os")) {
    if (m.kind === "reverse") {
      const line = m.side === "buy"
        ? t("detail.invSwitchLeg", { sell: invSym, buy: mainSym })
        : t("detail.invSwitchLeg", { sell: mainSym, buy: invSym });
      return withNarrative([line]);
    }
    if (m.kind === "open") {
      const sym = m.side === "buy" ? mainSym : invSym;
      return withNarrative([t("detail.invBuyLeg", { symbol: sym })]);
    }
    if (m.kind === "close") {
      const sym = m.side === "buy" ? invSym : mainSym;
      return withNarrative([t("detail.invSellLeg", { symbol: sym })]);
    }
  }
  const isLong = overlay === "p_v_link_ol";
  if (m.kind === "reverse") {
    if (m.narrative === "bottom") {
      return withNarrative([`${shortS} · ${op(m.short_op, "flat")}`, `${longS} · ${op("open")}`]);
    }
    if (m.narrative === "top" || m.narrative === "coil_build") {
      return withNarrative([`${longS} · ${op(m.long_op, "flat")}`, `${shortS} · ${op("open")}`]);
    }
    if (m.narrative === "short_slaughter" || m.narrative === "up_stable") {
      return withNarrative([`${shortS} · ${op(m.short_op, "stop")}`, `${longS} · ${op("open")}`]);
    }
    if (m.narrative === "dull_knife") {
      return withNarrative([`${longS} · ${op(m.long_op, "stop")}`, `${shortS} · ${op("open")}`]);
    }
    return [`${m.side === "buy" ? longS : shortS} · ${t("p_v_link.kind.reverse")}`];
  }
  const book = m.kind === "close"
    ? (m.side === "buy" ? shortS : longS)
    : (isLong || m.side === "buy" ? longS : shortS);
  const action = m.kind === "open"
    ? op("open")
    : op(m.side === "buy" ? m.short_op : m.long_op, "flat");
  return withNarrative([`${book} · ${action}`]);
}

export function strategyPclHtml(date, extra, { includeSignal = false } = {}) {
  if (!extra?.daily?.narrative || !extra.dates || !date) return "";
  const i = extra.dates.indexOf(date);
  if (i < 0 || i >= extra.daily.narrative.length) return "";
  const daily = extra.daily;
  const lines = [];
  if (includeSignal) {
    const m = (extra.markers || []).find((x) => x.date === date);
    if (m) {
      lines.push(...markerActionLines(m, extra.overlay, extra));
    }
  }
  const narrative = daily.narrative[i] || "none";
  lines.push(boldTipLabel(t("p_v_link.pcl.day", {
    narrative: t(`p_v_link.narrative.${narrative}`),
  })));
  lines.push(boldTipLabel(formatPStateLine(
    daily.price_state?.[i],
    daily.price_coil?.[i],
    daily.price_state_days?.[i],
  )));
  lines.push(tipChild(formatMove5dLine(daily.price_move_5d_atr?.[i])));
  lines.push(tipChild(formatPPulseLine(
    daily.price_atr_up?.[i],
    daily.price_atr_down?.[i],
    daily.price_atr_up_l2?.[i],
    daily.price_atr_down_l2?.[i],
    daily.price_atr_up_l3?.[i],
    daily.price_atr_down_l3?.[i],
    daily.price_tr?.[i],
    daily.price_true_atr?.[i],
    daily.price_diff?.[i],
  )));
  lines.push(boldTipLabel(formatVStateLine(daily.vol_state?.[i])));
  lines.push(tipChild(formatCLine(
    daily.vol_atr_up?.[i],
    daily.vol_atr_down?.[i],
    daily.vol_atr_up_l2?.[i],
    daily.vol_atr_down_l2?.[i],
    daily.vol_atr_up_l3?.[i],
    daily.vol_atr_down_l3?.[i],
    daily.vol_tr?.[i],
    daily.vol_true_atr?.[i],
    daily.vol_diff?.[i],
  )));
  lines.push(boldTipLabel(formatLLine(daily.l1_pct?.[i], daily.l3_pct?.[i])));
  lines.push(boldTipLabel(formatWLine(daily.w_pct?.[i])));
  if (daily.donchian_upper || daily.donchian_lower) {
    const up = daily.donchian_upper?.[i];
    const lo = daily.donchian_lower?.[i];
    lines.push(boldTipLabel(t("p_v_link.pcl.box", {
      upper: up == null ? t("p_v_link.pcl.dash") : fmtChartValue(up),
      lower: lo == null ? t("p_v_link.pcl.dash") : fmtChartValue(lo),
    })));
  }
  return lines.join("<br/>");
}
