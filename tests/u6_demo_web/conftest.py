"""U6 测试运行器：静态目录路径、U2 夹具加载、去注释扫描工具。

运行：
    python -m pytest tests/u6_demo_web -q
    node --test tests/u6_demo_web/js/
document 桩和 fetch 桩在 js/helpers.js（只供 node --test 使用）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from autocs_tools.fixture import load_fixture

REPO_ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = REPO_ROOT / "web" / "demo"
JS_TEST_DIR = Path(__file__).resolve().parent / "js"


def strip_js_comments(source: str) -> str:
    """去掉 JavaScript 注释，字符串里的 // 和 /* 不算注释。"""
    out: list[str] = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if ch in "\"'`":
            j = i + 1
            while j < n and source[j] != ch:
                j += 2 if source[j] == "\\" else 1
            out.append(source[i : j + 1])
            i = j + 1
        elif ch == "/" and nxt == "/":
            while i < n and source[i] != "\n":
                i += 1
        elif ch == "/" and nxt == "*":
            end = source.find("*/", i + 2)
            i = n if end < 0 else end + 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


@pytest.fixture(scope="session")
def web_dir() -> Path:
    return WEB_DIR


@pytest.fixture(scope="session")
def fixture_data() -> Any:
    return load_fixture()
