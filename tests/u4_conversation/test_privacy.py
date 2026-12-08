"""privacy.py：模型输入脱敏（NFR3.1）和区县提取（BR5.3）。"""

from __future__ import annotations

import pytest

from autocs_conversation.adapters.stub_model import RuleBasedIntentModel
from autocs_conversation.ports import GuardrailVerdict
from autocs_conversation.privacy import extract_district, mask_for_model

from .conftest import TEST_PHONE, TEST_VIN, Harness


def test_location_below_district_is_truncated() -> None:
    masked = mask_for_model("我在上海市浦东新区沪南公路边上，车坏了")
    assert "沪南公路" not in masked
    assert "上海市浦东新区" in masked


def test_phone_and_vin_are_replaced() -> None:
    masked = mask_for_model(f"我的手机 {TEST_PHONE}，车架号 {TEST_VIN}")
    assert TEST_PHONE not in masked
    assert TEST_VIN not in masked
    assert "CDEF" in masked  # VIN 只保留后 4 位


def test_extract_district_from_original_text() -> None:
    assert extract_district("好的，我在上海市浦东新区沪南公路边上") == "上海市浦东新区"
    assert extract_district("车停在路边") is None
    assert extract_district("我住在幸福小区") is None


LEAKS = [
    ("我在上海市浦东新区张江镇某某小区3栋，车打不着火", "某某小区", "上海市浦东新区张江镇"),
    ("我在浦东新区万达广场，仪表很暗", "万达广场", "浦东新区"),
    ("车停在海淀区中关村软件园，冒烟了", "中关村软件园", "海淀区"),
    ("我在上海市浦东新区沪南公路边上，仪表很暗", "沪南公路", "上海市浦东新区"),
]


@pytest.mark.parametrize(("message", "leak", "district"), LEAKS)
def test_sub_district_text_is_cut_and_symptom_stays(message: str, leak: str, district: str) -> None:
    masked = mask_for_model(message)
    assert leak not in masked and district in masked
    assert masked.split("，")[-1] == message.split("，")[-1]
    assert extract_district(message) is not None


@pytest.mark.parametrize(("message", "leak", "district"), LEAKS)
def test_model_and_guardrail_stubs_never_receive_sub_district(
    message: str, leak: str, district: str
) -> None:
    seen: list[str] = []

    class _Model(RuleBasedIntentModel):
        def interpret(self, masked_text: str, session_summary: str):  # type: ignore[no-untyped-def]
            seen.append(masked_text)
            return super().interpret(masked_text, session_summary)

    class _Guard:
        def check(self, text: str) -> GuardrailVerdict:
            seen.append(text)
            return GuardrailVerdict("pass")

    Harness(intent_model=_Model(), guardrail=_Guard()).ask("OW-A1", message, vehicle="V-A01")
    assert len(seen) >= 2
    assert all(leak not in text and district in text for text in seen)
