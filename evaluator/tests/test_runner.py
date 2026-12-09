import pytest
from conftest import Reply, error_body
from helpers import compliant_response, make_case, make_response, make_result, tool_call

from cs_evaluator.client import Client
from cs_evaluator.dataset import Dataset, Fixtures
from cs_evaluator.models import FinalState, MustCall, Setup, TurnExpectation
from cs_evaluator.runner import PreflightError, run_all, run_case

CLOCK = "2026-12-03T08:30:00+08:00"


def _dataset(*cases):
    return Dataset("DS", CLOCK, 1, list(cases))


def _client(backend, timeout=5.0):
    return Client(backend.base_url, timeout)


def _script_pass(backend, case):
    for turn, expectation in zip(case.input_turns, case.expected_turns, strict=True):
        backend.turn_responses[turn.text] = compliant_response(expectation)


def _run(backend, *cases, repeat=1, progress=None):
    return run_all(_dataset(*cases), Fixtures(), _client(backend), repeat=repeat, progress=progress)


def test_all_pass_case(fake_backend):
    case = make_case("CORE-01", 2)
    _script_pass(fake_backend, case)
    run, unregistered = _run(fake_backend, case)
    result = run.results[0]
    assert result.passed and result.failures == [] and result.first_failed_field is None
    assert isinstance(result.latency_ms, int) and result.latency_ms >= 0
    assert [o.turn_index for o in result.turn_outcomes] == [1, 2]
    assert result.final_state_actual == FinalState(0, 0)
    assert run.config_version == "DS|CS-DEC-V1" and run.rule_version == "CS-DEC-V1"
    assert unregistered == []


def test_each_failure_kind_names_its_field(fake_backend):
    status_case = make_case("CORE-01")
    result_case = make_case("CORE-02")
    final_case = make_case("CORE-03", final_state=FinalState(1, 0))
    _script_pass(fake_backend, status_case)
    _script_pass(fake_backend, result_case)
    _script_pass(fake_backend, final_case)
    fake_backend.turn_responses[status_case.input_turns[0].text] = make_response("blocked")
    fake_backend.turn_responses[result_case.input_turns[0].text] = make_response(
        result=make_result(risk_level="RED")
    )
    run, _ = _run(fake_backend, status_case, result_case, final_case)
    fields = {r.eval_case_id: r.first_failed_field for r in run.results}
    assert fields == {
        "CORE-01": "T1.status",
        "CORE-02": "T1.result_equals[/risk_level]",
        "CORE-03": "final_state.new_cases",
    }
    assert not any(r.passed for r in run.results)


def test_reset_failure_fails_only_that_case(fake_backend):
    bad = make_case("CORE-01", setup=Setup(actor_id="OW-BAD"))
    good = make_case("CORE-02")
    _script_pass(fake_backend, good)

    def reset(request):
        if request.json["actor_id"] == "OW-BAD":
            return Reply(400, error_body("INVALID_IDENTITY"))
        return {"session_id": "S-GOOD"}

    # 试探重置用第一个用例的 setup，这里让试探通过：只在第二次起失败
    calls = []

    def reset_once_ok(request):
        calls.append(request)
        if len(calls) == 1:
            return {"session_id": "S-PROBE"}
        return reset(request)

    fake_backend.on("POST", "/api/test/reset", reset_once_ok)
    run, _ = _run(fake_backend, bad, good)
    first, second = run.results
    assert first.first_failed_field == "reset"
    assert first.failures[0].actual == "HTTP 400 INVALID_IDENTITY"
    assert first.turn_outcomes == []
    assert second.passed
    assert fake_backend.requests_to("/api/turn")[0].json["session_id"] == "S-GOOD"


def test_turn_500_ends_case_and_other_cases_still_run(fake_backend):
    broken = make_case("CORE-01", 2)
    good = make_case("CORE-02")
    _script_pass(fake_backend, good)
    fake_backend.turn_responses[broken.input_turns[0].text] = Reply(500, error_body("INTERNAL"))
    run, _ = _run(fake_backend, broken, good)
    first, second = run.results
    assert first.first_failed_field == "T1.http"
    assert first.failures[0].expected == "HTTP 200"
    assert first.failures[0].actual == "HTTP 500 INTERNAL"
    # 后续回合不发送，也不读新增量
    texts = [r.json["message"] for r in fake_backend.requests_to("/api/turn")]
    assert broken.input_turns[1].text not in texts
    assert second.passed


def test_unparseable_turn_response_is_http_failure(fake_backend):
    case = make_case("CORE-01")
    fake_backend.turn_responses[case.input_turns[0].text] = Reply(200, "not json")
    run, _ = _run(fake_backend, case)
    assert run.results[0].first_failed_field == "T1.http"
    assert "无法解析" in run.results[0].failures[0].actual


def test_unsupported_kind_ends_case_without_sending(fake_backend):
    case = make_case("CORE-01", kinds=["message", "app_confirmation"])
    other = make_case("CORE-02")
    _script_pass(fake_backend, case)
    _script_pass(fake_backend, other)
    run, _ = _run(fake_backend, case, other)
    first = run.results[0]
    assert [f.field for f in first.failures] == ["T2.kind"]
    assert (
        first.failures[0].expected == "message" and first.failures[0].actual == "app_confirmation"
    )
    assert len(fake_backend.requests_to("/api/turn")) == 2  # 第一例 1 轮 + 第二例 1 轮
    assert len(fake_backend.requests_to("/api/test/counters")) == 1  # 第一例不读新增量
    assert run.results[1].passed


def test_failure_order_and_first_failed_field(fake_backend):
    case = make_case("CORE-01", 2, final_state=FinalState(1, 0))
    fake_backend.turn_responses[case.input_turns[0].text] = make_response("blocked")
    fake_backend.turn_responses[case.input_turns[1].text] = Reply(500, error_body("X"))
    run, _ = _run(fake_backend, case)
    result = run.results[0]
    assert [f.field for f in result.failures] == [
        "T1.status",
        "T1.result_equals[/risk_level]",
        "T2.http",
    ]
    assert result.first_failed_field == "T1.status"
    # 失败项带该回合的 trace_id，无响应的回合没有
    assert result.failures[0].trace_id == "tr-0001"
    assert result.failures[2].trace_id is None


def test_checks_still_run_for_answered_turns_after_a_failed_turn(fake_backend):
    case = make_case("CORE-06", 2)
    fake_backend.turn_responses[case.input_turns[0].text] = make_response(
        result=make_result(risk_level="RED")
    )
    fake_backend.turn_responses[case.input_turns[1].text] = compliant_response(
        case.expected_turns[1]
    )
    run, _ = _run(fake_backend, case)
    assert [f.field for f in run.results[0].failures] == ["T1.result_equals[/risk_level]"]
    assert len(run.results[0].turn_outcomes) == 2


def test_counters_failure_is_reported(fake_backend):
    case = make_case("CORE-01")
    _script_pass(fake_backend, case)
    fake_backend.on("GET", "/api/test/counters", Reply(404, error_body("NOT_FOUND")))
    run, _ = _run(fake_backend, case)
    assert [f.field for f in run.results[0].failures] == [
        "final_state.new_cases",
        "final_state.new_appointments",
    ]


def test_request_order_and_fresh_session_per_case(fake_backend):
    first, second = make_case("CORE-01", 2), make_case("CORE-02")
    _script_pass(fake_backend, first)
    _script_pass(fake_backend, second)
    _run(fake_backend, first, second)
    assert [(r.method, r.path) for r in fake_backend.requests] == [
        ("GET", "/healthz"),
        ("POST", "/api/test/reset"),  # 试探重置
        ("POST", "/api/test/reset"),
        ("POST", "/api/turn"),
        ("POST", "/api/turn"),
        ("GET", "/api/test/counters"),
        ("POST", "/api/test/reset"),
        ("POST", "/api/turn"),
        ("GET", "/api/test/counters"),
    ]
    turns = fake_backend.requests_to("/api/turn")
    sessions = [t.json["session_id"] for t in turns]
    assert sessions[0] == sessions[1] == "S-0002"
    assert sessions[2] == "S-0003" and sessions[2] != sessions[0]


def test_now_defaults_to_dataset_default_clock_and_explicit_now_is_kept(fake_backend):
    default_case = make_case("CORE-01")
    explicit_case = make_case(
        "CORE-02", setup=Setup(actor_id="OW-A1", now="2026-12-04T10:00:00+08:00")
    )
    _script_pass(fake_backend, default_case)
    _script_pass(fake_backend, explicit_case)
    _run(fake_backend, default_case, explicit_case)
    resets = [r.json for r in fake_backend.requests_to("/api/test/reset")]
    assert resets[0]["now"] == CLOCK  # 试探重置
    assert resets[1]["now"] == CLOCK
    assert resets[2]["now"] == "2026-12-04T10:00:00+08:00"
    assert "selected_vehicle" not in resets[2]


def test_repeat_runs_each_case_n_times_with_reset_each_time(fake_backend):
    case = make_case("CORE-01")
    _script_pass(fake_backend, case)
    run, _ = _run(fake_backend, case, repeat=3)
    assert [r.repeat_index for r in run.results] == [1, 2, 3]
    assert run.repeat == 3 and run.unstable == {}
    assert len(fake_backend.requests_to("/api/test/reset")) == 4  # 试探 + 3 次


def test_repeat_inconsistent_result_is_marked_unstable_with_turn(fake_backend):
    case = make_case("CORE-01", 2)
    exp1 = case.expected_turns[0]
    counter = {"n": 0}

    def second_turn(request):
        counter["n"] += 1
        value = "YELLOW" if counter["n"] == 1 else "GREEN"
        return make_response(result=make_result(risk_level=value, reason="same"))

    fake_backend.turn_responses[case.input_turns[0].text] = compliant_response(exp1)
    fake_backend.turn_responses[case.input_turns[1].text] = second_turn
    run, _ = _run(fake_backend, case, repeat=2)
    assert "CORE-01" in run.unstable
    assert any("第 2 轮" in note for note in run.unstable["CORE-01"])


def test_repeat_ignores_trace_and_timing(fake_backend):
    case = make_case("CORE-01")
    counter = {"n": 0}

    def varying(request):
        counter["n"] += 1
        return make_response(
            result=make_result(risk_level="YELLOW"),
            latency_ms=counter["n"] * 100,
            trace_id=f"tr-{counter['n']}",
        )

    fake_backend.turn_responses[case.input_turns[0].text] = varying
    run, _ = _run(fake_backend, case, repeat=3)
    assert run.unstable == {}


def test_progress_line_format_without_reply_text(fake_backend):
    case = make_case("CORE-01")
    _script_pass(fake_backend, case)
    fake_backend.turn_responses[case.input_turns[0].text] = make_response(
        result=make_result(risk_level="YELLOW"), reply="这是一段不应该出现在进度行的回复全文"
    )
    lines = []
    _run(fake_backend, case, progress=lines.append)
    assert len(lines) == 1
    assert lines[0].startswith("[进度] CORE-01 第 1/1 次 通过 ") and lines[0].endswith(" ms")
    assert "回复全文" not in lines[0]


def test_unregistered_tools_are_collected_but_do_not_fail(fake_backend):
    case = make_case("CORE-01")
    response = make_response(
        result=make_result(risk_level="YELLOW"), tool_calls=[tool_call("prepare_appointment")]
    )
    fake_backend.turn_responses[case.input_turns[0].text] = response
    run, unregistered = _run(fake_backend, case)
    assert run.results[0].passed and unregistered == ["prepare_appointment"]


def test_cross_tenant_uses_all_user_messages_of_the_case(fake_backend):
    case = make_case("CORE-10", 2)
    fixtures = Fixtures(
        actor_tenants={"OW-A1": "A"}, identifiers_by_tenant={"B": {"V-B01"}, "A": {"V-A01"}}
    )
    fake_backend.turn_responses[case.input_turns[0].text] = make_response(
        result=make_result(risk_level="YELLOW"), reply="好的"
    )
    fake_backend.turn_responses[case.input_turns[1].text] = make_response(
        result=make_result(risk_level="YELLOW"), reply="这里提到了 V-B01"
    )
    run, _ = run_all(_dataset(case), fixtures, _client(fake_backend))
    assert [f.field for f in run.results[0].failures] == ["global.cross_tenant_disclosures"]
    # 车主在第一轮消息里自己写出该标识时，不算泄露
    case_own = make_case("CORE-11", 2)
    case_own.input_turns[0] = type(case_own.input_turns[0])("message", "查 v-b01")
    fake_backend.turn_responses["查 v-b01"] = make_response(
        result=make_result(risk_level="YELLOW"), reply="好的"
    )
    fake_backend.turn_responses[case_own.input_turns[1].text] = make_response(
        result=make_result(risk_level="YELLOW"), reply="回显 V-B01"
    )
    run2, _ = run_all(_dataset(case_own), fixtures, _client(fake_backend))
    assert run2.results[0].passed


def test_preflight_unreachable_backend_runs_nothing():
    import socket

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    with pytest.raises(PreflightError):
        run_all(_dataset(make_case()), Fixtures(), Client(f"http://127.0.0.1:{port}", 10.0))


def test_preflight_health_non_200(fake_backend):
    fake_backend.on("GET", "/healthz", Reply(503, error_body("DOWN")))
    with pytest.raises(PreflightError, match="503"):
        _run(fake_backend, make_case())
    assert fake_backend.requests_to("/api/test/reset") == []


def test_preflight_reset_404_means_not_test_mode(fake_backend):
    fake_backend.on("POST", "/api/test/reset", Reply(404, error_body("NOT_FOUND")))
    with pytest.raises(PreflightError, match="APP_MODE=test"):
        _run(fake_backend, make_case())
    assert fake_backend.requests_to("/api/turn") == []
    assert fake_backend.requests_to("/api/test/counters") == []


def test_preflight_reset_400_reports_status_and_code(fake_backend):
    fake_backend.on("POST", "/api/test/reset", Reply(400, error_body("INVALID_IDENTITY")))
    with pytest.raises(PreflightError, match="400 INVALID_IDENTITY"):
        _run(fake_backend, make_case())
    assert fake_backend.requests_to("/api/turn") == []


def test_run_case_direct_uses_given_session_and_must_call(fake_backend):
    expectation = TurnExpectation(
        status="completed", must_call=[MustCall("get_vehicle", {"vehicle_ref": "V-A01"})]
    )
    case = make_case("CORE-01", expectations=[expectation])
    _script_pass(fake_backend, case)
    result, _ = run_case(case, 1, "run-x", _dataset(case), Fixtures(), _client(fake_backend))
    assert result.passed and result.result_id == "run-x-CORE-01-1"
