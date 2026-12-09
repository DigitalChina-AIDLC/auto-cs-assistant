from datetime import timedelta

from cs_backend.clock import DEFAULT_NOW
from cs_backend.models import Case, CaseCategory, ConversationSession, Queue, Role
from cs_backend.stores import (
    InMemoryCaseStore,
    InMemorySessionStore,
    is_valid_session_id,
    new_session_id,
    session_expiry,
)


def _session(session_id: str) -> ConversationSession:
    return ConversationSession(
        session_id=session_id,
        tenant_id="A",
        actor_id="OW-A1",
        role=Role.OWNER,
        expires_at=session_expiry(DEFAULT_NOW),
    )


def test_session_expires_after_30_idle_minutes():
    store = InMemorySessionStore()
    sid = new_session_id()
    store.create(_session(sid))
    assert store.get(sid, DEFAULT_NOW + timedelta(minutes=29)) is not None
    assert store.get(sid, DEFAULT_NOW + timedelta(minutes=30)) is None
    assert store.get(sid, DEFAULT_NOW) is None


def test_session_get_returns_copy():
    store = InMemorySessionStore()
    sid = new_session_id()
    store.create(_session(sid))
    copy = store.get(sid, DEFAULT_NOW)
    copy.symptom_code = "TPMS_LOW"
    assert store.get(sid, DEFAULT_NOW).symptom_code is None


def test_session_id_format():
    sid = new_session_id()
    assert is_valid_session_id(sid)
    assert not is_valid_session_id("abc")


def _case(tenant: str) -> Case:
    return Case(
        case_id=f"T-{tenant}-V-X01-handoff-01",
        tenant_id=tenant,
        vehicle_ref="V-X01",
        category=CaseCategory.HANDOFF,
        queue=Queue.SERVICE_DESK,
        created_at=DEFAULT_NOW,
    )


def test_open_case_key_is_isolated_by_tenant():
    store = InMemoryCaseStore()
    store.insert(_case("A"))
    assert store.find_open("A", "V-X01", CaseCategory.HANDOFF) is not None
    assert store.find_open("B", "V-X01", CaseCategory.HANDOFF) is None
    store.insert(_case("B"))
    assert store.created_count() == 2
    store.clear()
    assert store.created_count() == 0
