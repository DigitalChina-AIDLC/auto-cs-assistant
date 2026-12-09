"""车况服务（TelemetryService），按 functional-spec.md 的 WF2 实现。

实现：BR3.1（未授权车况返回 CONSENT_REQUIRED，不读取 T-Box）、BR3.2（按 tenant#turn_id 计数，
同一回合内所有车辆合计最多一次实时读取；同一回合同一车辆的第二次调用返回第一次的结果；同一回合的
第二台车不再实时读取，直接按缓存降级，没有缓存时返回 none 和 RATE_LIMITED）、BR3.3（live 并写入
缓存）、BR3.4（按缓存中快照的 fetched_at 计算缓存年龄：不超过 15 分钟为 cache，超过为 historical
和 STALE，没有缓存为 none 加上游原因）、BR3.5（battery_low 与 low_tire 判据，阈值来自 U1 RuleSet）、
BR3.6（fetched_at 是快照的抓取时刻，从不写入 now）。对应 FR4.1 至 FR4.4。
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from datetime import datetime, timedelta
from typing import Final

from autocs_rules import RuleSet
from autocs_tools.models import (
    WHEEL_ORDER,
    SnapshotReason,
    TelemetrySnapshot,
    ToolContext,
    ToolFailure,
    Vehicle,
)
from autocs_tools.ports import (
    CacheUnavailable,
    SnapshotCache,
    StorageUnavailable,
    TelemetryPort,
    TelemetryUnavailable,
    TurnCounter,
)
from autocs_tools.services.vehicle import VehicleService

_LOG = logging.getLogger("autocs_tools.telemetry")
CONSENT_REQUIRED_MESSAGE: Final = "车主未授权读取车况。"
MEMO_LIMIT: Final = 4096

MemoKey = tuple[str, str, str]


class TurnMemo:
    """同一回合同一车辆的第一次结果；容量有限，超出时淘汰最早的记录。"""

    def __init__(self, limit: int = MEMO_LIMIT) -> None:
        self._limit = limit
        self._items: OrderedDict[MemoKey, TelemetrySnapshot] = OrderedDict()

    def get(self, key: MemoKey) -> TelemetrySnapshot | None:
        return self._items.get(key)

    def put(self, key: MemoKey, snapshot: TelemetrySnapshot) -> None:
        self._items[key] = snapshot
        while len(self._items) > self._limit:
            self._items.popitem(last=False)

    def clear(self) -> None:
        self._items.clear()


def with_criteria(
    snapshot: TelemetrySnapshot, vehicle: Vehicle, rules: RuleSet
) -> TelemetrySnapshot:
    """按 RuleSet 计算 battery_low 和 low_tire（BR3.5）。"""
    battery = snapshot.battery_12v_v
    battery_low = None if battery is None else battery < rules.battery_12v_low_below_v
    low_tire = None
    if snapshot.tire_bar:
        threshold = vehicle.recommended_tire_bar * rules.tire_low_ratio_below
        lows = [
            (bar, WHEEL_ORDER.index(wheel), wheel)
            for wheel, bar in snapshot.tire_bar.items()
            if bar < threshold
        ]
        low_tire = min(lows)[2] if lows else None
    return snapshot.model_copy(update={"battery_low": battery_low, "low_tire": low_tire})


class TelemetryService:
    def __init__(
        self,
        vehicles: VehicleService,
        telemetry: TelemetryPort,
        cache: SnapshotCache,
        counter: TurnCounter,
        rules: RuleSet,
    ) -> None:
        self._vehicles = vehicles
        self._telemetry = telemetry
        self._cache = cache
        self._counter = counter
        self._rules = rules
        self.memo = TurnMemo()

    def get_status(self, ctx: ToolContext, vehicle_ref: str, now: datetime) -> TelemetrySnapshot:
        vehicle = self._vehicles.resolve(ctx.to_actor(), vehicle_ref)
        if not vehicle.telemetry_consent:
            raise ToolFailure("CONSENT_REQUIRED", CONSENT_REQUIRED_MESSAGE)
        memo_key = (ctx.tenant, ctx.turn_id, vehicle.vehicle_ref)
        remembered = self.memo.get(memo_key)
        if remembered is not None:
            return remembered
        snapshot = self._fetch(ctx, vehicle, now)
        self.memo.put(memo_key, snapshot)
        return snapshot

    def _claim(self, ctx: ToolContext) -> bool:
        try:
            return self._counter.claim(ctx.tenant, ctx.turn_id)
        except StorageUnavailable as exc:
            _LOG.warning("回合计数不可用，本次不做实时读取：%s", exc)
            return False

    def _fetch(self, ctx: ToolContext, vehicle: Vehicle, now: datetime) -> TelemetrySnapshot:
        if not self._claim(ctx):
            return self._degrade(ctx.tenant, vehicle, now, "RATE_LIMITED")
        try:
            raw = self._telemetry.read(ctx.tenant, vehicle.vehicle_ref, ctx.turn_id)
        except TelemetryUnavailable as exc:
            return self._degrade(ctx.tenant, vehicle, now, exc.reason)
        snapshot = with_criteria(
            TelemetrySnapshot(
                vehicle_ref=vehicle.vehicle_ref,
                battery_12v_v=raw.battery_12v_v,
                soc_pct=raw.soc_pct,
                tire_bar=raw.tire_bar,
                active_lamps=raw.active_lamps,
                fetched_at=raw.fetched_at,
                source="live",
            ),
            vehicle,
            self._rules,
        )
        try:
            self._cache.put(ctx.tenant, snapshot, now)
        except CacheUnavailable as exc:
            _LOG.warning("车况缓存写入失败，本次结果仍按 live 返回：%s", exc)
        return snapshot

    def _degrade(
        self, tenant: str, vehicle: Vehicle, now: datetime, reason: SnapshotReason
    ) -> TelemetrySnapshot:
        try:
            entry = self._cache.get(tenant, vehicle.vehicle_ref)
        except CacheUnavailable as exc:
            _LOG.warning("车况缓存读取失败，按没有缓存处理：%s", exc)
            entry = None
        fetched_at = None if entry is None else entry.snapshot.fetched_at
        if entry is None or fetched_at is None:
            return TelemetrySnapshot(vehicle_ref=vehicle.vehicle_ref, source="none", reason=reason)
        fresh = now - fetched_at <= timedelta(minutes=self._rules.cache_ttl_minutes_inclusive)
        degraded = entry.snapshot.model_copy(
            update={
                "source": "cache" if fresh else "historical",
                "reason": None if fresh else "STALE",
            }
        )
        return with_criteria(degraded, vehicle, self._rules)
