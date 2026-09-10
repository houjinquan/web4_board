"""Check whether 2026-04-30 becomes range under midline sticky."""
from __future__ import annotations

import pandas as pd

from config import PROJECT_ROOT, load_settings
from metrics.strategy1 import donchian_upper_lower
from storage.parquet_store import read_bars


def main() -> None:
    bars = read_bars("hk_hscei_vhscei", PROJECT_ROOT / "data")
    bars = bars.copy()
    bars["date"] = pd.to_datetime(bars["date"]).dt.normalize()
    bars = bars.sort_values("date").reset_index(drop=True)
    st = load_settings().strategy1
    c = bars["underlying_close"].astype(float)
    h = bars["underlying_high"].astype(float).fillna(c)
    lo_s = bars["underlying_low"].astype(float).fillna(c)
    u, lo = donchian_upper_lower(h, lo_s, st.donchian_n)
    mid = (u + lo) / 2
    dates = [d.strftime("%Y-%m-%d") for d in bars["date"]]

    prev = "range"
    states: list[str | None] = []
    for i in range(len(c)):
        if pd.isna(c.iloc[i]) or pd.isna(u.iloc[i]) or pd.isna(lo.iloc[i]):
            states.append(None)
            continue
        cf, uf, lf, mf = float(c.iloc[i]), float(u.iloc[i]), float(lo.iloc[i]), float(mid.iloc[i])
        if cf > uf:
            cur = "up"
        elif cf < lf:
            cur = "down"
        elif prev == "up" and cf >= mf:
            cur = "up"
        elif prev == "down" and cf <= mf:
            cur = "down"
        else:
            cur = "range"
        states.append(cur)
        prev = cur

    for d in [
        "2026-04-21",
        "2026-04-22",
        "2026-04-28",
        "2026-04-30",
        "2026-05-05",
        "2026-05-20",
        "2026-05-21",
        "2026-05-27",
        "2026-05-28",
    ]:
        i = dates.index(d)
        print(
            f"{d} C={c.iloc[i]:.2f} M={mid.iloc[i]:.2f} "
            f"U={u.iloc[i]:.2f} L={lo.iloc[i]:.2f} new={states[i]} "
            f"C<M={float(c.iloc[i]) < float(mid.iloc[i])}"
        )

    # first range after 2026-04-21 up
    i0 = dates.index("2026-04-21")
    for i in range(i0, min(i0 + 40, len(dates))):
        if states[i] == "range":
            print(f"first range after Apr21 up: {dates[i]} C={c.iloc[i]:.2f} M={mid.iloc[i]:.2f}")
            break
    else:
        print("no range within 40 bars after Apr21")


if __name__ == "__main__":
    main()
