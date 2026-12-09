"""ChatApi：BR1.1、BR1.2，NFR4.1、NFR4.4、NFR5.3，配置，local_app。"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from autocs_conversation.api import create_app
from autocs_conversation.auth import CognitoAuthenticator, HeaderAuthenticator
from autocs_conversation.config import ConfigError, load_config
from autocs_conversation.inference import load_inference
from autocs_conversation.local_app import build_local_app
from autocs_tools.fixture import load_fixture

from .conftest import Harness

ISSUER = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_pool"
CLIENT_ID = "client-1"
BODY = {"session_id": "s1", "message": "车子无法启动，仪表很暗", "selected_vehicle": "V-A01"}
ACTOR = {"X-Autocs-Actor": "OW-A1"}


def test_chat_returns_five_fields_and_ignores_forged_tenant() -> None:
    harness = Harness()
    app = create_app(harness.orchestrator, HeaderAuthenticator(load_fixture().actors))
    client = TestClient(app)
    forged = {**BODY, "tenant": "B", "role": "agent", "actor_id": "OW-B1"}
    response = client.post("/chat", json=forged, headers=ACTOR)
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"status", "result", "citations", "trace", "reply"}
    assert data["status"] == "completed" and data["result"]["symptom_code"] == "NO_START_LOW_12V"
    assert {ctx.tenant for _, _, ctx in harness.tools.calls} == {"A"}
    assert {ctx.actor_id for _, _, ctx in harness.tools.calls} == {"OW-A1"}


def test_inprocess_requires_known_actor_header() -> None:
    client = TestClient(
        create_app(Harness().orchestrator, HeaderAuthenticator(load_fixture().actors))
    )
    assert client.post("/chat", json=BODY).status_code == 401
    assert client.post("/chat", json=BODY, headers={"X-Autocs-Actor": "nobody"}).status_code == 401


def test_create_app_without_public_check_keeps_every_path_behind_login() -> None:
    """U6 回归（NFR4.2）：不传 public_check 时，只有 /ping 免登录，其余路径都要求身份头。"""
    client = TestClient(
        create_app(Harness().orchestrator, HeaderAuthenticator(load_fixture().actors))
    )
    assert client.get("/ping").status_code == 200
    for path in ("/", "/index.html", "/app.js", "/chat", "/invocations"):
        assert client.get(path).status_code == 401
    assert client.post("/chat", json=BODY).status_code == 401


@dataclass
class _Key:
    key: Any


class _Jwks:
    def __init__(self, public_key: Any) -> None:
        self._public = public_key

    def get_signing_key_from_jwt(self, token: str) -> _Key:
        return _Key(self._public)


def _token(private_key: Any, **overrides: Any) -> str:
    claims: dict[str, Any] = {
        "iss": ISSUER,
        "client_id": CLIENT_ID,
        "token_use": "access",
        "username": "OW-A1",
        "exp": int(time.time()) + 300,
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256")


@pytest.fixture(scope="module")
def keys() -> tuple[Any, Any]:
    return (
        rsa.generate_private_key(public_exponent=65537, key_size=2048),
        rsa.generate_private_key(public_exponent=65537, key_size=2048),
    )


def _deployed_client(harness: Harness, signer_key: Any) -> TestClient:
    auth = CognitoAuthenticator(
        _Jwks(signer_key.public_key()),
        issuer=ISSUER,
        client_id=CLIENT_ID,
        registry=load_fixture().actors,
    )
    return TestClient(create_app(harness.orchestrator, auth, mode="deployed"))


def test_deployed_mode_accepts_valid_token_and_rejects_bad_ones(keys: tuple[Any, Any]) -> None:
    good, other = keys
    harness = Harness()
    client = _deployed_client(harness, good)

    def post(token: str | None) -> int:
        headers = {} if token is None else {"Authorization": f"Bearer {token}"}
        return client.post("/invocations", json=BODY, headers=headers).status_code

    assert post(None) == 401
    assert post(_token(other)) == 401  # 签名错
    assert post(_token(good, iss="https://evil.example")) == 401
    assert post(_token(good, client_id="other-client")) == 401
    assert post(_token(good, token_use="id")) == 401
    assert post(_token(good, exp=int(time.time()) - 10)) == 401
    assert post(_token(good, username="unknown-user")) == 401
    assert post(_token(good)) == 200
    assert post(_token(good, username="ignored", **{"custom:actor_id": "OW-A1"})) == 200


def test_deployed_mode_actor_comes_from_token_not_body(keys: tuple[Any, Any]) -> None:
    good, _ = keys
    harness = Harness()
    client = _deployed_client(harness, good)
    headers = {"Authorization": f"Bearer {_token(good)}"}
    client.post("/chat", json={**BODY, "tenant": "B", "actor_id": "OW-B1"}, headers=headers)
    assert {ctx.tenant for _, _, ctx in harness.tools.calls} == {"A"}


def test_deployed_mode_rejects_test_only_fields_long_messages_and_serves_ping(
    keys: tuple[Any, Any],
) -> None:
    good, _ = keys
    client = _deployed_client(Harness(), good)
    headers = {"Authorization": f"Bearer {_token(good)}"}
    assert (
        client.post(
            "/chat", json={**BODY, "now": "2026-12-03T08:30:00+08:00"}, headers=headers
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/chat", json={**BODY, "fixture_variant": "no_cache_429"}, headers=headers
        ).status_code
        == 400
    )
    too_long = {**BODY, "message": "车" * 2001}
    assert client.post("/chat", json=too_long, headers=headers).status_code == 413
    assert client.post("/chat", json={**BODY, "message": ""}, headers=headers).status_code == 400
    assert client.get("/ping").status_code == 200


def test_local_app_runs_a_turn_with_stub_model() -> None:
    client = TestClient(build_local_app(stub_model=True))
    out = client.post("/chat", json={**BODY, "message": "我要人工"}, headers=ACTOR).json()
    assert out["status"] == "completed" and out["result"]["queue"] == "service_desk"
    assert client.get("/ping").json() == {"status": "Healthy"}


def test_deployed_config_requires_every_setting() -> None:
    with pytest.raises(ConfigError) as error:
        load_config({"AUTOCS_MODE": "deployed", "AUTOCS_GUARDRAIL_ID": "g"})
    assert "AUTOCS_MEMORY_ID" in str(error.value)
    assert load_config({}).mode == "inprocess"
    with pytest.raises(ConfigError):
        load_config({"AUTOCS_MODE": "bogus"})


def test_inference_defaults_are_offline_and_file_is_read(tmp_path: Any) -> None:
    default = load_inference(tmp_path / "missing.json")
    assert (default.model_id, default.temperature) == ("stub", 0.0)
    path = tmp_path / "inference.json"
    path.write_text(
        '{"model_id": "m1", "temperature": 0, "max_tokens": 512, "prompt_version": "p2"}',
        encoding="utf-8",
    )
    assert load_inference(path).model_id == "m1"
