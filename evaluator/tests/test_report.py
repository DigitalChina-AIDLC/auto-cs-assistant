import json
import time
import tracemalloc

from helpers import FIXTURES_PATH, GOLD_PATH, compliant_response, make_response

from cs_evaluator.checks import check_turn
from cs_evaluator.dataset import load_dataset, load_fixtures
from cs_evaluator.leaks import forbidden_identifiers
from cs_evaluator.models import (
    CheckFailure,
    EvalCaseResult,
    EvalRun,
    FinalState,
    ReviewItem,
    TurnOutcome,
)
from cs_evaluator.report import (
    build_result_document,
    cst_timestamp,
    render_console,
    write_result_file,
)


def _outcome(n=1, route="triage", latency=100, trace_id="tr-1", reviews=()):
    response = make_response(route=route, latency_ms=latency, trace_id=trace_id)
    return TurnOutcome(
        turn_index=n,
        sent_text="问",
        http_status=200,
        status="completed",
        result=response["result"],
        reply="回复原文",
        elapsed_ms=latency,
        trace_latency_ms=latency,
        review_items=[ReviewItem(c, "回复原文") for c in reviews],
        trace=response["trace"],
    )


def _result(case_id, passed=True, failures=(), outcomes=None, repeat_index=1, latency=1200):
    failures = list(failures)
    return EvalCaseResult(
        result_id=f"r-{case_id}-{repeat_index}",
        run_id="r",
        eval_case_id=case_id,
        repeat_index=repeat_index,
        passed=passed and not failures,
        first_failed_field=failures[0].field if failures else None,
        failures=failures,
        turn_outcomes=outcomes if outcomes is not None else [_outcome()],
        final_state_actual=FinalState(0, 0),
        latency_ms=latency,
    )


def _run(results, repeat=1, unstable=None):
    return EvalRun(
        run_id="run-1",
        base_url="http://127.0.0.1:8000",
        dataset_id="CS-GOLD-V1",
        config_version="CS-GOLD-V1|CS-DEC-V1",
        repeat=repeat,
        results=results,
        started_at="2026-12-03T08:30:00+08:00",
        finished_at="2026-12-03T08:31:00+08:00",
        unstable=unstable or {},
        rule_version="CS-DEC-V1",
    )


def _sample_run():
    failing = _result(
        "CORE-14",
        failures=[
            CheckFailure("T1.result_equals[/source]", "cache", "live", "tr-14"),
            CheckFailure("final_state.new_cases", 0, 1),
        ],
        latency=900,
    )
    passing = _result("CORE-01", outcomes=[_outcome(reviews=["写明电压"])], latency=1842)
    return _run([passing, failing])


def test_console_sections_present_and_ordered():
    text = render_console(_sample_run(), ["prepare_appointment"])
    markers = [
        "评测数据集：CS-GOLD-V1",
        "规则版本：CS-DEC-V1",
        "后端：http://127.0.0.1:8000",
        "执行数：2    全通过数：1    失败：1",
        "失败用例",
        "每例耗时（毫秒）",
        "延迟统计",
        "人工核对",
        "未检查的项目",
        "出现未登记的工具名：prepare_appointment",
    ]
    positions = [text.index(marker) for marker in markers]
    assert positions == sorted(positions)


def test_failure_details_order_format_and_trace_id():
    text = render_console(_sample_run(), [])
    assert "CORE-14  首个失败字段 T1.result_equals[/source]" in text
    first = text.index('1. T1.result_equals[/source]   期望 "cache"   实际 "live"   trace_id tr-14')
    second = text.index("2. final_state.new_cases   期望 0   实际 1")
    assert first < second
    # 没有 trace 的失败项不显示 trace_id
    assert "final_state.new_cases   期望 0   实际 1   trace_id" not in text


def test_per_case_latency_listed():
    text = render_console(_sample_run(), [])
    assert "CORE-01  1842" in text and "CORE-14  900" in text


def test_review_list_has_criterion_and_reply():
    text = render_console(_sample_run(), [])
    assert "CORE-01 第 1 轮" in text and "判据：写明电压" in text and "回复：回复原文" in text


def test_unchecked_items_and_no_unregistered_hint():
    text = render_console(_sample_run(), [])
    assert "external_messages、payments、remote_vehicle_commands" in text
    assert "new_appointments：第一天由后端固定为 0，只是形式核对" in text
    assert "出现未登记的工具名" not in text


def test_latency_section_has_route_rows_and_totals():
    text = render_console(_sample_run(), [])
    assert "triage  回合数 2" in text
    assert "调用了模型的回合  回合数 2" in text
    assert "确定不调用模型的回合  回合数 0  （无样本）" in text
    assert "样本不足 40，仅供参考" in text


def test_repeat_and_unstable_are_marked():
    runs = [_result("CORE-01", repeat_index=1), _result("CORE-01", repeat_index=2)]
    run = _run(
        runs, repeat=2, unstable={"CORE-01": ["第 2 次与第 1 次：第 1 轮的 status 或 result 不同"]}
    )
    text = render_console(run, [])
    assert "CORE-01（第 1 次）" in text and "CORE-01（第 2 次）" in text
    assert "CORE-01  不稳定" in text and "第 1 轮的 status 或 result 不同" in text


def test_result_file_keys_and_values(tmp_path, monkeypatch):
    monkeypatch.setenv("CS_EVAL_SECRET_PROBE", "super-secret-value-123")
    run = _sample_run()
    target = tmp_path / "nested" / "dir" / "out.json"
    assert write_result_file(run, target) is None  # 父目录自动创建
    document = json.loads(target.read_text(encoding="utf-8"))
    assert {
        "run_id",
        "config_version",
        "base_url",
        "repeat",
        "started_at",
        "finished_at",
        "latency_stats",
        "results",
    } <= set(document)
    assert document["config_version"] == "CS-GOLD-V1|CS-DEC-V1"
    assert document["base_url"] == "http://127.0.0.1:8000"
    assert document["dataset_id"] == "CS-GOLD-V1" and document["rule_version"] == "CS-DEC-V1"
    assert document["repeat"] == 1 and len(document["results"]) == 2
    assert "super-secret-value-123" not in target.read_text(encoding="utf-8")
    assert set(document["latency_stats"]) == {"routes", "model_called", "no_model"}
    failing = document["results"][1]
    assert failing["failures"][0]["trace_id"] == "tr-14"
    assert document["results"][0]["turn_outcomes"][0]["trace"]["trace_id"] == "tr-1"
    assert document["results"][0]["turn_outcomes"][0]["review_items"][0]["criterion"] == "写明电压"


def test_timestamps_use_fixed_plus_eight_offset():
    stamp = cst_timestamp()
    assert stamp.endswith("+08:00") and "T" in stamp


def test_write_failure_returns_warning_instead_of_raising(tmp_path):
    blocker = tmp_path / "file.txt"
    blocker.write_text("x", encoding="utf-8")
    warning = write_result_file(_sample_run(), blocker / "out.json")
    assert warning and "结果文件写入失败" in warning


def test_build_document_is_json_serialisable():
    json.dumps(build_result_document(_sample_run()), ensure_ascii=False)


def _core_shaped_data():
    dataset = load_dataset(GOLD_PATH)
    pairs = []
    for case in dataset.cases:
        for n, expectation in enumerate(case.expected_turns, start=1):
            response = compliant_response(expectation, trace_id=f"{case.case_id}-{n}")
            response["reply"] = "回复内容。" * 40
            pairs.append((case, n, expectation, response))
    return dataset, pairs


def test_check_stage_stays_within_time_budget():
    dataset, pairs = _core_shaped_data()
    fixtures = load_fixtures(FIXTURES_PATH)
    forbidden = {
        case.case_id: forbidden_identifiers(
            fixtures.foreign_identifiers(case.setup.actor_id), [t.text for t in case.input_turns]
        )
        for case in dataset.cases
    }
    per_case: dict[str, float] = {}
    started = time.perf_counter()
    for case, n, expectation, response in pairs:
        t0 = time.perf_counter()
        outcome = check_turn(
            n,
            expectation,
            response,
            telemetry_max=dataset.telemetry_fetch_attempts_per_turn_max,
            forbidden_ids=forbidden[case.case_id],
        )
        per_case[case.case_id] = per_case.get(case.case_id, 0) + time.perf_counter() - t0
        assert outcome.failures == []
    total = time.perf_counter() - started
    assert len(pairs) == 22
    assert total <= 2.0
    assert max(per_case.values()) <= 0.05


def test_ten_repeats_of_core_shape_peak_memory_within_50_mb():
    dataset, pairs = _core_shaped_data()
    tracemalloc.start()
    try:
        results = []
        for repeat_index in range(1, 11):
            for case in dataset.cases:
                outcomes = []
                for case_ref, n, _expectation, response in pairs:
                    if case_ref.case_id != case.case_id:
                        continue
                    outcomes.append(
                        TurnOutcome(
                            turn_index=n,
                            sent_text=case.input_turns[n - 1].text,
                            http_status=200,
                            status=response["status"],
                            result=response["result"],
                            citations=response["citations"],
                            tool_calls=response["trace"]["tool_calls"],
                            reply=response["reply"],
                            elapsed_ms=10,
                            trace_latency_ms=10,
                            trace=response["trace"],
                        )
                    )
                results.append(_result(case.case_id, outcomes=outcomes, repeat_index=repeat_index))
        run = _run(results, repeat=10)
        assert len(run.results) == 200
        text = render_console(run, [])
        document = json.dumps(build_result_document(run), ensure_ascii=False)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert text and document
    assert peak <= 50 * 1024 * 1024
