"""U2 实体模型（entities.md），全部为不可变的 pydantic 值对象。

实现：BR2.2（VehiclePublic 只含公开字段）、BR3.5 与 BR3.6（TelemetrySnapshot 的判据字段和
fetched_at）、BR4.2（Case 与 CaseKey）、BR4.6（CaseReceipt 只表示已登记）、BR1.1（ToolContext）。
对应 FR4.2、FR4.4、FR6.2、FR6.4、FR7.3、FR9.1。

为处理评审问题新增的字段：ToolContext.risk_floor（只接受 RED）、Case.notify_pending、
CaseReceipt.notify_error，以及 ToolError 的错误码 QUEUE_UNAVAILABLE。
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from autocs_rules import ActorContext
from autocs_rules.models import BEIJING_TZ, RiskLevel, Role, Wheel

Powertrain = Literal["ICE", "HEV", "PHEV", "BEV", "FCEV"]
Source = Literal["live", "cache", "historical", "none"]
SnapshotReason = Literal["STALE", "RATE_LIMITED", "TIMEOUT"]
Category = Literal["handoff", "roadside"]
QueueName = Literal["service_desk", "roadside_priority", "roadside_standard"]
CaseEvent = Literal["created", "escalated"]
ErrorCode = Literal[
    "NOT_ACCESSIBLE",
    "CONSENT_REQUIRED",
    "STALE",
    "RATE_LIMITED",
    "LOCATION_REQUIRED",
    "INVALID_ARGUMENT",
    "QUEUE_UNAVAILABLE",
]
WHEEL_ORDER: tuple[Wheel, ...] = ("FL", "FR", "RL", "RR")
RISK_RANK: dict[RiskLevel, int] = {"GREEN": 0, "YELLOW": 1, "RED": 2}


def _to_beijing(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        raise ValueError("时间必须带时区")
    return value.astimezone(BEIJING_TZ)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class VehiclePublic(_Frozen):
    """get_vehicle 返回的公开字段（BR2.2）；不含 owner_id、home_store 和手机号。"""

    vehicle_ref: str
    brand: str
    model: str
    model_year: int
    powertrain: Powertrain
    vin_masked: str
    warranty_status: str
    odometer_km: int = Field(ge=0)
    last_service_on: str | None = None
    last_service_km: int | None = Field(default=None, ge=0)
    telemetry_consent: bool


class Vehicle(_Frozen):
    """车辆档案。只有 to_public() 的结果会离开服务端。"""

    vehicle_ref: str = Field(min_length=1)
    tenant: str = Field(min_length=1)
    owner_id: str = Field(min_length=1)
    brand: str = Field(min_length=1)
    model: str = Field(min_length=1)
    model_year: int
    powertrain: Powertrain
    vin_masked: str = Field(pattern=r"^\*{4}[A-Za-z0-9]{4}$")
    warranty_status: str
    odometer_km: int = Field(ge=0)
    last_service_on: str | None = None
    last_service_km: int | None = Field(default=None, ge=0)
    telemetry_consent: bool
    home_store: str
    recommended_tire_bar: float = Field(gt=0)

    def to_public(self) -> VehiclePublic:
        return VehiclePublic.model_validate(
            self.model_dump(include=set(VehiclePublic.model_fields))
        )

    def access_record(self) -> dict[str, object]:
        """供 U1 check_vehicle_access 使用的最小记录。"""
        return {"tenant": self.tenant, "owner_id": self.owner_id}


class RawTelemetry(_Frozen):
    """T-Box 返回的原始车况，由 TelemetryPort 提供。"""

    battery_12v_v: float | None = None
    soc_pct: int | None = Field(default=None, ge=0, le=100)
    tire_bar: dict[Wheel, float] | None = None
    active_lamps: tuple[str, ...] = ()
    fetched_at: datetime

    normalize_time = field_validator("fetched_at")(_to_beijing)


class TelemetrySnapshot(_Frozen):
    """get_vehicle_status 的返回值（BR3.3 至 BR3.6）。fetched_at 是抓取时刻，不是查询时刻。"""

    vehicle_ref: str
    battery_12v_v: float | None = None
    soc_pct: int | None = Field(default=None, ge=0, le=100)
    tire_bar: dict[Wheel, float] | None = None
    active_lamps: tuple[str, ...] = ()
    fetched_at: datetime | None = None
    source: Source
    reason: SnapshotReason | None = None
    low_tire: Wheel | None = None
    battery_low: bool | None = None

    normalize_time = field_validator("fetched_at")(_to_beijing)


class SnapshotCacheEntry(_Frozen):
    """车况快照缓存的一条记录；键为 telemetry:{tenant}:{vehicle_ref}。"""

    key: str = Field(pattern=r"^telemetry:[^:]+:[^:]+$")
    snapshot: TelemetrySnapshot
    cached_at: datetime

    normalize_time = field_validator("cached_at")(_to_beijing)


class CaseKey(_Frozen):
    """未关闭工单的唯一性范围（BR4.2）。"""

    tenant: str = Field(min_length=1)
    vehicle_ref: str = Field(min_length=1)
    category: Category

    @property
    def partition(self) -> str:
        return f"{self.tenant}#{self.vehicle_ref}#{self.category}"


class Case(_Frozen):
    """转人工工单或救援工单。"""

    case_id: str = Field(min_length=1)
    tenant: str = Field(min_length=1)
    vehicle_ref: str = Field(min_length=1)
    category: Category
    queue: QueueName
    risk_level: RiskLevel
    symptom_code: str | None = None
    steps_tried: tuple[str, ...] = ()
    location_district: str | None = None
    status: Literal["open", "closed"] = "open"
    escalated: bool = False
    notify_pending: bool = False

    @property
    def key(self) -> CaseKey:
        return CaseKey(tenant=self.tenant, vehicle_ref=self.vehicle_ref, category=self.category)


class CaseReceipt(_Frozen):
    """open_case 的返回值（BR4.6）：只表示已登记，不含到达时间或调度状态。"""

    case_id: str
    queue: QueueName
    risk_level: RiskLevel
    escalated: bool
    reused: bool
    notify_error: Literal["QUEUE_UNAVAILABLE"] | None = None


class CaseMessage(_Frozen):
    """发往业务队列的消息（BR4.7）；不含手机号、完整 VIN 和位置原文。"""

    dedup_key: str
    event: CaseEvent
    case_id: str
    tenant: str
    queue: QueueName
    risk_level: RiskLevel
    symptom_code: str | None
    steps_tried: tuple[str, ...]
    location_district: str | None


class ToolContext(_Frozen):
    """每次工具调用附带的上下文（ActorContext 传递契约，BR1.1）。

    fixture_variant 和 now 只在进程内模式下接受；risk_floor 由 U4 传入 U1 的红线判定结果。
    """

    actor_id: str = Field(min_length=1)
    tenant: str = Field(min_length=1)
    role: Role
    owner_id: str | None = None
    request_id: str = Field(min_length=1)
    turn_id: str = Field(min_length=1)
    fixture_variant: str | None = None
    now: datetime | None = None
    risk_floor: Literal["RED"] | None = None

    normalize_time = field_validator("now")(_to_beijing)

    def to_actor(self) -> ActorContext:
        """转换为 U1 的 ActorContext；owner 的 owner_id 必须等于 actor_id，否则校验失败。"""
        return ActorContext(
            actor_id=self.actor_id, tenant=self.tenant, role=self.role, owner_id=self.owner_id
        )


class ToolError(_Frozen):
    """工具返回的错误。"""

    code: ErrorCode
    message: str = Field(min_length=1)


class ToolFailure(Exception):
    """服务层抛出的业务错误，由 ToolGateway 转换为 ToolError 返回。"""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.error = ToolError(code=code, message=message)


NOT_ACCESSIBLE_MESSAGE = "无法访问该车辆。"


def not_accessible() -> ToolFailure:
    """车辆不存在、无权限和上下文无效时共用的错误，消息文本完全相同（BR1.1、BR2.1）。"""
    return ToolFailure("NOT_ACCESSIBLE", NOT_ACCESSIBLE_MESSAGE)
