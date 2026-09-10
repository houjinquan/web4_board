import pandas as pd


def test_fetch_cn_pair(monkeypatch):
    from ingest.akshare_cn import fetch_cn_qvix_pair

    def fake_etf(*a, **k):
        return pd.DataFrame({"日期": ["2026-08-08"], "收盘": [3.1]})

    def fake_qvix(*a, **k):
        return pd.DataFrame({"date": ["2026-08-08"], "close": [18.5]})

    monkeypatch.setattr("ingest.akshare_cn.ak.fund_etf_hist_em", fake_etf)
    monkeypatch.setattr("ingest.akshare_cn.ak.index_option_50etf_qvix", fake_qvix)
    r = fetch_cn_qvix_pair("510050", "index_option_50etf_qvix", "2026-01-01")
    assert r.ok
    assert r.bars.iloc[-1]["vol_close"] == 18.5


def test_fetch_cn_pair_etf_ohlc_without_vol_ohlc(monkeypatch):
    from ingest.akshare_cn import fetch_cn_qvix_pair

    def fake_etf(*a, **k):
        return pd.DataFrame(
            {
                "日期": ["2026-08-08"],
                "开盘": [3.0],
                "最高": [3.2],
                "最低": [2.9],
                "收盘": [3.1],
            }
        )

    def fake_qvix(*a, **k):
        return pd.DataFrame({"date": ["2026-08-08"], "close": [18.5]})

    monkeypatch.setattr("ingest.akshare_cn.ak.fund_etf_hist_em", fake_etf)
    monkeypatch.setattr("ingest.akshare_cn.ak.index_option_50etf_qvix", fake_qvix)
    r = fetch_cn_qvix_pair("510050", "index_option_50etf_qvix", "2026-01-01")
    assert r.ok
    assert r.bars.iloc[-1]["underlying_open"] == 3.0
    assert "vol_open" not in r.bars.columns or pd.isna(r.bars.iloc[-1].get("vol_open"))


def test_fetch_cn_pair_keeps_qvix_ohlc(monkeypatch):
    from ingest.akshare_cn import fetch_cn_qvix_pair

    def fake_etf(*a, **k):
        return pd.DataFrame(
            {
                "日期": ["2026-08-08"],
                "开盘": [3.0],
                "最高": [3.2],
                "最低": [2.9],
                "收盘": [3.1],
            }
        )

    def fake_qvix(*a, **k):
        return pd.DataFrame(
            {
                "date": ["2026-08-08"],
                "open": [18.0],
                "high": [19.0],
                "low": [17.5],
                "close": [18.5],
            }
        )

    monkeypatch.setattr("ingest.akshare_cn.ak.fund_etf_hist_em", fake_etf)
    monkeypatch.setattr("ingest.akshare_cn.ak.index_option_50etf_qvix", fake_qvix)
    r = fetch_cn_qvix_pair("510050", "index_option_50etf_qvix", "2026-01-01")
    assert r.ok
    row = r.bars.iloc[-1]
    assert row["vol_open"] == 18.0
    assert row["vol_high"] == 19.0
    assert row["vol_low"] == 17.5
    assert row["vol_close"] == 18.5


def test_fetch_etf_history_maps_volume(monkeypatch):
    from ingest.akshare_cn import fetch_etf_history

    raw = pd.DataFrame(
        {
            "日期": ["2026-08-03"],
            "开盘": [1.0],
            "最高": [1.2],
            "最低": [0.9],
            "收盘": [1.1],
            "成交量": [888.0],
        }
    )
    monkeypatch.setattr("ingest.akshare_cn._fetch_etf_em", lambda *a, **k: raw)
    monkeypatch.setattr(
        "ingest.akshare_cn._fetch_etf_sina",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("skip")),
    )
    df, src = fetch_etf_history("510050", "2026-01-01")
    assert src == "akshare_em"
    assert df.iloc[0]["underlying_volume"] == 888.0
