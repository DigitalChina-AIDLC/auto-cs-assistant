"""车辆工具：get_vehicle、get_vehicle_status 与只读归属查询（BR2.2、BR3.3、BR5.2、NFR5.1）。

接口名称、参数与 MCP工具定义.json 一致；第一天由夹具实现，之后可换成 AgentCore Gateway 后端。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .clock import parse_iso
from .fixtures import FixtureStore
from .models import DataSource, Role, StatusReading, TelemetrySnapshot, TrustedContext, Vehicle
from .rules_loader import RuleConfigError, read_json

NOT_ACCESSIBLE = "NOT_ACCESSIBLE"
CONSENT_REQUIRED = "CONSENT_REQUIRED"
TIMEOUT = "TIMEOUT"
RATE_LIMITED = "RATE_LIMITED"
OK = "OK"


class ToolArgumentError(ValueError):
    """工具参数不符合 MCP inputSchema。"""


class ToolSchemas:
    """MCP工具定义.json 中各工具的 inputSchema。"""

    def __init__(self, schemas: dict[str, dict]) -> None:
        self._schemas = schemas

    @classmethod
    def load(cls, path: Path) -> ToolSchemas:
        data = read_json(path)
        try:
            return cls({tool["name"]: tool["inputSchema"] for tool in data["tools"]})
        except (KeyError, TypeError) as exc:
            raise RuleConfigError(f"MCP 工具定义格式错误（{path}）：{exc}") from exc

    def validate(self, tool: str, args: dict) -> None:
        schema = self._schemas.get(tool)
        if schema is None:
            raise ToolArgumentError(f"未知工具：{tool}")
        validate_args(schema, args)


def _check_property(name: str, spec: dict, value: object) -> None:
    if "enum" in spec and value not in spec["enum"]:
        raise ToolArgumentError(f"参数 {name} 取值不在枚举内：{value!r}")
    expected = spec.get("type")
    if expected == "string":
        if not isinstance(value, str):
            raise ToolArgumentError(f"参数 {name} 必须是字符串")
        if len(value) < spec.get("minLength", 0):
            raise ToolArgumentError(f"参数 {name} 长度不足")
    elif expected == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            raise ToolArgumentError(f"参数 {name} 必须是整数")
        if value < spec.get("minimum", value):
            raise ToolArgumentError(f"参数 {name} 小于最小值")
    elif expected == "array":
        if not isinstance(value, list):
            raise ToolArgumentError(f"参数 {name} 必须是数组")
        item_type = spec.get("items", {}).get("type")
        if item_type == "string" and not all(isinstance(item, str) for item in value):
            raise ToolArgumentError(f"参数 {name} 的元素必须是字符串")


def validate_args(schema: dict, args: dict) -> None:
    """按 MCP inputSchema 校验参数（type、required、additionalProperties、enum、minLength 等）。"""
    if not isinstance(args, dict):
        raise ToolArgumentError("参数必须是对象")
    properties = schema.get("properties", {})
    missing = [key for key in schema.get("required", []) if key not in args]
    if missing:
        raise ToolArgumentError(f"缺少必填参数：{missing}")
    if schema.get("additionalProperties") is False:
        extra = sorted(set(args) - set(properties))
        if extra:
            raise ToolArgumentError(f"不允许的参数：{extra}")
    for name, value in args.items():
        _check_property(name, properties.get(name, {}), value)


@dataclass(frozen=True)
class VehicleLookup:
    code: str
    vehicle: Vehicle | None = None


@dataclass(frozen=True)
class StatusFetch:
    reading: StatusReading
    upstream_code: str


def _snapshot(vehicle_ref: str, raw: dict, fetched_at: datetime) -> TelemetrySnapshot:
    tire = raw.get("tire_bar")
    battery = raw.get("battery_12v_v")
    return TelemetrySnapshot(
        snapshot_id=f"{vehicle_ref}@{fetched_at.isoformat()}",
        vehicle_ref=vehicle_ref,
        battery_12v_v=round(battery, 1) if battery is not None else None,
        soc_pct=raw.get("soc_pct"),
        tire_bar={wheel: round(bar, 1) for wheel, bar in tire.items()} if tire else None,
        active_lamps=list(raw.get("active_lamps") or []),
        fetched_at=fetched_at,
    )


class VehicleService:
    """车辆档案与车况读取，所有查询都按可信上下文的 tenant_id 与角色校验归属。"""

    def __init__(
        self,
        fixtures: FixtureStore,
        schemas: ToolSchemas,
        classify_cache: Callable[[datetime, datetime], DataSource],
    ) -> None:
        self._fixtures = fixtures
        self._schemas = schemas
        self._classify_cache = classify_cache

    def check_access(self, ctx: TrustedContext, vehicle_ref: str) -> Vehicle | None:
        """BR5.2：车主只能访问本人本租户车辆；坐席与顾问可访问本租户车辆。"""
        vehicle = self._fixtures.vehicle(vehicle_ref)
        if vehicle is None or vehicle.tenant_id != ctx.tenant_id:
            return None
        if ctx.role == Role.OWNER and vehicle.owner_id != ctx.actor_id:
            return None
        return vehicle

    def list_owned(self, actor_id: str) -> list[Vehicle]:
        return [v for v in self._fixtures.vehicles() if v.owner_id == actor_id]

    def get_vehicle(self, ctx: TrustedContext, args: dict) -> VehicleLookup:
        self._schemas.validate("get_vehicle", args)
        vehicle = self.check_access(ctx, args["vehicle_ref"])
        if vehicle is None:
            return VehicleLookup(NOT_ACCESSIBLE)
        return VehicleLookup(OK, vehicle)

    def get_vehicle_status(self, ctx: TrustedContext, args: dict) -> StatusFetch:
        self._schemas.validate("get_vehicle_status", args)
        ref = args["vehicle_ref"]
        vehicle = self.check_access(ctx, ref)
        if vehicle is None:
            return StatusFetch(self._none(ref, NOT_ACCESSIBLE), NOT_ACCESSIBLE)
        if not vehicle.telemetry_consent:
            return StatusFetch(self._none(ref, CONSENT_REQUIRED), CONSENT_REQUIRED)
        raw = self._fixtures.raw_status(ref) or {}
        detail = self._fixtures.variant_detail(ctx.fixture_variant)
        error = detail.get("telemetry_error") if detail else None
        if not error:
            fetched = parse_iso(raw["fetched_at"])
            snapshot = _snapshot(ref, raw, fetched)
            return StatusFetch(
                StatusReading(vehicle_ref=ref, source=DataSource.LIVE, snapshot=snapshot), OK
            )
        return StatusFetch(self._from_cache(ctx, ref, raw, detail), error)

    def _from_cache(self, ctx: TrustedContext, ref: str, raw: dict, detail: dict) -> StatusReading:
        cached_at = detail.get("cached_at")
        if not cached_at:
            return self._none(ref, RATE_LIMITED)
        snapshot = _snapshot(ref, raw, parse_iso(cached_at))
        source = self._classify_cache(ctx.now, snapshot.fetched_at)
        reason = "STALE" if source == DataSource.HISTORICAL else None
        return StatusReading(vehicle_ref=ref, source=source, reason=reason, snapshot=snapshot)

    @staticmethod
    def _none(ref: str, reason: str) -> StatusReading:
        return StatusReading(vehicle_ref=ref, source=DataSource.NONE, reason=reason)
