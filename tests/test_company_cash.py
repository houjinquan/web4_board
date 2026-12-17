import pandas as pd

from ingest.company_cash import (
    CAPEX_TAB_TICKERS,
    COMPANY_FAMILY_TICKERS,
    YtdPoint,
    capex_cache_id,
    capex_from_facts,
    discrete_quarters_from_ytd,
    fetch_sec_company_cash,
    fill_issuance_from_share_change,
)


def test_discrete_quarters_from_ytd_apple_style():
    points = [
        YtdPoint(end="2024-12-28", days=90, value=29.935),
        YtdPoint(end="2025-03-29", days=181, value=53.887),
        YtdPoint(end="2025-06-28", days=272, value=81.754),
        YtdPoint(end="2025-09-27", days=363, value=111.482),
    ]
    out = discrete_quarters_from_ytd(points)
    assert [round(p.value, 3) for p in out] == [29.935, 23.952, 27.867, 29.728]


def test_ytd_q3_is_not_emitted_as_discrete():
    points = [YtdPoint(end="2025-06-28", days=272, value=81.754)]
    assert discrete_quarters_from_ytd(points) == []


def test_amzn_capex_uses_productive_assets_when_ppe_stops():
    facts = {
        "us-gaap": {
            "PaymentsToAcquirePropertyPlantAndEquipment": {
                "units": {
                    "USD": [
                        {
                            "end": "2016-12-31",
                            "start": "2016-01-01",
                            "val": 6_737_000_000,
                            "form": "10-K",
                            "filed": "2017-02-10",
                        }
                    ]
                }
            },
            "PaymentsToAcquireProductiveAssets": {
                "units": {
                    "USD": [
                        {
                            "end": "2025-12-31",
                            "start": "2025-01-01",
                            "val": 7_804_000_000,
                            "form": "10-K",
                            "filed": "2026-02-06",
                        }
                    ]
                }
            },
        }
    }
    series = capex_from_facts(facts)
    latest = series.iloc[-1]
    assert str(latest["period_end"])[:10] == "2025-12-31"
    assert latest["capex"] == 7.804


def test_share_count_fallback_fills_missing_dollar_issuance():
    frame = pd.DataFrame(
        {
            "period_end": ["2026-03-31", "2026-06-30"],
            "shares": [10_000_000_000, 10_200_000_000],
            "close": [100.0, 110.0],
            "net_share_issuance": [None, None],
        }
    )
    out = fill_issuance_from_share_change(frame)
    assert out.loc[1, "net_share_issuance"] == 22.0


def test_share_count_fallback_skips_split_like_share_jumps():
    frame = pd.DataFrame(
        {
            "period_end": ["2022-06-30", "2022-09-30"],
            "shares": [1_000_000_000, 3_000_000_000],
            "close": [900.0, 300.0],
            "net_share_issuance": [None, None],
        }
    )
    out = fill_issuance_from_share_change(frame)
    assert pd.isna(out.loc[1, "net_share_issuance"])


def test_sec_net_method_recorded():
    facts = {"us-gaap": {"NetCommonStockIssuance": {"units": {"USD": [{
        "start": "2026-01-01", "end": "2026-03-31", "val": 1_000_000_000,
        "form": "10-Q", "filed": "2026-04-20",
    }]}}}}
    frame = fetch_sec_company_cash("TEST", facts=facts)
    assert frame.iloc[0]["issuance_method"] == "sec_net"


def test_sec_legs_method_recorded():
    facts = {
        "us-gaap": {
            "ProceedsFromIssuanceOfCommonStock": {
                "units": {
                    "USD": [{
                        "start": "2026-01-01",
                        "end": "2026-03-31",
                        "val": 2_000_000_000,
                        "form": "10-Q",
                        "filed": "2026-04-20",
                    }]
                }
            },
            "PaymentsForRepurchaseOfCommonStock": {
                "units": {
                    "USD": [{
                        "start": "2026-01-01",
                        "end": "2026-03-31",
                        "val": 500_000_000,
                        "form": "10-Q",
                        "filed": "2026-04-20",
                    }]
                }
            },
        }
    }
    frame = fetch_sec_company_cash("TEST", facts=facts)
    assert frame.iloc[0]["issuance_method"] == "sec_legs"
    assert frame.iloc[0]["net_share_issuance"] == 1.5


def test_share_price_method_recorded_on_fallback():
    frame = pd.DataFrame(
        {
            "period_end": ["2026-03-31", "2026-06-30"],
            "shares": [10_000_000_000, 10_200_000_000],
            "close": [100.0, 110.0],
            "net_share_issuance": [None, None],
        }
    )
    out = fill_issuance_from_share_change(frame)
    assert out.loc[1, "net_share_issuance"] == 22.0
    assert out.loc[1, "issuance_method"] == "share_price"


def test_supply_and_capex_universes():
    assert COMPANY_FAMILY_TICKERS[-3:] == ("META", "MSFT", "ORCL")
    assert len(COMPANY_FAMILY_TICKERS) == 12
    assert CAPEX_TAB_TICKERS == ("AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX")
    assert capex_cache_id("six") == "six"
    assert capex_cache_id("AMZN") == "capex_AMZN"
