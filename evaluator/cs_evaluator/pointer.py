"""JSON Pointer 取值（RFC 6901 的子集，边界见 tech-stack-decisions.md）。"""

from __future__ import annotations

import re
from typing import Any


class _Missing:
    """路径不存在的标记；与"找到值 null"区分开。"""

    _instance: _Missing | None = None

    def __new__(cls) -> _Missing:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "MISSING"

    def __bool__(self) -> bool:
        return False


MISSING = _Missing()

_INDEX = re.compile(r"(?:0|[1-9][0-9]*)")


def lookup(document: Any, pointer: str) -> Any:
    """返回找到的值（可以是 None），路径不存在时返回 MISSING。"""
    if not isinstance(pointer, str):
        return MISSING
    if pointer == "":
        return document
    if not pointer.startswith("/"):
        return MISSING
    current = document
    for raw in pointer[1:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict):
            if token not in current:
                return MISSING
            current = current[token]
        elif isinstance(current, list):
            if not _INDEX.fullmatch(token):
                return MISSING
            index = int(token)
            if index >= len(current):
                return MISSING
            current = current[index]
        else:
            return MISSING
    return current
