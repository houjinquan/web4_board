from ingest.orchestrator import RefreshOutcome, format_refresh_failure, refresh_market


def test_format_refresh_failure_timeout():
    msg = format_refresh_failure("hk_hsi_vhsi", "HTTPError: Read timed out")
    assert msg.startswith("恒生指数更新失败：超时：")
    assert "timed out" in msg.lower()


def test_format_refresh_failure_no_data():
    msg = format_refresh_failure("hk_hsi_vhsi", "empty series from yahoo")
    assert msg.startswith("恒生指数更新失败：无数据：")
    assert "yahoo" in msg


def test_format_refresh_failure_empty_bars_without_error():
    msg = format_refresh_failure("us_eem_vxeem", None, empty_bars=True)
    assert msg.startswith("新兴市场更新失败：无数据：")


def test_format_refresh_failure_all_vol_sources():
    msg = format_refresh_failure(
        "hk_hscei_vhscei",
        "all vol sources failed (yahoo empty; investing hang-seng-vix: Timed out)",
    )
    assert msg.startswith("国企指数更新失败：")
    assert "超时" in msg or "无数据" in msg
    assert "investing" in msg or "yahoo" in msg


def test_refresh_outcome_bool():
    assert RefreshOutcome(True)
    assert not RefreshOutcome(False, "超时：x")


def test_refresh_market_propagates_formatted_error(tmp_path, monkeypatch):
    from config import load_markets, load_settings
    from ingest.base import IngestResult
    import pandas as pd

    market = next(m for m in load_markets() if m.id == "hk_hsi_vhsi")

    def fake_fetch(*a, **k):
        return IngestResult(pd.DataFrame(), None, "yahoo", False, "Read timed out")

    monkeypatch.setattr("ingest.orchestrator.fetch_market_bars", fake_fetch)
    monkeypatch.setattr("ingest.orchestrator.read_bars", lambda *a, **k: pd.DataFrame())
    out = refresh_market(market, tmp_path, load_settings(), mode="intraday")
    assert not out
    assert out.error and out.error.startswith("恒生指数更新失败：超时：")
    assert "timed out" in out.error.lower()
