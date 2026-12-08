"""工单消息补发：resend_pending(records, queue, repo) 与 Lambda 入口 handler(event, context)。

实现：BR4.7 的“至少送达一次”。DynamoDB Streams 触发本函数；只处理 notify_pending=true 的工单新镜像，
锁记录（sk=OPEN）和其他记录跳过；发送前重新读取工单，已被清除标志的不再发送；发送失败时抛出
QueueUnavailable，交给 Lambda 的重试和失败目标；消息正文带去重键。对应 FR6.1。
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from functools import lru_cache
from typing import Any

from autocs_tools.aws_adapters import (
    LOCK_SORT_KEY,
    DynamoCaseRepository,
    SqsCaseQueue,
    build_boto3_client,
    case_from_item,
)
from autocs_tools.config import load_config
from autocs_tools.models import Case, CaseEvent
from autocs_tools.ports import CaseConflict, CaseQueuePort, CaseRepository
from autocs_tools.services.case import build_message

_LOG = logging.getLogger("autocs_tools.resend")


def _pending_case(record: Mapping[str, Any]) -> Case | None:
    if record.get("eventName") not in ("INSERT", "MODIFY"):
        return None
    image = (record.get("dynamodb") or {}).get("NewImage")
    if not isinstance(image, Mapping):
        return None
    sort_key = (image.get("sk") or {}).get("S")
    if sort_key is None or sort_key == LOCK_SORT_KEY:
        return None
    if not (image.get("notify_pending") or {}).get("BOOL"):
        return None
    return case_from_item(image)


def resend_pending(
    records: Iterable[Mapping[str, Any]], queue: CaseQueuePort, repo: CaseRepository
) -> int:
    """补发 notify_pending=true 的工单消息，返回实际发送的条数。"""
    sent = 0
    for record in records:
        candidate = _pending_case(record)
        if candidate is None:
            continue
        current = repo.get(candidate.key, candidate.case_id)
        if current is None or not current.notify_pending:
            continue
        event: CaseEvent = "escalated" if current.escalated else "created"
        queue.send(current.queue, build_message(current, event))
        try:
            repo.update(current.model_copy(update={"notify_pending": False}))
        except CaseConflict as exc:
            _LOG.warning("工单 %s 已补发，但工单已关闭，未清除标志：%s", current.case_id, exc)
        sent += 1
    return sent


@lru_cache(maxsize=1)
def _deployed_ports() -> tuple[CaseQueuePort, CaseRepository]:
    config = load_config(purpose="resend")
    queue = SqsCaseQueue(build_boto3_client("sqs", config.region), config.queue_urls)
    table = config.cases_table or ""
    repo = DynamoCaseRepository(build_boto3_client("dynamodb", config.region), table)
    return queue, repo


def handler(event: Mapping[str, Any], context: object) -> dict[str, int]:
    """Lambda 入口：处理一批 DynamoDB Streams 记录；发送失败时抛出异常以触发重试。"""
    queue, repo = _deployed_ports()
    return {"resent": resend_pending(event.get("Records") or [], queue, repo)}
