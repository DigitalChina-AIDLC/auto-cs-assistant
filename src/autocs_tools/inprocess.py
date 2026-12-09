"""进程内调用客户端（InProcessToolClient）：不走网络，直接调用 ToolGateway。

实现：FR9.2 与 ADR-003 的进程内模式。ToolContext 放在 _meta.autocs_context 中传入（BR1.1）；
时钟取 ToolContext.now，未提供时取夹具时钟。ToolContext.fixture_variant 只用于记录，夹具变体以
reset(variant, now) 为准（BR5.1）。另提供 reset、new_cases、telemetry_attempts 三个测试接口。
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from autocs_rules import RuleSet, load_rules
from autocs_tools.context import CONTEXT_META_KEY, InProcessContextReader
from autocs_tools.fixture import FixtureRun
from autocs_tools.gateway import CallRecordSink, ToolGateway, ToolResult, log_call_record
from autocs_tools.models import Case, ToolContext
from autocs_tools.services.case import CaseService
from autocs_tools.services.telemetry import TelemetryService
from autocs_tools.services.vehicle import VehicleService


class InProcessToolClient:
    def __init__(
        self,
        run: FixtureRun | None = None,
        rules: RuleSet | None = None,
        record_sink: CallRecordSink = log_call_record,
    ) -> None:
        self.run = run if run is not None else FixtureRun()
        rule_set = rules if rules is not None else load_rules()
        vehicles = VehicleService(self.run.vehicles)
        self._telemetry = TelemetryService(
            vehicles, self.run.telemetry, self.run.cache, self.run.counter, rule_set
        )
        cases = CaseService(vehicles, self.run.cases, self.run.queue, rule_set)
        self.gateway = ToolGateway(
            context_reader=InProcessContextReader(),
            vehicles=vehicles,
            telemetry=self._telemetry,
            cases=cases,
            rule_version=rule_set.version,
            clock=self._now,
            record_sink=record_sink,
        )

    def _now(self, ctx: ToolContext) -> datetime:
        return ctx.now if ctx.now is not None else self.run.clock()

    def call(
        self,
        tool: str,
        args: Mapping[str, Any] | None,
        context: ToolContext | Mapping[str, Any] | None,
    ) -> ToolResult:
        """调用工具；context 为 None 时模拟缺少 ToolContext。"""
        if isinstance(context, ToolContext):
            meta = {CONTEXT_META_KEY: context.model_dump(mode="json", exclude_none=True)}
        elif context is None:
            meta = {}
        else:
            meta = {CONTEXT_META_KEY: dict(context)}
        return self.gateway.call(tool, args, meta)

    def reset(self, variant: str | None = None, now: datetime | None = None) -> None:
        self.run.reset(variant, now)
        self._telemetry.memo.clear()

    def new_cases(self) -> list[Case]:
        return self.run.new_cases()

    def telemetry_attempts(self, turn_id: str) -> int:
        return self.run.telemetry_attempts(turn_id)
