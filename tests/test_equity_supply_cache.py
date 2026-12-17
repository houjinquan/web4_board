import json

import pandas as pd

from metrics.build_company_cash_cache import rebuild_company_family
from metrics.build_macro_cache import rebuild_all_macro_cache, rebuild_macro_family, rebuild_macro_tab_cache
from storage.company_cash_store import write_company_cash
from storage.macro_store import upsert_macro_series


def test_market_family_keeps_pre_backfill_history(tmp_path):
    upsert_macro_series(
        "eq_net",
        pd.DataFrame(
            {
                "date": pd.to_datetime(["1996-12-31", "2025-12-31"]),
                "value": [-10.0, 151.95],
                "source": ["efa", "efa"],
            }
        ),
        tmp_path,
    )
    fam = rebuild_macro_family("market", tmp_path)
    chart = next(c for c in fam["charts"] if c["series_id"] == "eq_net")
    assert chart["dates"][0] == "1996-12-31"


def test_supply_summary_group_order_after_growth(tmp_path):
    upsert_macro_series(
        "eq_net",
        pd.DataFrame(
            {
                "date": pd.to_datetime(["2025-12-31", "2026-03-31", "2026-06-30"]),
                "value": [-65.24, 45.35, 151.95],
                "source": ["efa", "efa", "efa"],
            }
        ),
        tmp_path,
    )
    write_company_cash(
        "GOOGL",
        pd.DataFrame(
            {
                "period_end": ["2026-03-31", "2026-06-30"],
                "ocf": [45.79, 39.069],
                "capex": [35.674, 44.924],
                "gap": [10.116, -5.855],
                "net_share_issuance": [0.0, 30.499],
                "source": ["sec", "sec"],
            }
        ),
        tmp_path,
    )
    payload = rebuild_all_macro_cache(tmp_path)
    ids = [g["id"] for g in payload["groups"] if g["id"] != "cn"]
    assert ids == ["rates", "inflation", "labor", "growth", "supply", "capex"]
    supply = next(g for g in payload["groups"] if g["id"] == "supply")
    fam_ids = [f["id"] for f in supply["families"]]
    assert fam_ids[0] == "market"
    assert "GOOGL" in fam_ids
    assert "GS" not in fam_ids
    market = next(f for f in supply["families"] if f["id"] == "market")
    assert market["latest"] == 151.95
    googl = json.loads(
        (tmp_path / "cache" / "macro" / "families" / "GOOGL.json").read_text(encoding="utf-8")
    )
    series = {c["series_id"] for c in googl["charts"]}
    assert series == {"ocf", "capex", "gap", "net_share_issuance"}
    assert googl["source"] == "sec"


def test_rebuild_supply_tab_inserts_group_before_cn(tmp_path):
    summary_dir = tmp_path / "cache" / "macro"
    summary_dir.mkdir(parents=True)
    (summary_dir / "summary.json").write_text(
        json.dumps(
            {
                "groups": [
                    {"id": "rates", "families": [], "indicators": []},
                    {"id": "inflation", "families": [], "indicators": []},
                    {"id": "labor", "families": [], "indicators": []},
                    {"id": "growth", "families": [], "indicators": []},
                    {"id": "cn", "families": [], "indicators": []},
                ]
            }
        ),
        encoding="utf-8",
    )
    payload = rebuild_macro_tab_cache("supply", tmp_path)
    ids = [g["id"] for g in payload["groups"]]
    assert ids == ["rates", "inflation", "labor", "growth", "supply", "capex", "cn"]


def test_company_family_passes_issuance_method(tmp_path):
    write_company_cash(
        "GOOGL",
        pd.DataFrame(
            {
                "period_end": ["2026-03-31", "2026-06-30"],
                "ocf": [45.79, 39.069],
                "capex": [35.674, 44.924],
                "gap": [10.116, -5.855],
                "net_share_issuance": [0.0, 30.499],
                "source": ["sec", "sec"],
                "issuance_method": ["sec_net", "sec_legs"],
            }
        ),
        tmp_path,
    )
    fam = rebuild_company_family("GOOGL", tmp_path)
    issuance = next(c for c in fam["charts"] if c["series_id"] == "net_share_issuance")
    assert issuance["issuance_method"] == ["sec_net", "sec_legs"]
