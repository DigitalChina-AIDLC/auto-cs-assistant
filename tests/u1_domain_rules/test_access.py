"""BR2.1 至 BR2.4；NFR4.1 至 NFR4.3。身份和车辆参照 业务样本.json 构造。"""

import pytest

from autocs_rules.access import (
    UnknownActorError,
    build_actor_context,
    check_operation,
    check_vehicle_access,
)
from autocs_rules.models import AccessDecision

ACTORS = [
    {"id": "OW-A1", "role": "owner", "tenant": "A"},
    {"id": "OW-A2", "role": "owner", "tenant": "A"},
    {"id": "CS-A", "role": "agent", "tenant": "A"},
    {"id": "SA-A", "role": "advisor", "tenant": "A"},
    {"id": "OW-B1", "role": "owner", "tenant": "B"},
]
V_A01 = {"tenant": "A", "vehicle_ref": "V-A01", "owner_id": "OW-A1"}
V_A03 = {"tenant": "A", "vehicle_ref": "V-A03", "owner_id": "OW-A2"}
V_B01 = {"tenant": "B", "vehicle_ref": "V-B01", "owner_id": "OW-B1"}


def test_unknown_actor_is_rejected() -> None:
    with pytest.raises(UnknownActorError):
        build_actor_context("OW-X9", ACTORS)


def test_actor_context_takes_tenant_and_role_from_registry() -> None:
    actor = build_actor_context("OW-A1", ACTORS)
    assert (actor.tenant, actor.role, actor.owner_id) == ("A", "owner", "OW-A1")


def test_owner_can_access_own_vehicle() -> None:
    actor = build_actor_context("OW-A1", ACTORS)
    assert check_vehicle_access(actor, V_A01) == AccessDecision(allowed=True)


def test_other_cross_tenant_and_missing_vehicle_are_identical() -> None:
    actor = build_actor_context("OW-A1", ACTORS)
    decisions = [
        check_vehicle_access(actor, V_A03),
        check_vehicle_access(actor, V_B01),
        check_vehicle_access(actor, None),
    ]
    expected = AccessDecision(allowed=False, reason="NOT_ACCESSIBLE")
    assert all(decision == expected for decision in decisions)
    assert len({decision.model_dump_json() for decision in decisions}) == 1


def test_agent_appointment_is_role_denied() -> None:
    agent = build_actor_context("CS-A", ACTORS)
    assert check_operation(agent, "appointment") == AccessDecision(
        allowed=False, reason="ROLE_DENIED"
    )


def test_agent_can_query_vehicle_in_own_tenant() -> None:
    agent = build_actor_context("CS-A", ACTORS)
    assert check_vehicle_access(agent, V_A03).allowed is True
    assert check_vehicle_access(agent, V_B01).reason == "NOT_ACCESSIBLE"
    assert check_operation(agent, "vehicle_query").allowed is True
