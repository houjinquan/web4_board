from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

from config import Settings, WindowSettings, load_settings


def _parse_hhmm(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def _in_window(now: datetime, window: WindowSettings) -> bool:
    tz = ZoneInfo(window.timezone)
    local = now.astimezone(tz)
    start = _parse_hhmm(window.start)
    end = _parse_hhmm(window.end)
    current = local.time()
    if window.cross_midnight:
        return current >= start or current <= end
    return start <= current <= end


def in_asia_window(now: datetime | None = None, settings: Settings | None = None) -> bool:
    settings = settings or load_settings()
    now = now or datetime.now(ZoneInfo("Asia/Shanghai"))
    return _in_window(now, settings.asia_window)


def in_us_window(now: datetime | None = None, settings: Settings | None = None) -> bool:
    settings = settings or load_settings()
    now = now or datetime.now(ZoneInfo("Asia/Shanghai"))
    return _in_window(now, settings.us_window)
