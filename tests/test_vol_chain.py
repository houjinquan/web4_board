"""波动率主源链：Cboe / Investing fallback 与 investing 主源。"""

from datetime import date

import pandas as pd

from config import SourceSpec, get_market, load_settings
from ingest.base import IngestResult
from ingest.orchestrator import fetch_market_bars
from ingest.vol_indices import fetch_vol_chain


def _u_ohlc(day: str, close: float = 100.0) -> pd.DataFrame:
    idx = pd.to_datetime([day])
    idx.name = "date"
    return pd.DataFrame(
        {
            "open": [close - 1],
            "high": [close + 1],
            "low": [close - 2],
            "close": [close],
            "volume": [1_000_000.0],
        },
        index=idx,
    )


def test_fetch_vol_chain_uses_cboe_when_yahoo_empty(monkeypatch):
    today = date.today().isoformat()

    monkeypatch.setattr(
        "ingest.vol_indices.fetch_yahoo_ohlc",
        lambda *a, **k: pd.DataFrame(),
    )
    monkeypatch.setattr(
        "ingest.vol_indices.fetch_yahoo_series",
        lambda *a, **k: pd.Series(dtype=float),
    )

    def fake_cboe(symbol, start, client=None):
        idx = pd.to_datetime([today])
        idx.name = "date"
        return pd.DataFrame(
            {"open": [20.0], "high": [21.0], "low": [19.0], "close": [20.5]},
            index=idx,
        )

    monkeypatch.setattr("ingest.vol_indices.fetch_cboe_ohlc", fake_cboe)
    result = fetch_vol_chain(
        SourceSpec(provider="yahoo", symbol="^VIX"),
        [SourceSpec(provider="cboe", symbol="VIX")],
        today,
    )
    assert result.ok
    assert result.source.startswith("cboe")
    assert float(result.bars["vol_close"].iloc[-1]) == 20.5


def test_hscei_uses_investing_primary(monkeypatch):
    today = date.today().isoformat()
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_ohlc",
        lambda *a, **k: _u_ohlc(today, 7800.0),
    )

    def fake_chain(primary, fallbacks, start):
        assert primary.provider == "investing"
        assert primary.slug == "hscei-volatility"
        return IngestResult(
            pd.DataFrame(
                {
                    "date": pd.to_datetime([today]),
                    "vol_close": [21.1],
                }
            ),
            {"vol_close": 21.1},
            "investing_api:hscei-volatility:1210471",
            True,
        )

    monkeypatch.setattr("ingest.orchestrator.fetch_vol_chain", fake_chain)
    market = get_market("hk_hscei_vhscei")
    result = fetch_market_bars(market, load_settings(), mode="intraday")
    assert result.ok
    assert "investing" in result.source
    assert float(result.latest["underlying_close"]) == 7800.0
    assert float(result.latest["vol_close"]) == 21.1


def test_hsi_vol_symbol_is_hsil():
    market = get_market("hk_hsi_vhsi")
    assert market.vol.symbol == "^HSIL"
    assert market.vol_fallbacks[0].slug == "hsi-volatility"
