"""Cross-repo seam between web4_board and sibling web4_option packages.

Owns ``web4_option_path`` isolation, root discovery, and board P_V_LINK
geometry binding so ``metrics.options_cache`` and ``metrics.options_signals``
share one acyclic dependency without late circular imports.
"""

from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pandas as pd

from config import PROJECT_ROOT, Settings
import strategy.p_v_link as board_p_v_link

compute_p_v_link = board_p_v_link.compute_p_v_link
donchian_upper_lower = board_p_v_link.donchian_upper_lower
true_atr = board_p_v_link.true_atr

GEOMETRY_DAILY_KEYS = [
    "price_state",
    "price_state_days",
    "price_atr_down",
    "price_atr_up",
    "narrative",
    "price_move_5d_atr",
    "price_move_5d_ok",
    "w_pct",
]

_OPTION_PKG_PREFIXES = (
    "config",
    "storage",
    "features",
    "strategy",
    "patterns",
    "preprocess",
    "ingest",
    "validation",
    "labels",
    "report",
    "backtest",
)


def default_option_root() -> Path:
    env = os.environ.get("WEB4_OPTION_ROOT", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return (PROJECT_ROOT.parent / "web4_option").resolve()


def _option_package_root(config_root: Path) -> Path:
    """Locate web4_option Python modules when config data lives in a test root."""
    if (config_root / "config" / "universe.py").is_file():
        return config_root
    return (PROJECT_ROOT.parent / "web4_option").resolve()


def build_vol_proxy_bars(aligned: pd.DataFrame, atr_n: int) -> pd.DataFrame:
    high = aligned["high"].astype(float)
    low = aligned["low"].astype(float)
    close = aligned["close"].astype(float)
    atr = true_atr(high, low, close, atr_n)
    return pd.DataFrame(
        {
            "date": pd.to_datetime(aligned["Date"]).dt.normalize(),
            "underlying_open": aligned["open"].astype(float),
            "underlying_high": high,
            "underlying_low": low,
            "underlying_close": close,
            "vol_close": atr,
            "vol_high": atr,
            "vol_low": atr,
        }
    )


def attach_p_v_link_geometry(aligned: pd.DataFrame, settings: Settings) -> pd.DataFrame:
    """用 ATR 冒充波动率列，让只有 OHLC 的表也能跑看板 P_V_LINK，再按日期左连接几何列。

    必须在 ``web4_option_path`` 上下文之外调用，否则 ``strategy`` 会解析到 option 包。
    """
    work = aligned.copy()
    atr_n = int(settings.p_v_link.atr_n)
    bars = build_vol_proxy_bars(work, atr_n)
    s1 = compute_p_v_link(bars, settings)
    geo = pd.DataFrame({"Date": pd.to_datetime(s1["dates"])})
    for key in GEOMETRY_DAILY_KEYS:
        geo[key] = s1["daily"][key]
    work["Date"] = pd.to_datetime(work["Date"]).dt.normalize()
    geo["Date"] = pd.to_datetime(geo["Date"]).dt.normalize()
    return work.merge(geo, on="Date", how="left")


@contextmanager
def web4_option_path(option_root: Path) -> Iterator[None]:
    """Prefer web4_option packages over board same-named top-level packages.

    While active, ``strategy`` resolves to *option*'s package (see
    ``_OPTION_PKG_PREFIXES``). Board P_V_LINK must be imported and bound
    *before* entering this context (e.g. ``board_p_v_link`` above);
    never ``import strategy.p_v_link`` inside the ``with`` block.
    ``attach_p_v_link_geometry`` must run outside this context.
    """
    root = str(option_root.resolve())
    saved = {
        key: sys.modules.pop(key)
        for key in list(sys.modules)
        if any(key == prefix or key.startswith(prefix + ".") for prefix in _OPTION_PKG_PREFIXES)
    }
    inserted = False
    if root not in sys.path:
        sys.path.insert(0, root)
        inserted = True
    try:
        yield
    finally:
        for key in list(sys.modules):
            if any(key == prefix or key.startswith(prefix + ".") for prefix in _OPTION_PKG_PREFIXES):
                sys.modules.pop(key, None)
        if inserted:
            try:
                sys.path.remove(root)
            except ValueError:
                pass
        sys.modules.update(saved)
