"""SessionMemory：短期会话与长期车辆事实。

实现：BR1.3（只有 App 当前车辆变化才清空车辆相关字段，消息点名的车辆不触发）、BR7.1（只保存
Session 列出的字段，最后一次访问后 30 分钟过期）、BR7.2（建单后写入已脱敏的长期事实，90 天内
同类问题查询）、FR8.1、FR8.2、NFR3.3。
"""

from __future__ import annotations

import uuid
from contextlib import AbstractContextManager
from datetime import datetime, timedelta

from autocs_conversation.models import Session, VehicleFact
from autocs_conversation.ports import SessionStore
from autocs_rules import mask_text

SESSION_TTL = timedelta(minutes=30)
FACT_WINDOW_DAYS = 90


class SessionMemory:
    def __init__(self, store: SessionStore) -> None:
        self._store = store

    def lock(self, tenant: str, actor_id: str, session_id: str) -> AbstractContextManager[None]:
        return self._store.lock(tenant, actor_id, session_id)

    def open(
        self,
        tenant: str,
        actor_id: str,
        session_id: str,
        selected_vehicle: str | None,
        now: datetime,
    ) -> tuple[Session, bool]:
        """读取会话（过期按新会话处理）；返回会话和本回合是否因换车清空过。"""
        session = self._store.load(tenant, actor_id, session_id, now)
        if session is None:
            fresh = Session(
                session_id=session_id,
                tenant=tenant,
                actor_id=actor_id,
                current_vehicle_ref=selected_vehicle,
                expires_at=now + SESSION_TTL,
            )
            return fresh, False
        if selected_vehicle != session.current_vehicle_ref:
            return self._cleared(session, selected_vehicle), True
        return session, False

    @staticmethod
    def _cleared(session: Session, vehicle: str | None) -> Session:
        return session.model_copy(
            update={
                "current_vehicle_ref": vehicle,
                "asked_slots": {},
                "steps_tried": [],
                "pending_offer": None,
                "last_risk": None,
                "last_symptom_code": None,
                "awaiting_location": False,
                "awaiting_store": False,
                "clarify_turns": 0,
            }
        )

    def save(self, session: Session, now: datetime) -> None:
        self._store.save(session.model_copy(update={"expires_at": now + SESSION_TTL}))

    @staticmethod
    def summary(session: Session) -> str:
        """给意图识别的会话摘要，只含槽位和待答复状态，不含身份和位置。"""
        parts: list[str] = []
        if session.pending_offer:
            parts.append(f"pending_offer={session.pending_offer}")
        if session.asked_slots:
            slots = ",".join(f"{k}={v}" for k, v in sorted(session.asked_slots.items()))
            parts.append(f"asked_slots={slots}")
        if session.last_symptom_code:
            parts.append(f"last_symptom={session.last_symptom_code}")
        return ";".join(parts)

    def record_fact(
        self, tenant: str, vehicle_ref: str, symptom_code: str, summary: str, now: datetime
    ) -> VehicleFact:
        fact = VehicleFact(
            fact_id=f"F-{uuid.uuid4().hex[:12]}",
            tenant=tenant,
            vehicle_ref=vehicle_ref,
            symptom_code=symptom_code,
            summary=mask_text(summary),
            occurred_on=now.date(),
        )
        self._store.add_fact(fact)
        return fact

    def seen_recently(
        self, tenant: str, vehicle_ref: str, symptom_code: str, now: datetime
    ) -> bool:
        since = (now - timedelta(days=FACT_WINDOW_DAYS)).date()
        return bool(self._store.recent_facts(tenant, vehicle_ref, symptom_code, since))
