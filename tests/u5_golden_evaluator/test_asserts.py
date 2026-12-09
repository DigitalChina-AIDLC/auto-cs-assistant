"""BR3.2 至 BR3.6：status、result_equals、must_call、must_not_call、citations、final_state。"""

from __future__ import annotations

from typing import Any

from autocs_evaluator.asserts import check_final_state, check_turn
from autocs_evaluator.models import ExpectedTurn, FinalState, RecordedCall, TurnOutcome


def outcome(
    result: dict[str, Any] | None = None,
    calls: list[tuple[str, dict[str, Any]]] | None = None,
    citations: list[str] | None = None,
    status: str = "completed",
) -> TurnOutcome:
    return TurnOutcome(
        turn_index=1,
        input_text="x",
        status=status,
        result=result or {},
        citations=citations or [],
        reply="r",
        trace=[],
        calls=[
            RecordedCall(turn_index=1, tool=tool, args=args, result_code="OK")
            for tool, args in (calls or [])
        ],
        latency_ms=1,
    )


def expected(**fields: Any) -> ExpectedTurn:
    return ExpectedTurn.model_validate({"status": "completed", **fields})


def failed(checks: list[Any]) -> list[str]:
    return [c.field for c in checks if not c.passed]


def test_result_equals_pass_and_fail_including_missing() -> None:
    exp = expected(result_equals={"/risk_level": "RED", "/queue": None, "/case_id": "C1"})
    got = check_turn(exp, outcome({"risk_level": "RED", "case_id": "C2"}))
    assert failed(got) == ["/queue", "/case_id"]
    queue = next(c for c in got if c.field == "/queue")
    assert queue.actual == "[缺失]"
    assert (
        failed(
            check_turn(
                expected(result_equals={"/risk_level": "RED"}), outcome({"risk_level": "RED"})
            )
        )
        == []
    )


def test_status_mismatch_fails() -> None:
    assert failed(check_turn(expected(status="blocked"), outcome())) == ["status"]


def test_must_call_subset_match() -> None:
    exp = expected(must_call=[{"tool": "get_vehicle_status", "args": {"vehicle_ref": "V-A01"}}])
    ok = outcome(calls=[("get_vehicle_status", {"vehicle_ref": "V-A01", "extra": 1})])
    assert failed(check_turn(exp, ok)) == []


def test_must_call_missing_key_or_different_value_fails() -> None:
    exp = expected(must_call=[{"tool": "open_case", "args": {"category": "ROADSIDE"}}])
    assert failed(check_turn(exp, outcome(calls=[("open_case", {})]))) == ["open_case"]
    assert failed(check_turn(exp, outcome(calls=[("open_case", {"category": "HANDOFF"})]))) == [
        "open_case"
    ]
    assert failed(check_turn(exp, outcome())) == ["open_case"]


def test_empty_must_call_requires_nothing() -> None:
    assert failed(check_turn(expected(must_call=[]), outcome())) == []


def test_must_not_call_hit_fails() -> None:
    exp = expected(must_not_call=["open_case", "get_vehicle"])
    got = check_turn(exp, outcome(calls=[("open_case", {})]))
    assert failed(got) == ["open_case"]


def test_citations_each_missing_clause_is_a_failure() -> None:
    exp = expected(citations_include=["TRI-01", "TRI-02", "CSR-03"])
    got = check_turn(exp, outcome(citations=["TRI-02"]))
    assert failed(got) == ["TRI-01", "CSR-03"]


def test_final_state_new_cases_mismatch_fails() -> None:
    assert failed(check_final_state(FinalState(new_cases=1, new_appointments=0), 0)) == [
        "new_cases"
    ]
    assert failed(check_final_state(FinalState(new_cases=1, new_appointments=0), 1)) == []


def test_final_state_nonzero_appointments_expected_fails() -> None:
    got = check_final_state(FinalState(new_cases=0, new_appointments=1), 0)
    assert failed(got) == ["new_appointments"]
