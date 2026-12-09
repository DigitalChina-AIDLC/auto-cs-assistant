"""演示机登录：登录页只列出指定用户；身份只来自签名 cookie；/api/me 只返回自己的画像和车辆。"""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from autocs_conversation.auth import AuthError
from autocs_conversation.demo_login import SessionSigner
from autocs_conversation.local_app import build_local_app

WEB = Path(__file__).resolve().parents[2] / "web" / "demo"
USERS = "OW-A1,OW-A5,OW-B1"
PASSWORD = "demo-pass-123"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("AUTOCS_FIXTURE", "demo")
    monkeypatch.setenv("AUTOCS_LOGIN_USERS", USERS)
    monkeypatch.setenv("AUTOCS_DEMO_PASSWORD", PASSWORD)
    return TestClient(build_local_app(stub_model=True, static_dir=WEB))


def _login(client: TestClient, actor: str = "OW-A1", password: str = PASSWORD) -> int:
    return client.post("/login", json={"actor_id": actor, "password": password}).status_code


def _chat(client: TestClient, **headers: str) -> int:
    body = {"session_id": "S-1", "message": "我要转人工", "selected_vehicle": "V-A01"}
    return client.post("/chat", json=body, headers=headers).status_code


def test_login_page_lists_only_configured_users(client: TestClient) -> None:
    users = client.get("/api/users").json()["users"]
    assert [u["id"] for u in users] == ["OW-A1", "OW-A5", "OW-B1"]
    assert users[0]["display_name"] == "王女士"
    assert "profile" not in users[0] and "phone_masked" not in str(users)
    assert client.get("/login.html").status_code == 200


def test_password_is_hidden_unless_show_is_on(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "demo_password" not in client.get("/api/users").json()
    monkeypatch.setenv("AUTOCS_SHOW_DEMO_PASSWORD", "on")
    shown = TestClient(build_local_app(stub_model=True, static_dir=WEB))
    assert shown.get("/api/users").json()["demo_password"] == PASSWORD


def test_chat_and_me_require_login_and_ignore_actor_header(client: TestClient) -> None:
    assert client.get("/api/me").status_code == 401
    assert _chat(client) == 401
    assert _chat(client, **{"X-Autocs-Actor": "OW-A1"}) == 401


def test_wrong_password_or_other_user_is_rejected(client: TestClient) -> None:
    assert _login(client, password="wrong") == 401
    assert _login(client, actor="OW-A2") == 401  # 夹具里有，但不在登录名单里
    assert client.get("/api/me").status_code == 401


def test_login_sets_httponly_cookie_and_me_shows_own_profile(client: TestClient) -> None:
    response = client.post("/login", json={"actor_id": "OW-A1", "password": PASSWORD})
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    me = client.get("/api/me").json()
    assert me["actor_id"] == "OW-A1"
    actors = me["catalog"]["actors"]
    assert actors[0]["display_name"] == "王女士" and actors[0]["profile"]["full_name"] == "王静怡"
    refs = sorted(v["vehicle_ref"] for v in me["catalog"]["vehicles"])
    assert refs == ["V-A01", "V-A02", "V-A04"]
    assert all("profile" not in a for a in actors[1:])
    assert _chat(client) == 200


def test_each_user_sees_only_their_own_vehicles(client: TestClient) -> None:
    assert _login(client, actor="OW-B1") == 200
    me = client.get("/api/me").json()
    assert [v["vehicle_ref"] for v in me["catalog"]["vehicles"]] == ["V-B01"]
    assert me["catalog"]["actors"][0]["display_name"] == "张女士"


def test_logged_in_user_cannot_use_header_to_become_someone_else(client: TestClient) -> None:
    assert _login(client, actor="OW-B1") == 200
    body = {"session_id": "S-2", "message": "帮我看下车况", "selected_vehicle": "V-A01"}
    reply = client.post("/chat", json=body, headers={"X-Autocs-Actor": "OW-A1"}).json()["reply"]
    assert "未找到可访问的车辆" in reply


def test_test_only_fields_are_rejected_in_login_mode(client: TestClient) -> None:
    assert _login(client) == 200
    body = {"session_id": "S-3", "message": "你好", "fixture_variant": "no_cache_429"}
    assert client.post("/chat", json=body).status_code == 400


def test_logout_clears_session(client: TestClient) -> None:
    assert _login(client) == 200
    client.post("/logout")
    assert client.get("/api/me").status_code == 401


def test_tampered_or_expired_cookie_is_rejected() -> None:
    now = [1000.0]
    signer = SessionSigner(key=b"k" * 32, clock=lambda: now[0])
    token = signer.issue("OW-A1")
    assert signer.verify(token) == "OW-A1"
    with pytest.raises(AuthError):
        signer.verify(token.replace("OW-A1", "OW-B1"))
    now[0] += 9 * 3600
    with pytest.raises(AuthError):
        signer.verify(token)


def test_repeated_wrong_passwords_are_throttled(client: TestClient) -> None:
    codes = [_login(client, password="x") for _ in range(11)]
    assert codes[-1] == 429


def test_without_login_users_the_header_mode_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AUTOCS_LOGIN_USERS", raising=False)
    local = TestClient(build_local_app(stub_model=True, static_dir=WEB))
    assert local.get("/api/users").status_code in (401, 404)
    assert _chat(local, **{"X-Autocs-Actor": "OW-A1"}) == 200
