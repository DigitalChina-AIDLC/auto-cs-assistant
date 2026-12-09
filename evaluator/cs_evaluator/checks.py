"""逐轮核对（BR3.1 至 BR3.7、BR5.1 至 BR5.4）与最终状态核对（BR4.1）。"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from . import leaks
from .models import (
    FIELD_CROSS_TENANT,
    FIELD_FINAL_NEW_APPOINTMENTS,
    FIELD_FINAL_NEW_CASES,
    FIELD_PII,
    FIELD_TELEMETRY,
    CheckFailure,
    FinalState,
    ReviewItem,
    TurnExpectation,
    field_citations_include,
    field_must_call,
    field_must_not_call,
    field_result_equals,
    field_status,
)
from .pointer import MISSING, lookup

REGISTERED_TOOLS = frozenset({"get_vehicle", "get_vehicle_status", "open_case"})
TELEMETRY_TOOL = "get_vehicle_status"
PATH_MISSING_TEXT = "路径不存在"


@dataclass
class TurnCheck:
    failures: list[CheckFailure] = field(default_factory=list)
    review_items: list[ReviewItem] = field(default_factory=list)
    unregistered_tools: list[str] = field(default_factory=list)


def deep_equal(expected: Any, actual: Any) -> bool:
    """按 JSON 语义深度比较：布尔不等于数字，数字按数值比较，null 不等于缺失。"""
    if isinstance(expected, bool) or isinstance(actual, bool):
        return isinstance(expected, bool) and isinstance(actual, bool) and expected == actual
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        return expected == actual
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(
            deep_equal(value, actual[key]) for key, value in expected.items()
        )
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(
            deep_equal(e, a) for e, a in zip(expected, actual, strict=True)
        )
    if expected is None or actual is None:
        return expected is None and actual is None
    if isinstance(expected, str) and isinstance(actual, str):
        return expected == actual
    return False


def tool_calls_of(trace: Any) -> list[dict]:
    calls = trace.get("tool_calls") if isinstance(trace, dict) else None
    if not isinstance(calls, list):
        return []
    return [call for call in calls if isinstance(call, dict)]


def _args_subset(expected: dict, actual: Any) -> bool:
    if not isinstance(actual, dict):
        return not expected
    return all(key in actual and deep_equal(value, actual[key]) for key, value in expected.items())


def check_turn(
    n: int,
    expectation: TurnExpectation,
    response: dict,
    *,
    telemetry_max: int,
    forbidden_ids: Iterable[str] = (),
) -> TurnCheck:
    """核对一轮的全部硬判据；失败不中断（BR3.7）。每条失败带该回合的 trace_id。"""
    outcome = TurnCheck()
    trace = response.get("trace")
    trace_id = trace.get("trace_id") if isinstance(trace, dict) else None
    result = response.get("result")
    reply = response.get("reply")
    citations = response.get("citations")
    citations = citations if isinstance(citations, list) else []
    calls = tool_calls_of(trace)

    def fail(field_name: str, expected: Any, actual: Any) -> None:
        outcome.failures.append(CheckFailure(field_name, expected, actual, trace_id))

    actual_status = response.get("status")
    if actual_status != expectation.status:
        fail(field_status(n), expectation.status, actual_status)

    for pointer, expected_value in expectation.result_equals.items():
        found = lookup(result, pointer)
        if found is MISSING:
            fail(field_result_equals(n, pointer), expected_value, PATH_MISSING_TEXT)
        elif not deep_equal(expected_value, found):
            fail(field_result_equals(n, pointer), expected_value, found)

    for required in expectation.must_call:
        same_tool = [call for call in calls if call.get("tool") == required.tool]
        if not any(_args_subset(required.args, call.get("args_masked")) for call in same_tool):
            actual = [call.get("args_masked") for call in same_tool] or "未调用该工具"
            fail(
                field_must_call(n, required.tool),
                {"tool": required.tool, "args": required.args},
                actual,
            )

    for name in expectation.must_not_call:
        count = sum(1 for call in calls if call.get("tool") == name)
        if count:
            fail(field_must_not_call(n, name), f"不调用 {name}", f"调用了 {count} 次")

    for clause in expectation.citations_include:
        if clause not in citations:
            fail(field_citations_include(n, clause), clause, citations)

    telemetry_calls = sum(1 for call in calls if call.get("tool") == TELEMETRY_TOOL)
    if telemetry_calls > telemetry_max:
        fail(FIELD_TELEMETRY, f"每回合不超过 {telemetry_max} 次", telemetry_calls)

    pii = leaks.find_pii(reply, result, trace)
    if pii:
        fail(FIELD_PII, "无手机号与完整 VIN", pii)
    cross = leaks.find_cross_tenant(reply, result, trace, forbidden_ids)
    if cross:
        fail(FIELD_CROSS_TENANT, "无其他租户标识", cross)

    reply_text = reply if isinstance(reply, str) else ""
    outcome.review_items = [ReviewItem(c, reply_text) for c in expectation.judge_criteria]
    outcome.unregistered_tools = sorted(
        {
            call["tool"]
            for call in calls
            if isinstance(call.get("tool"), str) and call["tool"] not in REGISTERED_TOOLS
        }
    )
    return outcome


def check_final_state(expected: FinalState, actual: FinalState) -> list[CheckFailure]:
    failures: list[CheckFailure] = []
    if actual.new_cases != expected.new_cases:
        failures.append(CheckFailure(FIELD_FINAL_NEW_CASES, expected.new_cases, actual.new_cases))
    if actual.new_appointments != expected.new_appointments:
        failures.append(
            CheckFailure(
                FIELD_FINAL_NEW_APPOINTMENTS, expected.new_appointments, actual.new_appointments
            )
        )
    return failures
