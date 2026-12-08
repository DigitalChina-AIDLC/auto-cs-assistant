"""部署模式的端口实现：DynamoDB、Valkey（Redis 协议）、SQS 和 Secrets Manager。

实现：BR3.2（DynamoTurnCounter 用 attribute_not_exists(pk) 条件的 PutItem 占位，TTL 1 小时，
同一回合所有车辆合计一次）、BR4.2 与 BR4.3（DynamoCaseRepository：同一分区下 sk=OPEN 的锁记录与
工单记录在同一个 TransactWriteItems 中写入，条件失败时读取锁记录复用已有工单；升级用带
status=open 条件的 UpdateItem）、BR3.3（ValkeySnapshotCache：键 telemetry:{tenant}:{vehicle_ref}，
TTL 24 小时，TLS 连接）、BR4.7（SqsCaseQueue 按逻辑队列名发送到三个队列地址）。
对应 FR4.3、FR6.1、FR6.2、FR9.2。

boto3 和 redis 只在 build_* 工厂函数中按需导入；客户端通过构造参数注入，测试用桩替代。
所有外部调用的异常都转换成 ports 中定义的错误类型。
"""

from __future__ import annotations

import importlib
import time
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any, Final

from pydantic import ValidationError

from autocs_tools.config import QUEUE_ENV_VARS, ConfigError
from autocs_tools.models import (
    Case,
    CaseKey,
    CaseMessage,
    QueueName,
    SnapshotCacheEntry,
    TelemetrySnapshot,
)
from autocs_tools.ports import (
    CacheUnavailable,
    CaseConflict,
    QueueUnavailable,
    StorageUnavailable,
    cache_key,
    format_case_id,
)

LOCK_SORT_KEY: Final = "OPEN"
TURN_COUNTER_TTL_SECONDS: Final = 3600
SNAPSHOT_TTL_SECONDS: Final = 24 * 3600
CONDITION_FAILED: Final = "ConditionalCheckFailedException"
CANCELLED: Final = "TransactionCanceledException"


def error_code(exc: BaseException) -> str | None:
    """读取 botocore ClientError 的错误码；其他异常返回 None。"""
    response = getattr(exc, "response", None)
    if isinstance(response, Mapping):
        error = response.get("Error")
        if isinstance(error, Mapping):
            code = error.get("Code")
            return str(code) if code is not None else None
    return None


def cancellation_codes(exc: BaseException) -> list[str]:
    """读取 TransactionCanceledException 中每个操作的取消原因。"""
    response = getattr(exc, "response", None)
    if not isinstance(response, Mapping):
        return []
    reasons = response.get("CancellationReasons") or []
    return [str(reason.get("Code")) for reason in reasons if isinstance(reason, Mapping)]


# ---- DynamoDB 条目编解码 ----


def _s(value: str) -> dict[str, Any]:
    return {"S": value}


def _optional_s(value: str | None) -> dict[str, Any]:
    return {"NULL": True} if value is None else {"S": value}


def case_to_item(case: Case) -> dict[str, Any]:
    """把 Case 编码为 DynamoDB 低层条目；pk = tenant#vehicle_ref#category，sk = case_id。"""
    return {
        "pk": _s(case.key.partition),
        "sk": _s(case.case_id),
        "case_id": _s(case.case_id),
        "tenant": _s(case.tenant),
        "vehicle_ref": _s(case.vehicle_ref),
        "category": _s(case.category),
        "queue": _s(case.queue),
        "risk_level": _s(case.risk_level),
        "symptom_code": _optional_s(case.symptom_code),
        "steps_tried": {"L": [_s(step) for step in case.steps_tried]},
        "location_district": _optional_s(case.location_district),
        "status": _s(case.status),
        "escalated": {"BOOL": case.escalated},
        "notify_pending": {"BOOL": case.notify_pending},
    }


def _read(attribute: Mapping[str, Any] | None) -> Any:
    if attribute is None or attribute.get("NULL"):
        return None
    if "S" in attribute:
        return attribute["S"]
    if "BOOL" in attribute:
        return bool(attribute["BOOL"])
    if "L" in attribute:
        return [_read(element) for element in attribute["L"]]
    raise ValueError(f"不支持的属性类型：{sorted(attribute)}")


def case_from_item(item: Mapping[str, Any]) -> Case:
    """解码工单条目（也用于 DynamoDB Streams 的 NewImage）。"""
    fields = (
        "case_id",
        "tenant",
        "vehicle_ref",
        "category",
        "queue",
        "risk_level",
        "symptom_code",
        "steps_tried",
        "location_district",
        "status",
        "escalated",
        "notify_pending",
    )
    values = {name: _read(item.get(name)) for name in fields}
    values["steps_tried"] = tuple(values["steps_tried"] or ())
    return Case.model_validate(values)


class DynamoTurnCounter:
    """TurnCounter：表 pk = tenant#turn_id，写入成功即本回合第一次实时读取。"""

    def __init__(self, client: Any, table: str, clock: Callable[[], float] = time.time) -> None:
        self._client = client
        self._table = table
        self._clock = clock

    def claim(self, tenant: str, turn_id: str) -> bool:
        expires_at = int(self._clock()) + TURN_COUNTER_TTL_SECONDS
        try:
            self._client.put_item(
                TableName=self._table,
                Item={"pk": _s(f"{tenant}#{turn_id}"), "expires_at": {"N": str(expires_at)}},
                ConditionExpression="attribute_not_exists(pk)",
            )
        except Exception as exc:
            if error_code(exc) == CONDITION_FAILED:
                return False
            raise StorageUnavailable(f"回合计数写入失败：{error_code(exc) or exc}") from exc
        return True


class DynamoCaseRepository:
    """CaseRepository：开放工单由 sk=OPEN 的锁记录保证唯一。"""

    def __init__(self, client: Any, table: str) -> None:
        self._client = client
        self._table = table

    def _call(self, operation: str, **kwargs: Any) -> Any:
        try:
            return getattr(self._client, operation)(TableName=self._table, **kwargs)
        except Exception as exc:
            raise StorageUnavailable(f"工单表 {operation} 失败：{error_code(exc) or exc}") from exc

    def _get_item(self, pk: str, sk: str) -> Mapping[str, Any] | None:
        response = self._call("get_item", Key={"pk": _s(pk), "sk": _s(sk)}, ConsistentRead=True)
        item = response.get("Item")
        return item if isinstance(item, Mapping) else None

    def get(self, key: CaseKey, case_id: str) -> Case | None:
        item = self._get_item(key.partition, case_id)
        return None if item is None else case_from_item(item)

    def find_open(self, key: CaseKey) -> Case | None:
        lock = self._get_item(key.partition, LOCK_SORT_KEY)
        if lock is None:
            return None
        case = self.get(key, str(_read(lock.get("case_id"))))
        return case if case is not None and case.status == "open" else None

    def next_case_id(self, key: CaseKey) -> str:
        response = self._call(
            "query",
            KeyConditionExpression="pk = :pk AND begins_with(sk, :prefix)",
            ExpressionAttributeValues={":pk": _s(key.partition), ":prefix": _s("T-")},
            Select="COUNT",
            ConsistentRead=True,
        )
        return format_case_id(key, int(response.get("Count", 0)) + 1)

    def insert_open(self, case: Case) -> tuple[Case, bool]:
        lock = {"pk": _s(case.key.partition), "sk": _s(LOCK_SORT_KEY), "case_id": _s(case.case_id)}
        try:
            self._client.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self._table,
                            "Item": lock,
                            "ConditionExpression": "attribute_not_exists(pk)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self._table,
                            "Item": case_to_item(case),
                            "ConditionExpression": "attribute_not_exists(sk)",
                        }
                    },
                ]
            )
        except Exception as exc:
            return self._resolve_conflict(case, exc), False
        return case, True

    def _resolve_conflict(self, case: Case, exc: Exception) -> Case:
        """事务因锁记录已存在而取消时，返回锁记录指向的已有工单。"""
        reasons = cancellation_codes(exc)
        if error_code(exc) == CANCELLED and reasons[:1] == ["ConditionalCheckFailed"]:
            existing = self.find_open(case.key)
            if existing is not None:
                return existing
        raise StorageUnavailable(f"工单写入失败：{error_code(exc) or exc}") from exc

    def update(self, case: Case) -> Case:
        values = {
            ":risk_level": _s(case.risk_level),
            ":queue": _s(case.queue),
            ":escalated": {"BOOL": case.escalated},
            ":notify_pending": {"BOOL": case.notify_pending},
            ":open": _s("open"),
        }
        try:
            self._client.update_item(
                TableName=self._table,
                Key={"pk": _s(case.key.partition), "sk": _s(case.case_id)},
                UpdateExpression=(
                    "SET #risk_level = :risk_level, #queue = :queue, "
                    "#escalated = :escalated, #notify_pending = :notify_pending"
                ),
                ConditionExpression="#status = :open",
                ExpressionAttributeNames={
                    "#risk_level": "risk_level",
                    "#queue": "queue",
                    "#escalated": "escalated",
                    "#notify_pending": "notify_pending",
                    "#status": "status",
                },
                ExpressionAttributeValues=values,
            )
        except Exception as exc:
            if error_code(exc) == CONDITION_FAILED:
                raise CaseConflict(f"工单不存在或已关闭：{case.case_id}") from exc
            raise StorageUnavailable(f"工单更新失败：{error_code(exc) or exc}") from exc
        return case


class ValkeySnapshotCache:
    """SnapshotCache：Valkey（Redis 协议）实现，值为 SnapshotCacheEntry 的 JSON。"""

    def __init__(self, client: Any, ttl_seconds: int = SNAPSHOT_TTL_SECONDS) -> None:
        self._client = client
        self._ttl = ttl_seconds

    def get(self, tenant: str, vehicle_ref: str) -> SnapshotCacheEntry | None:
        try:
            raw = self._client.get(cache_key(tenant, vehicle_ref))
        except Exception as exc:
            raise CacheUnavailable(f"车况缓存读取失败：{exc}") from exc
        if raw is None:
            return None
        try:
            return SnapshotCacheEntry.model_validate_json(raw)
        except ValidationError as exc:
            raise CacheUnavailable(f"车况缓存内容不合法：{exc}") from exc

    def put(self, tenant: str, snapshot: TelemetrySnapshot, cached_at: datetime) -> None:
        key = cache_key(tenant, snapshot.vehicle_ref)
        entry = SnapshotCacheEntry(key=key, snapshot=snapshot, cached_at=cached_at)
        try:
            self._client.set(key, entry.model_dump_json(), ex=self._ttl)
        except Exception as exc:
            raise CacheUnavailable(f"车况缓存写入失败：{exc}") from exc


class SqsCaseQueue:
    """CaseQueuePort：三个逻辑队列各对应一个 SQS 队列地址。"""

    def __init__(self, client: Any, queue_urls: Mapping[str, str]) -> None:
        missing = [name for name in QUEUE_ENV_VARS if not queue_urls.get(name)]
        if missing:
            raise ConfigError(f"缺少队列地址：{', '.join(missing)}")
        self._client = client
        self._urls = {name: queue_urls[name] for name in QUEUE_ENV_VARS}

    def send(self, queue: QueueName, message: CaseMessage) -> None:
        try:
            self._client.send_message(
                QueueUrl=self._urls[queue], MessageBody=message.model_dump_json()
            )
        except Exception as exc:
            raise QueueUnavailable(f"队列 {queue} 发送失败：{error_code(exc) or exc}") from exc


# ---- 部署模式工厂 ----


def _import(module: str) -> Any:
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise ConfigError(f"部署模式需要安装可选依赖 aws（缺少 {module}）") from exc


def build_boto3_client(service: str, region: str | None) -> Any:
    boto3 = _import("boto3")
    return boto3.client(service, region_name=region)


def build_valkey_client(url: str) -> Any:
    """连接 ElastiCache Serverless（Valkey）；url 必须是 rediss://（TLS）。"""
    if not url.startswith("rediss://"):
        raise ConfigError("Valkey 连接必须使用 TLS（rediss://）")
    redis = _import("redis")
    return redis.Redis.from_url(url, decode_responses=True, socket_timeout=1.0)


def secrets_fetcher(client: Any, secret_id: str) -> Callable[[], str]:
    """返回从 Secrets Manager 读取签名密钥的函数；读取失败时抛出 StorageUnavailable。"""

    def _fetch() -> str:
        try:
            response = client.get_secret_value(SecretId=secret_id)
        except Exception as exc:
            raise StorageUnavailable(f"签名密钥读取失败：{error_code(exc) or exc}") from exc
        secret = response.get("SecretString")
        if not isinstance(secret, str) or not secret:
            raise StorageUnavailable("签名密钥为空")
        return secret

    return _fetch
