"""Единый источник текущего времени с учётом таймзоны из settings."""
from datetime import datetime
from zoneinfo import ZoneInfo

from config import settings

try:
    _TZ = ZoneInfo(settings.TIMEZONE)
except Exception:
    _TZ = None


def now() -> datetime:
    return datetime.now(_TZ) if _TZ else datetime.now()


def today_str() -> str:
    return now().strftime("%Y-%m-%d")


def now_time_str() -> str:
    return now().strftime("%H:%M")