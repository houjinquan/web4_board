from pathlib import Path

import pandas as pd

root = Path(__file__).resolve().parent.parent / "data" / "parquet"
for f in sorted(root.glob("*.parquet")):
    df = pd.read_parquet(f)
    print(
        f.name,
        "rows=", len(df),
        "from", df["date"].min().date(),
        "to", df["date"].max().date(),
        "last_vol=", round(float(df["vol_close"].iloc[-1]), 2),
    )
