"""U1 实体模型（entities.md），全部为不可变的 pydantic 值对象。

实现：BR1.1（加载时的字段校验）、BR1.2（判定结果携带 rule_version 与 lexicon_version）、
BR1.3（北京时间换算，电压和胎压保留一位小数）。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RiskLevel = Literal["RED", "YELLOW", "GREEN"]
LampName = Literal[
    "OIL_PRESSURE",
    "COOLANT_TEMP",
    "BRAKE_SYSTEM",
    "HV_SYSTEM",
    "MIL",
    "ABS_ESP",
    "TPMS",
    "AIRBAG",
    "SERVICE_REMINDER",
]
Wheel = Literal["FL", "FR", "RL", "RR"]
Role = Literal["owner", "agent", "advisor"]

# Asia/Shanghai 自 1991 年起无夏令时，固定为 UTC+8；用固定偏移避免 Windows 上缺 tzdata（BR1.3）。
BEIJING_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class LampEntry(_Frozen):
    """故障灯表中的一行。"""

    lamp: LampName
    color: Literal["red", "yellow", "green"]
    symptom_code: str = Field(min_length=1)


class RuleSet(BaseModel):
    """业务规则 CS-DEC-V1 的只读视图；资料文件中本单元不用的字段被忽略。"""

    model_config = ConfigDict(frozen=True, extra="ignore")

    version: str = Field(min_length=1)
    timezone: Literal["Asia/Shanghai"]
    symptom_risk: dict[RiskLevel, tuple[str, ...]]
    lamp_table: tuple[LampEntry, ...]
    battery_12v_low_below_v: float
    tire_low_ratio_below: float = Field(ge=0, le=1)
    cache_ttl_minutes_inclusive: int = Field(ge=0)
    max_clarifying_turns: int = Field(ge=1)
    roadside_queue: dict[RiskLevel, str]
    handoff_queue: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_symptom_levels(self) -> RuleSet:
        if not self.symptom_risk.get("RED"):
            raise ValueError("symptom_risk.RED 不能为空")
        seen: dict[str, str] = {}
        for level, codes in self.symptom_risk.items():
            for code in codes:
                if code in seen:
                    raise ValueError(f"症状码 {code} 同时属于 {seen[code]} 和 {level}")
                seen[code] = level
        return self

    def risk_of(self, symptom_code: str) -> RiskLevel | None:
        """按 symptom_risk 查症状码的风险等级，查不到返回 None。"""
        for level, codes in self.symptom_risk.items():
            if symptom_code in codes:
                return level
        return None

    def lamp_entry(self, lamp: str) -> LampEntry | None:
        """按灯名查故障灯表，查不到返回 None。"""
        for entry in self.lamp_table:
            if entry.lamp == lamp:
                return entry
        return None


class LexiconEntry(_Frozen):
    """一个红线症状码的匹配规则。

    all_of_groups 中每个子列表各命中一个词才算命中（例如 [["红"], ["油壶", "机油"]]）。
    exclude_terms 是排除短语：匹配前先从文本中去掉（例如 SMOKE_FIRE 的“打不着火”）。
    """

    symptom_code: str = Field(min_length=1)
    any_terms: tuple[str, ...] = ()
    all_of_groups: tuple[tuple[str, ...], ...] = ()
    exclude_terms: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _check_not_empty(self) -> LexiconEntry:
        if not self.any_terms and not self.all_of_groups:
            raise ValueError(f"{self.symptom_code}：any_terms 与 all_of_groups 至少有一项非空")
        if any(not group for group in self.all_of_groups):
            raise ValueError(f"{self.symptom_code}：all_of_groups 中不能有空子列表")
        return self


class RedLineLexicon(_Frozen):
    """第一道红线检查使用的同义词词典。"""

    lexicon_version: str = Field(min_length=1)
    entries: tuple[LexiconEntry, ...]


class ActorContext(_Frozen):
    """由可信登录上下文生成的身份。"""

    actor_id: str = Field(min_length=1)
    tenant: str = Field(min_length=1)
    role: Role
    owner_id: str | None = None

    @model_validator(mode="after")
    def _check_owner_id(self) -> ActorContext:
        if self.role == "owner" and self.owner_id != self.actor_id:
            raise ValueError("role 为 owner 时 owner_id 必须等于 actor_id")
        return self


class AccessDecision(_Frozen):
    """一次权限判定的结果。"""

    allowed: bool
    reason: Literal["NOT_ACCESSIBLE", "ROLE_DENIED"] | None = None


class SafetySlots(_Frozen):
    """第二道红线检查和分诊使用的槽位，由 U4 的意图识别抽取后传入。"""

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


class SafetyVerdict(_Frozen):
    """红线检查的结果；字段 pass 在 Python 中写作 pass_，序列化时用别名 pass。"""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    hit: bool
    pass_: Literal["lexicon", "slots", "none"] = Field(alias="pass")
    symptom_code: str | None = None
    risk_level: Literal["RED"] | None = None
    safety_interrupt: bool
    next_action: Literal["ROADSIDE_OFFERED"] | None = None
    citations: tuple[str, ...] = ("TRI-01",)
    rule_version: str
    lexicon_version: str


class TelemetryEvidence(_Frozen):
    """分诊时引用的车况判据输入，由 U2 的车况服务提供。"""

    source: Literal["live", "cache", "historical", "none"]
    battery_12v_v: float | None = None
    tire_bar: dict[Wheel, float] | None = None
    recommended_tire_bar: float | None = None
    active_lamps: tuple[str, ...] = ()
    fetched_at: datetime | None = None
    reason: Literal["STALE", "RATE_LIMITED", "CONSENT_REQUIRED"] | None = None

    @field_validator("battery_12v_v", "recommended_tire_bar")
    @classmethod
    def _round_one_decimal(cls, value: float | None) -> float | None:
        return None if value is None else round(value, 1)

    @field_validator("tire_bar")
    @classmethod
    def _round_tires(cls, value: dict[Wheel, float] | None) -> dict[Wheel, float] | None:
        if value is None:
            return None
        return {wheel: round(bar, 1) for wheel, bar in value.items()}

    @field_validator("fetched_at")
    @classmethod
    def _to_beijing(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("fetched_at 必须带时区")
        return value.astimezone(BEIJING_TZ)


class TriageAssessment(_Frozen):
    """一个回合的分诊结果。追问次数由 U4 的 Session 保存，这里不保存。"""

    turn_id: str = Field(min_length=1)
    status: Literal["completed", "needs_input", "unavailable"]
    risk_level: RiskLevel | None = None
    symptom_code: str | None = None
    safety_interrupt: bool = False
    next_action: (
        Literal[
            "ROADSIDE_OFFERED",
            "APPOINTMENT_OFFERED",
            "SELF_HELP_OFFERED",
            "HANDOFF_OFFERED",
            "NONE",
        ]
        | None
    ) = None
    reason: Literal["LAMP_DETAIL_REQUIRED", "CONSENT_REQUIRED", "STALE", "RATE_LIMITED"] | None = (
        None
    )
    telemetry_required: bool
    low_tire: Wheel | None = None
    citations: tuple[str, ...]
    rule_version: str
    lexicon_version: str | None = None


class RouteOutcome(_Frozen):
    """一类回合路由对应的固定结果码和必需条款号。"""

    route: str = Field(min_length=1)
    status: Literal["completed", "needs_input", "blocked", "unavailable"]
    reason: str | None = None
    next_action: str | None = None
    citations: tuple[str, ...]
