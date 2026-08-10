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
    assert float(df.iloc[-1]["vol_close"]) == 19.12


def test_parse_investing_csv():
    text = """Date,Price,Open,High,Low,Vol.,Change %
08/10/2026,"19.12","19.24","19.43","18.62",,"1.16%"
08/07/2026,"18.90","19.42","19.55","18.69",,"-3.18%"
"""
    df = parse_investing_csv(text)
    assert len(df) == 2
    assert float(df.iloc[-1]["vol_close"]) == 19.12
