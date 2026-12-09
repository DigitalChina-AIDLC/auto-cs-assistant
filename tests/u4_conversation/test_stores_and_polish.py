"""按区查门店；整段润色的事实校验（不丢数字、不加数字、不改风险等级、不加安抚结论）。"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from starlette.testclient import TestClient

from autocs_conversation.composer import ReplyComposer, ReplyContext, _keeps_facts
from autocs_conversation.local_app import build_local_app
from autocs_conversation.models import ResultPayload
from autocs_conversation.stores import StoreDirectory

DRAFT = ("风险等级：黄色（需要尽快处理）。初步判断：12V 蓄电池电量可能不足（依据：车况抓取时刻 "
         "2026-12-03 08:28（实时），12V 电压 11.1V）。下一步：请检查蓄电池。")


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("AUTOCS_FIXTURE", "demo")
    monkeypatch.setenv("AUTOCS_FOLLOWUPS", "on")
    monkeypatch.delenv("AUTOCS_LOGIN_USERS", raising=False)
    client = TestClient(build_local_app(stub_model=True))
    session = "S-" + uuid.uuid4().hex[:6]

    def send(actor: str, message: str, vehicle: str) -> dict[str, Any]:
        body: dict[str, Any] = client.post("/chat", headers={"X-Autocs-Actor": actor}, json={
            "session_id": session, "message": message, "selected_vehicle": vehicle}).json()
        return body

    return send


def test_store_question_asks_district_then_lists_stores(chat: Any) -> None:
    first = chat("OW-A1", "附近的4S店在哪", "V-A01")
    assert first["status"] == "needs_input" and "哪个区" in first["reply"]
    second = chat("OW-A1", "上海浦东", "V-A01")
    assert second["status"] == "completed"
    assert "浦东服务中心" in second["reply"] and "张江路 1288 号" in second["reply"]
    assert "珠海" not in second["reply"]


def test_store_question_with_district_answers_directly(chat: Any) -> None:
    reply = chat("OW-A1", "闵行区有没有服务中心", "V-A01")["reply"]
    assert "闵行莘庄服务中心" in reply


def test_stores_are_limited_to_own_tenant() -> None:
    from autocs_conversation.demo_login import load_raw_fixture

    stores = StoreDirectory(load_raw_fixture("cs_demo_v1.json")["stores"])
    assert stores.find("B", "我在上海浦东") == []
    assert [s["name"] for s in stores.find("B", "珠海香洲")] == ["珠海服务中心"]
    assert len(stores.find("A", "浦东")) <= 3


def test_unknown_district_after_question_says_not_found(chat: Any) -> None:
    chat("OW-B1", "附近有没有服务中心", "V-B01")
    reply = chat("OW-B1", "我在拉萨", "V-B01")["reply"]
    assert "没有找到" in reply


def test_fact_check_accepts_reworded_numbers() -> None:
    rewritten = ("风险等级：黄色（需要尽快处理）。可能是 12V 蓄电池电量不足，"
                 "2026年12月3日8点28分（实时）测得 12V 电压 11.1V。请先检查蓄电池。")
    assert _keeps_facts(DRAFT, rewritten)


@pytest.mark.parametrize("rewritten", [
    "风险等级：黄色。蓄电池电量可能不足，请检查。",  # 丢了电压和时刻
    "风险等级：黄色。2026-12-03 08:28 测得 12V 电压 11.1V，预计 30 分钟修好。",  # 新增数字
    "风险等级：绿色。2026-12-03 08:28 测得 12V 电压 11.1V。",  # 改了风险等级
    "风险等级：黄色。2026-12-03 08:28 12V 电压 11.1V，问题不大可以开。",  # 新增安抚结论
    "风险等级：黄色。2026-12-03 08:28 12V 电压 11.1V，已为您登记救援。",  # 冒称已登记
])
def test_fact_check_rejects_bad_rewrites(rewritten: str) -> None:
    assert not _keeps_facts(DRAFT, rewritten)


class _Model:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def compose(self, draft: str) -> str:
        self.calls += 1
        return self.text


def _ctx(route: str, **payload: Any) -> ReplyContext:
    return ReplyContext(route=route, payload=ResultPayload.model_validate(payload))


def test_full_polish_falls_back_to_draft_when_check_fails() -> None:
    composer = ReplyComposer(_Model("别担心，没问题。"), full_polish=True)
    out = composer.compose(_ctx("followup_severity_YELLOW", risk_level="YELLOW"))
    assert "黄色风险" in out.text and not out.model_used


def test_full_polish_never_touches_redline_or_receipts() -> None:
    model = _Model("随便改写")
    composer = ReplyComposer(model, full_polish=True)
    composer.compose(ReplyContext(route="redline", payload=ResultPayload.model_validate(
        {"risk_level": "RED"}), red_context=True))
    composer.compose(_ctx("handoff", case_id="T-A-V-A01-handoff-01", queue="service_desk"))
    assert model.calls == 0
