"""调用 node --test 运行页面逻辑测试；没有 Node 时跳过并写明“页面逻辑未验证”。"""

from __future__ import annotations

import shutil
import subprocess

import pytest

from .conftest import JS_TEST_DIR


def test_page_logic_passes_under_node_test() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("页面逻辑未验证：没有 Node")
    done = subprocess.run(
        [node, "--test", str(JS_TEST_DIR) + "/"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-2000:]
