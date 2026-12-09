"""运行流程（BR2.1 至 BR2.5、BR4.1、BR6.1、BR7.1、BR7.2）：运行前检查、逐例逐轮执行、重复运行。

用例顺序执行，不并发：测试接口的重置会清空整个后端（NFR7.8）。
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from typing import Any

from .checks import check_final_state, check_turn
from .client import KIND_HTTP_ERROR, Client, ClientResult
from .dataset import Dataset, Fixtures
from .leaks import forbidden_identifiers
from .models import (
    FIELD_FINAL_NEW_APPOINTMENTS,
    FIELD_FINAL_NEW_CASES,
    FIELD_RESET,
    CheckFailure,
    EvalCase,
    EvalCaseResult,
    EvalRun,
    FinalState,
    TurnOutcome,
    field_http,
    field_kind,
)
from .report import cst_timestamp

SUPPORTED_KIND = "message"
Progress = Callable[[str], None]


class PreflightError(Exception):
    """后端不可用或不是测试模式；命令行转成退出码 2，没有任何用例被运行。"""


def preflight(client: Client, first_case: EvalCase, default_clock: str) -> None:
    health = client.health()
    if not health.ok:
        raise PreflightError(f"后端不可用（GET /healthz）：{health.describe()}。请先启动后端")
    probe = client.reset(first_case.setup, first_case.setup.now or default_clock)
    if probe.ok:
        return
    if probe.kind == KIND_HTTP_ERROR and probe.http_status == 404:
        raise PreflightError("后端未以测试模式启动（APP_MODE=test）：测试接口返回 404")
    raise PreflightError(f"试探重置失败：{probe.describe()}")


def _int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _final_state_failures(
    client: Client, case: EvalCase
) -> tuple[list[CheckFailure], FinalState | None]:
    expected = case.final_state
    response: ClientResult = client.counters()
    if not response.ok or response.data is None:
        reason = response.describe()
        return [
            CheckFailure(FIELD_FINAL_NEW_CASES, expected.new_cases, reason),
            CheckFailure(FIELD_FINAL_NEW_APPOINTMENTS, expected.new_appointments, reason),
        ], None
    data = response.data
    if _int(data.get("new_cases")) and _int(data.get("new_appointments")):
        actual = FinalState(data["new_cases"], data["new_appointments"])
        return check_final_state(expected, actual), actual
    failures = []
    for field_name, key, want in (
        (FIELD_FINAL_NEW_CASES, "new_cases", expected.new_cases),
        (FIELD_FINAL_NEW_APPOINTMENTS, "new_appointments", expected.new_appointments),
    ):
        value = data.get(key, "缺失")
        if not _int(value) or value != want:
            failures.append(CheckFailure(field_name, want, value))
    return failures, None


def _outcome(n: int, text: str, response: ClientResult, check: Any) -> TurnOutcome:
    data = response.data or {}
    trace = data.get("trace") if isinstance(data.get("trace"), dict) else None
    latency = trace.get("latency_ms") if trace else None
    citations = data.get("citations")
    result = data.get("result")
    reply = data.get("reply")
    calls = trace.get("tool_calls") if trace else None
    return TurnOutcome(
        turn_index=n,
        sent_text=text,
        http_status=response.http_status or 0,
        status=data.get("status") if isinstance(data.get("status"), str) else None,
        result=result if isinstance(result, dict) else None,
        citations=[c for c in citations if isinstance(c, str)]
        if isinstance(citations, list)
        else [],
        tool_calls=[c for c in calls if isinstance(c, dict)] if isinstance(calls, list) else [],
        reply=reply if isinstance(reply, str) else None,
        elapsed_ms=response.elapsed_ms,
        trace_latency_ms=latency if _int(latency) else None,
        review_items=check.review_items,
        trace=trace,
    )


def run_case(
    case: EvalCase,
    repeat_index: int,
    run_id: str,
    dataset: Dataset,
    fixtures: Fixtures,
    client: Client,
) -> tuple[EvalCaseResult, list[str]]:
    """运行一个用例一次；返回结果和该例出现的未登记工具名。"""
    started = time.perf_counter()
    failures: list[CheckFailure] = []
    outcomes: list[TurnOutcome] = []
    unregistered: list[str] = []
    final_actual: FinalState | None = None

    reset = client.reset(case.setup, case.setup.now or dataset.default_clock)
    session_id = reset.data.get("session_id") if reset.ok and reset.data else None
    if not isinstance(session_id, str) or not session_id:
        reason = reset.describe() if not reset.ok else "响应里没有 session_id"
        failures.append(CheckFailure(FIELD_RESET, "重置成功", reason))
    else:
        forbidden = forbidden_identifiers(
            fixtures.foreign_identifiers(case.setup.actor_id), [t.text for t in case.input_turns]
        )
        completed = True
        for n, (turn, expectation) in enumerate(
            zip(case.input_turns, case.expected_turns, strict=True), 1
        ):
            if turn.kind != SUPPORTED_KIND:
                failures.append(CheckFailure(field_kind(n), SUPPORTED_KIND, turn.kind))
                completed = False
                break
            response = client.turn(session_id, turn.text)
            if not response.ok or response.data is None:
                failures.append(CheckFailure(field_http(n), "HTTP 200", response.describe()))
                outcomes.append(
                    TurnOutcome(
                        n, turn.text, response.http_status or 0, elapsed_ms=response.elapsed_ms
                    )
                )
                completed = False
                break
            check = check_turn(
                n,
                expectation,
                response.data,
                telemetry_max=dataset.telemetry_fetch_attempts_per_turn_max,
                forbidden_ids=forbidden,
            )
            failures.extend(check.failures)
            unregistered.extend(check.unregistered_tools)
            outcomes.append(_outcome(n, turn.text, response, check))
        if completed:
            final_failures, final_actual = _final_state_failures(client, case)
            failures.extend(final_failures)

    result = EvalCaseResult(
        result_id=f"{run_id}-{case.case_id}-{repeat_index}",
        run_id=run_id,
        eval_case_id=case.case_id,
        repeat_index=repeat_index,
        passed=not failures,
        first_failed_field=failures[0].field if failures else None,
        failures=failures,
        turn_outcomes=outcomes,
        final_state_actual=final_actual,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    return result, unregistered


def progress_line(result: EvalCaseResult, repeat: int) -> str:
    verdict = "通过" if result.passed else "失败"
    return f"[进度] {result.eval_case_id} 第 {result.repeat_index}/{repeat} 次 {verdict} {result.latency_ms} ms"


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def find_unstable(results: list[EvalCaseResult]) -> dict[str, list[str]]:
    """同一用例各次的 passed、每轮 status 与 result 不完全相同时，指出差异所在回合（BR7.2）。"""
    by_case: dict[str, list[EvalCaseResult]] = {}
    for result in results:
        by_case.setdefault(result.eval_case_id, []).append(result)
    unstable: dict[str, list[str]] = {}
    for case_id, runs in by_case.items():
        first, notes = runs[0], []
        for other in runs[1:]:
            label = f"第 {other.repeat_index} 次与第 {first.repeat_index} 次"
            if other.passed != first.passed:
                notes.append(f"{label}：passed 不同")
            for index in range(max(len(first.turn_outcomes), len(other.turn_outcomes))):
                a = first.turn_outcomes[index] if index < len(first.turn_outcomes) else None
                b = other.turn_outcomes[index] if index < len(other.turn_outcomes) else None
                pair_a = (a.status, a.result) if a else None
                pair_b = (b.status, b.result) if b else None
                if _canonical(pair_a) != _canonical(pair_b):
                    notes.append(f"{label}：第 {index + 1} 轮的 status 或 result 不同")
        if notes:
            unstable[case_id] = notes
    return unstable


def _first_rule_version(results: list[EvalCaseResult]) -> str | None:
    for result in results:
        for outcome in result.turn_outcomes:
            if outcome.result and isinstance(outcome.result.get("rule_version"), str):
                return outcome.result["rule_version"]
    return None


def run_all(
    dataset: Dataset,
    fixtures: Fixtures,
    client: Client,
    *,
    repeat: int = 1,
    progress: Progress | None = None,
) -> tuple[EvalRun, list[str]]:
    """运行前检查后顺序运行全部用例；返回运行结果和出现过的未登记工具名（已去重排序）。"""
    preflight(client, dataset.cases[0], dataset.default_clock)
    run_id = uuid.uuid4().hex[:12]
    started_at = cst_timestamp()
    results: list[EvalCaseResult] = []
    tools: set[str] = set()
    for case in dataset.cases:
        for repeat_index in range(1, repeat + 1):
            result, unregistered = run_case(case, repeat_index, run_id, dataset, fixtures, client)
            results.append(result)
            tools.update(unregistered)
            if progress:
                progress(progress_line(result, repeat))
    rule_version = _first_rule_version(results)
    run = EvalRun(
        run_id=run_id,
        base_url=client.base_url,
        dataset_id=dataset.dataset_id,
        config_version=f"{dataset.dataset_id}|{rule_version or '未知'}",
        repeat=repeat,
        results=results,
        started_at=started_at,
        finished_at=cst_timestamp(),
        unstable=find_unstable(results),
        rule_version=rule_version,
    )
    return run, sorted(tools)
