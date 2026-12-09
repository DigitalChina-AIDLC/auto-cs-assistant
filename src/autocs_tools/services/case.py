"""工单服务（CaseService），按 functional-spec.md 的 WF3 实现。

实现：BR4.1（建单前核对车辆归属）、BR4.2（同一租户、车辆、类别只有一张未关闭工单，重复提交返回
原工单）、BR4.3（复用时风险升高则升级并重新分派队列）、BR4.4（救援工单必须带区县级位置，先调用
U1 的 mask_location 再保存）、BR4.5（风险等级取 RuleSet 中症状码对应的等级；OTHER 或空时取 GREEN；
ToolContext 带 risk_floor=RED 时取 RED；按等级分派队列）、BR4.6（回执只表示已登记）、BR4.7（新建或
升级后先写 notify_pending=true，再发送队列消息，成功后清除标志；发送失败时工单仍保存，回执带
notify_error=QUEUE_UNAVAILABLE）。对应 FR2.4、FR6.1 至 FR6.4。
"""

from __future__ import annotations

import logging
from typing import Final, cast, get_args

from pydantic import BaseModel, ConfigDict

from autocs_rules import RuleSet, mask_location, mask_text
from autocs_rules.models import RiskLevel
from autocs_rules.privacy import HIDDEN
from autocs_tools.models import (
    RISK_RANK,
    Case,
    CaseEvent,
    CaseKey,
    CaseMessage,
    CaseReceipt,
    Category,
    QueueName,
    ToolContext,
    ToolFailure,
)
from autocs_tools.ports import CaseQueuePort, CaseRepository, PortError, QueueUnavailable
from autocs_tools.services.vehicle import VehicleService

_LOG = logging.getLogger("autocs_tools.case")
LOCATION_REQUIRED_MESSAGE: Final = "救援工单需要区县级位置。"


class OpenCaseRequest(BaseModel):
    """open_case 的业务入参（已通过 schema 校验）。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    vehicle_ref: str
    category: Category
    symptom_code: str | None = None
    location_district: str | None = None
    steps_tried: tuple[str, ...] = ()


def dedup_key(case: Case, event: CaseEvent) -> str:
    """队列消息的去重键：case_id#created，或 case_id#escalated#等级（每次升级各一个）。"""
    if event == "created":
        return f"{case.case_id}#created"
    return f"{case.case_id}#escalated#{case.risk_level}"


def build_message(case: Case, event: CaseEvent) -> CaseMessage:
    """组装队列消息；位置已是区县级，steps_tried 已脱敏，不含手机号和完整 VIN。"""
    return CaseMessage(
        dedup_key=dedup_key(case, event),
        event=event,
        case_id=case.case_id,
        tenant=case.tenant,
        queue=case.queue,
        risk_level=case.risk_level,
        symptom_code=case.symptom_code,
        steps_tried=case.steps_tried,
        location_district=case.location_district,
    )


def _receipt(case: Case, reused: bool, notify_error: bool = False) -> CaseReceipt:
    return CaseReceipt(
        case_id=case.case_id,
        queue=case.queue,
        risk_level=case.risk_level,
        escalated=case.escalated,
        reused=reused,
        notify_error="QUEUE_UNAVAILABLE" if notify_error else None,
    )


class CaseService:
    def __init__(
        self,
        vehicles: VehicleService,
        repo: CaseRepository,
        queue: CaseQueuePort,
        rules: RuleSet,
    ) -> None:
        self._vehicles = vehicles
        self._repo = repo
        self._queue = queue
        self._rules = rules

    def open_case(self, ctx: ToolContext, request: OpenCaseRequest) -> CaseReceipt:
        vehicle = self._vehicles.resolve(ctx.to_actor(), request.vehicle_ref)
        location = self._location(request)
        risk = self._risk(request.symptom_code, ctx)
        queue = self._queue_for(request.category, risk)
        key = CaseKey(tenant=ctx.tenant, vehicle_ref=vehicle.vehicle_ref, category=request.category)
        existing = self._repo.find_open(key)
        if existing is None:
            candidate = Case(
                case_id=self._repo.next_case_id(key),
                tenant=key.tenant,
                vehicle_ref=key.vehicle_ref,
                category=key.category,
                queue=queue,
                risk_level=risk,
                symptom_code=request.symptom_code,
                steps_tried=tuple(mask_text(step) for step in request.steps_tried),
                location_district=location,
                notify_pending=True,
            )
            stored, created = self._repo.insert_open(candidate)
            if created:
                return self._notify(stored, "created", reused=False)
            existing = stored
        return self._reuse(existing, risk, queue)

    def _location(self, request: OpenCaseRequest) -> str | None:
        raw = (request.location_district or "").strip()
        masked = mask_location(raw) if raw else None
        if request.category == "roadside" and (masked is None or masked == HIDDEN):
            raise ToolFailure("LOCATION_REQUIRED", LOCATION_REQUIRED_MESSAGE)
        return masked

    def _risk(self, symptom_code: str | None, ctx: ToolContext) -> RiskLevel:
        if ctx.risk_floor == "RED":
            return "RED"
        if symptom_code is None or symptom_code == "OTHER":
            return "GREEN"
        return self._rules.risk_of(symptom_code) or "GREEN"

    def _queue_for(self, category: Category, risk: RiskLevel) -> QueueName:
        if category == "handoff":
            name = self._rules.handoff_queue
        else:
            name = self._rules.roadside_queue[risk]
        if name not in get_args(QueueName):
            raise ValueError(f"RuleSet 中的队列名不受支持：{name}")
        return cast(QueueName, name)

    def _reuse(self, existing: Case, risk: RiskLevel, queue: QueueName) -> CaseReceipt:
        if RISK_RANK[risk] <= RISK_RANK[existing.risk_level]:
            return _receipt(existing, reused=True)
        upgraded = existing.model_copy(
            update={"risk_level": risk, "queue": queue, "escalated": True, "notify_pending": True}
        )
        self._repo.update(upgraded)
        return self._notify(upgraded, "escalated", reused=True)

    def _notify(self, case: Case, event: CaseEvent, reused: bool) -> CaseReceipt:
        try:
            self._queue.send(case.queue, build_message(case, event))
        except QueueUnavailable as exc:
            _LOG.warning("工单 %s 的队列消息发送失败，保留 notify_pending：%s", case.case_id, exc)
            return _receipt(case, reused, notify_error=True)
        cleared = case.model_copy(update={"notify_pending": False})
        try:
            self._repo.update(cleared)
        except PortError as exc:
            _LOG.warning("工单 %s 已发送，但清除 notify_pending 失败：%s", case.case_id, exc)
        return _receipt(cleared, reused)
