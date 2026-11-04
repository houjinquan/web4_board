"""Pure overlay rules in web/js/returnOverlay.js, executed by Node."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
import {
  handoffReturnOverlay,
  normalizeReturnOverlays,
  overlayMenuIds,
  activeOverlayIds,
  sortCompareRows,
  tradeCellTone,
  narrativeTone,
  beginCompareRequest,
  isCompareCurrent,
  MARKET_STRATEGY_IDS,
} from "./web/js/returnOverlay.js";

function assertEqual(actual, expected, label) {
  const got = JSON.stringify(actual);
  const want = JSON.stringify(expected);
  if (got !== want) throw new Error(label + " got " + got + " expected " + want);
}

assertEqual(
  handoffReturnOverlay(["buy_hold"], "p_v_link_ol", "p_v_link_ls"),
  ["buy_hold", "p_v_link_ol"],
  "handoff",
);
assertEqual(
  handoffReturnOverlay(["buy_hold", "p_v_link_ls"], "divergence", "p_v_link_ol"),
  ["buy_hold", "p_v_link_ls"],
  "divergence",
);
assertEqual(normalizeReturnOverlays(undefined), ["buy_hold"], "default");
assertEqual(normalizeReturnOverlays([]), [], "empty");
assertEqual(
  normalizeReturnOverlays(["nope", "p_v_link_ol", "buy_hold"]),
  ["p_v_link_ol", "buy_hold"],
  "filter",
);
assertEqual(
  overlayMenuIds(MARKET_STRATEGY_IDS, "p_v_link_ol"),
  ["p_v_link_ls", "p_v_link_os", "donchian_mid", "donchian_long", "turtle_mid", "turtle_long", "buy_hold"],
  "menu",
);
assertEqual(
  normalizeReturnOverlays(["donchian_mid", "nope"]),
  ["donchian_mid"],
  "donchian kept",
);
assertEqual(
  handoffReturnOverlay([], "p_v_link_ls", "turtle_mid"),
  ["p_v_link_ls"],
  "turtle handoff",
);
assertEqual(
  activeOverlayIds(
    ["buy_hold", "p_v_link_ls", "p_option_link_v1"],
    MARKET_STRATEGY_IDS,
    "p_v_link_ol",
  ),
  ["p_v_link_ls", "buy_hold"],
  "active",
);
assertEqual(
  sortCompareRows([
    { totalReturn: null, order: 0 },
    { totalReturn: 0.1, order: 1 },
    { totalReturn: 0.2, order: 2 },
    { totalReturn: 0.1, order: 3 },
  ]).map((row) => row.order),
  [2, 1, 3, 0],
  "sort",
);
if (tradeCellTone("action", "stop") !== "neg") throw new Error("stop");
if (tradeCellTone("action", "reverse") !== "") throw new Error("reverse");
if (tradeCellTone("position", "flat") !== "") throw new Error("flat");
if (narrativeTone("bottom") !== "pos") throw new Error("narrative bull");
if (narrativeTone("top") !== "neg") throw new Error("narrative bear");
if (narrativeTone("none") !== "") throw new Error("narrative none");
if (tradeCellTone("narrative", "coil_build") !== "neg") throw new Error("narrative cell");
const first = beginCompareRequest();
beginCompareRequest();
if (isCompareCurrent(first)) throw new Error("stale token still current");
"""


def test_return_overlay_rules():
    result = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
