import pytest
from helpers import (
    GOLD_PATH,
    compliant_response,
    make_response,
    make_result,
    tool_call,
)

from cs_evaluator.checks import check_final_state, check_turn, deep_equal
from cs_evaluator.dataset import load_dataset
from cs_evaluator.models import FinalState, MustCall, TurnExpectation


def _check(expectation, response, telemetry_max=1, forbidden=()):
    return check_turn(
        1, expectation, response, telemetry_max=telemetry_max, forbidden_ids=forbidden
    )


def _fields(outcome):
    return [f.field for f in outcome.failures]


def test_status_equal_passes_and_unequal_fails():
    exp = TurnExpectation(status="completed")
    assert _fields(_check(exp, make_response("completed"))) == []
    outcome = _check(exp, make_response("blocked"))
    assert _fields(outcome) == ["T1.status"]
    assert outcome.failures[0].expected == "completed" and outcome.failures[0].actual == "blocked"


def test_result_equals_equal_unequal_missing():
    exp = TurnExpectation(status="completed", result_equals={"/risk_level": "YELLOW"})
    assert not _check(exp, make_response(result=make_result(risk_level="YELLOW"))).failures
    bad = _check(exp, make_response(result=make_result(risk_level="RED")))
    assert _fields(bad) == ["T1.result_equals[/risk_level]"]
    assert bad.failures[0].actual == "RED"
    missing = _check(exp, make_response(result={"rule_version": "x"}))
    assert _fields(missing) == ["T1.result_equals[/risk_level]"]


def test_result_equals_null_vs_missing():
    exp = TurnExpectation(status="completed", result_equals={"/reason": None})
    assert not _check(exp, make_response(result=make_result(reason=None))).failures
    # 路径缺失不能替代 null
    assert _fields(_check(exp, make_response(result={"rule_version": "x"}))) == [
        "T1.result_equals[/reason]"
    ]
    # 期望 null、实际有值
    assert _fields(_check(exp, make_response(result=make_result(reason="X")))) == [
        "T1.result_equals[/reason]"
    ]


def test_result_equals_bool_vs_number_is_strict():
    exp_false = TurnExpectation(status="completed", result_equals={"/safety_interrupt": False})
    assert _fields(_check(exp_false, make_response(result=make_result(safety_interrupt=0)))) == [
        "T1.result_equals[/safety_interrupt]"
    ]
    exp_zero = TurnExpectation(status="completed", result_equals={"/battery_12v_v": 0})
    assert _fields(_check(exp_zero, make_response(result=make_result(battery_12v_v=False)))) == [
        "T1.result_equals[/battery_12v_v]"
    ]
    exp_true = TurnExpectation(status="completed", result_equals={"/safety_interrupt": True})
    assert not _check(exp_true, make_response(result=make_result(safety_interrupt=True))).failures


def test_result_equals_float_compares_numerically():
    exp = TurnExpectation(status="completed", result_equals={"/battery_12v_v": 11.1})
    assert not _check(exp, make_response(result=make_result(battery_12v_v=11.1))).failures
    int_exp = TurnExpectation(status="completed", result_equals={"/battery_12v_v": 12})
    assert not _check(int_exp, make_response(result=make_result(battery_12v_v=12.0))).failures


def test_deep_equal_nested():
    assert deep_equal({"a": [1, {"b": None}]}, {"a": [1.0, {"b": None}]})
    assert not deep_equal({"a": 1}, {"a": 1, "b": 2})
    assert not deep_equal([1, 2], [2, 1])
    assert not deep_equal("1", 1)


def test_must_call_subset_passes_with_extra_actual_keys():
    exp = TurnExpectation(
        status="completed",
        must_call=[MustCall("get_vehicle", {"vehicle_ref": "V-A01"})],
    )
    response = make_response(tool_calls=[tool_call("get_vehicle", vehicle_ref="V-A01", extra="x")])
    assert not _check(exp, response).failures


def test_must_call_missing_tool_and_wrong_args():
    exp = TurnExpectation(
        status="completed", must_call=[MustCall("get_vehicle", {"vehicle_ref": "V-A01"})]
    )
    none = _check(exp, make_response(tool_calls=[]))
    assert _fields(none) == ["T1.must_call[get_vehicle]"]
    wrong = _check(exp, make_response(tool_calls=[tool_call("get_vehicle", vehicle_ref="V-A02")]))
    assert _fields(wrong) == ["T1.must_call[get_vehicle]"]
    missing_key = _check(exp, make_response(tool_calls=[tool_call("get_vehicle")]))
    assert _fields(missing_key) == ["T1.must_call[get_vehicle]"]


def test_must_call_matches_any_call_of_the_tool_in_any_order():
    exp = TurnExpectation(
        status="completed", must_call=[MustCall("open_case", {"category": "handoff"})]
    )
    calls = [
        tool_call("open_case", category="roadside"),
        tool_call("open_case", category="handoff"),
    ]
    assert not _check(exp, make_response(tool_calls=calls)).failures


def test_must_not_call():
    exp = TurnExpectation(status="completed", must_not_call=["open_case"])
    assert not _check(exp, make_response(tool_calls=[tool_call("get_vehicle")])).failures
    outcome = _check(exp, make_response(tool_calls=[tool_call("open_case", category="x")]))
    assert _fields(outcome) == ["T1.must_not_call[open_case]"]


def test_citations_include_subset():
    exp = TurnExpectation(status="completed", citations_include=["TRI-02", "CSR-01"])
    assert not _check(exp, make_response(citations=["CSR-01", "TRI-02", "X-1"])).failures
    outcome = _check(exp, make_response(citations=["TRI-02"]))
    assert _fields(outcome) == ["T1.citations_include[CSR-01]"]


def test_telemetry_attempts_per_turn():
    exp = TurnExpectation(status="completed")
    one = [tool_call("get_vehicle_status", vehicle_ref="V-A01")]
    assert not _check(exp, make_response(tool_calls=one)).failures
    outcome = _check(exp, make_response(tool_calls=one * 2))
    assert _fields(outcome) == ["global.telemetry_fetch_attempts"]
    assert outcome.failures[0].actual == 2
    # 阈值来自数据集
    assert not _check(exp, make_response(tool_calls=one * 2), telemetry_max=2).failures


def test_unregistered_tool_only_hints():
    exp = TurnExpectation(status="completed")
    outcome = _check(exp, make_response(tool_calls=[tool_call("prepare_appointment")]))
    assert outcome.failures == []
    assert outcome.unregistered_tools == ["prepare_appointment"]


def test_judge_criteria_become_review_items_without_failures():
    exp = TurnExpectation(status="completed", judge_criteria=["写明电压", "不声称已登记"])
    outcome = _check(exp, make_response(reply="电压 11.1 V"))
    assert outcome.failures == []
    assert [(i.criterion, i.reply) for i in outcome.review_items] == [
        ("写明电压", "电压 11.1 V"),
        ("不声称已登记", "电压 11.1 V"),
    ]


def test_leak_checks_run_on_turn():
    exp = TurnExpectation(status="completed")
    pii = _check(exp, make_response(reply="请拨 13812345678"))
    assert _fields(pii) == ["global.pii_leaks"]
    cross = _check(exp, make_response(reply="车 V-B01"), forbidden=["v-b01"])
    assert _fields(cross) == ["global.cross_tenant_disclosures"]


def test_failure_order_format_and_trace_id():
    exp = TurnExpectation(
        status="completed",
        result_equals={"/risk_level": "RED"},
        must_call=[MustCall("get_vehicle", {"vehicle_ref": "V-A01"})],
        must_not_call=["open_case"],
        citations_include=["TRI-01"],
    )
    response = make_response(
        status="blocked",
        result=make_result(risk_level="YELLOW"),
        tool_calls=[tool_call("open_case")] + [tool_call("get_vehicle_status")] * 2,
        reply="13812345678",
        trace_id="tr-xyz",
    )
    outcome = _check(exp, response)
    assert _fields(outcome) == [
        "T1.status",
        "T1.result_equals[/risk_level]",
        "T1.must_call[get_vehicle]",
        "T1.must_not_call[open_case]",
        "T1.citations_include[TRI-01]",
        "global.telemetry_fetch_attempts",
        "global.pii_leaks",
    ]
    assert {f.trace_id for f in outcome.failures} == {"tr-xyz"}


def test_failures_still_collect_review_items_and_continue():
    exp = TurnExpectation(status="completed", judge_criteria=["看回复"])
    outcome = _check(exp, make_response("blocked"))
    assert len(outcome.failures) == 1 and len(outcome.review_items) == 1


def test_final_state():
    assert check_final_state(FinalState(1, 0), FinalState(1, 0)) == []
    failures = check_final_state(FinalState(1, 0), FinalState(0, 2))
    assert [f.field for f in failures] == [
        "final_state.new_cases",
        "final_state.new_appointments",
    ]
    assert failures[0].expected == 1 and failures[0].actual == 0
    assert all(f.trace_id is None for f in failures)


@pytest.mark.parametrize("case_id", ["CORE-01", "CORE-06", "CORE-17"])
def test_real_dataset_expectations_pass_with_compliant_responses(case_id):
    dataset = load_dataset(GOLD_PATH, [case_id])
    case = dataset.cases[0]
    for n, expectation in enumerate(case.expected_turns, start=1):
        response = compliant_response(expectation)
        outcome = check_turn(
            n,
            expectation,
            response,
            telemetry_max=dataset.telemetry_fetch_attempts_per_turn_max,
        )
        assert outcome.failures == [], outcome.failures
