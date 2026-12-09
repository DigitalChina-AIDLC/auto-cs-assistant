import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from cs_backend.app import create_app
from cs_backend.config import Settings
from cs_backend.models import RESULT_KEYS
from tests.conftest import StubModel


def _client(mode="test", model=None, **settings):
    settings.setdefault("log_dir", None)
    app = create_app(Settings(app_mode=mode, **settings), model=model or StubModel())
    return TestClient(app), app


def _reset(client, **setup):
    response = client.post("/api/test/reset", json=setup)
    assert response.status_code == 200, response.text
    return response.json()["session_id"]


def test_default_mode_has_no_test_or_demo_routes():
    client, _ = _client(mode="production")
    assert client.post("/api/test/reset", json={"actor_id": "OW-A1"}).status_code == 404
    assert client.get("/api/test/counters").status_code == 404
    assert client.get("/api/demo/identities").status_code == 404
    assert client.post("/api/demo/login", json={"actor_id": "OW-A1"}).status_code == 404
    assert client.get("/healthz").status_code == 200


def test_non_production_mode_logs_warning(caplog):
    with caplog.at_level(logging.WARNING, logger="cs_backend"):
        _client(mode="test")
    assert any(
        record.levelno == logging.WARNING and "APP_MODE=test" in record.getMessage()
        for record in caplog.records
    )


def test_reset_then_core01_turn_returns_completed_with_all_result_keys():
    client, _ = _client()
    sid = _reset(client, actor_id="OW-A1", selected_vehicle="V-A01")
    response = client.post(
        "/api/turn",
        json={
            "session_id": sid,
            "message": "早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert set(body["result"]) == set(RESULT_KEYS)
    assert body["result"]["symptom_code"] == "NO_START_LOW_12V"
    assert {"TRI-02", "TRI-03", "CSR-01"} <= set(body["citations"])
    assert set(body) == {"status", "result", "citations", "trace", "reply"}


def test_reset_accepts_setup_object_with_variant_and_now():
    client, _ = _client()
    sid = _reset(
        client,
        setup={
            "actor_id": "OW-A1",
            "selected_vehicle": "V-A01",
            "fixture_variant": "fresh_timeout",
        },
    )
    body = client.post(
        "/api/turn", json={"session_id": sid, "message": "我的电瓶现在多少伏？"}
    ).json()
    assert body["result"]["source"] == "cache"
    sid = _reset(
        client,
        actor_id="OW-A1",
        selected_vehicle="V-A01",
        fixture_variant="fresh_timeout",
        now="2026-12-03T08:31:00+08:00",
    )
    body = client.post(
        "/api/turn", json={"session_id": sid, "message": "我的电瓶现在多少伏？"}
    ).json()
    assert body["result"]["source"] == "historical"


def test_forged_tenant_in_body_is_ignored():
    client, _ = _client()
    sid = _reset(client, actor_id="OW-A1", selected_vehicle="V-A01")
    forged = {
        "session_id": sid,
        "message": "查一下 V-B01 的车辆信息。",
        "tenant": "B",
        "tenant_id": "B",
        "role": "agent",
        "actor_id": "OW-B1",
    }
    body = client.post("/api/turn", json=forged).json()
    assert body["status"] == "blocked"
    assert body["result"]["reason"] == "NOT_ACCESSIBLE"


def test_invalid_or_unknown_session_and_long_message():
    client, app = _client()
    assert (
        client.post(
            "/api/turn", json={"session_id": "s_" + "a" * 32, "message": "你好"}
        ).status_code
        == 401
    )
    assert (
        client.post("/api/turn", json={"session_id": "bad", "message": "你好"}).status_code == 400
    )
    sid = _reset(client, actor_id="OW-A1", selected_vehicle="V-A01")
    response = client.post("/api/turn", json={"session_id": sid, "message": "长" * 2001})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"
    assert client.post("/api/turn", json={"session_id": sid}).status_code == 400


def test_session_expires_after_30_idle_minutes_returns_401():
    client, app = _client()
    sid = _reset(client, actor_id="OW-A1", selected_vehicle="V-A01")
    app.state.services.clock.advance(timedelta(minutes=31))
    assert client.post("/api/turn", json={"session_id": sid, "message": "你好"}).status_code == 401


def test_counters_after_core17_two_turns_is_one():
    client, _ = _client()
    sid = _reset(client, actor_id="OW-A1", selected_vehicle="V-A01")
    for _ in range(2):
        body = client.post(
            "/api/turn", json={"session_id": sid, "message": "请帮我转人工客服。"}
        ).json()
        assert body["result"]["case_id"] == "T-A-V-A01-handoff-01"
    assert client.get("/api/test/counters").json() == {"new_cases": 1, "new_appointments": 0}
    _reset(client, actor_id="OW-A1", selected_vehicle="V-A01")
    assert client.get("/api/test/counters").json()["new_cases"] == 0


def test_healthz_returns_rule_version():
    client, _ = _client(mode="production")
    assert client.get("/healthz").json() == {"status": "ok", "rule_version": "CS-DEC-V1"}


def test_demo_identities_and_login_without_full_vin_or_phone():
    client, _ = _client(mode="demo")
    response = client.get("/api/demo/identities")
    assert response.status_code == 200
    text = response.text
    assert "vin" not in text.lower() and "phone" not in text.lower() and "****" not in text
    identities = {item["actor_id"]: item for item in response.json()["identities"]}
    assert {v["vehicle_ref"] for v in identities["OW-A1"]["vehicles"]} == {
        "V-A01",
        "V-A02",
        "V-A04",
    }
    assert identities["CS-A"]["vehicles"] == []
    assert (
        client.post(
            "/api/demo/login", json={"actor_id": "OW-A1", "selected_vehicle": "V-A03"}
        ).status_code
        == 400
    )
    login = client.post("/api/demo/login", json={"actor_id": "OW-A1", "selected_vehicle": "V-A02"})
    assert login.status_code == 200 and login.json()["session_id"].startswith("s_")
    assert client.post("/api/test/reset", json={"actor_id": "OW-A1"}).status_code == 404


def test_root_without_web_dir_returns_notice_and_static_serves_files(scratch_dir):
    client, _ = _client(mode="production", web_dir=scratch_dir / "missing")
    assert client.get("/").status_code == 200 and "U2" in client.get("/").text
    assert client.get("/static/app.js").status_code == 404
    web = scratch_dir / "web"
    web.mkdir()
    (web / "index.html").write_text("<h1>chat</h1>", encoding="utf-8")
    (web / "app.js").write_text("console.log(1)", encoding="utf-8")
    client, _ = _client(mode="production", web_dir=web)
    assert "chat" in client.get("/").text
    assert client.get("/static/app.js").text == "console.log(1)"
    assert client.get("/static/../conftest.py").status_code == 404


def test_turn_trace_is_written_to_log(scratch_dir):
    client, _ = _client(log_dir=scratch_dir)
    sid = _reset(client, actor_id="OW-A1", selected_vehicle="V-A01")
    trace_id = client.post("/api/turn", json={"session_id": sid, "message": "胎压灯亮了"}).json()[
        "trace"
    ]["trace_id"]
    assert trace_id in (scratch_dir / "turns-20261203.jsonl").read_text(encoding="utf-8")


CONCURRENT = [
    (
        "OW-A1",
        "V-A01",
        "早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。",
        "symptom_code",
        "NO_START_LOW_12V",
    ),
    ("OW-A1", "V-A02", "胎压灯亮了，怎么回事？", "low_tire", "RL"),
    ("OW-A1", "V-A04", "仪表亮了个黄色发动机图案的灯，车还能开吗？", "symptom_code", "MIL_YELLOW"),
    ("OW-A2", "V-A03", "车启动不了，怎么办？", "reason", "CONSENT_REQUIRED"),
    ("OW-B1", "V-B01", "我的电瓶现在多少伏？", "battery_12v_v", 12.7),
]


@pytest.mark.parametrize("delay", [2.0])
def test_five_concurrent_sessions_do_not_cross_talk(delay):
    client, _ = _client(model=StubModel(delay_s=delay))
    with client:
        sessions = [
            client.post("/api/demo/login", json={"actor_id": a, "selected_vehicle": v}).json()[
                "session_id"
            ]
            for a, v, *_ in CONCURRENT
        ]

        def run(index):
            begin = time.monotonic()
            body = client.post(
                "/api/turn", json={"session_id": sessions[index], "message": CONCURRENT[index][2]}
            ).json()
            return body, time.monotonic() - begin

        begin = time.monotonic()
        with ThreadPoolExecutor(max_workers=5) as pool:
            outcomes = list(pool.map(run, range(5)))
        total = time.monotonic() - begin
    for (_, _, _, key, value), (body, elapsed) in zip(CONCURRENT, outcomes, strict=True):
        assert body["result"][key] == value
        assert elapsed <= 8.0
    assert total <= 8.0


def test_turn_response_trace_carries_status():
    """R-06：响应中的 trace 带本回合 status，与顶层 status 一致（NFR7.8）。"""
    client, _ = _client()
    sid = _reset(client, actor_id="OW-A1", selected_vehicle="V-A01")
    body = client.post("/api/turn", json={"session_id": sid, "message": "帮我叫救援。"}).json()
    assert body["status"] == "needs_input"
    assert body["trace"]["status"] == body["status"]
