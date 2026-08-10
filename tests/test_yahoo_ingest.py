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
