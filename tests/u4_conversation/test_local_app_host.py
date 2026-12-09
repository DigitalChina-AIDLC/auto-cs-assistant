"""local_app 的 --host 参数：默认只监听 127.0.0.1，显式传入时才改为其他地址。"""

from __future__ import annotations

import sys
import types
from typing import Any

import pytest
from starlette.testclient import TestClient

from autocs_conversation import local_app


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    def fake_run(app: Any, host: str, port: int) -> None:
        seen.update(host=host, port=port, app=app)

    monkeypatch.setitem(sys.modules, "uvicorn", types.SimpleNamespace(run=fake_run))
    return seen


def test_default_host_is_loopback(captured: dict[str, Any]) -> None:
    local_app.main(["--stub-model"])
    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 8000


def test_host_can_be_set_explicitly(captured: dict[str, Any]) -> None:
    local_app.main(["--stub-model", "--host", "0.0.0.0", "--port", "8080"])
    assert captured["host"] == "0.0.0.0"
    assert captured["port"] == 8080


def test_static_dir_is_still_checked_with_public_host(captured: dict[str, Any]) -> None:
    with pytest.raises(SystemExit):
        local_app.main(["--stub-model", "--host", "0.0.0.0", "--static", "no-such-dir"])
    assert "host" not in captured


def test_timed_wrapper_logs_chat_duration(
    captured: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    local_app.main(["--stub-model"])
    client = TestClient(captured["app"])
    with caplog.at_level("INFO", logger="autocs.timing"):
        response = client.post(
            "/chat",
            headers={"X-Autocs-Actor": "OW-A1"},
            json={"session_id": "S-1", "message": "我要转人工", "selected_vehicle": "V-A01"},
        )
    assert response.status_code == 200
    assert any("chat status=200 elapsed_ms=" in r.getMessage() for r in caplog.records)
    assert not any("我要转人工" in r.getMessage() for r in caplog.records)
