from metrics.build_capex_cache import rebuild_capex_family
from metrics.build_company_cash_cache import rebuild_company_family
from metrics.build_macro_cache import rebuild_all_macro_cache
from storage.company_cash_store import write_company_cash
import pandas as pd


def _cash(ticker, tmp_path):
    write_company_cash(
        ticker,
        pd.DataFrame({
            "period_end": ["2025-12-31", "2026-03-31", "2026-06-30"],
            "ocf": [40.0, 41.0, 42.0],
            "capex": [30.0, 35.0, 44.0],
            "gap": [10.0, 6.0, -2.0],
            "net_share_issuance": [1.0, 2.0, 3.0],
            "source": ["sec", "sec", "sec"],
        }),
        tmp_path,
    )


def test_supply_googl_and_capex_googl_do_not_share_cache_id(tmp_path):
    _cash("GOOGL", tmp_path)
    supply = rebuild_company_family("GOOGL", tmp_path)
    capex = rebuild_capex_family("GOOGL", tmp_path, current_year=2026)
    assert supply["id"] == "GOOGL"
    assert supply["tab"] == "supply"
    assert {c["series_id"] for c in supply["charts"]} == {"ocf", "capex", "gap", "net_share_issuance"}
    assert capex["id"] == "GOOGL"
    assert capex["cache_id"] == "capex_GOOGL"
    assert capex["tab"] == "capex"
    assert {c["series_id"] for c in capex["charts"]} == {"ocf", "capex", "gap"}
    assert "net_share_issuance" not in {c["series_id"] for c in capex["charts"]}
    assert capex["capex_panel"]["kind"] == "company_annual"


def test_summary_inserts_capex_between_supply_and_cn(tmp_path):
    payload = rebuild_all_macro_cache(tmp_path)
    ids = [g["id"] for g in payload["groups"] if g["id"] != "cn"]
    assert ids == ["rates", "inflation", "labor", "growth", "supply", "capex"]
    capex = next(g for g in payload["groups"] if g["id"] == "capex")
    assert [f["id"] for f in capex["families"]] == ["six", "AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX"]
    supply = next(g for g in payload["groups"] if g["id"] == "supply")
    assert [f["id"] for f in supply["families"] if f["id"] != "market"][-3:] == ["META", "MSFT", "ORCL"]