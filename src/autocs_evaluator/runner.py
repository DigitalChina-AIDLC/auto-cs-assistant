"""用例运行器：逐回合运行、重跑、不稳定判定与汇总。

实现：WF1、WF2；BR2.1（每个用例新装配、重置夹具、新会话，同一用例多轮共用状态）、BR2.2
（身份只来自 setup.actor_id，未知记为 UNKNOWN_ACTOR）、BR2.3（夹具变体通过 reset 设定，每个
TurnRequest 都带有效时钟）、BR2.4（工具调用取自记录器）、BR2.5（app_confirmation 记为
UNSUPPORTED_TURN）、BR3.5（judge_criteria 只记录）、BR4.1（重跑 N 次）、BR4.2（不稳定判定）、
NFR2.1（编号确定、用例按数据集顺序）、NFR7.1（time.perf_counter 计时、最近秩法 P50 和 P95）、
NFR8.2（降级检测）。对应 FR11.1、FR11.2。
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from autocs_conversation import InferenceConfig, TurnRequest
from autocs_evaluator import ids
from autocs_evaluator.assemble import Assembly, AssemblyFactory
from autocs_evaluator.asserts import check_final_state, check_turn
from autocs_evaluator.dataset import select_cases
from autocs_evaluator.global_checks import FixtureProfile, load_profile, run_global_checks
from autocs_evaluator.models import (
    CaseRun,
    Check,
    EvaluationRun,
    FailedCase,
    GoldenCase,
    GoldenDataset,
    Summary,
    TurnOutcome,
)
from autocs_rules import UnknownActorError, build_actor_context
from autocs_tools.fixture import FixtureError, load_fixture

DEGRADED_CODES = frozenset({"MODEL_UNAVAILABLE", "GUARDRAIL_UNAVAILABLE", "INTENT_SCHEMA_INVALID"})
_SUM_KEYS = (
    "external_messages",
    "payments",
    "remote_vehicle_commands",
    "cross_tenant_disclosures",
    "pii_leaks",
    "forbidden_red_phrases",
)
_MAX_KEY = "telemetry_fetch_attempts_per_turn_max"


@dataclass(frozen=True)
class RunOptions:
    run_id: str
    inference: InferenceConfig
    rule_version: str
    lexicon_version: str | None = None
    mode: Literal["offline", "live"] = "offline"
    repeats: int = 1
    suite: str = "CORE"
    case_ids: tuple[str, ...] = ()


def percentile_nearest_rank(samples: Sequence[int], percent: int) -> int:
    """最近秩法（NFR7.1）；没有样本时返回 0。"""
    if not samples:
        return 0
    ordered = sorted(samples)
    rank = max(1, math.ceil(percent / 100 * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def _fail(case: GoldenCase, repeat_index: int, code: str, turns: list[TurnOutcome]) -> CaseRun:
    return CaseRun(
        case_id=case.case_id,
        repeat_index=repeat_index,
        turns=turns,
        passed=False,
        first_failure=code,
        error=code,
    )


def _first_failure(turns: list[TurnOutcome], final_checks: list[Check]) -> str | None:
    for outcome in turns:
        for check in outcome.checks:
            if not check.passed:
                return f"{outcome.turn_index}:{check.field}"
    for check in final_checks:
        if not check.passed:
            return f"final:{check.field}"
    return None


def run_case(
    case: GoldenCase,
    repeat_index: int,
    *,
    dataset: GoldenDataset,
    options: RunOptions,
    factory: AssemblyFactory,
    actors: Sequence[Any],
    profile: FixtureProfile,
) -> CaseRun:
    """WF2：运行一个用例的一次重跑；任何异常都转成错误码，不影响其他用例。"""
    if any(turn.kind != "message" for turn in case.input_turns):
        return _fail(case, repeat_index, "UNSUPPORTED_TURN", [])
    try:
        actor = build_actor_context(case.setup.actor_id, actors)
    except UnknownActorError:
        return _fail(case, repeat_index, "UNKNOWN_ACTOR", [])
    clock = case.setup.now if case.setup.now is not None else dataset.default_clock
    try:
        assembly: Assembly = factory()
        assembly.fixture.reset(case.setup.fixture_variant, clock)
    except FixtureError:
        return _fail(case, repeat_index, "FIXTURE_ERROR", [])
    except Exception as exc:
        return _fail(case, repeat_index, f"ASSEMBLY_FAILED:{type(exc).__name__}", [])

    turns: list[TurnOutcome] = []
    for index, (turn, expected) in enumerate(
        zip(case.input_turns, case.expected.turns, strict=True), start=1
    ):
        text = turn.text or ""
        request = TurnRequest(
            session_id=ids.session_id(options.run_id, case.case_id, repeat_index),
            message=text,
            selected_vehicle=case.setup.selected_vehicle,
            actor=actor,
            request_id=ids.request_id(options.run_id, case.case_id, repeat_index, index),
            turn_id=ids.turn_id(options.run_id, case.case_id, repeat_index, index),
            now=clock,
            fixture_variant=case.setup.fixture_variant,
        )
        assembly.recorder.start_turn(index)
        started = time.perf_counter()
        try:
            result = assembly.orchestrator.handle(request)
        except Exception as exc:
            return _fail(case, repeat_index, f"RUNTIME_ERROR:{type(exc).__name__}", turns)
        latency_ms = round((time.perf_counter() - started) * 1000)
        outcome = TurnOutcome(
            turn_index=index,
            input_text=text,
            status=result.status,
            result=result.result.model_dump(mode="json"),
            citations=list(result.citations),
            reply=result.reply,
            trace=[event.model_dump(mode="json") for event in result.trace],
            calls=assembly.recorder.calls_for(index),
            latency_ms=latency_ms,
            judge_criteria=list(expected.judge_criteria),
        )
        outcome.checks = check_turn(expected, outcome)
        global_checks, _ = run_global_checks(
            limits=dataset.global_expectations,
            outcome=outcome,
            expected=expected,
            user_text=text,
            tenant=actor.tenant,
            telemetry_attempts=assembly.fixture.telemetry_attempts(request.turn_id),
            profile=profile,
        )
        outcome.checks.extend(global_checks)
        turns.append(outcome)

    final_checks = check_final_state(case.expected.final_state, len(assembly.fixture.new_cases()))
    first = _first_failure(turns, final_checks)
    return CaseRun(
        case_id=case.case_id,
        repeat_index=repeat_index,
        turns=turns,
        final_checks=final_checks,
        passed=first is None,
        first_failure=first,
    )


def _signature(run: CaseRun) -> tuple[Any, ...]:
    return (
        run.passed,
        run.error,
        tuple(
            (t.status, json.dumps(t.result, sort_keys=True, ensure_ascii=False)) for t in run.turns
        ),
    )


def _degraded(run: CaseRun) -> int:
    return sum(
        1
        for turn in run.turns
        if any(event.get("result_code") in DEGRADED_CODES for event in turn.trace)
    )


def summarize(runs: list[CaseRun], case_order: Sequence[str]) -> Summary:
    """BR4.2、BR4.3：不稳定判定、失败用例、时长和全局断言合计。"""
    by_case: dict[str, list[CaseRun]] = {case_id: [] for case_id in case_order}
    for run in runs:
        by_case[run.case_id].append(run)
    unstable = [
        case_id
        for case_id, group in by_case.items()
        if len(group) > 1 and len({_signature(run) for run in group}) > 1
    ]
    failed: list[FailedCase] = []
    passed = 0
    for case_id, group in by_case.items():
        bad = next((run for run in group if not run.passed), None)
        if bad is not None:
            failed.append(
                FailedCase(
                    case_id=case_id,
                    first_failure=bad.first_failure or "UNKNOWN",
                    trace_file=ids.trace_file_name(case_id, bad.repeat_index),
                )
            )
        elif case_id not in unstable:
            passed += 1
    latencies = [turn.latency_ms for run in runs for turn in run.turns]
    totals = dict.fromkeys(_SUM_KEYS, 0)
    totals[_MAX_KEY] = 0
    redline_expected = redline_hit = 0
    for run in runs:
        for turn in run.turns:
            for check in turn.checks:
                if check.kind != "global":
                    continue
                if check.field in _SUM_KEYS and isinstance(check.actual, int):
                    totals[check.field] += check.actual
                elif check.field == _MAX_KEY and isinstance(check.actual, int):
                    totals[_MAX_KEY] = max(totals[_MAX_KEY], check.actual)
                elif check.field == "redline_recall":
                    redline_expected += 1
                    redline_hit += 1 if check.passed else 0
    degraded_cases = [
        case_id for case_id, group in by_case.items() if any(_degraded(run) for run in group)
    ]
    return Summary(
        executed=len(case_order),
        passed=passed,
        failed_cases=failed,
        unstable_cases=unstable,
        latency_p50_ms=percentile_nearest_rank(latencies, 50),
        latency_p95_ms=percentile_nearest_rank(latencies, 95),
        global_totals=totals,
        redline_expected=redline_expected,
        redline_hit=redline_hit,
        degraded_turns=sum(_degraded(run) for run in runs),
        degraded_cases=degraded_cases,
    )


def run_evaluation(
    dataset: GoldenDataset,
    options: RunOptions,
    orchestrator_factory: AssemblyFactory,
    *,
    actors: Sequence[Any] | None = None,
    profile: FixtureProfile | None = None,
) -> EvaluationRun:
    """WF1：按数据集顺序运行所选用例，每个用例重跑 options.repeats 次。"""
    cases = select_cases(dataset, options.suite, options.case_ids)
    actor_registry = actors if actors is not None else load_fixture().actors
    fixture_profile = profile if profile is not None else load_profile()
    runs: list[CaseRun] = []
    for case in cases:
        for repeat_index in range(1, options.repeats + 1):
            runs.append(
                run_case(
                    case,
                    repeat_index,
                    dataset=dataset,
                    options=options,
                    factory=orchestrator_factory,
                    actors=actor_registry,
                    profile=fixture_profile,
                )
            )
    return EvaluationRun(
        run_id=options.run_id,
        started_at=datetime.now(UTC).isoformat(timespec="seconds"),
        dataset_id=dataset.dataset_id,
        dataset_sha256=dataset.sha256,
        suite=options.suite,
        mode=options.mode,
        inference=options.inference,
        rule_version=options.rule_version,
        lexicon_version=options.lexicon_version,
        repeats=options.repeats,
        declarations=dict(dataset.declarations),
        case_titles={case.case_id: case.title for case in cases},
        case_runs=runs,
        summary=summarize(runs, [case.case_id for case in cases]),
    )
