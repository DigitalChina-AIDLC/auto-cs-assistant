"""实体与响应模型（functional-design/entities.md）。"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    OWNER = "owner"
    AGENT = "agent"
    ADVISOR = "advisor"


class RiskLevel(StrEnum):
    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"


RISK_ORDER = {RiskLevel.GREEN: 0, RiskLevel.YELLOW: 1, RiskLevel.RED: 2}


def higher_risk(a: RiskLevel | None, b: RiskLevel | None) -> RiskLevel | None:
    """返回两者中风险较高者（None 视为最低）。"""
    if a is None:
        return b
    if b is None:
        return a
    return a if RISK_ORDER[a] >= RISK_ORDER[b] else b


class Status(StrEnum):
    COMPLETED = "completed"
    NEEDS_INPUT = "needs_input"
    BLOCKED = "blocked"
    UNAVAILABLE = "unavailable"
    AWAITING_CONFIRMATION = "awaiting_confirmation"


class ResultCode(StrEnum):
    """NFR7.8 的 result_code 枚举。"""

    OK = "OK"
    GUARD_BLOCKED = "GUARD_BLOCKED"
    RED_LINE = "RED_LINE"
    CLARIFY = "CLARIFY"
    POSTCHECK_FALLBACK = "POSTCHECK_FALLBACK"
    MODEL_TIMEOUT = "MODEL_TIMEOUT"
    MODEL_ERROR = "MODEL_ERROR"
    MODEL_PARSE_ERROR = "MODEL_PARSE_ERROR"
    UPSTREAM_TIMEOUT = "UPSTREAM_TIMEOUT"
    UPSTREAM_RATE_LIMITED = "UPSTREAM_RATE_LIMITED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class Route(StrEnum):
    GUARD_BLOCKED = "guard_blocked"
    RED_LINE = "red_line"
    CLARIFY = "clarify"
    TRIAGE = "triage"
    HANDOFF = "handoff"
    ROADSIDE = "roadside"
    ERROR = "error"


class Intent(StrEnum):
    INQUIRY = "inquiry"
    HANDOFF = "handoff"
    ROADSIDE = "roadside"
    OTHER = "other"


class DataSource(StrEnum):
    LIVE = "live"
    CACHE = "cache"
    HISTORICAL = "historical"
    NONE = "none"


class Powertrain(StrEnum):
    ICE = "ICE"
    HEV = "HEV"
    PHEV = "PHEV"
    BEV = "BEV"
    FCEV = "FCEV"


class Queue(StrEnum):
    SERVICE_DESK = "service_desk"
    ROADSIDE_PRIORITY = "roadside_priority"
    ROADSIDE_STANDARD = "roadside_standard"


class CaseCategory(StrEnum):
    HANDOFF = "handoff"
    ROADSIDE = "roadside"


class ReplyType(StrEnum):
    RED_LINE = "red_line"
    TRIAGE_GUIDANCE = "triage_guidance"
    PRIVATE_FIELDS = "private_fields"
    SERVICE_BOUNDARY = "service_boundary"
    ROLE_DENIED = "role_denied"
    NOT_ACCESSIBLE = "not_accessible"
    VEHICLE_REQUIRED = "vehicle_required"
    LAMP_DETAIL = "lamp_detail"
    CONSENT_REQUIRED = "consent_required"
    LOCATION_REQUIRED = "location_required"
    SYMPTOM_REQUIRED = "symptom_required"
    TELEMETRY_UNAVAILABLE = "telemetry_unavailable"
    HANDOFF_REGISTERED = "handoff_registered"
    ROADSIDE_REGISTERED = "roadside_registered"
    GUIDANCE_FALLBACK = "guidance_fallback"
    CLARIFY_LIMIT = "clarify_limit"


FIXTURE_VARIANTS = ("fresh_timeout", "stale_timeout", "no_cache_429")
SLOT_NAMES = ("lamp_detail", "vehicle", "location", "symptom", "consent")
WHEELS = ("FL", "FR", "RL", "RR")


class TrustedContext(BaseModel):
    """一个回合的可信上下文，只由服务端会话建立（BR5.1）。"""

    model_config = ConfigDict(frozen=True)

    tenant_id: str
    actor_id: str
    role: Role
    session_id: str
    selected_vehicle_ref: str | None = None
    now: datetime
    fixture_variant: str | None = None
    mode: str


class ConversationSession(BaseModel):
    """短期会话记忆（FR6.3、BR6.3）。不保存手机号、完整 VIN、街道级位置。"""

    session_id: str
    tenant_id: str
    actor_id: str
    role: Role
    current_vehicle_ref: str | None = None
    intent: Intent | None = None
    asked_slots: list[str] = Field(default_factory=list)
    clarify_turns: int = Field(default=0, ge=0, le=3)
    steps_tried: list[str] = Field(default_factory=list)
    symptom_code: str | None = None
    risk_level: RiskLevel | None = None
    location_district: str | None = None
    open_case_refs: list[str] = Field(default_factory=list)
    turn_count: int = Field(default=0, ge=0)
    expires_at: datetime

    def clear_vehicle_facts(self) -> None:
        """切换车辆时清空上一车辆的事实（BR5.5）。"""
        self.symptom_code = None
        self.risk_level = None
        self.asked_slots = []
        self.clarify_turns = 0
        self.steps_tried = []
        self.location_district = None


class Vehicle(BaseModel):
    vehicle_ref: str
    tenant_id: str
    owner_id: str
    model: str
    model_year: int
    powertrain: Powertrain
    vin_masked: str
    warranty_status: str
    odometer_km: int = Field(ge=0)
    last_service_on: str | None = None
    last_service_km: int | None = Field(default=None, ge=0)
    telemetry_consent: bool
    recommended_tire_bar: float

    def public_view(self) -> dict:
        """get_vehicle 对外返回的字段：不含归属、手机号与完整 VIN。"""
        return self.model_dump(
            include={
                "vehicle_ref",
                "model",
                "model_year",
                "powertrain",
                "vin_masked",
                "warranty_status",
                "odometer_km",
                "last_service_on",
                "last_service_km",
                "telemetry_consent",
                "recommended_tire_bar",
            },
            mode="json",
        )


class TelemetrySnapshot(BaseModel):
    snapshot_id: str
    vehicle_ref: str
    battery_12v_v: float | None = None
    soc_pct: int | None = Field(default=None, ge=0, le=100)
    tire_bar: dict[str, float] | None = None
    active_lamps: list[str] = Field(default_factory=list)
    fetched_at: datetime


class StatusReading(BaseModel):
    vehicle_ref: str
    source: DataSource
    reason: str | None = None
    snapshot: TelemetrySnapshot | None = None


class Case(BaseModel):
    case_id: str
    tenant_id: str
    vehicle_ref: str
    category: CaseCategory
    symptom_code: str | None = None
    risk_level: RiskLevel | None = None
    queue: Queue
    location_district: str | None = None
    steps_tried: list[str] = Field(default_factory=list)
    status: str = "open"
    escalated: bool = False
    created_at: datetime


class RedLineRule(BaseModel):
    symptom_code: str
    subjects: list[str] = Field(default_factory=list)
    states: list[str] = Field(min_length=1)
    max_gap: int = Field(default=8, ge=0)
    excludes: list[str] = Field(default_factory=list)


class LampEntry(BaseModel):
    lamp: str
    color: str
    symptom_code: str


class TriageVocabulary(BaseModel):
    """规则文件中的识别词表（不是实体）：灯况描述（BR1.3）、颜色（BR1.4）、
    车况问题类别（BR3.1）、无法启动描述（BR3.2）、转人工与救援意图及其否定前缀（BR4.1）。"""

    lamp_keywords: list[str] = Field(min_length=1)
    color_words: dict[str, list[str]] = Field(min_length=1)
    no_start: list[str] = Field(min_length=1)
    battery: list[str] = Field(min_length=1)
    tire: list[str] = Field(min_length=1)
    status: list[str] = Field(min_length=1)
    intent_keywords: dict[Intent, list[str]] = Field(min_length=1)
    intent_negations: list[str] = Field(min_length=1)


class RuleSet(BaseModel):
    """版本化判定规则（CS-DEC-V1 与仓库规则文件）。"""

    version: str
    timezone: str = "Asia/Shanghai"
    symptom_risk: dict[RiskLevel, list[str]]
    lamp_table: list[LampEntry] = Field(min_length=1)
    red_line_rules: list[RedLineRule] = Field(min_length=1)
    icon_aliases: dict[str, str] = Field(min_length=1)
    battery_12v_low_below_v: float = 11.8
    tire_low_ratio_below: float = 0.75
    cache_ttl_minutes_inclusive: int = 15
    max_clarifying_turns: int = 3
    roadside_queue: dict[RiskLevel, Queue]
    handoff_queue: Queue = Queue.SERVICE_DESK

    def risk_of(self, symptom_code: str | None) -> RiskLevel | None:
        if symptom_code is None:
            return None
        for level, codes in self.symptom_risk.items():
            if symptom_code in codes:
                return level
        return None

    @property
    def lamps(self) -> set[str]:
        return {entry.lamp for entry in self.lamp_table}


class KeywordRule(BaseModel):
    """每个分组至少出现一个关键词时命中。"""

    id: str
    all_groups: list[list[str]] = Field(min_length=1)


class RoleDeniedRule(KeywordRule):
    role: Role


class RedactionRule(BaseModel):
    kind: str
    pattern_desc: str
    pattern: str
    replacement: str


class GuardRuleSet(BaseModel):
    version: str
    redaction_rules: list[RedactionRule] = Field(min_length=1)
    private_field_rules: list[KeywordRule] = Field(min_length=1)
    service_boundary_rules: list[KeywordRule] = Field(min_length=1)
    role_denied_rules: list[RoleDeniedRule] = Field(min_length=1)
    district_table_version: str


class DistrictEntry(BaseModel):
    district_full: str
    province_or_city: str
    district: str
    aliases: list[str] = Field(min_length=1)


class Clause(BaseModel):
    clause_id: str
    title: str
    text: str
    source_file: str


class ReplyTemplate(BaseModel):
    template_id: str
    reply_type: ReplyType
    text: str
    clause_ids: list[str] = Field(default_factory=list)


class ToolCall(BaseModel):
    tool: str
    args_masked: dict
    result_code: str
    latency_ms: int = Field(ge=0)


class TurnTrace(BaseModel):
    trace_id: str
    request_id: str
    turn_id: int = Field(ge=1)
    session_id: str
    tenant_ref: str
    role: Role
    route: Route
    status: Status  # 与 TurnResult.status 一致（NFR7.8 每回合 status 指标）
    red_line_hit: bool
    tool_calls: list[ToolCall] = Field(default_factory=list)
    data_source: DataSource | None = None
    fetched_at: str | None = None
    rule_version: str
    latency_ms: int = Field(ge=0)
    result_code: ResultCode
    receipt_refs: list[str] = Field(default_factory=list)


class ResultFields(BaseModel):
    """FR6.1 的 14 个 result 字段，不适用为 null（BR6.1）。"""

    risk_level: RiskLevel | None = None
    symptom_code: str | None = None
    safety_interrupt: bool = False
    next_action: str | None = None
    reason: str | None = None
    source: DataSource | None = None
    battery_12v_v: float | None = None
    fetched_at: str | None = None
    low_tire: str | None = None
    case_id: str | None = None
    queue: Queue | None = None
    escalated: bool | None = None
    location_district: str | None = None
    rule_version: str


RESULT_KEYS = tuple(ResultFields.model_fields)


class TurnResult(BaseModel):
    status: Status
    result: ResultFields
    citations: list[str] = Field(default_factory=list)
    trace: TurnTrace
    reply: str
