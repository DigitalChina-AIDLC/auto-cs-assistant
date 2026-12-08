"""models.py：ResultPayload 序列化（BR1.2）、IntentFrame 与 SafetySlots（BR3.3）。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from autocs_conversation.models import IntentFrame, ResultPayload, TurnResult


def test_result_payload_serializes_only_assigned_fields() -> None:
    payload = ResultPayload(risk_level="YELLOW", battery_12v_v=11.1)
    assert payload.model_dump(mode="json") == {"risk_level": "YELLOW", "battery_12v_v": 11.1}
    assert ResultPayload().model_dump(mode="json") == {}


def test_turn_result_has_exactly_five_fields() -> None:
    result = TurnResult(status="completed", result=ResultPayload(), reply="好的")
    assert set(result.to_dict()) == {"status", "result", "citations", "trace", "reply"}


def test_intent_frame_maps_one_to_one_to_safety_slots() -> None:
    frame = IntentFrame(
        intent="triage",
        lamp_color="yellow",
        lamp_icon="MIL",
        symptom_text="发动机灯亮",
        topic="lamp",
        no_start_branch=None,
        redline_suspected=True,
    )
    slots = frame.to_safety_slots()
    assert (slots.lamp_color, slots.lamp_icon, slots.topic) == ("yellow", "MIL", "lamp")
    assert slots.symptom_text == "发动机灯亮"
    assert slots.no_start_branch is None
    assert slots.redline_suspected is True


def test_intent_frame_rejects_fields_outside_schema() -> None:
    with pytest.raises(ValidationError):
        IntentFrame.model_validate({"intent": "triage", "tenant": "B"})
    with pytest.raises(ValidationError):
        IntentFrame.model_validate({"intent": "not_an_intent"})
