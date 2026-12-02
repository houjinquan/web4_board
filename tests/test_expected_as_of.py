# -*- coding: utf-8 -*-
"""Python expected_as_of must match web/js/expectedAsOf.js cases."""
from __future__ import annotations

from types import SimpleNamespace

from api.expected_as_of import (
    add_calendar_days,
    expected_as_of,
    is_as_of_lagging,
    is_trading_day,
    previous_trading_day,
)


def _m(market_id: str, job_group: str, timezone: str):
    return SimpleNamespace(id=market_id, job_group=job_group, timezone=timezone)


def test_expected_as_of_matches_js_cases():
    us = _m("us_spx_vix", "us", "America/New_York")
    jp = _m("jp_n225_jniv", "asia", "Asia/Tokyo")
    hk = _m("hk_hsi_vhsi", "asia", "Asia/Hong_Kong")
    cn = _m("cn_50etf_qvix", "asia", "Asia/Shanghai")

    assert expected_as_of(us, "2025-12-03") == "2025-12-02"
    assert expected_as_of(jp, "2025-12-03") == "2025-12-03"
    assert expected_as_of(hk, "2025-12-03") == "2025-12-03"
    assert expected_as_of(cn, "2025-12-03") == "2025-12-03"
    assert expected_as_of(us, "2025-12-01") == "2025-11-28"
    assert expected_as_of(us, "2025-11-28") == "2025-11-26"
    assert expected_as_of(cn, "2025-10-07") == previous_trading_day("2025-10-07", "cn")
    assert is_as_of_lagging(None, "2025-12-02") is True
    assert is_as_of_lagging("2025-12-01", "2025-12-02") is True
    assert is_as_of_lagging("2025-12-02", "2025-12-02") is False
    assert is_trading_day("2025-11-29", "us") is False
    assert add_calendar_days("2025-12-01", -1) == "2025-11-30"
