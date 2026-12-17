import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from config import CONFIG_DIR
from ingest.capex_tables import CapexTableError, load_capex_forecast, load_capex_guidance
from storage.company_cash_store import write_company_cash


def _config_copy(tmp_path: Path) -> Path:
    cfg = tmp_path / "config"
    cfg.mkdir(parents=True)
    for name in ("capex_guidance.json", "capex_forecast.json"):
        shutil.copy(CONFIG_DIR / name, cfg / name)
    return cfg


def _edit_json(path: Path, edit) -> None:
    raw = json.loads(path.read_text(encoding="utf-8"))
    edit(raw)
    path.write_text(json.dumps(raw), encoding="utf-8")


def _bad_guidance(cfg: Path) -> None:
    def edit(rows):
        orcl = next(r for r in rows if r["ticker"] == "ORCL")
        orcl["low"] = "ninety"

    _edit_json(cfg / "capex_guidance.json", edit)


def test_seed_tables_validate():
    assert len(load_capex_guidance()) == 6
    assert set(load_capex_forecast()["years"]) == {"2027", "2028", "2029", "2030"}


def test_malformed_guidance_row_names_the_row(tmp_path):
    cfg = _config_copy(tmp_path)
    _bad_guidance(cfg)
    with pytest.raises(CapexTableError, match=r"capex_guidance\.json row 5 \(ORCL FY2027\).*low"):
        load_capex_guidance(cfg)


def test_guidance_row_without_point_or_range_names_the_row(tmp_path):
    cfg = _config_copy(tmp_path)

    def edit(rows):
        rows[0]["point"] = None

    _edit_json(cfg / "capex_guidance.json", edit)
    with pytest.raises(CapexTableError, match=r"row 1 \(AMZN calendar 2026\)"):
        load_capex_guidance(cfg)


def test_guidance_row_with_inverted_range_or_dates_fails(tmp_path):
    cfg = _config_copy(tmp_path)

    def edit(rows):
        rows[1]["low"], rows[1]["high"] = 205, 195

    _edit_json(cfg / "capex_guidance.json", edit)
    with pytest.raises(CapexTableError, match=r"row 2 \(GOOGL calendar 2026\).*low.*high"):
        load_capex_guidance(cfg)

    cfg2 = _config_copy(tmp_path / "b")

    def edit_dates(rows):
        rows[2]["period_end"] = "2025-12-31"

    _edit_json(cfg2 / "capex_guidance.json", edit_dates)
    with pytest.raises(CapexTableError, match=r"row 3 \(META calendar 2026\).*period"):
        load_capex_guidance(cfg2)


def test_malformed_forecast_cell_names_year_and_ticker(tmp_path):
    cfg = _config_copy(tmp_path)

    def edit(raw):
        raw["years"]["2028"]["SPCX"] = "n/a"

    _edit_json(cfg / "capex_forecast.json", edit)
    with pytest.raises(CapexTableError, match=r"capex_forecast\.json year 2028 SPCX"):
        load_capex_forecast(cfg)


def test_forecast_unknown_ticker_or_bad_year_fails(tmp_path):
    cfg = _config_copy(tmp_path)

    def edit(raw):
        raw["years"]["2029"]["NVDA"] = 10.0

    _edit_json(cfg / "capex_forecast.json", edit)
    with pytest.raises(CapexTableError, match=r"year 2029 NVDA"):
        load_capex_forecast(cfg)

    cfg2 = _config_copy(tmp_path / "b")

    def edit_year(raw):
        raw["years"]["twenty"] = raw["years"].pop("2030")

    _edit_json(cfg2 / "capex_forecast.json", edit_year)
    with pytest.raises(CapexTableError, match=r"year twenty"):
        load_capex_forecast(cfg2)


def test_unparseable_table_is_a_named_table_error(tmp_path):
    cfg = _config_copy(tmp_path)
    (cfg / "capex_guidance.json").write_text("[{", encoding="utf-8")
    with pytest.raises(CapexTableError, match=r"capex_guidance\.json"):
        load_capex_guidance(cfg)


# --- containment: a bad capex table must not take down other lanes ------------


def _cash(ticker: str, data_dir: Path) -> None:
    write_company_cash(
        ticker,
        pd.DataFrame(
            {
                "period_end": ["2025-12-31", "2026-03-31"],
                "ocf": [40.0, 41.0],
                "capex": [30.0, 33.0],
                "gap": [10.0, 8.0],
                "net_share_issuance": [1.0, 2.0],
                "source": ["sec", "sec"],
            }
        ),
        data_dir,
    )


@pytest.fixture
def bad_capex_config(tmp_path, monkeypatch):
    cfg = _config_copy(tmp_path)
    _bad_guidance(cfg)
    monkeypatch.setattr("ingest.capex_tables.CONFIG_DIR", cfg)
    return cfg


def test_bad_capex_table_does_not_abort_supply_tab_rebuild(tmp_path, bad_capex_config):
    from metrics.build_macro_cache import rebuild_macro_tab_cache

    data_dir = tmp_path / "data"
    _cash("GOOGL", data_dir)
    summary = rebuild_macro_tab_cache("supply", data_dir)
    supply = next(g for g in summary["groups"] if g["id"] == "supply")
    googl = next(f for f in supply["families"] if f["id"] == "GOOGL")
    capex_chart = next(c for c in googl["charts"] if c["series_id"] == "capex")
    assert capex_chart["latest"] == 33.0
    assert (data_dir / "cache" / "macro" / "families" / "GOOGL.json").exists()


def test_bad_capex_table_fails_capex_tab_rebuild_with_named_row(tmp_path, bad_capex_config):
    from metrics.build_macro_cache import rebuild_macro_tab_cache

    data_dir = tmp_path / "data"
    _cash("GOOGL", data_dir)
    with pytest.raises(CapexTableError, match=r"ORCL"):
        rebuild_macro_tab_cache("capex", data_dir)


def test_bad_capex_table_keeps_previous_capex_summary_on_full_rebuild(tmp_path, bad_capex_config):
    from metrics.build_macro_cache import rebuild_all_macro_cache

    data_dir = tmp_path / "data"
    summary_dir = data_dir / "cache" / "macro"
    summary_dir.mkdir(parents=True)
    previous = {"id": "six", "latest": 1.0}
    (summary_dir / "summary.json").write_text(
        json.dumps({"groups": [{"id": "capex", "families": [previous], "indicators": []}]}),
        encoding="utf-8",
    )
    summary = rebuild_all_macro_cache(data_dir)
    ids = [g["id"] for g in summary["groups"]]
    assert "rates" in ids and "supply" in ids and "cn" in ids
    capex = next(g for g in summary["groups"] if g["id"] == "capex")
    assert capex["families"] == [previous]


def test_bad_capex_table_does_not_abort_daily_rates_refresh(tmp_path, bad_capex_config, monkeypatch):
    from ingest.macro_orchestrator import MACRO_DAILY_FREQUENCIES, refresh_all_macro

    data_dir = tmp_path / "data"
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    refresh_all_macro(
        data_dir,
        ingest=False,
        frequencies=MACRO_DAILY_FREQUENCIES,
        auto_sync=False,
    )
    assert (data_dir / "cache" / "macro" / "summary.json").exists()


def test_bad_capex_table_does_not_abort_rates_tab_refresh(tmp_path, bad_capex_config, monkeypatch):
    from api.macro_refresh_service import read_macro_refresh_status, run_macro_refresh

    data_dir = tmp_path / "data"
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "0")
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)
    run_macro_refresh(data_dir, tab="rates", force=True)
    assert read_macro_refresh_status(data_dir)["state"] == "done"


def test_bad_capex_table_does_not_abort_partial_full_rebuild(tmp_path, bad_capex_config, monkeypatch):
    from api.macro_refresh_service import read_macro_refresh_status, run_macro_rebuild
    from api.refresh_stamps import remember

    data_dir = tmp_path / "data"
    remember(data_dir, macro_tabs=["rates"])
    rebuilt = []
    real = __import__("metrics.build_macro_cache", fromlist=["x"]).rebuild_macro_tab_cache

    def tracking(tab, d):
        rebuilt.append(tab)
        return real(tab, d)

    monkeypatch.setattr("api.macro_refresh_service.rebuild_macro_tab_cache", tracking)
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)
    run_macro_rebuild(data_dir, force=False)
    status = read_macro_refresh_status(data_dir)
    assert status["state"] == "done"
    assert rebuilt[-1] == "cn"
    assert "capex" in rebuilt
    assert any("ORCL" in w for w in status.get("warnings") or [])
