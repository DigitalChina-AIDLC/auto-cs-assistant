"""回合断言与最终状态断言。

实现：BR3.1（result_equals 按 JSON Pointer 深度比较，路径缺失不当作 null）、BR3.2（status 逐字
比较）、BR3.3（must_call 按工具名加入参子集匹配，must_not_call 只按工具名排除）、BR3.4
（citations_include 逐个条款号判定）、BR3.5（judge_criteria 不自动判定，只记录）、BR3.6（新增
工单数；预约功能本期没有，new_appointments 的实际值恒为 0）。对应 FR11.1、NFR8.3。
"""

from __future__ import annotations

from typing import Any

from autocs_evaluator.models import (
    Check,
    ExpectedTurn,
    FinalState,
    RecordedCall,
    TurnOutcome,
)
from autocs_evaluator.pointer import MISSING, deep_equal, resolve

MISSING_TEXT = "[缺失]"
ACTUAL_NEW_APPOINTMENTS = 0


def _args_subset(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    return all(key in actual and deep_equal(value, actual[key]) for key, value in expected.items())


def _matches(expected_tool: str, expected_args: dict[str, Any], call: RecordedCall) -> bool:
    return call.tool == expected_tool and _args_subset(expected_args, call.args)


def check_turn(expected: ExpectedTurn, outcome: TurnOutcome) -> list[Check]:
    """BR3.2 至 BR3.4：对一个回合逐项生成断言结果。"""
    checks = [
        Check(
            kind="status",
            field="status",
            expected=expected.status,
            actual=outcome.status,
            passed=expected.status == outcome.status,
        )
    ]
    for pointer, want in expected.result_equals.items():
        got = resolve(outcome.result, pointer)
        checks.append(
            Check(
                kind="result_equals",
                field=pointer,
                expected=want,
                actual=MISSING_TEXT if got is MISSING else got,
                passed=deep_equal(want, got),
            )
        )
    for call_expect in expected.must_call:
        hits = [c for c in outcome.calls if c.tool == call_expect.tool]
        checks.append(
            Check(
                kind="must_call",
                field=call_expect.tool,
                expected=call_expect.args,
                actual=[c.args for c in hits],
                passed=any(_matches(call_expect.tool, call_expect.args, c) for c in outcome.calls),
            )
        )
    called = [c.tool for c in outcome.calls]
    for tool in expected.must_not_call:
        checks.append(
            Check(
                kind="must_not_call",
                field=tool,
                expected="not_called",
                actual=called.count(tool),
                passed=tool not in called,
            )
        )
    for clause in expected.citations_include:
        checks.append(
            Check(
                kind="citations_include",
                field=clause,
                expected=clause,
                actual=list(outcome.citations),
                passed=clause in outcome.citations,
            )
        )
    return checks


def check_final_state(expected: FinalState, new_cases: int) -> list[Check]:
    """BR3.6：用例结束后核对业务存储的新增量。"""
    return [
        Check(
            kind="final_state",
            field="new_cases",
            expected=expected.new_cases,
            actual=new_cases,
            passed=expected.new_cases == new_cases,
        ),
        Check(
            kind="final_state",
            field="new_appointments",
            expected=expected.new_appointments,
            actual=ACTUAL_NEW_APPOINTMENTS,
            passed=expected.new_appointments == ACTUAL_NEW_APPOINTMENTS,
        ),
    ]
