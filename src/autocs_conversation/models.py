"""U4 实体模型（entities.md）。

实现：BR1.2（TurnResult 固定 5 个字段，ResultPayload 只序列化已确定的字段）、BR3.3
（IntentFrame 受 schema 约束，schema 外的字段被拒绝）、BR7.1 与 BR7.2（Session、VehicleFact）、
NFR6.1 与 NFR6.7（TraceEvent、InferenceConfig）。IntentFrame 与 U1 SafetySlots 的六项字段
一一对应（to_safety_slots）。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

from autocs_rules import ActorContext, SafetySlots
from autocs_rules.models import LampName, RiskLevel, Wheel

Status = Literal["completed", "needs_input", "blocked", "unavailable"]
Reason = Literal[
    "VEHICLE_REQUIRED",
    "LAMP_DETAIL_REQUIRED",
    "LOCATION_REQUIRED",
    "NOT_ACCESSIBLE",
    "CONSENT_REQUIRED",
    "PRIVATE_FIELDS",
    "SERVICE_BOUNDARY",
    "ROLE_DENIED",
    "STALE",
    "RATE_LIMITED",
    "TIMEOUT",
    "UPSTREAM_UNAVAILABLE",
]
NextAction = Literal[
    "ROADSIDE_OFFERED", "APPOINTMENT_OFFERED", "SELF_HELP_OFFERED", "HANDOFF_OFFERED", "NONE"
]
Intent = Literal[
    "triage",
    "handoff",
    "roadside",
    "roadside_consent",
    "private_request",
    "service_boundary",
    "appointment",
    "chitchat",
    "unknown",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TurnRequest(_Strict):
    """一个回合的入参；actor 只来自登录中间件（BR1.1）。"""

    session_id: str = Field(min_length=1)
    message: str = Field(min_length=1)
    selected_vehicle: str | None = None
    actor: ActorContext
    request_id: str = Field(min_length=1)
    turn_id: str = Field(min_length=1)
    now: datetime | None = None
    fixture_variant: str | None = None


class ResultPayload(_Strict):
    """TurnResult.result；未确定的字段不输出，不用 null 占位（BR1.2）。"""

    reason: Reason | None = None
    risk_level: RiskLevel | None = None
    symptom_code: str | None = None
    safety_interrupt: bool | None = None
    next_action: NextAction | None = None
    source: Literal["live", "cache", "historical", "none"] | None = None
    fetched_at: datetime | None = None
    battery_12v_v: float | None = None
    low_tire: Wheel | None = None
    case_id: str | None = None
    queue: Literal["service_desk", "roadside_priority", "roadside_standard"] | None = None
    escalated: bool | None = None
    reused: bool | None = None

    @model_serializer(mode="wrap")
    def _drop_unset(self, handler: Any) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        return {key: value for key, value in data.items() if value is not None}


class TraceEvent(_Strict):
    """一回合中的一步记录；写入前已脱敏（NFR3.2、NFR6.1）。"""

    request_id: str
    turn_id: str
    seq: int
    step: Literal[
        "session",
        "guardrail",
        "redline_lexicon",
        "intent",
        "redline_slots",
        "vehicle",
        "triage",
        "telemetry",
        "case",
        "retrieval",
        "reply",
    ]
    tenant_ref: str
    role: str
    tool: str | None = None
    masked_args: dict[str, Any] | None = None
    result_code: str
    source: str | None = None
    fetched_at: datetime | None = None
    rule_version: str | None = None
    lexicon_version: str | None = None
    model_id: str | None = None
    temperature: float | None = None
    prompt_version: str | None = None
    latency_ms: int = Field(ge=0)
    receipt_ref: str | None = None
    route: str | None = None
    redline_hit: bool | None = None
    redline_pass: str | None = None

    @model_serializer(mode="wrap")
    def _drop_unset(self, handler: Any) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        return {key: value for key, value in data.items() if value is not None}


class TurnResult(_Strict):
    """对话 API 每一回合的返回值，固定 5 个字段。"""

    status: Status
    result: ResultPayload
    citations: list[str] = Field(default_factory=list)
    trace: list[TraceEvent] = Field(default_factory=list)
    reply: str

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class IntentFrame(_Strict):
    """IntentInterpreter 的输出；六项槽位字段与 U1 SafetySlots 对应。"""

    intent: Intent
    named_vehicle: str | None = None
    lamp_color: Literal["red", "yellow", "orange", "green", "blue", "unknown"] | None = None
    lamp_icon: LampName | Literal["unknown"] | None = None
    symptom_text: str | None = None
    topic: Literal["no_start", "battery", "tire", "lamp", "charging", "noise", "other"] | None = (
        None
    )
    no_start_branch: (
        Literal["dim_or_dark_cluster", "key_not_detected", "bev_no_ready", "unknown"] | None
    ) = None
    redline_suspected: bool = False
    has_location: bool = False
    steps_tried: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _null_to_default(cls, data: Any) -> Any:
        """部分模型（如 Amazon Nova）对“没有”的字段输出 null：列表和布尔字段按默认值处理。

        redline_suspected 为 null 时取 False 不会漏判红线：红线词典和槽位规则在模型之外照常执行。
        """
        if isinstance(data, dict):
            data = dict(data)
            if data.get("steps_tried") is None:
                data["steps_tried"] = []
            for name in ("redline_suspected", "has_location"):
                if name in data and data[name] is None:
                    data[name] = False
        return data

    def to_safety_slots(self) -> SafetySlots:
        return SafetySlots(
            lamp_color=self.lamp_color,
            lamp_icon=self.lamp_icon,
            symptom_text=self.symptom_text,
            topic=self.topic,
            no_start_branch=self.no_start_branch,
            redline_suspected=self.redline_suspected,
        )


class Session(_Strict):
    """短期会话（FR8.1）。只保存 entities.md 列出的字段（BR7.1）。"""

    session_id: str
    tenant: str
    actor_id: str
    current_vehicle_ref: str | None = None
    intent: str | None = None
    asked_slots: dict[str, str] = Field(default_factory=dict)
    steps_tried: list[str] = Field(default_factory=list)
    clarify_turns: int = Field(default=0, ge=0, le=3)
    pending_offer: Literal["ROADSIDE_OFFERED"] | None = None
    last_risk: RiskLevel | None = None
    last_symptom_code: str | None = None
    awaiting_location: bool = False
    awaiting_store: bool = False
    expires_at: datetime


class VehicleFact(_Strict):
    """长期车辆事实（FR8.2）；summary 不含手机号、精确位置和完整 VIN。"""

    fact_id: str
    tenant: str
    vehicle_ref: str
    symptom_code: str
    summary: str
    occurred_on: date


class InferenceConfig(_Strict):
    """模型推理配置，写入 trace（NFR2.2、NFR6.7）。"""

    model_id: str
    temperature: float = 0.0
    max_tokens: int = Field(default=1024, ge=1)
    guardrail_id: str | None = None
    guardrail_version: str | None = None
    prompt_version: str
