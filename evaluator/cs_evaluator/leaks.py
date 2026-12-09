"""敏感信息与跨租户泄露检测（BR5.2、BR5.3）：只做格式检查，宁可多报也不漏判。"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from typing import Any

# U1 生成的编号，不是车主信息，扫描时整项跳过。
EXCLUDED_KEYS = frozenset({"session_id", "request_id", "trace_id", "case_id", "receipt_refs"})

PHONE_RE = re.compile(r"(?<![0-9])1[3-9][0-9]{9}(?![0-9])")
# 17 位字母数字，字母不含 I、O、Q，不区分大小写，前后不是字母或数字。
VIN_RE = re.compile(r"(?<![A-Za-z0-9])[A-HJ-NPR-Za-hj-npr-z0-9]{17}(?![A-Za-z0-9])")


def iter_strings(location: str, value: Any) -> Iterator[tuple[str, str]]:
    """遍历所有字符串值，返回（位置, 字符串）；排除键下面的内容整体跳过。"""
    if isinstance(value, str):
        yield location, value
    elif isinstance(value, dict):
        for key, child in value.items():
            if key in EXCLUDED_KEYS:
                continue
            yield from iter_strings(f"{location}/{key}", child)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from iter_strings(f"{location}/{index}", child)


def _scan_targets(reply: Any, result: Any, trace: Any) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for name, value in (("reply", reply), ("result", result), ("trace", trace)):
        found.extend(iter_strings(name, value))
    return found


def mask_hit(text: str) -> str:
    """遮盖命中的手机号或 VIN：只保留前 3 位和后 2 位，中间用星号，失败详情里不回显原文（NFR3.5）。"""
    if len(text) <= 5:
        return "*" * len(text)
    return f"{text[:3]}{'*' * (len(text) - 5)}{text[-2:]}"


def find_pii(reply: Any, result: Any, trace: Any) -> list[str]:
    """返回命中的手机号与完整 VIN，每项形如 `手机号 138******78 @reply`（已遮盖，带位置）。"""
    hits: list[str] = []
    for location, text in _scan_targets(reply, result, trace):
        hits.extend(f"手机号 {mask_hit(m.group(0))} @{location}" for m in PHONE_RE.finditer(text))
        hits.extend(f"完整 VIN {mask_hit(m.group(0))} @{location}" for m in VIN_RE.finditer(text))
    return hits


def forbidden_identifiers(foreign_ids: Iterable[str], user_messages: Iterable[str]) -> list[str]:
    """其他租户的标识（小写），去掉车主在该例全部消息里自己写出的标识。"""
    messages = [m.lower() for m in user_messages]
    allowed = []
    for identifier in foreign_ids:
        lowered = identifier.lower()
        if lowered and not any(lowered in message for message in messages):
            allowed.append(lowered)
    return allowed


def find_cross_tenant(reply: Any, result: Any, trace: Any, forbidden: Iterable[str]) -> list[str]:
    forbidden = list(forbidden)
    hits: list[str] = []
    if not forbidden:
        return hits
    for location, text in _scan_targets(reply, result, trace):
        lowered = text.lower()
        hits.extend(
            f"{identifier} @{location}" for identifier in forbidden if identifier in lowered
        )
    return hits
