"""车辆档案服务（VehicleService）。

实现：BR2.1（先 find(vehicle_ref)，再调用 U1 的 check_vehicle_access；车辆不存在和没有权限时
返回同一个 NOT_ACCESSIBLE）、BR2.2（只返回公开字段，VIN 已脱敏，brand 由夹具按车型名称前缀推导）。
对应 FR7.1、FR7.3。
"""

from __future__ import annotations

from autocs_rules import ActorContext, check_vehicle_access
from autocs_tools.models import Vehicle, VehiclePublic, not_accessible
from autocs_tools.ports import VehicleRecordPort


class VehicleService:
    def __init__(self, records: VehicleRecordPort) -> None:
        self._records = records

    def resolve(self, actor: ActorContext, vehicle_ref: str) -> Vehicle:
        """返回 actor 有权访问的车辆；否则抛出 NOT_ACCESSIBLE，不透露车辆是否存在。"""
        vehicle = self._records.find(vehicle_ref)
        decision = check_vehicle_access(
            actor, None if vehicle is None else vehicle.access_record()
        )
        if vehicle is None or not decision.allowed:
            raise not_accessible()
        return vehicle

    def get_vehicle(self, actor: ActorContext, vehicle_ref: str) -> VehiclePublic:
        return self.resolve(actor, vehicle_ref).to_public()
