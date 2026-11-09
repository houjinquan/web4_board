"""刷新中国宏观三块，并写出页面 cache。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ingest.eastmoney_cn import fetch_holder_rows, fetch_ipo_rows, fetch_margin_rows
from metrics.build_cn_macro_cache import write_cn_cache
from metrics.cn_macro import holder_frame_from_rows, ipo_frame_from_rows, margin_frame_from_rows
from scripts.sync_to_aliyun import maybe_auto_sync
from storage.cn_macro_store import read_holder, replace_ipo, replace_margin, upsert_holder

HOLDER_OVERLAP_DAYS = 28


def holder_overlap_start(last: date) -> date:
    """已有公告时，从最后公告日往前 28 天重拉。"""
    return last - timedelta(days=HOLDER_OVERLAP_DAYS)


def refresh_cn_macro(data_dir: Path, *, auto_sync: bool = True) -> None:
    """融资融券和 IPO 全量重拉。增减持首次全量，之后只补重叠窗内的公告。"""
    margin = margin_frame_from_rows(fetch_margin_rows())
    if margin.empty:
        raise RuntimeError("eastmoney margin empty")
    replace_margin(margin, data_dir)

    ipo = ipo_frame_from_rows(fetch_ipo_rows())
    if ipo.empty:
        raise RuntimeError("eastmoney ipo empty")
    replace_ipo(ipo, data_dir)

    existing = read_holder(data_dir)
    since: date | None = None
    if not existing.empty:
        last = pd.to_datetime(existing["notice_date"]).max()
        since = holder_overlap_start(pd.Timestamp(last).date())
    holder = holder_frame_from_rows(
        fetch_holder_rows(since.isoformat() if since else None)
    )
    if holder.empty and existing.empty:
        raise RuntimeError("eastmoney holder empty")
    if not holder.empty:
        upsert_holder(holder, data_dir)

    write_cn_cache(data_dir)
    if auto_sync:
        maybe_auto_sync(data_dir)
