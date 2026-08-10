from datetime import datetime
from zoneinfo import ZoneInfo

from jobs.schedule import in_asia_window, in_us_window

BJ = ZoneInfo("Asia/Shanghai")


def test_asia_window_noon():
    assert in_asia_window(datetime(2026, 8, 10, 12, 0, tzinfo=BJ)) is True


def test_asia_window_early():
    assert in_asia_window(datetime(2026, 8, 10, 7, 0, tzinfo=BJ)) is False


def test_us_window_late_night():
    assert in_us_window(datetime(2026, 8, 10, 22, 30, tzinfo=BJ)) is True
