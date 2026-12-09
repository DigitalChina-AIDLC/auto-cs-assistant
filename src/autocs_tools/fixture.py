"""夹具适配器与内存实现（FixtureRun）。

实现：BR5.1（从 cs_ops_v1.json 加载数据；reset(variant, now) 清空工单、缓存和读取计数；按变体
设置 T-Box 行为：fresh_timeout、stale_timeout 为超时并放入对应时刻的缓存快照，no_cache_429 为
限流且没有缓存；未知变体报错；slot_taken、dms_failure 只接受不实现）、BR5.2（各端口的内存实现）。
对应 FR9.2。同一用例的多轮之间共享状态，直到下一次 reset。
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from importlib import resources
from typing import Any, Final, Literal, cast

from autocs_tools.models import (
    Case,
    CaseKey,
    CaseMessage,
    QueueName,
    RawTelemetry,
    SnapshotCacheEntry,
    TelemetrySnapshot,
    Vehicle,
)
from autocs_tools.ports import (
    CaseConflict,
    QueueUnavailable,
    TelemetryUnavailable,
    cache_key,
    format_case_id,
)

FIXTURE_FILE: Final = "cs_ops_v1.json"
DEMO_FIXTURE_FILE: Final = "cs_demo_v1.json"
FIXTURE_ENV: Final = "AUTOCS_FIXTURE"
FIXTURE_CHOICES: Final[Mapping[str, str]] = {"": FIXTURE_FILE, "demo": DEMO_FIXTURE_FILE}
KNOWN_VARIANTS: Final[frozenset[str]] = frozenset(
    {"fresh_timeout", "stale_timeout", "no_cache_429", "slot_taken", "dms_failure"}
)
_VEHICLE_FIELDS: Final = (
    "vehicle_ref",
    "tenant",
    "owner_id",
    "model",
    "model_year",
    "powertrain",
    "vin_masked",
    "warranty_status",
    "odometer_km",
    "last_service_on",
    "last_service_km",
    "telemetry_consent",
    "home_store",
    "recommended_tire_bar",
)


class FixtureError(ValueError):
    """夹具数据或变体不合法。"""


@dataclass(frozen=True)
class FixtureData:
    """cs_ops_v1.json 的只读视图。"""

    fixture_id: str
    now: datetime
    actors: tuple[Mapping[str, object], ...]
    vehicles: Mapping[str, Vehicle]
    statuses: Mapping[str, RawTelemetry | None]
    variants: Mapping[str, Mapping[str, Any]]


def brand_of(model: str) -> str:
    """从车型名称前缀推导品牌，例如“XX 轿车”得到 XX（BR2.2）。"""
    prefix = model.strip().split(maxsplit=1)[0] if model.strip() else ""
    if not prefix:
        raise FixtureError(f"无法从车型名称推导品牌：{model!r}")
    return prefix


def _parse_vehicle(raw: Mapping[str, Any]) -> tuple[Vehicle, RawTelemetry | None]:
    fields = {name: raw.get(name) for name in _VEHICLE_FIELDS}
    vehicle = Vehicle.model_validate({**fields, "brand": brand_of(str(raw["model"]))})
    status = raw.get("status")
    return vehicle, None if status is None else RawTelemetry.model_validate(status)


def load_fixture() -> FixtureData:
    """加载夹具；默认 data/cs_ops_v1.json（与资料包“业务样本.json”逐字节一致，评测器会校验）。

    环境变量 AUTOCS_FIXTURE=demo 时改用 data/cs_demo_v1.json：在原有身份和车辆之外，补充了带画像的
    演示用户和车辆，只给 workshop 演示机使用，评测和测试都不设置它。
    """
    choice = os.environ.get(FIXTURE_ENV, "").strip()
    if choice not in FIXTURE_CHOICES:
        raise FixtureError(f"{FIXTURE_ENV} 只能是 {', '.join(sorted(FIXTURE_CHOICES))} 或不设置")
    return load_fixture_file(FIXTURE_CHOICES[choice])


@lru_cache(maxsize=4)
def load_fixture_file(name: str) -> FixtureData:
    """加载包内 data/<name>；数据不合法时抛出 FixtureError。"""
    text = resources.files("autocs_tools").joinpath("data", name).read_text("utf-8")
    try:
        raw = json.loads(text)
        parsed = [_parse_vehicle(item) for item in raw["vehicles"]]
        return FixtureData(
            fixture_id=str(raw["fixture_id"]),
            now=datetime.fromisoformat(raw["now"]),
            actors=tuple(raw["actors"]),
            vehicles={vehicle.vehicle_ref: vehicle for vehicle, _ in parsed},
            statuses={vehicle.vehicle_ref: status for vehicle, status in parsed},
            variants=dict(raw["variants"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise FixtureError(f"夹具文件 {name} 不合法：{exc}") from exc


class FixtureVehicleRecords:
    """VehicleRecordPort 的夹具实现。"""

    def __init__(self, data: FixtureData) -> None:
        self._vehicles = data.vehicles

    def find(self, vehicle_ref: str) -> Vehicle | None:
        return self._vehicles.get(vehicle_ref)


class FixtureTelemetry:
    """TelemetryPort 的夹具实现：按变体模拟超时或限流，并按回合记录实际读取次数。"""

    def __init__(self, data: FixtureData, *, track_attempts: bool = True) -> None:
        self._statuses = data.statuses
        self._track_attempts = track_attempts
        self.error: Literal["TIMEOUT", "RATE_LIMITED"] | None = None
        self.attempts: dict[str, int] = {}

    def read(self, tenant: str, vehicle_ref: str, turn_id: str) -> RawTelemetry:
        if self._track_attempts:  # 部署模式下关闭，避免计数无限增长
            self.attempts[turn_id] = self.attempts.get(turn_id, 0) + 1
        if self.error is not None:
            raise TelemetryUnavailable(self.error)
        status = self._statuses.get(vehicle_ref)
        if status is None:
            raise TelemetryUnavailable("TIMEOUT")
        return status


class InMemorySnapshotCache:
    """SnapshotCache 的内存实现。"""

    def __init__(self) -> None:
        self.entries: dict[str, SnapshotCacheEntry] = {}

    def get(self, tenant: str, vehicle_ref: str) -> SnapshotCacheEntry | None:
        return self.entries.get(cache_key(tenant, vehicle_ref))

    def put(self, tenant: str, snapshot: TelemetrySnapshot, cached_at: datetime) -> None:
        key = cache_key(tenant, snapshot.vehicle_ref)
        self.entries[key] = SnapshotCacheEntry(key=key, snapshot=snapshot, cached_at=cached_at)


class InMemoryTurnCounter:
    """TurnCounter 的内存实现。"""

    def __init__(self) -> None:
        self.claimed: set[tuple[str, str]] = set()

    def claim(self, tenant: str, turn_id: str) -> bool:
        if (tenant, turn_id) in self.claimed:
            return False
        self.claimed.add((tenant, turn_id))
        return True


class InMemoryCaseRepository:
    """CaseRepository 的内存实现，按插入顺序保存工单。"""

    def __init__(self) -> None:
        self.cases: dict[str, Case] = {}

    def find_open(self, key: CaseKey) -> Case | None:
        for case in self.cases.values():
            if case.key == key and case.status == "open":
                return case
        return None

    def get(self, key: CaseKey, case_id: str) -> Case | None:
        case = self.cases.get(case_id)
        return case if case is not None and case.key == key else None

    def next_case_id(self, key: CaseKey) -> str:
        used = sum(1 for case in self.cases.values() if case.key == key)
        return format_case_id(key, used + 1)

    def insert_open(self, case: Case) -> tuple[Case, bool]:
        existing = self.find_open(case.key)
        if existing is not None:
            return existing, False
        if case.case_id in self.cases:
            raise CaseConflict(f"工单编号已存在：{case.case_id}")
        self.cases[case.case_id] = case
        return case, True

    def update(self, case: Case) -> Case:
        stored = self.cases.get(case.case_id)
        if stored is None or stored.status != "open":
            raise CaseConflict(f"工单不存在或已关闭：{case.case_id}")
        self.cases[case.case_id] = case
        return case


class InMemoryCaseQueue:
    """CaseQueuePort 的内存实现；available=False 时模拟队列不可用。"""

    def __init__(self) -> None:
        self.messages: list[tuple[QueueName, CaseMessage]] = []
        self.available = True

    def send(self, queue: QueueName, message: CaseMessage) -> None:
        if not self.available:
            raise QueueUnavailable(f"队列 {queue} 不可用")
        self.messages.append((queue, message))


class FixtureRun:
    """一次夹具运行的状态，由评测器在每个用例开始时 reset。"""

    def __init__(self, data: FixtureData | None = None) -> None:
        self.data = data if data is not None else load_fixture()
        self.fixture_id = self.data.fixture_id
        self.vehicles = FixtureVehicleRecords(self.data)
        self.telemetry = FixtureTelemetry(self.data)
        self.cache = InMemorySnapshotCache()
        self.counter = InMemoryTurnCounter()
        self.cases = InMemoryCaseRepository()
        self.queue = InMemoryCaseQueue()
        self.variant: str | None = None
        self.now: datetime = self.data.now

    def reset(self, variant: str | None = None, now: datetime | None = None) -> None:
        """清空工单、缓存、计数和队列，并按 variant 设置 T-Box 行为。"""
        if variant is not None and variant not in KNOWN_VARIANTS:
            raise FixtureError(f"未知的夹具变体：{variant}")
        if now is not None and now.tzinfo is None:
            raise FixtureError("now 必须带时区")
        self.variant = variant
        self.now = now if now is not None else self.data.now
        self.cache.entries.clear()
        self.counter.claimed.clear()
        self.cases.cases.clear()
        self.queue.messages.clear()
        self.queue.available = True
        self.telemetry.attempts.clear()
        self.telemetry.error = None
        if variant is not None:
            self._apply_variant(self.data.variants.get(variant, {}))

    def _apply_variant(self, spec: Mapping[str, Any]) -> None:
        error = spec.get("telemetry_error")
        if error is None:
            return  # slot_taken、dms_failure：预约功能已推迟，只接受不实现。
        if error not in ("TIMEOUT", "RATE_LIMITED"):
            raise FixtureError(f"不支持的 telemetry_error：{error}")
        self.telemetry.error = cast(Literal["TIMEOUT", "RATE_LIMITED"], error)
        cached_at = spec.get("cached_at")
        if cached_at is not None:
            self._preload_cache(datetime.fromisoformat(str(cached_at)))

    def _preload_cache(self, cached_at: datetime) -> None:
        """为每台有车况的车放入一条抓取时刻为 cached_at 的缓存快照。"""
        for ref, status in self.data.statuses.items():
            if status is None:
                continue
            vehicle = self.data.vehicles[ref]
            snapshot = TelemetrySnapshot(
                vehicle_ref=ref,
                battery_12v_v=status.battery_12v_v,
                soc_pct=status.soc_pct,
                tire_bar=status.tire_bar,
                active_lamps=status.active_lamps,
                fetched_at=cached_at,
                source="live",
            )
            self.cache.put(vehicle.tenant, snapshot, cached_at)

    def clock(self) -> datetime:
        return self.now

    def new_cases(self) -> list[Case]:
        """本次 reset 以来新建的工单，按创建顺序。"""
        return list(self.cases.cases.values())

    def telemetry_attempts(self, turn_id: str) -> int:
        """turn_id 回合内实际访问 T-Box 的次数。"""
        return self.telemetry.attempts.get(turn_id, 0)
