"""进程内端口实现，完全离线（NFR8.1）。

实现：ToolPort（包装 U2 InProcessToolClient，ToolContext 中带评测器注入的 now 和
fixture_variant）、U3 LocalRetriever 直接满足 RetrieverPort、内存 SessionStore（按 tenant、
actor_id、session_id 加锁，同一会话串行，NFR2.5；会话键含 actor_id，NFR4.3；30 分钟过期由
编排器写入的 expires_at 判断，BR7.1）、内存与 JSON Lines 两种 TraceSink（NFR6.4）、
放行的 Guardrail 桩。
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any

from autocs_conversation.models import Session, VehicleFact
from autocs_conversation.ports import GuardrailVerdict
from autocs_tools import InProcessToolClient, ToolContext, ToolResult

SessionKey = tuple[str, str, str]


class InProcessTools:
    """ToolPort：把调用转给 U2 的进程内客户端。"""

    def __init__(self, client: InProcessToolClient | None = None) -> None:
        self.client = client if client is not None else InProcessToolClient()

    def call(self, tool: str, args: dict[str, Any], context: ToolContext) -> ToolResult:
        return self.client.call(tool, args, context)


class MemorySessionStore:
    def __init__(self) -> None:
        self._sessions: dict[SessionKey, Session] = {}
        self._facts: list[VehicleFact] = []
        self._locks: dict[SessionKey, threading.RLock] = {}
        self._guard = threading.Lock()

    @contextmanager
    def lock(self, tenant: str, actor_id: str, session_id: str) -> Iterator[None]:
        key = (tenant, actor_id, session_id)
        with self._guard:
            lock = self._locks.setdefault(key, threading.RLock())
        with lock:
            yield

    def load(self, tenant: str, actor_id: str, session_id: str, now: datetime) -> Session | None:
        session = self._sessions.get((tenant, actor_id, session_id))
        if session is None or session.expires_at <= now:
            return None
        return session.model_copy(deep=True)

    def save(self, session: Session) -> None:
        key = (session.tenant, session.actor_id, session.session_id)
        self._sessions[key] = session.model_copy(deep=True)

    def add_fact(self, fact: VehicleFact) -> None:
        self._facts.append(fact)

    def recent_facts(
        self, tenant: str, vehicle_ref: str, symptom_code: str, since: date
    ) -> list[VehicleFact]:
        return [
            fact
            for fact in self._facts
            if fact.tenant == tenant
            and fact.vehicle_ref == vehicle_ref
            and fact.symptom_code == symptom_code
            and fact.occurred_on >= since
        ]

    def raw_dump(self) -> str:
        """测试用：返回存储内容的文本，供检查不含手机号和完整 VIN（NFR3.3）。"""
        sessions = [s.model_dump_json() for s in self._sessions.values()]
        facts = [f.model_dump_json() for f in self._facts]
        return "\n".join([*sessions, *facts])


class MemoryTraceSink:
    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    def write(self, record: dict[str, Any]) -> None:
        self.records.append(record)


class JsonlTraceSink:
    """每回合一行 JSON；记录已脱敏（NFR6.4）。"""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._lock = threading.Lock()

    def write(self, record: dict[str, Any]) -> None:
        line = json.dumps(record, ensure_ascii=False, default=str)
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")


class AllowAllGuardrail:
    """进程内模式的放行桩。"""

    def check(self, text: str) -> GuardrailVerdict:
        return GuardrailVerdict("pass")
