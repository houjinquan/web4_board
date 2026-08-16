"""判断当前是否落在 settings 配置的亚盘 / 美盘窗口。"""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

from config import Settings, WindowSettings, load_settings


def _parse_hhmm(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def _in_window(now: datetime, window: WindowSettings) -> bool:
    """把 now 转到窗口时区后判断是否在 start–end 之间。"""
    tz = ZoneInfo(window.timezone)
    local = now.astimezone(tz)
    start = _parse_hhmm(window.start)
    end = _parse_hhmm(window.end)
    current = local.time()
    if window.cross_midnight:
        return current >= start or current <= end
    return start <= current <= end


def in_asia_window(now: datetime | None = None, settings: Settings | None = None) -> bool:
    """默认用上海时区的当前时间。"""
    settings = settings or load_settings()
    now = now or datetime.now(ZoneInfo("Asia/Shanghai"))
    return _in_window(now, settings.asia_window)


def in_us_window(now: datetime | None = None, settings: Settings | None = None) -> bool:
    """美盘窗口可跨午夜（cross_midnight）。"""
    settings = settings or load_settings()
    now = now or datetime.now(ZoneInfo("Asia/Shanghai"))
    return _in_window(now, settings.us_window)
