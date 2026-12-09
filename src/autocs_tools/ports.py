"""后端端口（BackendAdapters）：服务层只依赖这些接口。

实现：BR5.2（端口与夹具实现分开定义，便于替换为 ISV 实现）；BR3.2（TurnCounter 的回合占位）、
BR4.2（CaseRepository 的未关闭工单唯一性）、BR4.7（CaseQueuePort）。对应 FR9.2。

适配器把外部调用的异常转换成这里定义的 PortError 子类，不吞掉错误。
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol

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


class PortError(RuntimeError):
    """后端调用失败的基类。"""


class TelemetryUnavailable(PortError):
    """T-Box 实时读取失败；reason 是上游原因。"""

    def __init__(self, reason: Literal["TIMEOUT", "RATE_LIMITED"]) -> None:
        super().__init__(f"T-Box 读取失败：{reason}")
        self.reason: Literal["TIMEOUT", "RATE_LIMITED"] = reason


class CacheUnavailable(PortError):
    """车况缓存无法读写。"""


class StorageUnavailable(PortError):
    """工单表或回合计数表无法读写。"""


class CaseConflict(PortError):
    """工单在更新前已被关闭或不存在。"""


class QueueUnavailable(PortError):
    """业务队列发送失败。"""


class VehicleRecordPort(Protocol):
    def find(self, vehicle_ref: str) -> Vehicle | None:
        """按车辆引用查档案；不存在返回 None。"""
        ...


class TelemetryPort(Protocol):
    def read(self, tenant: str, vehicle_ref: str, turn_id: str) -> RawTelemetry:
        """实时读取 T-Box；失败时抛出 TelemetryUnavailable。"""
        ...


class SnapshotCache(Protocol):
    def get(self, tenant: str, vehicle_ref: str) -> SnapshotCacheEntry | None: ...

    def put(self, tenant: str, snapshot: TelemetrySnapshot, cached_at: datetime) -> None: ...


class TurnCounter(Protocol):
    def claim(self, tenant: str, turn_id: str) -> bool:
        """为 (tenant, turn_id) 占位一次实时读取；本回合第一次返回 True，之后返回 False。"""
        ...


class CaseRepository(Protocol):
    def find_open(self, key: CaseKey) -> Case | None: ...

    def get(self, key: CaseKey, case_id: str) -> Case | None: ...

    def next_case_id(self, key: CaseKey) -> str:
        """生成新工单编号 T-{tenant}-{vehicle_ref}-{category}-NN，NN 从 01 开始。"""
        ...

    def insert_open(self, case: Case) -> tuple[Case, bool]:
        """原子写入新工单；同一 key 已有未关闭工单时返回 (已有工单, False)。"""
        ...

    def update(self, case: Case) -> Case:
        """更新未关闭工单的可变字段；工单已关闭或不存在时抛出 CaseConflict。"""
        ...


class CaseQueuePort(Protocol):
    def send(self, queue: QueueName, message: CaseMessage) -> None:
        """发送到逻辑队列 queue；失败时抛出 QueueUnavailable。"""
        ...


def cache_key(tenant: str, vehicle_ref: str) -> str:
    """车况缓存键，带租户（NFR4 租户隔离）。"""
    return f"telemetry:{tenant}:{vehicle_ref}"


def format_case_id(key: CaseKey, sequence: int) -> str:
    return f"T-{key.tenant}-{key.vehicle_ref}-{key.category}-{sequence:02d}"
