from config import load_settings
from metrics.divergence import detect_divergence


def test_down_no_panic():
    s = load_settings()
    code, msg = detect_divergence(
        ret_5d=-0.05, vol_pct=50.0, vol_change_5d=0.5, settings=s
    )
    assert code == "down_no_panic"
    assert "下跌" in msg


def test_none_default():
    s = load_settings()
    code, _ = detect_divergence(
        ret_5d=-0.01, vol_pct=55.0, vol_change_5d=1.5, settings=s
    )
    assert code == "none"
