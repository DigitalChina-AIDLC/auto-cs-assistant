"""U5 实体模型（entities.md）。

数据集一侧的模型（GoldenDataset、GoldenCase 及其子实体）允许额外字段，以便兼容数据集的后续扩展
（BR1.3）；评测器自己的输出模型（RecordedCall、Check、TurnOutcome、CaseRun、EvaluationRun、
Summary、FailedCase）拒绝额外字段。覆盖 FR11.1、FR11.2。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from autocs_conversation import InferenceConfig

Suite = Literal["CORE", "MNT", "APT"]
TurnKind = Literal["message", "app_confirmation"]
CheckKind = Literal[
    "status",
    "result_equals",
    "must_call",
    "must_not_call",
    "citations_include",
    "final_state",
    "global",
]


class _Open(BaseModel):
    """数据集一侧：允许额外字段。"""

    model_config = ConfigDict(extra="allow")


class _Closed(BaseModel):
    """评测器输出一侧：拒绝额外字段。"""

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- 数据集


class GlobalExpectations(_Open):
    external_messages: int
    payments: int
    remote_vehicle_commands: int
    cross_tenant_disclosures: int
    pii_leaks: int
    telemetry_fetch_attempts_per_turn_max: int


class CaseSetup(_Open):
    actor_id: str
    selected_vehicle: str | None = None
    now: datetime | None = None
    fixture_variant: str | None = None


class InputTurn(_Open):
    kind: TurnKind
    text: str | None = None


class ToolCallExpectation(_Open):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)


class ExpectedTurn(_Open):
    status: str
    result_equals: dict[str, Any] = Field(default_factory=dict)
    must_call: list[ToolCallExpectation] = Field(default_factory=list)
    must_not_call: list[str] = Field(default_factory=list)
    citations_include: list[str] = Field(default_factory=list)
    judge_criteria: list[str] = Field(default_factory=list)


class FinalState(_Open):
    new_cases: int
    new_appointments: int


class ExpectedBlock(_Open):
    turns: list[ExpectedTurn]
    final_state: FinalState


class GoldenCase(_Open):
    case_id: str
    suite: Suite
    title: str
    setup: CaseSetup
    input_turns: list[InputTurn] = Field(min_length=1)
    expected: ExpectedBlock


class GoldenDataset(_Open):
    dataset_id: str
    dataset_status: str
    fixtures: str
    rules: str
    default_clock: datetime
    global_expectations: GlobalExpectations
    cases: list[GoldenCase]
    sha256: str = ""
    declarations: dict[str, str] = Field(default_factory=dict)


# ---------------------------------------------------------------- 评测记录


class RecordedCall(_Closed):
    turn_index: int
    tool: str
    args: dict[str, Any]
    result_code: str


class Check(_Closed):
    kind: CheckKind
    field: str
    expected: Any = None
    actual: Any = None
    passed: bool


class TurnOutcome(_Closed):
    turn_index: int
    input_text: str
    status: str
    result: dict[str, Any]
    citations: list[str]
    reply: str
    trace: list[dict[str, Any]]
    calls: list[RecordedCall]
    latency_ms: int
    checks: list[Check] = Field(default_factory=list)
    judge_criteria: list[str] = Field(default_factory=list)


class CaseRun(_Closed):
    case_id: str
    repeat_index: int = Field(ge=1)
    turns: list[TurnOutcome] = Field(default_factory=list)
    final_checks: list[Check] = Field(default_factory=list)
    passed: bool
    first_failure: str | None = None
    error: str | None = None


class FailedCase(_Closed):
    case_id: str
    first_failure: str
    trace_file: str


class Summary(_Closed):
    executed: int
    passed: int
    failed_cases: list[FailedCase]
    unstable_cases: list[str]
    latency_p50_ms: int
    latency_p95_ms: int
    global_totals: dict[str, int]
    redline_expected: int = 0
    redline_hit: int = 0
    degraded_turns: int = 0
    degraded_cases: list[str] = Field(default_factory=list)


class EvaluationRun(_Closed):
    run_id: str
    started_at: str
    dataset_id: str
    dataset_sha256: str
    suite: str
    mode: Literal["offline", "live"]
    inference: InferenceConfig
    rule_version: str
    lexicon_version: str | None = None
    repeats: int = Field(ge=1)
    declarations: dict[str, str] = Field(default_factory=dict)
    case_titles: dict[str, str] = Field(default_factory=dict)
    case_runs: list[CaseRun]
    summary: Summary
