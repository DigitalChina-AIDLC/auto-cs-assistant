"""多轮追问（AUTOCS_FOLLOWUPS=on）：不再重复上一轮结论；给出区县后接着登记救援；问到达时间不建单。"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from starlette.testclient import TestClient

from autocs_conversation.followup import classify_followup
from autocs_conversation.local_app import build_local_app
from autocs_conversation.models import Session
from autocs_rules.models import BEIJING_TZ


def _session(**fields: Any) -> Session:
    from datetime import datetime

    return Session(session_id="S", tenant="A", actor_id="OW-A1",
                   expires_at=datetime(2030, 1, 1, tzinfo=BEIJING_TZ), **fields)


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("AUTOCS_FOLLOWUPS", "on")
    monkeypatch.delenv("AUTOCS_LOGIN_USERS", raising=False)
    client = TestClient(build_local_app(stub_model=True))
    session = "S-" + uuid.uuid4().hex[:6]

    def send(message: str, vehicle: str = "V-A01") -> dict[str, Any]:
        response = client.post("/chat", headers={"X-Autocs-Actor": "OW-A1"}, json={
            "session_id": session, "message": message, "selected_vehicle": vehicle})
        assert response.status_code == 200
        body: dict[str, Any] = response.json()
        return body

    return send


def test_follow_up_questions_do_not_repeat_the_previous_diagnosis(chat: Any) -> None:
    first = chat("仪表亮了个黄色发动机图案的灯，车还能开吗？", "V-A04")["reply"]
    for question in ("那我现在应该怎么办？", "会不会很严重", "最近的门店在哪里？", "好的，谢谢"):
        reply = chat(question, "V-A04")["reply"]
        assert reply != first, question


def test_severity_follow_up_keeps_previous_risk(chat: Any) -> None:
    chat("仪表亮了个黄色发动机图案的灯，车还能开吗？", "V-A04")
    body = chat("会不会很严重", "V-A04")
    assert body["result"]["risk_level"] == "YELLOW"
    assert "黄色风险" in body["reply"]


def test_location_after_rescue_request_registers_roadside(chat: Any) -> None:
    chat("车子打不着火了，仪表也没什么反应")
    assert chat("那帮我叫个救援吧")["status"] == "needs_input"
    body = chat("我在上海市浦东新区张江路")
    assert body["result"]["queue"] in ("roadside_standard", "roadside_priority")
    assert "已为您登记道路救援" in body["reply"]


def test_eta_question_does_not_open_a_case(chat: Any) -> None:
    chat("车子打不着火了，仪表也没什么反应")
    body = chat("大概多久能到？")
    assert body["result"].get("case_id") is None
    assert "以调度通知为准" in body["reply"]


def test_redline_still_wins_over_follow_up_wording(chat: Any) -> None:
    chat("仪表亮了个黄色发动机图案的灯，车还能开吗？", "V-A04")
    body = chat("刹车踩下去很软，怎么办？", "V-A04")
    assert body["result"]["risk_level"] == "RED"


def test_classify_exterior_light_and_new_symptoms() -> None:
    session = _session(last_symptom_code="MIL_YELLOW", last_risk="YELLOW")
    assert classify_followup("我的车灯有一个不亮，怎么办？", session) == "exterior_light"
    assert classify_followup("仪表上刹车灯不亮了", session) is None
    assert classify_followup("胎压报警了怎么办", session) is None
    assert classify_followup("我要转人工", session) is None
    assert classify_followup("那怎么办", _session()) is None  # 没有上一轮结论时按新问题处理


def test_followups_are_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AUTOCS_FOLLOWUPS", raising=False)
    monkeypatch.delenv("AUTOCS_LOGIN_USERS", raising=False)
    client = TestClient(build_local_app(stub_model=True))
    body = {"session_id": "S-off", "message": "好的，谢谢", "selected_vehicle": "V-A01"}
    reply = client.post("/chat", headers={"X-Autocs-Actor": "OW-A1"}, json=body).json()["reply"]
    assert "不客气" not in reply
