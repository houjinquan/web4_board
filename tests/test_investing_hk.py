from pathlib import Path

import pandas as pd

from ingest.investing_hk import parse_investing_csv, parse_investing_rendered_table


def test_parse_cn_rendered_table():
    html = Path("tests/fixtures/vhsi_sample.html").read_text(encoding="utf-8")
    # extend fixture style with Chinese date format
    html_cn = """
    <table>
    <tr><td>2026年08月10日</td><td>19.12</td><td>19.24</td><td>19.43</td><td>18.62</td></tr>
    <tr><td>2026年08月07日</td><td>18.90</td><td>19.42</td><td>19.55</td><td>18.69</td></tr>
    </table>
    """
    df = parse_investing_rendered_table(html_cn)
    assert len(df) >= 2
    last = df.sort_values("date").iloc[-1]
    assert float(last["vol_close"]) == 19.12
    assert float(last["vol_open"]) == 19.24
    assert float(last["vol_high"]) == 19.43
    assert float(last["vol_low"]) == 18.62


def test_parse_investing_csv():
    text = """Date,Price,Open,High,Low,Vol.,Change %
08/10/2026,"19.12","19.24","19.43","18.62",,"1.16%"
08/07/2026,"18.90","19.42","19.55","18.69",,"-3.18%"
"""
    df = parse_investing_csv(text)
    assert len(df) == 2
    last = df.sort_values("date").iloc[-1]
    assert float(last["vol_close"]) == 19.12
    assert float(last["vol_open"]) == 19.24
    assert float(last["vol_high"]) == 19.43
    assert float(last["vol_low"]) == 18.62


def test_parse_api_rows_keeps_ohlc():
    from ingest.investing_hk import _parse_api_rows

    rows = [
        {
            "rowDate": "2026-08-10",
            "last_closeRaw": "19.12",
            "last_openRaw": "19.24",
            "last_maxRaw": "19.43",
            "last_minRaw": "18.62",
        }
    ]
    df = _parse_api_rows(rows)
    assert len(df) == 1
    assert float(df.iloc[0]["vol_close"]) == 19.12
    assert float(df.iloc[0]["vol_open"]) == 19.24
    assert float(df.iloc[0]["vol_high"]) == 19.43
    assert float(df.iloc[0]["vol_low"]) == 18.62


def test_api_bars_sufficient_short_window_accepts_few_rows():
    from ingest.investing_hk import api_bars_sufficient

    # ingest_overlap_days≈5：增量窗永远到不了旧硬门槛 20
    assert api_bars_sufficient(3, "2026-10-23", "2026-10-28") is True
    assert api_bars_sufficient(1, "2026-10-27", "2026-10-28") is True
    assert api_bars_sufficient(0, "2026-10-23", "2026-10-28") is False


def test_api_bars_sufficient_long_window_keeps_elevated_bar():
    from ingest.investing_hk import api_bars_sufficient

    # ~1y 日历：期望交易日一半仍封顶到 20
    assert api_bars_sufficient(19, "2025-10-28", "2026-10-28") is False
    assert api_bars_sufficient(20, "2025-10-28", "2026-10-28") is True
    # 约 30 日：min(20, expected//2) ≈ 10
    assert api_bars_sufficient(9, "2026-09-28", "2026-10-28") is False
    assert api_bars_sufficient(10, "2026-09-28", "2026-10-28") is True


def test_fetch_investing_vol_series_skips_playwright_when_short_api_ok(monkeypatch):
    from ingest import investing_hk
    from ingest.base import IngestResult

    few = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-10-27", "2026-10-28"]),
            "vol_close": [21.0, 22.0],
        }
    )
    api = IngestResult(few, {"vol_close": 22.0}, "investing_api:hscei-volatility:1", True)
    monkeypatch.setattr(investing_hk, "fetch_investing_api", lambda *a, **k: api)

    def boom(*_a, **_k):
        raise AssertionError("playwright should not run for short sufficient API")

    monkeypatch.setattr(investing_hk, "fetch_investing_playwright", boom)
    out = investing_hk.fetch_investing_vol_series("hscei-volatility", "2026-10-23")
    assert out.ok
    assert len(out.bars) == 2
    assert out.source.startswith("investing_api")
