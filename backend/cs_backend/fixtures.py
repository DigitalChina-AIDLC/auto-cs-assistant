"""业务样本夹具加载（业务样本.json：actors、vehicles、variants），支持重置。"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from .models import FIXTURE_VARIANTS, Role, Vehicle
from .rules_loader import RuleConfigError, read_json


@dataclass(frozen=True)
class Actor:
    """夹具中的一个登录身份（只读行，不是持久化实体）。"""

    actor_id: str
    role: Role
    tenant_id: str


@dataclass(frozen=True)
class FixtureSnapshot:
    actors: dict[str, Actor]
    vehicles: dict[str, Vehicle]
    statuses: dict[str, dict | None]
    variants: dict[str, dict]


def _parse(data: dict, path: Path) -> FixtureSnapshot:
    try:
        actors = {
            item["id"]: Actor(item["id"], Role(item["role"]), item["tenant"])
            for item in data["actors"]
        }
        vehicles: dict[str, Vehicle] = {}
        statuses: dict[str, dict | None] = {}
        for item in data["vehicles"]:
            vehicle = Vehicle.model_validate({**item, "tenant_id": item["tenant"]})
            vehicles[vehicle.vehicle_ref] = vehicle
            statuses[vehicle.vehicle_ref] = item.get("status")
        return FixtureSnapshot(actors, vehicles, statuses, dict(data.get("variants", {})))
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        raise RuleConfigError(f"夹具文件格式错误（{path}）：{exc}") from exc


class FixtureStore:
    """进程内的只读夹具；测试重置时重新加载并设置夹具变体。"""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._snapshot = _parse(read_json(path), path)
        self._variant: str | None = None

    def reset(self, variant: str | None = None) -> None:
        snapshot = _parse(read_json(self._path), self._path)
        with self._lock:
            self._snapshot = snapshot
            self._variant = self.normalize_variant(variant, snapshot)

    @staticmethod
    def normalize_variant(variant: str | None, snapshot: FixtureSnapshot) -> str | None:
        """车况相关的三种变体生效；夹具中存在但与车况无关的变体（如 slot_taken）视为无变体。"""
        if variant is None:
            return None
        if variant not in snapshot.variants:
            raise ValueError(f"未知的夹具变体：{variant}")
        return variant if variant in FIXTURE_VARIANTS else None

    @property
    def active_variant(self) -> str | None:
        with self._lock:
            return self._variant

    def actor(self, actor_id: str) -> Actor | None:
        return self._snapshot.actors.get(actor_id)

    def actors(self) -> list[Actor]:
        return list(self._snapshot.actors.values())

    def vehicle(self, vehicle_ref: str) -> Vehicle | None:
        return self._snapshot.vehicles.get(vehicle_ref)

    def vehicles(self) -> list[Vehicle]:
        return list(self._snapshot.vehicles.values())

    def raw_status(self, vehicle_ref: str) -> dict | None:
        return self._snapshot.statuses.get(vehicle_ref)

    def variant_detail(self, variant: str | None) -> dict | None:
        if variant is None:
            return None
        return self._snapshot.variants.get(variant)
