import pandas as pd

from ingest.yahoo import fetch_yahoo_pair


def test_fetch_yahoo_pair_merged(monkeypatch):
    def fake_download(tickers, start, end, progress=False, auto_adjust=False):
        idx = pd.date_range("2026-08-01", periods=3, freq="B")
        return pd.DataFrame(
            {
                ("Close", "^GSPC"): [100, 101, 102],
                ("Close", "^VIX"): [20, 21, 22],
            },
            index=idx,
        )

    monkeypatch.setattr("ingest.yahoo.yf.download", fake_download)
    result = fetch_yahoo_pair("^GSPC", "^VIX", start="2026-08-01")
    assert result.ok
    assert len(result.bars) == 3
    assert result.latest["vol_close"] == 22.0


def test_fetch_yahoo_pair_includes_ohlc(monkeypatch):
    def fake_download(tickers, start, end, progress=False, auto_adjust=False):
        idx = pd.date_range("2026-08-01", periods=2, freq="B")
        return pd.DataFrame(
            {
                ("Open", tickers): [100.0, 101.0],
                ("High", tickers): [101.0, 103.0],
                ("Low", tickers): [99.0, 100.5],
                ("Close", tickers): [100.5, 102.0],
            },
            index=idx,
        )

    monkeypatch.setattr("ingest.yahoo.yf.download", fake_download)
    result = fetch_yahoo_pair("^GSPC", "^VIX", start="2026-08-01")
    assert result.ok
    assert result.bars.iloc[-1]["underlying_high"] == 103.0
    assert result.bars.iloc[-1]["vol_low"] == 100.5


def test_fetch_yahoo_pair_includes_underlying_volume(monkeypatch):
    def fake_download(tickers, start, end, progress=False, auto_adjust=False):
        idx = pd.date_range("2026-08-01", periods=2, freq="B")
        return pd.DataFrame(
            {
                "Open": [100.0, 101.0],
                "High": [101.0, 103.0],
                "Low": [99.0, 100.5],
                "Close": [100.5, 102.0],
                "Volume": [1_000_000.0, 1_100_000.0],
            },
            index=idx,
        )

    monkeypatch.setattr("ingest.yahoo.yf.download", fake_download)
    result = fetch_yahoo_pair("^GSPC", "^VIX", start="2026-08-01")
    assert result.ok
    assert "underlying_volume" in result.bars.columns
    assert result.bars.iloc[-1]["underlying_volume"] == 1_100_000.0


def test_yahoo_pair_sets_provenance(monkeypatch):
    def fake_download(tickers, start, end, progress=False, auto_adjust=False):
        idx = pd.date_range("2026-08-01", periods=2, freq="B")
        return pd.DataFrame(
            {
                "Open": [100.0, 101.0],
                "High": [101.0, 103.0],
                "Low": [99.0, 100.5],
                "Close": [100.5, 102.0],
            },
            index=idx,
        )

    monkeypatch.setattr("ingest.yahoo.yf.download", fake_download)
    result = fetch_yahoo_pair("^GSPC", "^VIX", start="2026-08-01")
    assert result.ok
    assert (result.bars["underlying_source"] == "yahoo").all()
    assert (result.bars["vol_source"] == "yahoo").all()
    assert result.bars.iloc[-1]["source"] == "yahoo|yahoo"
