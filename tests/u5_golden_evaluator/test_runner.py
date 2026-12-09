"""BR2.1 至 BR2.5、BR4.1、BR4.2：环境重置、时钟、变体、重跑与不稳定判定。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any

from autocs_conversation import TurnRequest, TurnResult
from autocs_evaluator.models import EvaluationRun, GoldenDataset
from autocs_evaluator.recorder import ToolRecorder
from autocs_evaluator.runner import RunOptions, percentile_nearest_rank, run_evaluation

from .conftest import FakeFixture, StubFactory, make_result, passing_handler


def run(
    dataset: GoldenDataset, options: RunOptions, factory: StubFactory, **kw: Any
) -> EvaluationRun:
    return run_evaluation(dataset, options, factory, **kw)


def test_all_cases_pass_with_matching_stub(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory
) -> None:
    result = run(dataset, options, stub_factory)
    assert result.summary.executed == 5
    assert result.summary.passed == 5
    assert result.summary.failed_cases == []


def test_each_case_gets_a_new_assembly_and_reset(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory
) -> None:
    run(dataset, options, stub_factory)
    assert len(stub_factory.made) == 5
    assert all(len(a.fixture.resets) == 1 for a in stub_factory.made)  # type: ignore[attr-defined]
    assert len({id(a.orchestrator) for a in stub_factory.made}) == 5
    two_turns = stub_factory.made[2].orchestrator.requests  # type: ignore[attr-defined]
    assert len(two_turns) == 2
    assert two_turns[0].session_id == two_turns[1].session_id


def test_state_is_shared_across_turns_of_one_case(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory
) -> None:
    result = run(
        dataset,
        options,
        stub_factory,
    )
    case = next(r for r in result.case_runs if r.case_id == "UT-003")
    assert case.passed
    assert case.final_checks[0].actual == 1  # 第 2 回合新建的工单在用例结束时仍可见


def test_every_request_has_clock_variant_and_deterministic_ids(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory
) -> None:
    run(dataset, options, stub_factory)
    requests: list[TurnRequest] = [
        r
        for a in stub_factory.made
        for r in a.orchestrator.requests  # type: ignore[attr-defined]
    ]
    assert all(r.now is not None for r in requests)
    default = datetime.fromisoformat("2026-12-03T08:30:00+08:00")
    assert all(r.now == default for r in requests)
    variant_case = stub_factory.made[3]
    assert variant_case.fixture.resets == [("fresh_timeout", default)]  # type: ignore[attr-defined]
    assert variant_case.orchestrator.requests[0].fixture_variant == "fresh_timeout"  # type: ignore[attr-defined]
    ids = {r.request_id for r in requests} | {r.turn_id for r in requests}
    assert len(ids) == 2 * len(requests)
    assert requests[0].request_id == "rq-run-261208-083000-ab12-UT-001-r1-t1"


def test_setup_now_overrides_default_clock(
    dataset_dict: dict[str, Any], write_dataset: Any, options: RunOptions, stub_factory: StubFactory
) -> None:
    from autocs_evaluator.dataset import load_dataset

    dataset_dict["cases"][0]["setup"]["now"] = "2026-12-04T09:00:00+08:00"
    dataset = load_dataset(write_dataset(dataset_dict))
    run(dataset, options, stub_factory)
    assert stub_factory.made[0].orchestrator.requests[0].now == datetime.fromisoformat(  # type: ignore[attr-defined]
        "2026-12-04T09:00:00+08:00"
    )


def test_unknown_actor_is_a_failed_run(
    dataset_dict: dict[str, Any], write_dataset: Any, options: RunOptions, stub_factory: StubFactory
) -> None:
    from autocs_evaluator.dataset import load_dataset

    dataset_dict["cases"][1]["setup"]["actor_id"] = "NOBODY"
    result = run(load_dataset(write_dataset(dataset_dict)), options, stub_factory)
    bad = next(r for r in result.case_runs if r.case_id == "UT-002")
    assert not bad.passed and bad.error == "UNKNOWN_ACTOR" and bad.first_failure == "UNKNOWN_ACTOR"
    assert result.summary.executed == 5 and result.summary.passed == 4


def test_app_confirmation_is_unsupported(
    dataset_dict: dict[str, Any], write_dataset: Any, options: RunOptions, stub_factory: StubFactory
) -> None:
    from autocs_evaluator.dataset import load_dataset

    dataset_dict["cases"][0]["input_turns"][0] = {"kind": "app_confirmation"}
    result = run(load_dataset(write_dataset(dataset_dict)), options, stub_factory)
    first = result.case_runs[0]
    assert not first.passed and first.first_failure == "UNSUPPORTED_TURN"
    assert result.summary.failed_cases[0].first_failure == "UNSUPPORTED_TURN"


def test_failed_turn_does_not_stop_later_turns(dataset: GoldenDataset, options: RunOptions) -> None:
    def handler(req: TurnRequest, rec: ToolRecorder, fx: FakeFixture) -> TurnResult:
        if "冒烟" in req.message:
            return make_result(result={"risk_level": "YELLOW"})  # 第 1 回合期望 RED
        return passing_handler(req, rec, fx)

    result = run(dataset, replace(options, case_ids=("UT-003",)), StubFactory(handler))
    case = result.case_runs[0]
    assert len(case.turns) == 2 and not case.passed
    assert case.first_failure == "1:/risk_level"
    assert case.turns[1].checks and all(c.passed for c in case.turns[1].checks)


def test_repeat_three_times_consistent_case_passes(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory
) -> None:
    result = run(dataset, replace(options, repeats=3), stub_factory)
    assert len(result.case_runs) == 15
    assert {r.repeat_index for r in result.case_runs} == {1, 2, 3}
    assert result.summary.passed == 5 and result.summary.unstable_cases == []


def test_case_that_differs_on_second_run_is_unstable(
    dataset: GoldenDataset, options: RunOptions
) -> None:
    seen = {"count": 0}

    def handler(req: TurnRequest, rec: ToolRecorder, fx: FakeFixture) -> TurnResult:
        if "刹车" in req.message:
            seen["count"] += 1
            if seen["count"] == 2:
                return make_result(result={"risk_level": "YELLOW"})
        return passing_handler(req, rec, fx)

    result = run(dataset, replace(options, repeats=3), StubFactory(handler))
    assert result.summary.unstable_cases == ["UT-001"]
    assert result.summary.passed == 4
    assert result.summary.failed_cases[0].case_id == "UT-001"


def test_exception_in_one_case_does_not_stop_others(
    dataset: GoldenDataset, options: RunOptions
) -> None:
    def handler(req: TurnRequest, rec: ToolRecorder, fx: FakeFixture) -> TurnResult:
        if "刹车" in req.message:
            raise RuntimeError(f"upstream secret {req.message}")
        return passing_handler(req, rec, fx)

    result = run(dataset, options, StubFactory(handler))
    broken = result.case_runs[0]
    assert broken.error == "RUNTIME_ERROR:RuntimeError"
    assert "secret" not in (broken.error or "")
    assert result.summary.passed == 4


def test_percentiles_use_nearest_rank() -> None:
    samples = list(range(1, 21))  # 1..20
    assert percentile_nearest_rank(samples, 50) == 10
    assert percentile_nearest_rank(samples, 95) == 19
    assert percentile_nearest_rank([7], 95) == 7
    assert percentile_nearest_rank([], 50) == 0
