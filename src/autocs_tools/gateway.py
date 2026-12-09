"""工具网关（ToolGateway），按 functional-spec.md 的 WF1 实现。

实现：BR1.1（先读取并校验 ToolContext，失败统一返回 NOT_ACCESSIBLE，调用记录结果码为
CONTEXT_INVALID）、BR1.2（再按 schema 校验入参）、BR1.3（只分发 get_vehicle、get_vehicle_status、
open_case，其余工具返回 INVALID_ARGUMENT），然后把服务层的 ToolFailure 转换为 ToolError。
每次调用写一条结构化调用记录：tool、request_id、turn_id、tenant、结果码、耗时毫秒、rule_version，
不写手机号、完整 VIN 和位置原文。对应 FR9.1、FR9.2。
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from autocs_tools.context import ContextError, ContextReader
from autocs_tools.models import ToolContext, ToolError, ToolFailure, not_accessible
from autocs_tools.schemas import validate_args
from autocs_tools.services.case import CaseService, OpenCaseRequest
from autocs_tools.services.telemetry import TelemetryService
from autocs_tools.services.vehicle import VehicleService

_LOG = logging.getLogger("autocs_tools.calls")

CallRecordSink = Callable[[Mapping[str, object]], None]
Clock = Callable[[ToolContext], datetime]


class ToolResult(BaseModel):
    """一次工具调用的结果：ok 时 result 为返回值，否则 error 为 ToolError。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ok: bool
    result: dict[str, Any] | None = None
    error: ToolError | None = None


def log_call_record(record: Mapping[str, object]) -> None:
    """默认的调用记录输出：一行 JSON 写入 autocs_tools.calls 日志。"""
    _LOG.info(json.dumps(dict(record), ensure_ascii=False))


class ToolGateway:
    def __init__(
        self,
        *,
        context_reader: ContextReader,
        vehicles: VehicleService,
        telemetry: TelemetryService,
        cases: CaseService,
        rule_version: str,
        clock: Clock,
        record_sink: CallRecordSink = log_call_record,
        perf_counter: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._reader = context_reader
        self._vehicles = vehicles
        self._telemetry = telemetry
        self._cases = cases
        self._rule_version = rule_version
        self._clock = clock
        self._sink = record_sink
        self._perf_counter = perf_counter

    def call(
        self, tool: str, args: Mapping[str, Any] | None, meta: Mapping[str, Any] | None
    ) -> ToolResult:
        started = self._perf_counter()
        try:
            context = self._reader.read(meta)
        except ContextError as exc:
            _LOG.warning("工具 %s 的调用上下文无效：%s", tool, exc)
            self._record(tool, None, "CONTEXT_INVALID", started)
            return ToolResult(ok=False, error=not_accessible().error)
        try:
            payload = self._dispatch(tool, args if args is not None else {}, context)
        except ToolFailure as failure:
            self._record(tool, context, failure.error.code, started)
            return ToolResult(ok=False, error=failure.error)
        except Exception:
            self._record(tool, context, "INTERNAL_ERROR", started)
            raise
        self._record(tool, context, "OK", started)
        return ToolResult(ok=True, result=payload)

    def _dispatch(self, tool: str, args: Mapping[str, Any], ctx: ToolContext) -> dict[str, Any]:
        valid = validate_args(tool, args)
        if tool == "get_vehicle":
            vehicle = self._vehicles.get_vehicle(ctx.to_actor(), valid["vehicle_ref"])
            return vehicle.model_dump(mode="json")
        if tool == "get_vehicle_status":
            snapshot = self._telemetry.get_status(ctx, valid["vehicle_ref"], self._clock(ctx))
            return snapshot.model_dump(mode="json")
        request = OpenCaseRequest(
            vehicle_ref=valid["vehicle_ref"],
            category=valid["category"],
            symptom_code=valid.get("symptom_code"),
            location_district=valid.get("location_district"),
            steps_tried=tuple(valid.get("steps_tried", ())),
        )
        return self._cases.open_case(ctx, request).model_dump(mode="json", exclude_none=True)

    def _record(
        self, tool: str, ctx: ToolContext | None, result: str, started: float
    ) -> None:
        self._sink(
            {
                "tool": tool,
                "request_id": None if ctx is None else ctx.request_id,
                "turn_id": None if ctx is None else ctx.turn_id,
                "tenant": None if ctx is None else ctx.tenant,
                "result": result,
                "duration_ms": round((self._perf_counter() - started) * 1000, 3),
                "rule_version": self._rule_version,
            }
        )
