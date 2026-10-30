"""波动率指数：按 SourceSpec 链拉取（Yahoo / Cboe / Investing）。"""

from __future__ import annotations

import pandas as pd

from config import SourceSpec
from ingest.base import IngestResult
from ingest.cboe import cboe_symbol, fetch_cboe_ohlc
from ingest.investing_hk import fetch_investing_vol_series, parse_investing_rendered_table
from ingest.yahoo import fetch_yahoo_ohlc, fetch_yahoo_series


def parse_investing_table(html: str) -> pd.DataFrame:
    """兼容旧测试：解析 Investing 历史表 HTML。"""
    return parse_investing_rendered_table(html)


def fetch_investing_vol(slug: str, start: str) -> IngestResult:
    """Investing API + Playwright 链（港/日波动率）。"""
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


def _ok_vol(df: pd.DataFrame, source: str) -> IngestResult:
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
            ohlc = fetch_yahoo_ohlc(spec.symbol, start)
            if not ohlc.empty:
                return _ok_vol(rename_ohlc_prefix(ohlc, "vol"), "yahoo")
            series = fetch_yahoo_series(spec.symbol, start)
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
            return fetch_investing_vol(spec.slug, start)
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
    """按标的交易日左连接波动率；vol 可有限向前填充。不因 vol 独有日期 invent 标的行。"""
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
    merged["vol_close"] = merged["vol_close"].ffill(limit=forward_fill_limit)
    for col in ("vol_open", "vol_high", "vol_low"):
        if col in merged.columns:
            merged[col] = merged[col].ffill(limit=forward_fill_limit)
    merged = merged.dropna(subset=["underlying_close", "vol_close"])
    if "underlying_source" not in merged.columns:
        merged["underlying_source"] = pd.NA
    merged["underlying_source"] = merged["underlying_source"].fillna("yahoo")
    merged["vol_source"] = source
    merged["source"] = [
        compose_source(u_s, v_s, source)
        for u_s, v_s in zip(merged["underlying_source"], merged["vol_source"])
    ]
    return merged.reset_index(drop=True)
