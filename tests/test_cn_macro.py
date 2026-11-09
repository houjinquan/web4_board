"""中国宏观：IPO/增减持聚合、价格冻结、cache。"""

from __future__ import annotations

import json
from datetime import date

import pandas as pd
import pytest

from metrics.cn_macro import aggregate_holder, aggregate_ipo, margin_snapshot
from storage.cn_macro_store import read_holder, replace_margin, upsert_holder


def test_ipo_counts_once_per_company_and_zero_fills_gaps():
    rows = pd.DataFrame(
        [
            {"org_code": "A", "accept_date": "2024-01-03", "market": "沪主板"},
            {"org_code": "A", "accept_date": "2024-01-03", "market": "沪主板"},
            {"org_code": "B", "accept_date": "2024-01-07", "market": "创业板"},
            {"org_code": "C", "accept_date": "2024-01-17", "market": "科创板"},
            {"org_code": "D", "accept_date": "2024-03-04", "market": "北交所"},
            {"org_code": "E", "accept_date": "2024-01-10", "market": "美股"},
            {"org_code": "", "accept_date": "2024-01-10", "market": "深主板"},
        ]
    )
    weekly = aggregate_ipo(rows, "weekly")
    assert weekly["dates"][0] == "2024-01-01"
    assert weekly["dates"][1] == "2024-01-08"
    assert weekly["dates"][2] == "2024-01-15"
    assert weekly["dates"][-1] == "2024-03-04"
    assert weekly["columns"]["total"][0] == 2
    assert weekly["columns"]["total"][1] == 0
    assert weekly["columns"]["total"][2] == 1
    assert weekly["columns"]["total"][-1] == 1
    assert sum(weekly["columns"]["total"]) == 4
    assert weekly["columns"]["sh_main"][0] == 1
    assert weekly["columns"]["chinext"][0] == 1
    assert weekly["columns"]["star"][2] == 1
    assert weekly["columns"]["bse"][-1] == 1
    assert weekly["columns"]["sz_main"][0] == 0

    monthly = aggregate_ipo(rows, "monthly")
    assert monthly["dates"] == ["2024-01-01", "2024-02-01", "2024-03-01"]
    assert monthly["columns"]["total"] == [3, 0, 1]
    assert monthly["columns"]["bse"] == [0, 0, 1]


def test_holder_splits_direction_and_drops_other_markets():
    rows = pd.DataFrame(
        [
            {
                "notice_date": "2024-01-03",
                "direction": "增持",
                "market": "二级市场",
                "change_num": 100,
                "newest_price": 10,
            },
            {
                "notice_date": "2024-01-04",
                "direction": "增持",
                "market": "大宗交易",
                "change_num": 50,
                "newest_price": 20,
            },
            {
                "notice_date": "2024-01-06",
                "direction": "减持",
                "market": "二级市场以及大宗交易",
                "change_num": -80,
                "newest_price": 5,
            },
            {
                "notice_date": "2024-01-06",
                "direction": "增持",
                "market": "协议转让",
                "change_num": 999,
                "newest_price": 1,
            },
            {
                "notice_date": "2024-01-20",
                "direction": "减持",
                "market": "二级市场",
                "change_num": 10,
                "newest_price": 10,
            },
            {
                "notice_date": "2024-01-20",
                "direction": "其他",
                "market": "二级市场",
                "change_num": 10,
                "newest_price": 10,
            },
        ]
    )
    weekly = aggregate_holder(rows, "weekly")
    assert weekly["dates"] == ["2024-01-01", "2024-01-08", "2024-01-15"]
    assert weekly["columns"]["buy_count"] == [2, 0, 0]
    assert weekly["columns"]["sell_count"] == [1, 0, 1]
    assert weekly["columns"]["buy_value"] == [pytest.approx(0.2), 0, 0]
    assert weekly["columns"]["sell_value"] == [pytest.approx(0.04), 0, pytest.approx(0.01)]


def test_holder_upsert_freezes_first_price_and_updates_quantity(tmp_path):
    first = pd.DataFrame(
        [
            {
                "notice_date": "2024-05-01",
                "security_code": "000001",
                "holder_name": "甲",
                "direction": "减持",
                "start_date": "2024-04-01",
                "end_date": "2024-04-30",
                "market": "二级市场",
                "change_num": 10,
                "newest_price": 8,
            }
        ]
    )
    upsert_holder(first, tmp_path)
    revised = first.copy()
    revised["change_num"] = 12
    revised["newest_price"] = 30
    extra = pd.DataFrame(
        [
            {
                "notice_date": "2024-05-02",
                "security_code": "000002",
                "holder_name": "乙",
                "direction": "增持",
                "start_date": "2024-05-01",
                "end_date": "2024-05-02",
                "market": "大宗交易",
                "change_num": 3,
                "newest_price": 4,
            }
        ]
    )
    upsert_holder(pd.concat([revised, extra], ignore_index=True), tmp_path)
    stored = read_holder(tmp_path)
    old = stored[stored["security_code"] == "000001"].iloc[0]
    assert old["change_num"] == 12
    assert old["newest_price"] == 8
    assert len(stored) == 2


def test_margin_snapshot_uses_last_two_balances():
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-02", "2024-01-03"]),
            "fin_balance": [100.0, 110.5],
        }
    )
    snap = margin_snapshot(frame)
    assert snap["as_of"] == "2024-01-03"
    assert snap["latest"] == 110.5
    assert snap["previous"] == 100.0


def test_replace_margin_drops_dates_absent_from_incoming(tmp_path):
    replace_margin(
        pd.DataFrame({"date": pd.to_datetime(["2024-01-02"]), "fin_balance": [1.0]}),
        tmp_path,
    )
    replace_margin(
        pd.DataFrame({"date": pd.to_datetime(["2024-01-03"]), "fin_balance": [2.0]}),
        tmp_path,
    )
    from storage.cn_macro_store import read_margin

    stored = read_margin(tmp_path)
    assert list(pd.to_datetime(stored["date"]).dt.strftime("%Y-%m-%d")) == ["2024-01-03"]


def test_holder_overlap_start_is_28_days():
    from ingest.cn_macro import holder_overlap_start

    assert holder_overlap_start(date(2024, 5, 31)) == date(2024, 5, 3)


def test_refresh_cn_uses_overlap_and_writes_cache(tmp_path, monkeypatch):
    from ingest.cn_macro import refresh_cn_macro

    upsert_holder(
        pd.DataFrame(
            [
                {
                    "notice_date": "2024-05-31",
                    "security_code": "000001",
                    "holder_name": "甲",
                    "direction": "增持",
                    "start_date": "2024-05-01",
                    "end_date": "2024-05-31",
                    "market": "二级市场",
                    "change_num": 10,
                    "newest_price": 8,
                }
            ]
        ),
        tmp_path,
    )
    seen: dict = {}

    def fake_holder(since):
        seen["since"] = since
        return []

    monkeypatch.setattr("ingest.cn_macro.fetch_margin_rows", lambda: [
        {"STATISTICS_DATE": "2024-06-03 00:00:00", "FIN_BALANCE": 12.5, "FIN_BUY_AMT": 1.0, "LOAN_BALANCE": 0.2},
    ])
    monkeypatch.setattr("ingest.cn_macro.fetch_ipo_rows", lambda: [
        {"ORG_CODE": "A", "ACCEPT_DATE": "2024-06-03 00:00:00", "PREDICT_LISTING_MARKET": "沪主板"},
    ])
    monkeypatch.setattr("ingest.cn_macro.fetch_holder_rows", fake_holder)
    monkeypatch.setattr("ingest.cn_macro.maybe_auto_sync", lambda *a, **k: None)

    refresh_cn_macro(tmp_path)
    assert seen["since"] == "2024-05-03"
    payload = json.loads((tmp_path / "cache" / "macro" / "cn.json").read_text(encoding="utf-8"))
    assert payload["margin"]["latest"] == 12.5
    assert payload["ipo"]["monthly"]["columns"]["total"] == [1]


def test_summary_group_reads_margin_balance(tmp_path):
    from metrics.build_macro_cache import rebuild_macro_summary

    replace_margin(
        pd.DataFrame(
            {
                "date": pd.to_datetime(["2024-06-03", "2024-06-04"]),
                "fin_balance": [10.0, 11.0],
            }
        ),
        tmp_path,
    )
    summary = rebuild_macro_summary(tmp_path)
    group = next(g for g in summary["groups"] if g["id"] == "cn")
    family = group["families"][0]
    assert family["latest"] == 11.0
    assert family["previous"] == 10.0
    assert family["as_of"] == "2024-06-04"
    assert family["missing"] is False
