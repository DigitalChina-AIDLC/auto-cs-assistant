"""评测的实体（entities.md）：只存在于一次运行的内存里，以及可选写出的结果文件中。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# 失败字段（CheckFailure.field）的格式集中在这里（BR6.3）。
FIELD_RESET = "reset"
FIELD_FINAL_NEW_CASES = "final_state.new_cases"
FIELD_FINAL_NEW_APPOINTMENTS = "final_state.new_appointments"
FIELD_TELEMETRY = "global.telemetry_fetch_attempts"
FIELD_PII = "global.pii_leaks"
FIELD_CROSS_TENANT = "global.cross_tenant_disclosures"


def field_status(n: int) -> str:
    return f"T{n}.status"


def field_result_equals(n: int, pointer: str) -> str:
    return f"T{n}.result_equals[{pointer}]"


def field_must_call(n: int, tool: str) -> str:
    return f"T{n}.must_call[{tool}]"


def field_must_not_call(n: int, tool: str) -> str:
    return f"T{n}.must_not_call[{tool}]"


def field_citations_include(n: int, clause: str) -> str:
    return f"T{n}.citations_include[{clause}]"


def field_http(n: int) -> str:
    return f"T{n}.http"


def field_kind(n: int) -> str:
    return f"T{n}.kind"


@dataclass(frozen=True)
class Setup:
    actor_id: str
    selected_vehicle: str | None = None
    now: str | None = None
    fixture_variant: str | None = None


@dataclass(frozen=True)
class InputTurn:
    kind: str
    text: str


@dataclass(frozen=True)
class MustCall:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TurnExpectation:
    status: str
    result_equals: dict[str, Any] = field(default_factory=dict)
    must_call: list[MustCall] = field(default_factory=list)
    must_not_call: list[str] = field(default_factory=list)
    citations_include: list[str] = field(default_factory=list)
    judge_criteria: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class FinalState:
    new_cases: int
    new_appointments: int


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    title: str
    setup: Setup
    input_turns: list[InputTurn]
    expected_turns: list[TurnExpectation]
    final_state: FinalState


@dataclass
class CheckFailure:
    field: str
    expected: Any
    actual: Any
    trace_id: str | None = None


@dataclass
class ReviewItem:
    criterion: str
    reply: str


@dataclass
class TurnOutcome:
    turn_index: int
    sent_text: str
    http_status: int
    status: str | None = None
    result: dict | None = None
    citations: list[str] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)
    reply: str | None = None
    elapsed_ms: int = 0
    trace_latency_ms: int | None = None
    review_items: list[ReviewItem] = field(default_factory=list)
    trace: dict | None = None


@dataclass
class EvalCaseResult:
    result_id: str
    run_id: str
    eval_case_id: str
    repeat_index: int
    passed: bool
    first_failed_field: str | None
    failures: list[CheckFailure]
    turn_outcomes: list[TurnOutcome]
    final_state_actual: FinalState | None
    latency_ms: int


@dataclass
class EvalRun:
    run_id: str
    base_url: str
    dataset_id: str
    config_version: str
    repeat: int
    results: list[EvalCaseResult]
    started_at: str = ""
    finished_at: str = ""
    # 重复运行时不稳定的用例：用例编号 -> 差异所在回合说明（BR7.2）
    unstable: dict[str, list[str]] = field(default_factory=dict)
    rule_version: str | None = None
