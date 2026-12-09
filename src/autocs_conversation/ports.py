"""端口定义（functional-spec.md“依赖的端口”）。

每个端口有进程内实现（adapters/inprocess.py、adapters/stub_model.py）和部署实现
（adapters/aws.py、adapters/strands_model.py）。编排器只依赖这里的协议，所以评测器 U5 和
单元测试可以不访问网络（NFR8.1）。外部依赖不可用时端口抛出 PortUnavailable 或返回“不可用”结果，
编排器按 BR5.5、BR6.2、BR1.5 降级（NFR2.4）。
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal, Protocol

from autocs_conversation.models import IntentFrame, Session, VehicleFact
from autocs_knowledge import RetrievalQuery, RetrievalResult
from autocs_tools import ToolContext, ToolResult


class PortUnavailable(RuntimeError):
    """外部依赖不可用或超时；消息不得包含上游返回的原文（NFR6.3）。"""


class SchemaInvalid(ValueError):
    """模型输出不符合 IntentFrame schema（BR3.3）。"""


class ToolPort(Protocol):
    def call(self, tool: str, args: dict[str, Any], context: ToolContext) -> ToolResult: ...


class RetrieverPort(Protocol):
    def search(self, query: RetrievalQuery) -> RetrievalResult: ...


class IntentModelPort(Protocol):
    def interpret(self, masked_text: str, session_summary: str) -> IntentFrame:
        """输出不符合 schema 时抛出 SchemaInvalid，模型不可用时抛出 PortUnavailable。"""
        ...


class ReplyModelPort(Protocol):
    def compose(self, draft: str) -> str:
        """改写草稿中允许改写的段落；模型不可用时抛出 PortUnavailable。"""
        ...


@dataclass(frozen=True)
class GuardrailVerdict:
    """outcome：pass 放行，blocked 提示词攻击被拦截，unavailable 服务不可用。"""

    outcome: Literal["pass", "blocked", "unavailable"]


class GuardrailPort(Protocol):
    def check(self, text: str) -> GuardrailVerdict: ...


class SessionStore(Protocol):
    def lock(self, tenant: str, actor_id: str, session_id: str) -> AbstractContextManager[None]:
        """同一会话的回合串行执行（NFR2.5）。"""
        ...

    def load(self, tenant: str, actor_id: str, session_id: str, now: datetime) -> Session | None:
        """会话不存在或已过期时返回 None（BR7.1）。"""
        ...

    def save(self, session: Session) -> None: ...

    def add_fact(self, fact: VehicleFact) -> None: ...

    def recent_facts(
        self, tenant: str, vehicle_ref: str, symptom_code: str, since: date
    ) -> list[VehicleFact]: ...


class TraceSink(Protocol):
    def write(self, record: dict[str, Any]) -> None: ...
