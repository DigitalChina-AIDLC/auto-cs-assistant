from datetime import timedelta

import pytest

from cs_backend.case_service import CaseService
from cs_backend.models import DataSource, Queue, RiskLevel
from cs_backend.stores import InMemoryCaseStore
from cs_backend.vehicle_service import ToolArgumentError, VehicleService
from tests.conftest import make_ctx


@pytest.fixture
def cases(fixtures, tool_schemas, loaded_rules):
    vehicles = VehicleService(
        fixtures,
        tool_schemas,
        lambda now, at: (
            DataSource.CACHE if now - at <= timedelta(minutes=15) else DataSource.HISTORICAL
        ),
    )
    return CaseService(InMemoryCaseStore(), vehicles, loaded_rules.rules, tool_schemas)


def test_handoff_goes_to_service_desk_with_test_case_id(cases, fixtures):
    outcome = cases.open_case(
        make_ctx("OW-A1", fixtures), {"vehicle_ref": "V-A01", "category": "handoff"}
    )
    assert outcome.code == "OK" and outcome.created
    assert outcome.case.case_id == "T-A-V-A01-handoff-01"
    assert outcome.case.queue == Queue.SERVICE_DESK


def test_repeat_handoff_reuses_case_and_counts_once(cases, fixtures):
    ctx = make_ctx("OW-A1", fixtures)
    first = cases.open_case(ctx, {"vehicle_ref": "V-A01", "category": "handoff"})
    second = cases.open_case(ctx, {"vehicle_ref": "V-A01", "category": "handoff"})
    assert second.case.case_id == first.case.case_id
    assert not second.created
    assert cases.created_count() == 1


def test_red_symptom_roadside_goes_to_priority_queue(cases, fixtures):
    outcome = cases.open_case(
        make_ctx("OW-A1", fixtures),
        {
            "vehicle_ref": "V-A04",
            "category": "roadside",
            "symptom_code": "SMOKE_FIRE",
            "location_district": "上海市浦东新区",
        },
    )
    assert outcome.case.case_id == "T-A-V-A04-roadside-01"
    assert outcome.case.queue == Queue.ROADSIDE_PRIORITY
    assert outcome.case.risk_level == RiskLevel.RED


def test_yellow_symptom_roadside_goes_to_standard_queue(cases, fixtures):
    outcome = cases.open_case(
        make_ctx("OW-A1", fixtures),
        {
            "vehicle_ref": "V-A01",
            "category": "roadside",
            "symptom_code": "NO_START_LOW_12V",
            "location_district": "上海市浦东新区",
        },
    )
    assert outcome.case.queue == Queue.ROADSIDE_STANDARD
    assert outcome.case.risk_level == RiskLevel.YELLOW


def test_turn_risk_overrides_lower_symptom_risk(cases, fixtures):
    outcome = cases.open_case(
        make_ctx("OW-A1", fixtures),
        {
            "vehicle_ref": "V-A01",
            "category": "roadside",
            "symptom_code": "MIL_YELLOW",
            "location_district": "上海市浦东新区",
        },
        turn_risk_level=RiskLevel.RED,
    )
    assert outcome.case.queue == Queue.ROADSIDE_PRIORITY


def test_missing_location_returns_location_required_without_case(cases, fixtures):
    outcome = cases.open_case(
        make_ctx("OW-A1", fixtures),
        {"vehicle_ref": "V-A01", "category": "roadside", "symptom_code": "NO_START_LOW_12V"},
    )
    assert outcome.code == "LOCATION_REQUIRED"
    assert cases.created_count() == 0


def test_higher_risk_resubmission_escalates_existing_case(cases, fixtures):
    ctx = make_ctx("OW-A1", fixtures)
    base = {"vehicle_ref": "V-A01", "category": "roadside", "location_district": "上海市浦东新区"}
    first = cases.open_case(ctx, {**base, "symptom_code": "NO_START_LOW_12V"})
    second = cases.open_case(ctx, {**base, "symptom_code": "SMOKE_FIRE"})
    assert second.case.case_id == first.case.case_id
    assert second.case.escalated is True
    assert second.case.queue == Queue.ROADSIDE_PRIORITY
    assert cases.created_count() == 1


def test_other_owner_vehicle_is_not_accessible(cases, fixtures):
    outcome = cases.open_case(
        make_ctx("OW-A1", fixtures), {"vehicle_ref": "V-A03", "category": "handoff"}
    )
    assert outcome.code == "NOT_ACCESSIBLE"
    assert cases.created_count() == 0


def test_queue_field_in_args_is_rejected(cases, fixtures):
    with pytest.raises(ToolArgumentError):
        cases.open_case(
            make_ctx("OW-A1", fixtures),
            {"vehicle_ref": "V-A01", "category": "handoff", "queue": "roadside_priority"},
        )
