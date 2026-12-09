"""可信时钟（NFR4.1、NFR4.2）。

业务逻辑只通过 Clock 取当前时间，不直接读系统时间。北京时间没有夏令时，
所以用固定 +08:00 偏移表示 Asia/Shanghai，不依赖系统的时区数据库。
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from typing import Protocol

BEIJING = timezone(timedelta(hours=8), "Asia/Shanghai")
DEFAULT_NOW = datetime(2026, 12, 3, 8, 30, tzinfo=BEIJING)


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    """演示与生产模式使用系统时间（转换为北京时间）。"""

    def now(self) -> datetime:
        return datetime.now(BEIJING)


class FixedClock:
    """测试模式使用的可注入时钟，缺省 2026-12-03T08:30:00+08:00。"""

    def __init__(self, value: datetime = DEFAULT_NOW) -> None:
        self._lock = threading.Lock()
        self._value = to_beijing(value)

    def now(self) -> datetime:
        with self._lock:
            return self._value

    def set(self, value: datetime) -> None:
        with self._lock:
            self._value = to_beijing(value)

    def advance(self, delta: timedelta) -> None:
        with self._lock:
            self._value = self._value + delta


def to_beijing(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=BEIJING)
    return value.astimezone(BEIJING)


def parse_iso(text: str) -> datetime:
    """解析 ISO 8601 时间，无时区时按北京时间处理。"""
    return to_beijing(datetime.fromisoformat(text))


def format_iso(value: datetime) -> str:
    """输出带 +08:00 的 ISO 8601 时间。"""
    return to_beijing(value).isoformat()


def format_hm(value: datetime) -> str:
    return to_beijing(value).strftime("%H:%M")
