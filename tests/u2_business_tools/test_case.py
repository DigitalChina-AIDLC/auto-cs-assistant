"""工单服务与补发的测试：BR4.1 至 BR4.7，FR2.4、FR6.1 至 FR6.4。"""

from __future__ import annotations

from typing import Any

import pytest

from autocs_tools.aws_adapters import case_to_item
from autocs_tools.fixture import FixtureRun
from autocs_tools.models import ToolFailure
from autocs_tools.resend import resend_pending
from autocs_tools.services.case import CaseService, OpenCaseRequest

from .conftest import ContextFactory


def _request(**values: Any) -> OpenCaseRequest:
    return OpenCaseRequest.model_validate({"vehicle_ref": "V-A01", **values})


def test_core17_repeated_handoff_reuses_case(
    run: FixtureRun, case_service: CaseService, make_context: ContextFactory
) -> None:
    first = case_service.open_case(make_context(), _request(category="handoff"))
    second = case_service.open_case(
        make_context(turn_id="turn-2"), _request(category="handoff")
    )
    assert first.case_id == second.case_id == "T-A-V-A01-handoff-01"
    assert (first.reused, second.reused) == (False, True)
    assert first.queue == "service_desk"
    assert len(run.new_cases()) == 1


def test_core06_smoke_fire_goes_to_priority_with_district_only(
    run: FixtureRun, case_service: CaseService, make_context: ContextFactory
) -> None:
    receipt = case_service.open_case(
        make_context(),
        _request(
            vehicle_ref="V-A04",
            category="roadside",
            symptom_code="SMOKE_FIRE",
            location_district="上海市浦东新区沪南公路边上",
        ),
    )
    assert receipt.case_id == "T-A-V-A04-roadside-01"
    assert (receipt.queue, receipt.risk_level) == ("roadside_priority", "RED")
    assert run.new_cases()[0].location_district == "上海市浦东新区"
    assert set(receipt.model_dump(exclude_none=True)) == {
        "case_id",
        "queue",
        "risk_level",
        "escalated",
        "reused",
    }


def test_core18_low_12v_goes_to_standard_yellow(
    case_service: CaseService, make_context: ContextFactory
) -> None:
    receipt = case_service.open_case(
        make_context(),
        _request(
            category="roadside",
            symptom_code="NO_START_LOW_12V",
            location_district="上海市浦东新区",
        ),
    )
    assert (receipt.queue, receipt.risk_level) == ("roadside_standard", "YELLOW")


def test_core19_roadside_without_location_is_rejected(
    run: FixtureRun, case_service: CaseService, make_context: ContextFactory
) -> None:
    with pytest.raises(ToolFailure) as caught:
        case_service.open_case(
            make_context(), _request(category="roadside", symptom_code="NO_START_LOW_12V")
        )
    assert caught.value.error.code == "LOCATION_REQUIRED"
    assert run.new_cases() == []


def test_other_symptom_with_red_floor_goes_to_priority(
    case_service: CaseService, make_context: ContextFactory
) -> None:
    receipt = case_service.open_case(
        make_context(risk_floor="RED"),
        _request(category="roadside", symptom_code="OTHER", location_district="上海市浦东新区"),
    )
    assert (receipt.queue, receipt.risk_level) == ("roadside_priority", "RED")


def test_higher_risk_escalates_the_same_case(
    run: FixtureRun, case_service: CaseService, make_context: ContextFactory
) -> None:
    location = {"category": "roadside", "location_district": "上海市浦东新区"}
    yellow = _request(symptom_code="NO_START_LOW_12V", **location)
    red = _request(symptom_code="SMOKE_FIRE", **location)
    first = case_service.open_case(make_context(), yellow)
    second = case_service.open_case(make_context(), red)
    assert second.case_id == first.case_id and second.reused is True
    assert (second.escalated, second.risk_level, second.queue) == (True, "RED", "roadside_priority")
    events = [message.dedup_key for _, message in run.queue.messages]
    assert events == [f"{first.case_id}#created", f"{first.case_id}#escalated#RED"]
    assert len(run.new_cases()) == 1


def test_queue_failure_keeps_case_and_resend_clears_flag(
    run: FixtureRun, case_service: CaseService, make_context: ContextFactory
) -> None:
    run.queue.available = False
    receipt = case_service.open_case(make_context(), _request(category="handoff"))
    assert receipt.notify_error == "QUEUE_UNAVAILABLE"
    stored = run.new_cases()[0]
    assert stored.notify_pending is True and run.queue.messages == []
    run.queue.available = True
    records = [
        {"eventName": "INSERT", "dynamodb": {"NewImage": case_to_item(stored)}},
        {"eventName": "REMOVE", "dynamodb": {}},
    ]
    assert resend_pending(records, run.queue, run.cases) == 1
    assert run.new_cases()[0].notify_pending is False
    assert run.queue.messages[0][1].dedup_key == f"{stored.case_id}#created"
    assert resend_pending(records, run.queue, run.cases) == 0  # 标志已清除，不再重复发送


def test_queue_message_has_no_phone_vin_or_raw_location(
    run: FixtureRun, case_service: CaseService, make_context: ContextFactory
) -> None:
    case_service.open_case(
        make_context(),
        _request(
            vehicle_ref="V-A04",
            category="roadside",
            symptom_code="SMOKE_FIRE",
            location_district="上海市浦东新区沪南公路边上",
            steps_tried=["已拨打 13812345678", "车架号 LSVAB2CD3EF456789"],
        ),
    )
    body = run.queue.messages[0][1].model_dump_json()
    assert "13812345678" not in body
    assert "LSVAB2CD3EF456789" not in body
    assert "沪南公路" not in body
    assert "上海市浦东新区" in body
