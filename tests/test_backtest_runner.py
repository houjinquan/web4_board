# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import replace
from datetime import date

import pandas as pd
import pytest

from backtest.config import STRATEGIES
from backtest.export_excel import write_excel
from backtest.runner import bars_from_start, run_all_markets, run_market, run_one
from config import load_settings
from storage.parquet_store import upsert_bars


def _tiny_settings():
    base = load_settings()
    st = replace(
        base.strategy1,
        warmup_bars=2,
        donchian_n=3,
        atr_n=3,
        min_percentile_samples=3,
        min_percentile_samples_l1=3,
        percentile_years=10,
        ls_reverse_short_slaughter=False,
        ls_reverse_up_stable=False,
        ls_reverse_dull_knife=False,
    )
    return replace(base, strategy1=st)


def _bars(n: int = 40) -> pd.DataFrame:
    dates = pd.date_range("2020-01-01", periods=n, freq="B")
    close = [100.0 + (i % 7) - 3 for i in range(n)]
    vol = [20.0 + (i % 5) for i in range(n)]
    return pd.DataFrame(
        {
            "date": dates,
            "underlying_open": close,
            "underlying_high": [c + 1 for c in close],
            "underlying_low": [c - 1 for c in close],
            "underlying_close": close,
            "vol_close": vol,
            "vol_high": [v + 0.5 for v in vol],
            "vol_low": [v - 0.5 for v in vol],
            "source": ["t"] * n,
        }
    )


def test_run_market_emits_8_rows():
    rows = run_market(_bars(), market_id="us_spx_vix", settings=_tiny_settings())
    assert len(rows) == 8  # 2 atr × 4 strategies
    keys = {(r["atr_kind"], r["strategy"]) for r in rows}
    assert ("close", "ls") in keys
    assert ("tr", "ls_rev_all") in keys
    for r in rows:
        assert "sharpe" in r
        assert "max_drawdown" in r
        assert "annualized_return" in r
        assert r["fee_bps"] == 5.0


def test_ls_rev_all_uses_ls_book():
    row = run_one(
        _bars(),
        market_id="x",
        atr_kind="close",
        strategy="ls_rev_all",
        settings=_tiny_settings(),
    )
    assert row["book"] == "ls"
    assert row["strategy"] == "ls_rev_all"


def test_write_excel_four_sheets(tmp_path):
    rows = run_market(_bars(), market_id="us_spx_vix", settings=_tiny_settings())
    path = write_excel({"rows": rows}, tmp_path / "comparison.xlsx")
    assert path.exists()
    xl = pd.ExcelFile(path)
    assert set(xl.sheet_names) == {
        "汇总_summary",
        "年化_pivot_return",
        "夏普_pivot_sharpe",
        "回撤_pivot_mdd",
    }
    summary = pd.read_excel(path, sheet_name="汇总_summary", header=[0, 1])
    assert len(summary) == 8
    zh = [c[0] for c in summary.columns]
    en = [c[1] for c in summary.columns]
    assert "市场ID" in zh
    assert "年化收益" in zh
    assert "market_id" in en
    assert "annualized_return" in en
    piv = pd.read_excel(path, sheet_name="年化_pivot_return", header=[0, 1])
    assert any("close|ls" in str(c[1]) for c in piv.columns)
    assert any("收盘账" in str(c[0]) for c in piv.columns)
    assert list(STRATEGIES) == ["short", "long", "ls", "ls_rev_all"]

    from openpyxl import load_workbook

    wb = load_workbook(path)
    ws = wb["汇总_summary"]
    # row1 zh, row2 en — find annualized_return / sharpe / n_trades cols
    en_headers = [ws.cell(2, c).value for c in range(1, ws.max_column + 1)]
    i_ann = en_headers.index("annualized_return") + 1
    i_sharpe = en_headers.index("sharpe") + 1
    i_n = en_headers.index("n_trades") + 1
    assert ws.cell(3, i_ann).number_format == "0.00%"
    assert ws.cell(3, i_sharpe).number_format == "0.00%"
    assert ws.cell(3, i_n).number_format == "0.00"
    ws_ret = wb["年化_pivot_return"]
    # data rows start at 3 when pivot has values
    if ws_ret.max_row >= 3 and ws_ret.max_column >= 2:
        assert ws_ret.cell(3, 2).number_format == "0.00%"
    ws_mdd = wb["回撤_pivot_mdd"]
    if ws_mdd.max_row >= 3 and ws_mdd.max_column >= 2:
        assert ws_mdd.cell(3, 2).number_format == "0.00%"


def test_bars_from_start_inclusive():
    bars = _bars(5)
    out = bars_from_start(bars, date(2020, 1, 3))
    assert list(pd.to_datetime(out["date"]).dt.date) == [
        date(2020, 1, 3),
        date(2020, 1, 6),
        date(2020, 1, 7),
    ]


def test_run_all_markets_start_empty_skipped(tmp_path):
    upsert_bars("us_spx_vix", _bars(5), tmp_path)
    payload = run_all_markets(
        data_dir=tmp_path,
        settings=_tiny_settings(),
        market_ids=["us_spx_vix"],
        start=date(2030, 1, 1),
    )
    assert payload["rows"] == []
    assert payload["skipped"] == [
        {"market_id": "us_spx_vix", "reason": "empty_bars"}
    ]


def test_cli_invalid_start_errors():
    from backtest.__main__ import main

    with pytest.raises(SystemExit) as exc:
        main(["--start", "2020-13-01"])
    assert exc.value.code != 0
