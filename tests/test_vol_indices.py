from pathlib import Path

import pandas as pd

from ingest.vol_indices import parse_investing_table


def test_parse_investing_historical():
    html = Path("tests/fixtures/vhsi_sample.html").read_text(encoding="utf-8")
    df = parse_investing_table(html)
    assert "date" in df.columns and "vol_close" in df.columns
    assert len(df) >= 1
