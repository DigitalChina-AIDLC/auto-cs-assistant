"""登录模式保存对话：退出或换人后再登录，原来的对话还在；只能看到自己的；可开始新会话。"""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from autocs_conversation.chat_history import MAX_TURNS, ChatHistory
from autocs_conversation.local_app import build_local_app

WEB = Path(__file__).resolve().parents[2] / "web" / "demo"
PASSWORD = "demo-pass-123"


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> object:
    monkeypatch.setenv("AUTOCS_FIXTURE", "demo")
    monkeypatch.setenv("AUTOCS_LOGIN_USERS", "OW-A1,OW-A5,OW-B1")
    monkeypatch.setenv("AUTOCS_DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("AUTOCS_HISTORY_FILE", str(tmp_path / "history.json"))
    return build_local_app(stub_model=True, static_dir=WEB)


def _login(client: TestClient, actor: str) -> None:
    assert client.post("/login", json={"actor_id": actor, "password": PASSWORD}).status_code == 200


def _chat(client: TestClient, session: str, message: str, vehicle: str) -> None:
    body = {"session_id": session, "message": message, "selected_vehicle": vehicle}
    assert client.post("/chat", json=body).status_code == 200


def test_history_survives_switching_users(app: object) -> None:
    client = TestClient(app)  # type: ignore[arg-type]
    _login(client, "OW-A1")
    _chat(client, "S-wang", "车子打不着火了，仪表也没什么反应", "V-A01")
    _chat(client, "S-wang", "那我现在应该怎么办？", "V-A01")
    client.post("/logout")
    _login(client, "OW-B1")
    assert client.get("/api/me").json()["history"] is None  # 张女士看不到王女士的对话
    _chat(client, "S-zhang", "我要转人工", "V-B01")
    client.post("/logout")
    _login(client, "OW-A1")
    history = client.get("/api/me").json()["history"]
    assert history["session_id"] == "S-wang"
    assert [t["message"] for t in history["turns"]] == [
        "车子打不着火了，仪表也没什么反应", "那我现在应该怎么办？"]
    assert history["turns"][0]["response"]["result"]["symptom_code"] == "NO_START_LOW_12V"


def test_new_session_clears_saved_history(app: object) -> None:
    client = TestClient(app)  # type: ignore[arg-type]
    _login(client, "OW-A1")
    _chat(client, "S-1", "我要转人工", "V-A01")
    assert client.post("/api/new-session", json={"session_id": "S-2"}).status_code == 200
    history = client.get("/api/me").json()["history"]
    assert history == {"session_id": "S-2", "turns": []}


def test_new_session_requires_login(app: object) -> None:
    client = TestClient(app)  # type: ignore[arg-type]
    assert client.post("/api/new-session", json={"session_id": "S-2"}).status_code == 401


def test_history_file_is_reloaded_after_restart(tmp_path: Path) -> None:
    path = tmp_path / "h.json"
    ChatHistory(path).record("OW-A1", "S-1", "你好", {"status": "completed"})
    assert ChatHistory(path).get("OW-A1") == {
        "session_id": "S-1", "turns": [{"message": "你好", "response": {"status": "completed"}}]}


def test_history_keeps_only_recent_turns(tmp_path: Path) -> None:
    history = ChatHistory(tmp_path / "h.json")
    for i in range(MAX_TURNS + 5):
        history.record("OW-A1", "S-1", f"第{i}轮", {})
    saved = history.get("OW-A1")
    assert saved is not None and len(saved["turns"]) == MAX_TURNS
    assert saved["turns"][0]["message"] == "第5轮"
