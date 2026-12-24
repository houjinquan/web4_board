"""市场日线 parquet：date + 标的/波动率收盘（及可选 OHLC / 成交量）。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from config import Settings, load_settings


REQUIRED_COLUMNS = ("date", "underlying_close", "vol_close", "source")
OPTIONAL_OHLC = (
    "underlying_open",
    "underlying_high",
    "underlying_low",
    "vol_open",
    "vol_high",
    "vol_low",
)
OPTIONAL_VOLUME = ("underlying_volume",)
OPTIONAL_SOURCE = ("underlying_source", "vol_source")


def _ensure_optional_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in (*OPTIONAL_OHLC, *OPTIONAL_VOLUME, *OPTIONAL_SOURCE):
        if col not in out.columns:
            out[col] = pd.NA
    return out


def compose_source(u_src, v_src, fallback: str = "") -> str:
    """展示用 source：两侧都有则 underlying|vol。"""
    u_ok = not pd.isna(u_src) and str(u_src).strip() != ""
    v_ok = not pd.isna(v_src) and str(v_src).strip() != ""
    if u_ok and v_ok:
        return f"{u_src}|{v_src}"
    if u_ok:
        return str(u_src)
    if v_ok:
        return str(v_src)
    return str(fallback) if fallback is not None else ""


def _ensure_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    """兼容旧调用名。"""
    return _ensure_optional_columns(df)


def ohlc_row_coverage(df: pd.DataFrame, prefix: str) -> float:
    """有收盘的行里，开高低收齐全的比例。"""
    close_col = f"{prefix}_close"
    cols = [f"{prefix}_open", f"{prefix}_high", f"{prefix}_low", close_col]
    if df.empty or any(c not in df.columns for c in cols):
        return 0.0
    has_close = df[close_col].notna()
    n = int(has_close.sum())
    if n == 0:
        return 0.0
    return float(df.loc[has_close, cols].notna().all(axis=1).mean())


def underlying_bad_mask(df: pd.DataFrame) -> pd.Series:
    """有标的收盘但缺 open/high/low 任一。"""
    work = _ensure_optional_columns(df)
    has_close = work["underlying_close"].notna()
    incomplete = (
        work["underlying_open"].isna()
        | work["underlying_high"].isna()
        | work["underlying_low"].isna()
    )
    return has_close & incomplete


def volume_coverage(df: pd.DataFrame) -> float:
    """有 close 的行里，有效成交量（非空且 ≠0）比例。"""
    work = _ensure_optional_columns(df)
    has_close = work["underlying_close"].notna()
    n = int(has_close.sum())
    if n == 0:
        return 0.0
    vol = pd.to_numeric(work.loc[has_close, "underlying_volume"], errors="coerce")
    effective = vol.notna() & (vol != 0)
    return float(effective.mean())


def ohlc_coverage_since(df: pd.DataFrame, since: pd.Timestamp) -> float:
    work = _ensure_optional_columns(df)
    sub = work[work["date"] >= pd.Timestamp(since).normalize()]
    return ohlc_row_coverage(sub, "underlying")


def needs_ohlc_backfill(df: pd.DataFrame, min_coverage: float = 0.8) -> bool:
    """标的 OHLC 覆盖不足时，刷新应全量回填（不因 vol close-only 强制）。"""
    if df.empty:
        return False
    return ohlc_row_coverage(df, "underlying") < min_coverage


def _is_effective_volume(val) -> bool:
    if pd.isna(val):
        return False
    try:
        return float(val) != 0.0
    except (TypeError, ValueError):
        return False


def _prefer_optional(old, new):
    if pd.isna(new):
        return old
    if pd.isna(old):
        return new
    return new


def _prefer_volume(old, new):
    if _is_effective_volume(new):
        return new
    if _is_effective_volume(old):
        return old
    if pd.isna(new):
        return old
    return new


def _prefer_close(old, new):
    if pd.isna(new):
        return old
    return new


def _row_settled_underlying(row) -> bool:
    """正成交量视为标的正式日线；0 / 空为盘中快照。"""
    return _is_effective_volume(row["underlying_volume"])


def merge_bars_frames(existing: pd.DataFrame, incoming: pd.DataFrame) -> pd.DataFrame:
    """按 date 字段级合并；incoming 独有日期整行采用。

    标的侧：已正式（正成交量）不被后到的 0 量快照改开高低收；
    快照之间、或正式覆盖快照，仍取 incoming。
    波动率侧：有 vol_close 则按日整组采用 open/high/low/close（禁止混源拼装）；
    无 vol_close 则整组保留 existing。
    """
    if existing.empty:
        return (
            _ensure_optional_columns(incoming.copy())
            .sort_values("date")
            .reset_index(drop=True)
        )
    if incoming.empty:
        return (
            _ensure_optional_columns(existing.copy())
            .sort_values("date")
            .reset_index(drop=True)
        )

    left = (
        _ensure_optional_columns(existing)
        .drop_duplicates("date", keep="last")
        .set_index("date")
    )
    right = (
        _ensure_optional_columns(incoming)
        .drop_duplicates("date", keep="last")
        .set_index("date")
    )
    records: list[dict] = []
    underlying_ohlc = (
        "underlying_open",
        "underlying_high",
        "underlying_low",
    )
    vol_block = ("vol_open", "vol_high", "vol_low", "vol_close")
    for dt in left.index.union(right.index).sort_values():
        if dt not in right.index:
            rec = left.loc[dt].to_dict()
            rec["date"] = dt
            records.append(rec)
            continue
        if dt not in left.index:
            rec = right.loc[dt].to_dict()
            rec["date"] = dt
            records.append(rec)
            continue
        o = left.loc[dt]
        n = right.loc[dt]
        rec: dict = {"date": dt}
        adopted = False
        lock_underlying = _row_settled_underlying(o) and not _row_settled_underlying(n)
        for col in underlying_ohlc:
            val = o[col] if lock_underlying else _prefer_optional(o[col], n[col])
            rec[col] = val
            if not lock_underlying and not pd.isna(n[col]) and (
                pd.isna(o[col]) or val == n[col]
            ):
                adopted = True
        if not pd.isna(n["vol_close"]):
            for col in vol_block:
                rec[col] = n[col]
            adopted = True
        else:
            for col in vol_block:
                rec[col] = o[col]
        rec["underlying_volume"] = _prefer_volume(
            o["underlying_volume"], n["underlying_volume"]
        )
        if _is_effective_volume(n["underlying_volume"]) and (
            rec["underlying_volume"] == n["underlying_volume"]
        ):
            adopted = True
        if lock_underlying:
            rec["underlying_close"] = o["underlying_close"]
        else:
            rec["underlying_close"] = _prefer_close(o["underlying_close"], n["underlying_close"])
            if not pd.isna(n["underlying_close"]):
                adopted = True
        for col in OPTIONAL_SOURCE:
            val = _prefer_optional(o[col], n[col])
            rec[col] = val
            if not pd.isna(n[col]) and (pd.isna(o[col]) or val == n[col]):
                adopted = True
        fallback = n["source"] if adopted else o["source"]
        rec["source"] = compose_source(
            rec["underlying_source"], rec["vol_source"], fallback
        )
        records.append(rec)
    return pd.DataFrame(records).sort_values("date").reset_index(drop=True)


def _parquet_path(data_dir: Path, market_id: str) -> Path:
    return data_dir / "parquet" / f"{market_id}.parquet"


def last_bar_date(market_id: str, data_dir: Path) -> pd.Timestamp | None:
    """parquet 最晚交易日；空表返回 None。"""
    df = read_bars(market_id, data_dir)
    if df.empty or "date" not in df.columns:
        return None
    last = df["date"].max()
    return None if pd.isna(last) else pd.Timestamp(last).normalize()


def _full_start_floor(
    market_ids: tuple[str, ...],
    settings: Settings,
    end: date,
) -> date:
    """全量回填地板：默认 today − backfill_years；市场配置了更早 history_start 时取更早值。"""
    from config import get_market

    floor = end - timedelta(days=365 * settings.backfill_years)
    for mid in market_ids:
        try:
            market = get_market(mid)
        except KeyError:
            continue
        if market.history_start:
            custom = date.fromisoformat(market.history_start)
            if custom < floor:
                floor = custom
    return floor


def incremental_start(
    data_dir: Path,
    *market_ids: str,
    force_full: bool = False,
    last: pd.Timestamp | None = None,
    settings: Settings | None = None,
) -> str:
    """已有 parquet 时只拉最近 overlap 窗口；空表或 force_full 才全量 backfill。"""
    settings = settings or load_settings()
    end = date.today()
    full_start = _full_start_floor(market_ids, settings, end)
    if force_full:
        return full_start.isoformat()
    dates = [d for d in [last, *[last_bar_date(mid, data_dir) for mid in market_ids]] if d is not None]
    if not dates:
        return full_start.isoformat()
    overlap = max(int(settings.ingest_overlap_days), 0)
    inc_start = (max(dates).date() - timedelta(days=overlap))
    return max(inc_start, full_start).isoformat()


def heal_start(
    data_dir: Path,
    market_id: str,
    settings: Settings | None = None,
) -> str:
    """短窗自愈起点：last − lookback，不低于全量地板。"""
    settings = settings or load_settings()
    end = date.today()
    floor = _full_start_floor((market_id,), settings, end)
    last = last_bar_date(market_id, data_dir)
    if last is None:
        return floor.isoformat()
    lookback = max(int(settings.ohlc_heal_lookback_days), int(settings.ingest_overlap_days))
    start = last.date() - timedelta(days=lookback)
    return max(start, floor).isoformat()


def read_bars(market_id: str, data_dir: Path) -> pd.DataFrame:
    """读 data/parquet/{market_id}.parquet；不存在返回空表。"""
    path = _parquet_path(data_dir, market_id)
    if not path.exists():
        return pd.DataFrame(columns=list(REQUIRED_COLUMNS))
    df = pd.read_parquet(path)
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    return _ensure_optional_columns(df).sort_values("date").reset_index(drop=True)


def _invalidate_leader_signal_cache(market_id: str) -> None:
    """Leader parquet 变更后丢掉进程内跟随缓存（同日修正也要失效）。"""
    from strategy.p_v_link import SIGNAL_FOLLOW_LEADER
    from strategy.spx_follow import invalidate_leader_cache_for

    if market_id in set(SIGNAL_FOLLOW_LEADER.values()):
        invalidate_leader_cache_for(market_id)


def upsert_bars(market_id: str, df: pd.DataFrame, data_dir: Path) -> None:
    """按 date 字段级合并写入（空不覆盖非空 OHLC/volume）。"""
    if df.empty:
        return
    incoming = df.copy()
    for col in REQUIRED_COLUMNS:
        if col not in incoming.columns:
            raise ValueError(f"Missing column {col}")
    incoming["date"] = pd.to_datetime(incoming["date"]).dt.normalize()
    incoming = _ensure_optional_columns(incoming)
    existing = read_bars(market_id, data_dir)
    merged = merge_bars_frames(existing, incoming)

    path = _parquet_path(data_dir, market_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(path, index=False)
    _invalidate_leader_signal_cache(market_id)


def replace_bars(market_id: str, df: pd.DataFrame, data_dir: Path) -> None:
    """整段覆盖写入，不与旧 parquet 合并（复权口径切换 / 全量 backfill）。"""
    if df.empty:
        return
    incoming = df.copy()
    for col in REQUIRED_COLUMNS:
        if col not in incoming.columns:
            raise ValueError(f"Missing column {col}")
    incoming["date"] = pd.to_datetime(incoming["date"]).dt.normalize()
    incoming = (
        _ensure_optional_columns(incoming)
        .drop_duplicates("date", keep="last")
        .sort_values("date")
        .reset_index(drop=True)
    )
    path = _parquet_path(data_dir, market_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    incoming.to_parquet(path, index=False)
    _invalidate_leader_signal_cache(market_id)


def drop_underlying_bad_rows(market_id: str, data_dir: Path) -> int:
    """删除标的缺 OHLC 的脏行（如 vol 周末外连 invent 的假日），返回删除行数。"""
    df = read_bars(market_id, data_dir)
    if df.empty:
        return 0
    mask = underlying_bad_mask(df)
    n = int(mask.sum())
    if n == 0:
        return 0
    cleaned = df.loc[~mask].sort_values("date").reset_index(drop=True)
    path = _parquet_path(data_dir, market_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_parquet(path, index=False)
    _invalidate_leader_signal_cache(market_id)
    return n


def _vol_block_equal(a: pd.Series, b: pd.Series, eps: float = 1e-6) -> bool:
    """两行波动率是否完全相同（close 必比；有 OHLC 则一并比）。"""
    ca, cb = a.get("vol_close"), b.get("vol_close")
    if pd.isna(ca) or pd.isna(cb):
        return False
    if abs(float(ca) - float(cb)) >= eps:
        return False
    ohlc = ("vol_open", "vol_high", "vol_low")
    a_vals = [a.get(c) for c in ohlc]
    b_vals = [b.get(c) for c in ohlc]
    a_ok = all(not pd.isna(v) for v in a_vals)
    b_ok = all(not pd.isna(v) for v in b_vals)
    if a_ok and b_ok:
        return all(abs(float(x) - float(y)) < eps for x, y in zip(a_vals, b_vals))
    # close-only：仅收盘相同即视为克隆候选
    return True


def drop_unconfirmed_vol_clones(
    market_id: str,
    data_dir: Path,
    confirmed_dates: set | frozenset,
) -> int:
    """删除「未被本次 incoming 确认、且 vol 与前一日完全相同」的本地克隆日。

    真平稳日若被源确认（日期在 confirmed_dates）则保留。
    """
    df = read_bars(market_id, data_dir)
    if df.empty or len(df) < 2:
        return 0
    confirmed = {
        pd.Timestamp(d).normalize()
        for d in confirmed_dates
    }
    drop_mask = [False] * len(df)
    for i in range(1, len(df)):
        dt = pd.Timestamp(df.iloc[i]["date"]).normalize()
        if dt in confirmed:
            continue
        if _vol_block_equal(df.iloc[i], df.iloc[i - 1]):
            drop_mask[i] = True
    n = int(sum(drop_mask))
    if n == 0:
        return 0
    cleaned = df.loc[[not x for x in drop_mask]].sort_values("date").reset_index(drop=True)
    path = _parquet_path(data_dir, market_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_parquet(path, index=False)
    _invalidate_leader_signal_cache(market_id)
    return n
