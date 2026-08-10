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
