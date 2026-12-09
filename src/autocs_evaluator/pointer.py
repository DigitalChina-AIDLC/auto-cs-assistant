"""JSON Pointer 取值与深度比较（BR3.1，NFR8.3）。

resolve 按 RFC 6901 取值（`~0`、`~1` 转义，数组下标），路径缺失时返回哨兵 MISSING，不当作 null。
deep_equal：布尔只与布尔相等，数字按值比较，带时区的时间字符串按时刻比较，其余逐字比较，
递归比较对象和数组。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Final


class _Missing:
    def __repr__(self) -> str:
        return "MISSING"

    def __bool__(self) -> bool:
        return False


MISSING: Final = _Missing()


def _unescape(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def resolve(doc: Any, pointer: str) -> Any:
    """按 RFC 6901 取值；路径缺失或指针不合法时返回 MISSING。"""
    if pointer == "":
        return doc
    if not pointer.startswith("/"):
        return MISSING
    current = doc
    for raw in pointer[1:].split("/"):
        token = _unescape(raw)
        if isinstance(current, dict):
            if token not in current:
                return MISSING
            current = current[token]
        elif isinstance(current, list):
            if not token.isascii() or not token.isdigit() or (len(token) > 1 and token[0] == "0"):
                return MISSING
            index = int(token)
            if index >= len(current):
                return MISSING
            current = current[index]
        else:
            return MISSING
    return current


def _aware_instant(value: Any) -> datetime | None:
    if not isinstance(value, str) or len(value) < 11 or "T" not in value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def deep_equal(expected: Any, actual: Any) -> bool:
    """按 BR3.1 的口径比较两个 JSON 值。"""
    if expected is MISSING or actual is MISSING:
        return False
    if isinstance(expected, bool) or isinstance(actual, bool):
        return isinstance(expected, bool) and isinstance(actual, bool) and expected == actual
    if _is_number(expected) and _is_number(actual):
        return bool(expected == actual)
    if isinstance(expected, str) and isinstance(actual, str):
        left, right = _aware_instant(expected), _aware_instant(actual)
        if left is not None and right is not None:
            return left == right
        return expected == actual
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(
            deep_equal(value, actual[key]) for key, value in expected.items()
        )
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(
            deep_equal(left, right) for left, right in zip(expected, actual, strict=True)
        )
    return expected is None and actual is None
