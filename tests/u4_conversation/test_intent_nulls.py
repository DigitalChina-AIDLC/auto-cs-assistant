"""IntentFrame：模型对列表和布尔字段输出 null 时按默认值处理（Nova 实测会这样输出）。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from autocs_conversation.models import IntentFrame


def test_null_steps_tried_becomes_empty_list() -> None:
    frame = IntentFrame.model_validate({"intent": "triage", "topic": "tire", "steps_tried": None})
    assert frame.steps_tried == []


def test_null_booleans_become_false() -> None:
    frame = IntentFrame.model_validate(
        {"intent": "triage", "redline_suspected": None, "has_location": None}
    )
    assert frame.redline_suspected is False and frame.has_location is False


def test_invalid_values_are_still_rejected() -> None:
    with pytest.raises(ValidationError):
        IntentFrame.model_validate({"intent": "triage", "topic": "weather"})
    with pytest.raises(ValidationError):
        IntentFrame.model_validate({"intent": "triage", "steps_tried": "重启过"})
