from backtest.engine import SimulateResult
from backtest.tune_windows import windows_from_simulation
from config import load_settings


def test_window_rebases_and_matches_total_return():
    sim = SimulateResult(
        dates=["2024-01-02", "2024-06-03", "2024-12-02", "2024-12-31"],
        equity=[1.0, 1.0, 2.0, 2.0],
        buy_hold_equity=[1.0, 1.0, 1.0, 1.0],
        positions_held=[0, 0, 1, 1],
        metrics_start_index=1,
        open_fallback_count=0,
        n_trades=0,
        win_rate=None,
        held_end=1,
    )
    windows = windows_from_simulation(sim, load_settings())
    one_m = windows["1M"]
    assert one_m["curve"][0] == 0.0
    assert one_m["metrics"]["total_return"] == one_m["curve"][-1]
    assert set(windows) == {"1M", "3M", "6M", "1Y", "YTD", "3Y", "5Y", "10Y"}
