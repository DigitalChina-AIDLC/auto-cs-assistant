"""SessionMemory：BR1.3、BR7.1、BR7.2、NFR3.3，FR8。"""

from __future__ import annotations

from datetime import timedelta

from autocs_conversation.models import Session
from autocs_conversation.session import SessionMemory

from .conftest import FIXTURE_NOW, TEST_PHONE, Harness


def _saved(harness: Harness, session_id: str = "S1") -> Session:
    session = harness.sessions.load("A", "OW-A1", session_id, FIXTURE_NOW)
    assert session is not None
    return session


def test_changing_app_vehicle_clears_slots_and_pending_offer() -> None:
    harness = Harness()
    harness.ask("OW-A1", "车冒烟了", vehicle="V-A01")
    before = _saved(harness)
    assert before.pending_offer == "ROADSIDE_OFFERED" and before.last_risk == "RED"
    harness.ask("OW-A1", "你好", vehicle="V-A02")
    after = _saved(harness)
    assert after.current_vehicle_ref == "V-A02"
    assert after.pending_offer is None and after.last_risk is None
    assert after.last_symptom_code is None


def test_vehicle_named_in_message_does_not_clear_session() -> None:
    harness = Harness()
    harness.ask("OW-A1", "仪表上亮了个灯", vehicle="V-A01")
    harness.ask("OW-A1", "顺便问下 V-A02 的车子无法启动", vehicle="V-A01")
    after = _saved(harness)
    assert after.current_vehicle_ref == "V-A01"
    assert after.clarify_turns == 1  # 点名其他车辆不清空会话


def test_memory_clears_only_vehicle_related_fields() -> None:
    harness = Harness()
    memory = SessionMemory(harness.sessions)
    session, _ = memory.open("A", "OW-A1", "S9", "V-A01", FIXTURE_NOW)
    session.steps_tried = ["重启车辆"]
    memory.save(session, FIXTURE_NOW)
    reopened, cleared = memory.open("A", "OW-A1", "S9", "V-A02", FIXTURE_NOW)
    assert cleared and reopened.steps_tried == [] and reopened.actor_id == "OW-A1"


def test_session_expires_after_30_minutes_idle() -> None:
    harness = Harness()
    harness.ask("OW-A1", "车冒烟了", vehicle="V-A01")
    later = FIXTURE_NOW + timedelta(minutes=31)
    out = harness.ask("OW-A1", "好的请登记救援，我在上海市浦东新区", vehicle="V-A01", now=later)
    assert out.result.case_id is not None  # 救援词由代码判定，不依赖已过期的 pending_offer
    assert harness.sessions.load("A", "OW-A1", "S1", FIXTURE_NOW + timedelta(minutes=62)) is None


def test_repeat_problem_within_90_days_suggests_inspection() -> None:
    harness = Harness()
    earlier = FIXTURE_NOW - timedelta(days=30)
    harness.ask(
        "OW-A1",
        "车子无法启动，仪表很暗，请安排救援，我在上海市浦东新区",
        vehicle="V-A01",
        session="S-OLD",
        now=earlier,
    )
    harness.client.reset(None, FIXTURE_NOW)
    out = harness.ask("OW-A1", "车子无法启动，仪表很暗", vehicle="V-A01", session="S-NEW")
    assert "近期出现过同类问题，建议到店检测" in out.reply


def test_old_facts_and_phone_are_not_kept() -> None:
    harness = Harness()
    old = FIXTURE_NOW - timedelta(days=120)
    harness.ask(
        "OW-A1",
        f"车子无法启动，仪表很暗，请安排救援，我在上海市浦东新区，电话 {TEST_PHONE}",
        vehicle="V-A01",
        session="S-OLD",
        now=old,
    )
    harness.client.reset(None, FIXTURE_NOW)
    out = harness.ask("OW-A1", "车子无法启动，仪表很暗", vehicle="V-A01", session="S-NEW")
    assert "近期出现过同类问题" not in out.reply  # 超过 90 天
    assert TEST_PHONE not in harness.sessions.raw_dump()
