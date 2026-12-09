import socket
import time

import pytest
from conftest import Reply, error_body

from cs_evaluator.client import (
    ALLOWED_PATHS,
    KIND_HTTP_ERROR,
    KIND_NETWORK,
    KIND_OK,
    KIND_TIMEOUT,
    KIND_UNPARSEABLE,
    Client,
)
from cs_evaluator.models import Setup

AUTO_HEADERS = {"host", "user-agent", "accept-encoding", "connection", "content-length"}


def _client(backend, timeout=5.0):
    return Client(backend.base_url, timeout)


def _all_calls(client):
    setup = Setup(actor_id="OW-A1", selected_vehicle="V-A01", fixture_variant="fresh_timeout")
    client.health()
    client.reset(setup, "2026-12-03T08:30:00+08:00")
    client.turn("S-0001", "你好")
    client.counters()


def test_paths_methods_and_bodies(fake_backend):
    _all_calls(_client(fake_backend))
    assert fake_backend.paths() == [
        ("GET", "/healthz"),
        ("POST", "/api/test/reset"),
        ("POST", "/api/turn"),
        ("GET", "/api/test/counters"),
    ]
    reset_body = fake_backend.requests[1].json
    assert reset_body == {
        "actor_id": "OW-A1",
        "selected_vehicle": "V-A01",
        "now": "2026-12-03T08:30:00+08:00",
        "fixture_variant": "fresh_timeout",
    }
    assert fake_backend.requests[2].json == {"session_id": "S-0001", "message": "你好"}


def test_reset_omits_absent_fields(fake_backend):
    _client(fake_backend).reset(Setup(actor_id="OW-A1"), None)
    assert fake_backend.requests[0].json == {"actor_id": "OW-A1"}


def test_only_allowed_paths_and_headers(fake_backend):
    _all_calls(_client(fake_backend))
    for request in fake_backend.requests:
        assert request.path in ALLOWED_PATHS
        extra = set(request.headers) - AUTO_HEADERS
        assert extra == {"content-type", "accept"}, extra
        assert not any(name.startswith("x-") for name in request.headers)
        assert "authorization" not in request.headers


def test_request_bodies_carry_no_expected_content(fake_backend):
    _all_calls(_client(fake_backend))
    blob = b" ".join(r.raw_body for r in fake_backend.requests).decode("utf-8")
    for forbidden in ("expected", "judge_criteria", "case_id", "CORE-"):
        assert forbidden not in blob


def test_unknown_path_is_refused_without_sending(fake_backend):
    with pytest.raises(ValueError):
        _client(fake_backend)._request("GET", "/api/demo/identities")
    assert fake_backend.requests == []


def test_success_result(fake_backend):
    result = _client(fake_backend).health()
    assert result.kind == KIND_OK and result.http_status == 200
    assert result.data == {"status": "ok", "rule_version": "CS-DEC-V1"}
    assert result.elapsed_ms >= 0


@pytest.mark.parametrize("status", [400, 401, 500, 404])
def test_error_body_is_parsed(fake_backend, status):
    fake_backend.on("POST", "/api/turn", Reply(status, error_body("SESSION_INVALID", "会话无效")))
    result = _client(fake_backend).turn("S-1", "x")
    assert result.kind == KIND_HTTP_ERROR
    assert result.http_status == status
    assert result.error_code == "SESSION_INVALID" and result.error_message == "会话无效"
    assert result.describe() == f"HTTP {status} SESSION_INVALID"


def test_error_without_json_body(fake_backend):
    fake_backend.on("POST", "/api/turn", Reply(502, "<html>bad gateway</html>"))
    result = _client(fake_backend).turn("S-1", "x")
    assert result.kind == KIND_HTTP_ERROR and result.error_code is None


def test_connection_refused_is_network_error():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    # Windows 上连接被拒绝要约 2 秒才返回，超时留足余量
    result = Client(f"http://127.0.0.1:{port}", 10.0).health()
    assert result.kind == KIND_NETWORK
    assert result.describe().startswith("连接失败")


def test_timeout_result_is_fast(fake_backend):
    fake_backend.on("GET", "/healthz", Reply(200, {"status": "ok"}, delay=1.5))
    started = time.perf_counter()
    result = _client(fake_backend, timeout=0.3).health()
    elapsed = time.perf_counter() - started
    assert result.kind == KIND_TIMEOUT
    assert 0.25 <= elapsed < 1.4


@pytest.mark.parametrize("body", ["not json", "[1, 2]", "", '"text"'])
def test_http_200_with_unparseable_body(fake_backend, body):
    fake_backend.on("POST", "/api/turn", Reply(200, body))
    result = _client(fake_backend).turn("S-1", "x")
    assert result.kind == KIND_UNPARSEABLE and result.data is None


def test_failed_turn_is_sent_only_once(fake_backend):
    fake_backend.on("POST", "/api/turn", Reply(500, error_body("INTERNAL")))
    _client(fake_backend).turn("S-1", "x")
    assert len(fake_backend.requests_to("/api/turn")) == 1


def test_timed_out_turn_is_sent_only_once(fake_backend):
    fake_backend.on("POST", "/api/turn", Reply(200, {}, delay=1.0))
    _client(fake_backend, timeout=0.2).turn("S-1", "x")
    assert len(fake_backend.requests_to("/api/turn")) == 1


def test_redirects_are_not_followed(fake_backend):
    fake_backend.on("GET", "/healthz", Reply(302, {}))
    result = _client(fake_backend).health()
    assert result.kind == KIND_HTTP_ERROR and result.http_status == 302
