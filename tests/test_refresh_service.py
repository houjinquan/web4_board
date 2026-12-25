from pathlib import Path

import pandas as pd

from api.refresh_service import (
    idle_refresh_status,
    read_refresh_status,
    reconcile_refresh_status,
    request_refresh_cancel,
    run_refresh_all,
    run_refresh_market,
    write_refresh_status,
)
from metrics.build_cache import rebuild_market_cache, rebuild_summary, write_market_cache, write_summary_cache
from storage.parquet_store import upsert_bars


def _seed(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=30, freq="B"),
            "underlying_close": [100 + i * 0.5 for i in range(30)],
            "vol_close": [20 + i * 0.1 for i in range(30)],
            "source": ["test"] * 30,
        }
    )
    upsert_bars("us_spx_vix", df, tmp_path)
    write_market_cache(tmp_path, rebuild_market_cache("us_spx_vix", tmp_path))
    write_summary_cache(tmp_path, rebuild_summary(tmp_path))


def test_reconcile_heals_running_when_lock_free(tmp_path):
    payload = idle_refresh_status()
    payload["state"] = "running"
    payload["started_at_bj"] = "2026-01-01 00:00:00"
    write_refresh_status(tmp_path, payload)
    got = reconcile_refresh_status(tmp_path, lock_held=False)
    assert got["state"] == "idle"
    assert read_refresh_status(tmp_path)["state"] == "idle"


def test_reconcile_keeps_running_when_lock_held(tmp_path):
    payload = idle_refresh_status()
    payload["state"] = "running"
    write_refresh_status(tmp_path, payload)
    got = reconcile_refresh_status(tmp_path, lock_held=True)
    assert got["state"] == "running"


def test_idle_and_read_write_status(tmp_path):
    assert read_refresh_status(tmp_path) == idle_refresh_status()
    payload = idle_refresh_status()
    payload["state"] = "running"
    payload["progress"] = {"done": 1, "total": 7}
    write_refresh_status(tmp_path, payload)
    got = read_refresh_status(tmp_path)
    assert got["state"] == "running"
    assert got["progress"]["done"] == 1


def test_request_refresh_cancel_idle_is_idempotent(tmp_path):
    got = request_refresh_cancel(tmp_path)
    assert got["state"] == "idle"
    assert got.get("cancel_requested") is False


def test_run_refresh_all_honours_cancel_between_markets(tmp_path, monkeypatch):
    calls = []

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        calls.append(market.id)
        if len(calls) == 1:
            request_refresh_cancel(tmp_path)
        return True

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    monkeypatch.setattr("api.refresh_service.refresh_margin_overlay", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.rebuild_summary",
        lambda *a, **k: {"markets": []},
    )
    monkeypatch.setattr("api.refresh_service.write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.audit_all", lambda *a, **k: [])
    monkeypatch.setattr("api.refresh_service.warn_if_unhealthy", lambda *a, **k: [])
    monkeypatch.setattr(
        "api.refresh_service.plan_vol_steps",
        lambda markets, stamps, *, force, include_rates, force_market_ids=None: [
            type("S", (), {
                "kind": "market",
                "skip_key": "",
                "skip": False,
                "weight": 1,
                "page": m.board,
                "item_id": m.id,
                "market": m,
            })()
            for m in markets[:3]
        ],
    )

    run_refresh_all(tmp_path, force=True)
    status = read_refresh_status(tmp_path)
    assert status["state"] == "cancelled"
    assert len(calls) == 1


def test_run_refresh_market_updates_summary(tmp_path, monkeypatch):
    _seed(tmp_path)
    calls = []

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        calls.append(market.id)
        return True

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    monkeypatch.setattr("api.refresh_service.maybe_auto_sync", lambda *a, **k: None)
    run_refresh_market("us_spx_vix", tmp_path)
    assert calls == ["us_spx_vix"]
    status = read_refresh_status(tmp_path)
    assert status["state"] == "done"
    assert status["scope"] == "market"
    assert status["market_id"] == "us_spx_vix"


def test_run_refresh_market_narrow_sync_passes_relpaths(tmp_path, monkeypatch):
    from api.refresh_service import term_market_ids
    from scripts.sync_to_aliyun import market_refresh_relpaths

    _seed(tmp_path)
    sync_calls: list[dict] = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda *a, **k: True,
    )
    monkeypatch.setattr(
        "api.refresh_service.maybe_auto_sync",
        lambda *a, **k: sync_calls.append({"args": a, "kwargs": k}),
    )
    run_refresh_market("us_spx_vix", tmp_path)
    assert len(sync_calls) == 1
    rels = sync_calls[0]["kwargs"].get("relpaths") or []
    for rel in market_refresh_relpaths("us_spx_vix", include_brk=True):
        assert rel in rels
    for term_id in term_market_ids():
        assert f"cache/markets/{term_id}.json" in rels


def test_run_refresh_all_narrow_sync_passes_relpaths(tmp_path, monkeypatch):
    from ingest.macro_orchestrator import MACRO_DAILY_FREQUENCIES, iter_raw_series

    _seed(tmp_path)
    sync_calls: list[dict] = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda *a, **k: True,
    )
    monkeypatch.setattr(
        "api.refresh_service.refresh_all_macro",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "api.refresh_service.maybe_auto_sync",
        lambda *a, **k: sync_calls.append({"args": a, "kwargs": k}),
    )
    run_refresh_all(tmp_path, force=True)
    assert len(sync_calls) == 1
    relpaths = sync_calls[0]["kwargs"].get("relpaths")
    assert relpaths is not None
    rates_ids = {s.id for s in iter_raw_series(frequencies=MACRO_DAILY_FREQUENCIES)}
    assert "cache/refresh_last.json" in relpaths
    assert "cache/summary.json" in relpaths
    assert "parquet/brk_b.parquet" in relpaths
    synced_rates = {
        Path(r).stem for r in relpaths if r.startswith("parquet/macro/raw/")
    }
    assert rates_ids <= synced_rates


def test_run_refresh_asia_narrow_sync_only_succeeded(tmp_path, monkeypatch):
    from api.refresh_service import markets_for_asia_refresh, run_refresh_asia

    _seed(tmp_path)
    sync_calls: list[dict] = []
    asia_ids = [m.id for m in markets_for_asia_refresh()]

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        if market.id == asia_ids[0]:
            return False
        return True

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    monkeypatch.setattr(
        "api.refresh_service.maybe_auto_sync",
        lambda *a, **k: sync_calls.append({"args": a, "kwargs": k}),
    )
    run_refresh_asia(tmp_path)
    assert len(sync_calls) == 1
    relpaths = sync_calls[0]["kwargs"]["relpaths"]
    assert f"parquet/{asia_ids[0]}.parquet" not in relpaths
    for mid in asia_ids[1:]:
        assert f"parquet/{mid}.parquet" in relpaths
    assert "parquet/brk_b.parquet" in relpaths
    assert not any(r.startswith("parquet/macro/raw/") for r in relpaths)


def test_run_rebuild_market_skips_ingest(tmp_path, monkeypatch):
    from api.refresh_service import run_rebuild_market

    _seed(tmp_path)
    calls = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda *a, **k: calls.append("ingest") or True,
    )
    run_rebuild_market("us_spx_vix", tmp_path)
    assert calls == []
    status = read_refresh_status(tmp_path)
    assert status["state"] == "done"


def test_run_refresh_all_includes_daily_rates(tmp_path, monkeypatch):
    from api.refresh_service import run_refresh_all
    from ingest.macro_orchestrator import MACRO_DAILY_FREQUENCIES

    _seed(tmp_path)
    market_ids = []
    macro_kwargs = {}

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        market_ids.append(market.id)
        return True

    def fake_macro(data_dir, **kwargs):
        macro_kwargs.update(kwargs)

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    monkeypatch.setattr("api.refresh_service.refresh_margin_overlay", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", fake_macro)
    monkeypatch.setattr("api.refresh_service.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.rebuild_summary",
        lambda *a, **k: {"as_of": "2026-01-01", "markets": []},
    )
    monkeypatch.setattr("api.refresh_service.write_summary_cache", lambda *a, **k: None)

    run_refresh_all(tmp_path)
    assert len(market_ids) >= 1
    assert macro_kwargs.get("frequencies") == MACRO_DAILY_FREQUENCIES
    assert macro_kwargs.get("auto_sync") is False
    status = read_refresh_status(tmp_path)
    assert status["state"] == "done"
    assert status["progress"]["done"] == status["progress"]["total"]
    assert status["progress"]["total"] > len(market_ids)


def test_refresh_all_names_current_page_and_item(tmp_path, monkeypatch):
    from config import MacroRawSeries

    from api.refresh_service import run_refresh_all
    from ingest.macro_orchestrator import MACRO_DAILY_FREQUENCIES

    seen = []

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        status = read_refresh_status(tmp_path)
        seen.append((status["page"], status["item_id"], status["progress"]["done"]))
        return True

    def fake_macro(data_dir, **kwargs):
        start = kwargs.get("on_item_start")
        assert kwargs.get("frequencies") == MACRO_DAILY_FREQUENCIES
        if start:
            start(MacroRawSeries(id="dgs10", frequency="daily"), 7, 18)
            status = read_refresh_status(tmp_path)
            seen.append((status["page"], status["item_id"], status["progress"]["done"]))
        if kwargs.get("progress_cb"):
            kwargs["progress_cb"](18, 18)

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    monkeypatch.setattr("api.refresh_service.refresh_margin_overlay", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", fake_macro)
    monkeypatch.setattr("api.refresh_service.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.rebuild_summary",
        lambda *a, **k: {"as_of": "2026-01-01", "markets": []},
    )
    monkeypatch.setattr("api.refresh_service.write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.audit_all", lambda *a, **k: [])
    monkeypatch.setattr("api.refresh_service.warn_if_unhealthy", lambda *a, **k: [])

    run_refresh_all(tmp_path)
    assert seen[0][0] == "index"
    assert seen[0][2] == 0
    assert seen[-1] == ("rates", "us_10y", 7)


def test_markets_for_asia_refresh_matches_intraday_group():
    from api.refresh_service import markets_for_asia_refresh, refresh_asia_total
    from config import load_markets
    from ingest.ifund import CN_MARKET_IDS

    markets = load_markets()
    asia = markets_for_asia_refresh(markets)
    ids = {m.id for m in asia}
    assert ids == {"jp_n225_jniv", "hk_hsi_vhsi", "hk_hscei_vhscei"}
    assert ids.isdisjoint(CN_MARKET_IDS)
    assert refresh_asia_total(markets) == 3
    assert all(m.job_group == "asia" for m in asia)


def _quiet_refresh(monkeypatch):
    monkeypatch.setattr("api.refresh_service.refresh_margin_overlay", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.rebuild_summary",
        lambda *a, **k: {"as_of": "2026-01-01", "markets": []},
    )
    monkeypatch.setattr("api.refresh_service.write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.audit_all", lambda *a, **k: [])
    monkeypatch.setattr("api.refresh_service.warn_if_unhealthy", lambda *a, **k: [])


def test_wide_refresh_skips_fresh_markets_not_board_stamp(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_all
    from api.refresh_stamps import read_stamps, today_bj, write_stamps
    from config import load_markets

    _quiet_refresh(monkeypatch)
    called: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda market, *a, **k: called.append(market.id) or True,
    )
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: called.append("rates"))
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)

    run_refresh_all(tmp_path, force=True)
    stamps = read_stamps(tmp_path)
    assert stamps["boards"]["term"]
    assert stamps["markets"]["us_spx_vix1d"]
    called.clear()
    run_refresh_all(tmp_path, force=False)
    status = read_refresh_status(tmp_path)
    assert "us_spx_vix1d" not in called
    assert "market:us_spx_vix1d" in status["skipped"]
    assert "board:term" not in status["skipped"]
    assert status["progress"]["total"] == status["progress"]["done"]
    assert status["skipped_only"] is True

    # Board stamp alone must not skip markets.
    equity_ids = [m.id for m in load_markets() if m.board == "us_equity"]
    stamps = read_stamps(tmp_path)
    stamps["boards"]["us_equity"] = today_bj()
    for mid in equity_ids:
        stamps["markets"].pop(mid, None)
    write_stamps(tmp_path, stamps)
    called.clear()
    run_refresh_all(tmp_path, force=False)
    assert any(mid in called for mid in equity_ids)


def test_market_refresh_ignores_stamp_and_records_only_that_market(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_all, run_refresh_market
    from api.refresh_stamps import read_stamps, remember

    _seed(tmp_path)
    _quiet_refresh(monkeypatch)
    called: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda market, *a, **k: called.append(market.id) or True,
    )
    remember(tmp_path, markets=["us_spx_vix"])
    run_refresh_market("us_spx_vix", tmp_path)
    assert called == ["us_spx_vix"]
    called.clear()
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: None)
    run_refresh_all(tmp_path, force=False)
    assert "us_spx_vix" not in called
    status = read_refresh_status(tmp_path)
    assert "market:us_spx_vix" in status["skipped"]
    stamps = read_stamps(tmp_path)
    assert stamps["markets"]["us_spx_vix"]
    # 板内其余市场本次跑完后，全体已是今日章 → 盖板戳作摘要
    assert stamps["boards"]["index"]


def test_partial_failure_continues_stamps_success_and_writes_last(monkeypatch, tmp_path):
    from api.refresh_service import read_refresh_last, run_refresh_all
    from api.refresh_stamps import read_stamps
    from config import load_markets
    from ingest.base import RefreshOutcome

    _quiet_refresh(monkeypatch)
    called: list[str] = []

    def fake_refresh(market, *a, **k):
        called.append(market.id)
        if market.id == "us_spx_vix1d":
            return RefreshOutcome(False, "无数据：empty vol from cboe")
        return RefreshOutcome(True)

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    run_refresh_all(tmp_path, force=True)
    term_ids = [m.id for m in load_markets() if m.board == "term"]
    assert set(term_ids) <= set(called)
    status = read_refresh_status(tmp_path)
    assert status["state"] == "done_with_errors"
    stamps = read_stamps(tmp_path)
    assert "term" not in stamps["boards"]
    assert "us_spx_vix1d" not in stamps["markets"]
    assert stamps["markets"]["us_spx_vix9d"]
    last = read_refresh_last(tmp_path)
    assert last["state"] == "done_with_errors"
    assert "us_spx_vix9d" in last["succeeded"]
    fail = next(f for f in last["failed"] if f["id"] == "us_spx_vix1d")
    assert fail["error"].startswith("无数据：")
    assert "cboe" in fail["error"]
    assert last["scope"] == "all"


def test_force_market_failure_tears_stamp(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_market
    from api.refresh_stamps import read_stamps, remember

    _seed(tmp_path)
    _quiet_refresh(monkeypatch)
    remember(tmp_path, markets=["us_spx_vix"])
    assert read_stamps(tmp_path)["markets"]["us_spx_vix"]
    monkeypatch.setattr("api.refresh_service.refresh_market", lambda *a, **k: False)
    try:
        run_refresh_market("us_spx_vix", tmp_path)
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected failure")
    assert "us_spx_vix" not in read_stamps(tmp_path)["markets"]
    assert read_refresh_status(tmp_path)["state"] == "failed"


def test_retry_wide_refresh_only_reruns_unstamped(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_all
    from api.refresh_stamps import remember
    from config import load_markets

    _quiet_refresh(monkeypatch)
    all_ids = [m.id for m in load_markets()]
    remember(tmp_path, markets=[mid for mid in all_ids if mid != "us_spx_vix1d"])
    called: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda market, *a, **k: called.append(market.id) or True,
    )
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    run_refresh_all(tmp_path, force=False)
    assert called == ["us_spx_vix1d"]
    assert read_refresh_status(tmp_path)["state"] == "done"


def test_run_refresh_all_skips_cn_markets_and_margin(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_all

    _quiet_refresh(monkeypatch)
    called: list[str] = []
    margin: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda market, *a, **k: called.append(market.id) or True,
    )
    monkeypatch.setattr(
        "api.refresh_service.refresh_margin_overlay",
        lambda *a, **k: margin.append("margin"),
    )
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: called.append("rates"))

    run_refresh_all(tmp_path, force=True)
    assert "cn_50etf_qvix" not in called
    assert "cn_300etf_qvix" not in called
    assert "hk_hsi_vhsi" in called
    assert "rates" in called
    assert margin == []


def test_single_cn_refresh_still_pulls_margin(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_market

    _quiet_refresh(monkeypatch)
    called: list[str] = []
    margin: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda market, *a, **k: called.append(market.id) or True,
    )
    monkeypatch.setattr(
        "api.refresh_service.refresh_margin_overlay",
        lambda *a, **k: margin.append("margin"),
    )

    run_refresh_market("cn_300etf_qvix", tmp_path)
    assert called == ["cn_300etf_qvix"]
    assert margin == ["margin"]


def test_build_vol_refresh_plan_all_aligns_ingest_and_rebuild(tmp_path):
    from api.refresh_service import build_vol_refresh_plan
    from ingest.ifund import CN_MARKET_IDS

    ingest_plan = build_vol_refresh_plan(tmp_path, scope="all", force=True, ingest=True)
    rebuild_plan = build_vol_refresh_plan(tmp_path, scope="all", force=True, ingest=False)

    assert [m.id for m in ingest_plan.markets] == [m.id for m in rebuild_plan.markets]
    assert not any(m.id in CN_MARKET_IDS for m in ingest_plan.markets)
    assert ingest_plan.include_rates is True
    assert rebuild_plan.include_rates is True
    assert ingest_plan.refresh is True
    assert rebuild_plan.refresh is False
    assert ingest_plan.progress_total == rebuild_plan.progress_total
    assert ingest_plan.progress_total == sum(s.weight for s in ingest_plan.steps)


def test_rebuild_all_excludes_cn_markets_and_runs_rates(monkeypatch, tmp_path):
    from api.refresh_service import run_rebuild_all

    seen: list[str] = []
    rates: list[object] = []
    monkeypatch.setattr(
        "api.refresh_service.rebuild_market_cache",
        lambda market_id, *a, **k: seen.append(market_id) or {"id": market_id},
    )
    monkeypatch.setattr("api.refresh_service.write_market_cache", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.rebuild_summary",
        lambda *a, **k: {"as_of": "2026-01-01", "markets": []},
    )
    monkeypatch.setattr("api.refresh_service.write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.refresh_all_macro",
        lambda *a, **k: rates.append(k.get("ingest")),
    )
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)

    run_rebuild_all(tmp_path)
    assert "cn_50etf_qvix" not in seen
    assert "cn_300etf_qvix" not in seen
    assert "hk_hsi_vhsi" in seen
    assert rates == [False]


def test_term_refresh_pulls_base_vix_first(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_market

    _seed(tmp_path)
    _quiet_refresh(monkeypatch)
    called: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda market, *a, **k: called.append(market.id) or True,
    )
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)

    run_refresh_market("us_spx_vix3m", tmp_path)
    assert called == ["us_spx_vix", "us_spx_vix3m"]


def test_term_refresh_continues_when_base_vix_fails(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_market

    _seed(tmp_path)
    _quiet_refresh(monkeypatch)
    called: list[str] = []

    def fake_refresh(market, *a, **k):
        called.append(market.id)
        return market.id != "us_spx_vix"

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)

    run_refresh_market("us_spx_vix6m", tmp_path)
    assert called == ["us_spx_vix", "us_spx_vix6m"]
    assert read_refresh_status(tmp_path)["state"] == "done"


def test_base_vix_refresh_rebuilds_term_caches(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_market

    _seed(tmp_path)
    _quiet_refresh(monkeypatch)
    monkeypatch.setattr("api.refresh_service.refresh_market", lambda *a, **k: True)
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    rebuilt: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.rebuild_term_caches",
        lambda data_dir, settings: rebuilt.append("term") or [],
    )

    run_refresh_market("us_spx_vix", tmp_path)
    assert rebuilt == ["term"]


def test_wide_refresh_rebuilds_term_only_when_base_vix_executed(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_all

    _quiet_refresh(monkeypatch)
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    rebuilt: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.rebuild_term_caches",
        lambda data_dir, settings: rebuilt.append("term") or [],
    )

    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda market, *a, **k: market.id != "us_spx_vix",
    )
    run_refresh_all(tmp_path, force=True)
    assert rebuilt == []

    monkeypatch.setattr("api.refresh_service.refresh_market", lambda *a, **k: True)
    run_refresh_all(tmp_path, force=True)
    assert rebuilt == ["term"]


def test_single_leader_refresh_rebuilds_signal_followers_and_syncs(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_market
    from strategy.p_v_link import SPX_FOLLOWER_IDS

    _quiet_refresh(monkeypatch)
    monkeypatch.setattr("api.refresh_service.refresh_market", lambda *a, **k: True)
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.rebuild_term_caches", lambda *a, **k: [])

    rebuilt: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.rebuild_market_cache",
        lambda mid, *a, **k: rebuilt.append(mid) or {"id": mid},
    )
    monkeypatch.setattr("api.refresh_service.write_market_cache", lambda *a, **k: None)

    synced: list[list[str]] = []
    monkeypatch.setattr(
        "api.refresh_service.maybe_auto_sync",
        lambda data_dir, relpaths=None: synced.append(list(relpaths or [])),
    )

    run_refresh_market("us_spx_vix", tmp_path)
    assert set(rebuilt) == SPX_FOLLOWER_IDS
    for fid in SPX_FOLLOWER_IDS:
        assert f"cache/markets/{fid}.json" in synced[-1]

    rebuilt.clear()
    run_refresh_market("hk_hscei_vhscei", tmp_path)
    assert rebuilt == ["us_yinn_vhscei"]
    assert "cache/markets/us_yinn_vhscei.json" in synced[-1]

    rebuilt.clear()
    run_refresh_market("us_ibit_bitvx", tmp_path)
    assert rebuilt == ["us_mstr_bitvx"]
    assert "cache/markets/us_mstr_bitvx.json" in synced[-1]


def test_single_follower_refresh_does_not_pull_leader(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_market

    _quiet_refresh(monkeypatch)
    pulled: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda market, *a, **k: pulled.append(market.id) or True,
    )
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.rebuild_market_cache", lambda mid, *a, **k: {"id": mid})
    monkeypatch.setattr("api.refresh_service.write_market_cache", lambda *a, **k: None)

    run_refresh_market("us_ndx_vxn", tmp_path)
    assert pulled == ["us_ndx_vxn"]


def test_scope_refresh_rebuilds_only_unexecuted_followers(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_all
    from api.refresh_stamps import remember
    from config import load_markets
    from strategy.p_v_link import SPX_FOLLOWER_IDS

    _quiet_refresh(monkeypatch)
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_market", lambda *a, **k: True)
    monkeypatch.setattr("api.refresh_service.rebuild_term_caches", lambda *a, **k: [])

    rebuilt: list[str] = []
    monkeypatch.setattr(
        "api.refresh_service.rebuild_market_cache",
        lambda mid, *a, **k: rebuilt.append(mid) or {"id": mid},
    )
    monkeypatch.setattr("api.refresh_service.write_market_cache", lambda *a, **k: None)

    synced: list[list[str]] = []
    monkeypatch.setattr(
        "api.refresh_service.maybe_auto_sync",
        lambda data_dir, relpaths=None: synced.append(list(relpaths or [])),
    )

    # 模拟其他市场今天已盖章，只有 us_spx_vix 补刷
    all_ids = [m.id for m in load_markets() if m.id != "us_spx_vix"]
    remember(tmp_path, markets=all_ids, rates=True)
    run_refresh_all(tmp_path, force=False)
    assert set(rebuilt) == SPX_FOLLOWER_IDS
    for fid in SPX_FOLLOWER_IDS:
        assert f"cache/markets/{fid}.json" in synced[-1]

    # 全量刷新时，followers 本轮已在 leader 之后执行过，不重复级联重算
    rebuilt.clear()
    run_refresh_all(tmp_path, force=True)
    assert rebuilt == []
