"""U4 测试运行器：规则化模型桩、U2 进程内工具、U3 本地检索，全部离线。

运行：python -m pytest tests/u4_conversation -q
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import pytest

from autocs_conversation.adapters.inprocess import (
    AllowAllGuardrail,
    InProcessTools,
    MemorySessionStore,
    MemoryTraceSink,
)
from autocs_conversation.adapters.stub_model import PassthroughReplyModel, RuleBasedIntentModel
from autocs_conversation.inference import default_inference
from autocs_conversation.models import TurnRequest, TurnResult
from autocs_conversation.orchestrator import ConversationOrchestrator
from autocs_conversation.ports import (
    GuardrailPort,
    IntentModelPort,
    ReplyModelPort,
    RetrieverPort,
    ToolPort,
)
from autocs_knowledge import LocalRetriever
from autocs_rules import build_actor_context
from autocs_tools import InProcessToolClient, ToolContext, ToolResult
from autocs_tools.fixture import load_fixture

FIXTURE_NOW = datetime.fromisoformat("2026-12-03T08:30:00+08:00")
TEST_PHONE = "13800138000"
TEST_VIN = "LSVAB12345678CDEF"


@dataclass
class RecordingTools:
    """包装 U2 进程内客户端，记录每次调用，供统计调用次数。"""

    inner: InProcessTools
    calls: list[tuple[str, dict[str, Any], ToolContext]] = field(default_factory=list)

    def call(self, tool: str, args: dict[str, Any], context: ToolContext) -> ToolResult:
        self.calls.append((tool, dict(args), context))
        return self.inner.call(tool, args, context)

    def count(self, tool: str) -> int:
        return sum(1 for name, _, _ in self.calls if name == tool)


class Harness:
    def __init__(
        self,
        *,
        intent_model: IntentModelPort | None = None,
        reply_model: ReplyModelPort | None = None,
        guardrail: GuardrailPort | None = None,
        retriever: RetrieverPort | None = None,
        tools: ToolPort | None = None,
    ) -> None:
        self.client = InProcessToolClient()
        self.tools = RecordingTools(InProcessTools(self.client))
        self.sessions = MemorySessionStore()
        self.traces = MemoryTraceSink()
        self.intent_model = intent_model if intent_model is not None else RuleBasedIntentModel()
        self.reply_model = reply_model if reply_model is not None else PassthroughReplyModel()
        self._ids = itertools.count(1)
        self.orchestrator = ConversationOrchestrator(
            tools=tools if tools is not None else self.tools,
            retriever=retriever if retriever is not None else LocalRetriever(),
            intent_model=self.intent_model,
            reply_model=self.reply_model,
            guardrail=guardrail if guardrail is not None else AllowAllGuardrail(),
            sessions=self.sessions,
            traces=self.traces,
            inference=default_inference(),
        )

    def request(
        self,
        actor_id: str,
        message: str,
        *,
        vehicle: str | None = None,
        session: str = "S1",
        now: datetime = FIXTURE_NOW,
    ) -> TurnRequest:
        n = next(self._ids)
        return TurnRequest(
            session_id=session,
            message=message,
            selected_vehicle=vehicle,
            actor=build_actor_context(actor_id, load_fixture().actors),
            request_id=f"R{n}",
            turn_id=f"T{n}",
            now=now,
        )

    def ask(
        self,
        actor_id: str,
        message: str,
        *,
        vehicle: str | None = None,
        session: str = "S1",
        now: datetime = FIXTURE_NOW,
    ) -> TurnResult:
        return self.orchestrator.handle(
            self.request(actor_id, message, vehicle=vehicle, session=session, now=now)
        )


@pytest.fixture
def make_harness() -> type[Harness]:
    return Harness


@pytest.fixture
def harness() -> Harness:
    return Harness()
