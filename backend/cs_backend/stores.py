"""会话存储与工单存储：接口加进程内实现（NFR5.2、NFR5.3）。"""

from __future__ import annotations

import re
import secrets
import threading
from datetime import datetime, timedelta
from typing import Protocol

from .models import Case, CaseCategory, ConversationSession

SESSION_IDLE_MINUTES = 30
SESSION_ID_PATTERN = re.compile(r"^s_[A-Za-z0-9_-]{32}$")


def new_session_id() -> str:
    """服务端签发的会话标识：s_ 加 32 个 URL 安全字符。"""
    return "s_" + secrets.token_urlsafe(24)


def is_valid_session_id(value: str) -> bool:
    return bool(SESSION_ID_PATTERN.fullmatch(value))


def session_expiry(now: datetime) -> datetime:
    return now + timedelta(minutes=SESSION_IDLE_MINUTES)


class SessionStore(Protocol):
    def create(self, session: ConversationSession) -> None: ...

    def get(self, session_id: str, now: datetime) -> ConversationSession | None: ...

    def save(self, session: ConversationSession) -> None: ...

    def clear(self) -> None: ...


class InMemorySessionStore:
    """进程内会话存储；get 返回副本，过期会话被删除（NFR3.9）。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, ConversationSession] = {}

    def create(self, session: ConversationSession) -> None:
        with self._lock:
            self._sessions[session.session_id] = session.model_copy(deep=True)

    def get(self, session_id: str, now: datetime) -> ConversationSession | None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if now >= session.expires_at:
                del self._sessions[session_id]
                return None
            return session.model_copy(deep=True)

    def save(self, session: ConversationSession) -> None:
        with self._lock:
            self._sessions[session.session_id] = session.model_copy(deep=True)

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()


CaseKey = tuple[str, str, CaseCategory]


class CaseStore(Protocol):
    def find_open(
        self, tenant_id: str, vehicle_ref: str, category: CaseCategory
    ) -> Case | None: ...

    def count_for_key(self, tenant_id: str, vehicle_ref: str, category: CaseCategory) -> int: ...

    def insert(self, case: Case) -> None: ...

    def update(self, case: Case) -> None: ...

    def created_count(self) -> int: ...

    def clear(self) -> None: ...


class InMemoryCaseStore:
    """进程内工单存储；开放工单按 (tenant_id, vehicle_ref, category) 唯一。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cases: dict[str, Case] = {}
        self._created = 0

    def find_open(self, tenant_id: str, vehicle_ref: str, category: CaseCategory) -> Case | None:
        with self._lock:
            for case in self._cases.values():
                key = (case.tenant_id, case.vehicle_ref, case.category)
                if key == (tenant_id, vehicle_ref, category) and case.status == "open":
                    return case.model_copy(deep=True)
            return None

    def count_for_key(self, tenant_id: str, vehicle_ref: str, category: CaseCategory) -> int:
        with self._lock:
            return sum(
                1
                for case in self._cases.values()
                if (case.tenant_id, case.vehicle_ref, case.category)
                == (tenant_id, vehicle_ref, category)
            )

    def insert(self, case: Case) -> None:
        with self._lock:
            if case.case_id in self._cases:
                raise ValueError(f"工单编号重复：{case.case_id}")
            self._cases[case.case_id] = case.model_copy(deep=True)
            self._created += 1

    def update(self, case: Case) -> None:
        with self._lock:
            if case.case_id not in self._cases:
                raise KeyError(case.case_id)
            self._cases[case.case_id] = case.model_copy(deep=True)

    def created_count(self) -> int:
        with self._lock:
            return self._created

    def clear(self) -> None:
        with self._lock:
            self._cases.clear()
            self._created = 0
