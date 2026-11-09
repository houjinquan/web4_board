"""中国宏观 parquet：融资融券全量替换，IPO 全量替换，增减持按公告冻结价格。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

HOLDER_KEY = [
    "notice_date",
    "security_code",
    "holder_name",
    "direction",
    "start_date",
    "end_date",
]
HOLDER_COLUMNS = [
    *HOLDER_KEY,
    "market",
    "change_num",
    "newest_price",
]


def _root(data_dir: Path) -> Path:
    return data_dir / "parquet" / "cn_macro"


def _read(path: Path, columns: list[str]) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=columns)
    return pd.read_parquet(path)


def read_margin(data_dir: Path) -> pd.DataFrame:
    frame = _read(_root(data_dir) / "margin.parquet", ["date", "fin_balance"])
    if frame.empty:
        return frame
    frame["date"] = pd.to_datetime(frame["date"]).dt.normalize()
    return frame.sort_values("date").reset_index(drop=True)


def replace_margin(frame: pd.DataFrame, data_dir: Path) -> None:
    """全量覆盖。空表不写，避免一次失败把历史抹掉。"""
    if frame is None or frame.empty:
        return
    out = frame.copy()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    out = out.drop_duplicates("date", keep="last").sort_values("date")
    path = _root(data_dir) / "margin.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    out.reset_index(drop=True).to_parquet(path, index=False)


def read_ipo(data_dir: Path) -> pd.DataFrame:
    columns = ["org_code", "accept_date", "market"]
    frame = _read(_root(data_dir) / "ipo.parquet", columns)
    if frame.empty:
        return frame
    frame["accept_date"] = pd.to_datetime(frame["accept_date"]).dt.normalize()
    return frame.reset_index(drop=True)


def replace_ipo(frame: pd.DataFrame, data_dir: Path) -> None:
    if frame is None or frame.empty:
        return
    out = frame.copy()
    out["accept_date"] = pd.to_datetime(out["accept_date"]).dt.normalize()
    out["org_code"] = out["org_code"].astype(str)
    out = out.drop_duplicates("org_code", keep="first")
    path = _root(data_dir) / "ipo.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    out.reset_index(drop=True).to_parquet(path, index=False)


def _normalize_holder(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame(columns=HOLDER_COLUMNS)
    out = frame.copy()
    for col in ("notice_date", "start_date", "end_date"):
        out[col] = pd.to_datetime(out[col], errors="coerce").dt.strftime("%Y-%m-%d")
        out[col] = out[col].fillna("")
    out["security_code"] = out["security_code"].astype(str)
    out["holder_name"] = out["holder_name"].astype(str)
    out["direction"] = out["direction"].astype(str)
    out["market"] = out["market"].astype(str)
    out["change_num"] = pd.to_numeric(out["change_num"], errors="coerce").abs()
    out["newest_price"] = pd.to_numeric(out["newest_price"], errors="coerce")
    out = out[out["notice_date"] != ""]
    out = out.dropna(subset=["change_num", "newest_price"])
    return out[HOLDER_COLUMNS].reset_index(drop=True)


def read_holder(data_dir: Path) -> pd.DataFrame:
    return _normalize_holder(_read(_root(data_dir) / "holder.parquet", HOLDER_COLUMNS))


def upsert_holder(frame: pd.DataFrame, data_dir: Path) -> None:
    """新公告写入当时的最新价；同一条公告再出现时更新数量，价格保持第一次。"""
    incoming = _normalize_holder(frame)
    if incoming.empty:
        return
    existing = read_holder(data_dir)
    if not existing.empty:
        price = (
            existing.drop_duplicates(HOLDER_KEY, keep="first")
            .set_index(HOLDER_KEY)["newest_price"]
        )
        keys = pd.MultiIndex.from_frame(incoming[HOLDER_KEY])
        frozen = pd.Series(price.reindex(keys).to_numpy(), index=incoming.index)
        incoming = incoming.copy()
        incoming["newest_price"] = frozen.fillna(incoming["newest_price"])
        incoming = pd.concat([existing, incoming], ignore_index=True)
        incoming = incoming.drop_duplicates(HOLDER_KEY, keep="last")
    path = _root(data_dir) / "holder.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    incoming.reset_index(drop=True).to_parquet(path, index=False)
