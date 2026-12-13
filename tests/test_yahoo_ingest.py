import pandas as pd

from ingest.yahoo import fetch_yahoo_pair


def test_fetch_yahoo_pair_merged(monkeypatch):
    seen = []

    def fake_download(tickers, start, end, progress=False, auto_adjust=False):
        seen.append((tickers, auto_adjust))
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
    assert ("^GSPC", True) in seen
    assert ("^VIX", False) in seen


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


def test_trailing_zero_volume_bar_is_kept_as_intraday_snapshot(monkeypatch):
    """日经盘中 Volume=0 的当日 K 仍写入，供盘中显示；收盘后靠合并规则覆盖。"""

    def fake_download(tickers, start, end, progress=False, auto_adjust=False):
        idx = pd.to_datetime(["2026-10-20", "2026-10-22", "2026-10-23"])
        if tickers == "^N225":
            return pd.DataFrame(
                {
                    "Open": [64755.49, 64539.36, 62667.05],
                    "High": [64822.22, 64866.44, 62681.88],
                    "Low": [63807.15, 62907.84, 61462.61],
                    "Close": [64075.42, 62907.84, 61944.86],
                    "Volume": [148_400_000.0, 153_300_000.0, 0.0],
                },
                index=idx,
            )
        return pd.DataFrame(
            {
                "Open": [34.61, 35.16, 40.37],
                "High": [36.97, 38.72, 42.46],
                "Low": [32.18, 34.59, 40.06],
                "Close": [32.18, 35.97, 40.96],
                "Volume": [0.0, 0.0, 0.0],
            },
            index=idx,
        )

    monkeypatch.setattr("ingest.yahoo.yf.download", fake_download)
    result = fetch_yahoo_pair("^N225", "^NKVI.OS", start="2026-10-20")
    assert result.ok
    assert list(pd.to_datetime(result.bars["date"]).dt.strftime("%Y-%m-%d")) == [
        "2026-10-20",
        "2026-10-22",
        "2026-10-23",
    ]
    assert result.latest["underlying_close"] == 61944.86
    assert result.latest["vol_close"] == 40.96
    assert float(result.bars.iloc[-1]["underlying_volume"]) == 0.0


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
