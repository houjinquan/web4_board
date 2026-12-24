import pandas as pd

from ingest.ifund import (
    ifund_credentials,
    margin_ratio_from_ifund_frame,
)
from ingest.margin_ratio import combine_margin_buy_to_turnover, fetch_margin_ratio
from storage.margin_store import read_margin_ratio, upsert_margin_ratio


def test_ifund_credentials_require_both_env_vars(monkeypatch):
    monkeypatch.delenv("WEB4_IFUND_USER", raising=False)
    monkeypatch.delenv("WEB4_IFUND_PASSWORD", raising=False)
    assert ifund_credentials() is None
    monkeypatch.setenv("WEB4_IFUND_USER", "acct")
    assert ifund_credentials() is None
    monkeypatch.setenv("WEB4_IFUND_PASSWORD", "secret")
    assert ifund_credentials() == ("acct", "secret")


def test_margin_ratio_from_ifund_sell_amt_is_buy():
    raw = pd.DataFrame(
        {
            "time": ["2026-08-03", "2026-08-03", "2026-08-04", "2026-08-04"],
            "thscode": ["000001.SH", "399106.SZ", "000001.SH", "399106.SZ"],
            "ths_trans_amt_index": [100.0, 50.0, 200.0, 50.0],
            "ths_margin_trading_sell_amt_index": [10.0, 5.0, 20.0, 10.0],
        }
    )
    out = margin_ratio_from_ifund_frame(raw)
    assert out.iloc[0]["ratio_pct"] == 10.0
    assert out.iloc[1]["ratio_pct"] == 12.0
    assert out.iloc[0]["source"] == "ifund"


def test_combine_margin_buy_to_turnover_single_line():
    dates = pd.to_datetime(["2026-08-03", "2026-08-04"])
    sh_buy = pd.DataFrame({"date": dates, "buy": [10.0, 20.0]})
    sz_buy = pd.DataFrame({"date": dates, "buy": [5.0, 10.0]})
    sh_amt = pd.DataFrame({"date": dates, "amount": [100.0, 200.0]})
    sz_amt = pd.DataFrame({"date": dates, "amount": [50.0, 50.0]})
    out = combine_margin_buy_to_turnover(sh_buy, sz_buy, sh_amt, sz_amt)
    assert out.iloc[0]["ratio_pct"] == 10.0
    assert out.iloc[1]["ratio_pct"] == 12.0


def test_fetch_margin_ratio_prefers_ifund(monkeypatch):
    ifund_df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-03"]),
            "ratio_pct": [9.5],
            "source": ["ifund"],
        }
    )
    monkeypatch.setattr("ingest.margin_ratio.fetch_ifund_margin_ratio", lambda *a, **k: ifund_df)

    def boom(*a, **k):
        raise AssertionError("akshare should not run")

    monkeypatch.setattr("ingest.margin_ratio.fetch_akshare_margin_ratio", boom)
    out = fetch_margin_ratio("2026-01-01")
    assert out.iloc[0]["source"] == "ifund"


def test_fetch_margin_ratio_akshare_fallback(monkeypatch):
    monkeypatch.setattr(
        "ingest.margin_ratio.fetch_ifund_margin_ratio",
        lambda *a, **k: pd.DataFrame(columns=["date", "ratio_pct", "source"]),
    )
    monkeypatch.setattr(
        "ingest.margin_ratio.fetch_akshare_margin_ratio",
        lambda *a, **k: pd.DataFrame(
            {
                "date": pd.to_datetime(["2026-08-03"]),
                "ratio_pct": [8.1],
                "source": ["akshare"],
            }
        ),
    )
    out = fetch_margin_ratio("2026-01-01")
    assert out.iloc[0]["source"] == "akshare"
    assert out.iloc[0]["ratio_pct"] == 8.1


def test_margin_store_roundtrip(tmp_path):
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-03", "2026-08-04"]),
            "ratio_pct": [9.0, 10.5],
            "source": ["ifund", "ifund"],
        }
    )
    upsert_margin_ratio(df, tmp_path)
    got = read_margin_ratio(tmp_path)
    assert len(got) == 2
    assert got.iloc[-1]["ratio_pct"] == 10.5
