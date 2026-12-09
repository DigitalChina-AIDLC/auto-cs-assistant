"""静态放行与挂载（NFR4.2、NFR8.1）：无身份头只能取静态文件，/chat 和 /invocations 仍要求身份头。"""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient
from tests.u4_conversation.conftest import Harness

from autocs_conversation.api import create_app
from autocs_conversation.auth import HeaderAuthenticator
from autocs_conversation.local_app import build_local_app, make_static_public_check
from autocs_tools.fixture import load_fixture

ACTOR = {"X-Autocs-Actor": "OW-A1"}
BODY = {"session_id": "s1", "message": "我要人工", "selected_vehicle": "V-A01"}


@pytest.fixture(scope="module")
def client(web_dir: Path) -> TestClient:
    return TestClient(build_local_app(stub_model=True, static_dir=web_dir))


@pytest.mark.parametrize(
    ("path", "content_type"),
    [
        ("/", "text/html"),
        ("/index.html", "text/html"),
        ("/app.js", "javascript"),
        ("/catalog.js", "javascript"),
        ("/app.css", "text/css"),
    ],
)
def test_static_files_load_without_identity_header(
    client: TestClient, path: str, content_type: str
) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert content_type in response.headers["content-type"]


def test_head_request_for_static_file_is_allowed(client: TestClient) -> None:
    assert client.head("/app.js").status_code == 200


def test_chat_and_invocations_still_require_identity(client: TestClient) -> None:
    for path in ("/chat", "/invocations"):
        assert client.get(path).status_code == 401
        assert client.post(path, json=BODY).status_code == 401


def test_chat_round_trip_with_identity_returns_five_fields(client: TestClient) -> None:
    response = client.post("/chat", json=BODY, headers=ACTOR)
    assert response.status_code == 200
    assert set(response.json()) == {"status", "result", "citations", "trace", "reply"}


@pytest.mark.parametrize(
    "path",
    ["/%2e%2e/", "/app.js/../../pyproject.toml", "/..%2fpyproject.toml", "/missing.js"],
)
def test_traversal_and_unknown_paths_return_no_content(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code in (401, 404)
    assert "[project]" not in response.text
    with_identity = client.get(path, headers=ACTOR)
    assert with_identity.status_code in (401, 404)
    assert "[project]" not in with_identity.text


@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("GET", "/", True),
        ("GET", "/app.js", True),
        ("HEAD", "/app.css", True),
        ("POST", "/app.js", False),
        ("GET", "/chat", False),
        ("GET", "/invocations", False),
        ("GET", "/../pyproject.toml", False),
        ("GET", "/app.js/../../pyproject.toml", False),
        ("GET", "/..", False),
        ("GET", "/%2e%2e/pyproject.toml", False),
        ("GET", "/..\\pyproject.toml", False),
        ("GET", "//app.js", False),
        ("GET", "/missing.js", False),
        ("GET", "/app.js/", False),
    ],
)
def test_public_check_decides_on_raw_scope(
    web_dir: Path, method: str, path: str, expected: bool
) -> None:
    check = make_static_public_check(web_dir)
    assert check({"type": "http", "method": method, "path": path}) is expected


def test_unknown_static_path_is_not_public(client: TestClient) -> None:
    assert client.get("/no-such-file.js").status_code == 401
    assert client.get("/sub/").status_code == 401
    assert client.post("/app.js").status_code == 401


def test_static_directory_with_python_file_is_refused(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "evil.py").write_text("print(1)", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"\.py|evil"):
        build_local_app(stub_model=True, static_dir=tmp_path)


def test_missing_static_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        build_local_app(stub_model=True, static_dir=tmp_path / "nope")


def test_without_static_option_root_requires_identity() -> None:
    client = TestClient(build_local_app(stub_model=True))
    assert client.get("/").status_code == 401
    assert client.get("/app.js").status_code == 401
    assert client.get("/ping").status_code == 200


def test_deployed_style_app_has_no_static_paths() -> None:
    app = create_app(
        Harness().orchestrator, HeaderAuthenticator(load_fixture().actors), mode="deployed"
    )
    client = TestClient(app)
    assert client.get("/").status_code == 401
    assert client.get("/app.js", headers=ACTOR).status_code == 404
