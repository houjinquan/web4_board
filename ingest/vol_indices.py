"""波动率指数：按 SourceSpec 链拉取（Yahoo / Cboe / Investing）。"""

from __future__ import annotations

import pandas as pd

from config import SourceSpec
from ingest.base import IngestResult
from ingest.cboe import cboe_symbol, fetch_cboe_ohlc
from ingest.investing_hk import fetch_investing_vol_series, parse_investing_rendered_table
from ingest.yahoo import fetch_yahoo_ohlc, fetch_yahoo_series

# close 相对 high/low 的绝对容差（波动率点数）
VOL_OHLC_EPS = 1e-4


def parse_investing_table(html: str) -> pd.DataFrame:
    """兼容旧测试：解析 Investing 历史表 HTML。"""
    return parse_investing_rendered_table(html)


def fetch_investing_vol(slug: str, start: str) -> IngestResult:
    """Investing：先 API，失败/不够再 Playwright（港/日波动率）。"""
    return fetch_investing_vol_series(slug, start)


def rename_ohlc_prefix(df: pd.DataFrame, prefix: str) -> pd.DataFrame:
    out = df.copy()
    if "date" not in out.columns:
        out = out.reset_index()
    mapping = {
        "open": f"{prefix}_open",
        "high": f"{prefix}_high",
        "low": f"{prefix}_low",
        "close": f"{prefix}_close",
        "volume": f"{prefix}_volume",
    }
    out = out.rename(columns={k: v for k, v in mapping.items() if k in out.columns})
    keep = ["date", f"{prefix}_close"]
    for col in (f"{prefix}_open", f"{prefix}_high", f"{prefix}_low"):
        if col in out.columns:
            keep.append(col)
    if prefix == "underlying" and f"{prefix}_volume" in out.columns:
        keep.append(f"{prefix}_volume")
    return out[keep]


def vol_ohlc_inconsistent(df: pd.DataFrame, eps: float = VOL_OHLC_EPS) -> bool:
    """任一完整 OHLC 行 close 落在 [low, high] 外或 high<low → True。

    缺 high/low 的 close-only 帧不算不一致。
    """
    if df.empty or "vol_close" not in df.columns:
        return False
    if "vol_high" not in df.columns or "vol_low" not in df.columns:
        return False
    close = pd.to_numeric(df["vol_close"], errors="coerce")
    high = pd.to_numeric(df["vol_high"], errors="coerce")
    low = pd.to_numeric(df["vol_low"], errors="coerce")
    mask = close.notna() & high.notna() & low.notna()
    if not mask.any():
        return False
    bad = (high + eps < low) | (close > high + eps) | (close < low - eps)
    return bool(bad[mask].any())


def _ok_vol(df: pd.DataFrame, source: str) -> IngestResult:
    if vol_ohlc_inconsistent(df):
        return IngestResult(
            pd.DataFrame(),
            None,
            source,
            False,
            f"{source}: vol OHLC inconsistent",
        )
    return IngestResult(
        df,
        {"vol_close": float(df["vol_close"].iloc[-1])},
        source,
        True,
    )


def fetch_one_vol(spec: SourceSpec, start: str) -> IngestResult:
    """拉一条波动率 SourceSpec；失败返回 ok=False。"""
    try:
        if spec.provider == "yahoo" and spec.symbol:
            ohlc = fetch_yahoo_ohlc(spec.symbol, start, auto_adjust=False)
            if not ohlc.empty:
                return _ok_vol(rename_ohlc_prefix(ohlc, "vol"), "yahoo")
            series = fetch_yahoo_series(spec.symbol, start, auto_adjust=False)
            if not series.empty:
                df = pd.DataFrame({"date": series.index, "vol_close": series.values})
                return _ok_vol(df, "yahoo")
            return IngestResult(
                pd.DataFrame(), None, "yahoo", False, f"yahoo {spec.symbol}: empty"
            )
        if spec.provider == "cboe" and spec.symbol:
            ohlc = fetch_cboe_ohlc(spec.symbol, start)
            if ohlc.empty:
                return IngestResult(
                    pd.DataFrame(),
                    None,
                    "cboe",
                    False,
                    f"cboe {spec.symbol}: empty",
                )
            src = f"cboe:{cboe_symbol(spec.symbol)}"
            return _ok_vol(rename_ohlc_prefix(ohlc, "vol"), src)
        if spec.provider == "investing" and spec.slug:
            result = fetch_investing_vol(spec.slug, start)
            if result.ok and vol_ohlc_inconsistent(result.bars):
                return IngestResult(
                    pd.DataFrame(),
                    None,
                    result.source,
                    False,
                    f"{result.source}: vol OHLC inconsistent",
                )
            return result
    except Exception as exc:  # noqa: BLE001
        label = spec.slug or spec.symbol or spec.provider
        return IngestResult(
            pd.DataFrame(),
            None,
            spec.provider,
            False,
            f"{spec.provider} {label}: {exc}",
        )
    return IngestResult(
        pd.DataFrame(),
        None,
        spec.provider or "none",
        False,
        f"unsupported vol spec: provider={spec.provider!r}",
    )


def fetch_vol_chain(
    primary: SourceSpec,
    fallbacks: list[SourceSpec] | tuple[SourceSpec, ...],
    start: str,
) -> IngestResult:
    """按主源 + fallbacks 顺序拉波动率，首个非空成功即返回。"""
    notes: list[str] = []
    for spec in (primary, *fallbacks):
        result = fetch_one_vol(spec, start)
        if result.ok:
            return result
        notes.append(result.error or f"{spec.provider} failed")
    detail = "; ".join(notes) if notes else "no sources tried"
    return IngestResult(
        pd.DataFrame(),
        None,
        "none",
        False,
        f"all vol sources failed ({detail})",
    )


def fill_vol_date_gaps(
    primary_bars: pd.DataFrame,
    primary_source: str,
    fallbacks: list[SourceSpec] | tuple[SourceSpec, ...],
    start: str,
    needed_dates: pd.Series | pd.DatetimeIndex,
) -> tuple[pd.DataFrame, str]:
    """主源缺标的交易日时，按 fallback 顺序补齐这些日期（整日 OHLC，不混字段）。

    返回 (bars, source_label)。bars 含 ``vol_source`` 列（按日）。
    """
    needed = set(pd.to_datetime(pd.Index(needed_dates)).normalize())
    if not needed:
        out = primary_bars.copy()
        if "vol_source" not in out.columns:
            out["vol_source"] = primary_source
        return out, primary_source

    pieces: list[pd.DataFrame] = []
    if primary_bars is not None and not primary_bars.empty:
        base = primary_bars.copy()
        base["date"] = pd.to_datetime(base["date"]).dt.normalize()
        if "vol_source" not in base.columns:
            base["vol_source"] = primary_source
        pieces.append(base)
        needed -= set(base["date"])

    sources_used = [primary_source] if pieces else []
    for spec in fallbacks:
        if not needed:
            break
        alt = fetch_one_vol(spec, start)
        if not alt.ok or alt.bars is None or alt.bars.empty:
            continue
        add = alt.bars.copy()
        add["date"] = pd.to_datetime(add["date"]).dt.normalize()
        add["vol_source"] = alt.source
        hit = add[add["date"].isin(needed)]
        if hit.empty:
            continue
        pieces.append(hit)
        sources_used.append(alt.source)
        needed -= set(hit["date"])

    if not pieces:
        return pd.DataFrame(), primary_source
    out = (
        pd.concat(pieces, ignore_index=True)
        .drop_duplicates("date", keep="first")
        .sort_values("date")
        .reset_index(drop=True)
    )
    label = sources_used[0] if len(sources_used) == 1 else "+".join(sources_used)
    return out, label


def fetch_vol_for_market(
    vol_symbol: str,
    fallbacks: list,
    start: str,
) -> IngestResult:
    """兼容旧调用：Yahoo 符号优先，再走 fallbacks（Investing / Cboe）。"""
    primary = SourceSpec(provider="yahoo", symbol=vol_symbol)
    return fetch_vol_chain(primary, list(fallbacks), start)


def merge_underlying_vol(
    underlying: pd.DataFrame,
    vol: pd.DataFrame,
    source: str,
    forward_fill_limit: int = 3,
) -> pd.DataFrame:
    """按标的交易日左连接波动率；vol 可有限向前填充内部缺口。

    不因 vol 独有日期 invent 标的行。
    **禁止**把波动率向前填到超过 vol 序列末日（避免标的已更新、波动率未到时
    用昨日 OHLC 冒充今日，例如 VIX 仍显示 16.61 而真值已到 28）。
    """
    from storage.parquet_store import compose_source

    u = underlying.copy()
    v = vol.copy()
    u["date"] = pd.to_datetime(u["date"]).dt.normalize()
    v["date"] = pd.to_datetime(v["date"]).dt.normalize()
    u_keep = [
        c
        for c in u.columns
        if c == "date" or c.startswith("underlying_")
    ]
    v_keep = [c for c in v.columns if c == "date" or c.startswith("vol_")]
    merged = pd.merge(u[u_keep], v[v_keep], on="date", how="left")
    merged = merged.sort_values("date")
    vol_last = v["date"].max() if not v.empty else None
    vol_value_cols = [
        c for c in ("vol_open", "vol_high", "vol_low", "vol_close") if c in merged.columns
    ]
    for col in vol_value_cols:
        merged[col] = merged[col].ffill(limit=forward_fill_limit)
    if "vol_source" in merged.columns:
        merged["vol_source"] = merged["vol_source"].ffill(limit=forward_fill_limit)
    if vol_last is not None and vol_value_cols:
        beyond = merged["date"] > vol_last
        if beyond.any():
            merged.loc[beyond, vol_value_cols] = pd.NA
            if "vol_source" in merged.columns:
                merged.loc[beyond, "vol_source"] = pd.NA
    merged = merged.dropna(subset=["underlying_close", "vol_close"])
    if "underlying_source" not in merged.columns:
        merged["underlying_source"] = pd.NA
    merged["underlying_source"] = merged["underlying_source"].fillna("yahoo")
    if "vol_source" not in merged.columns:
        merged["vol_source"] = source
    else:
        merged["vol_source"] = merged["vol_source"].fillna(source)
    merged["source"] = [
        compose_source(u_s, v_s, source)
        for u_s, v_s in zip(merged["underlying_source"], merged["vol_source"])
    ]
    return merged.reset_index(drop=True)
