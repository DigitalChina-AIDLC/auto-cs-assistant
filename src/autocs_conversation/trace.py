"""TraceRecorder：每回合按 turn_id 和 seq 记录各步。

实现：NFR6.1（字段）、NFR6.2（tenant_ref 是 HMAC-SHA256(租户, 盐) 的前 12 位）、NFR6.3
（上游错误只记录错误码）、NFR6.7（推理配置和 Guardrails 结果）、NFR3.2 与 BR6.3
（masked_args 中的位置经 mask_location，文本经 mask_text）、NFR7.1（latency_ms）。
TurnResult.trace 与写入 TraceSink 的内容相同（NFR6.6）。
"""

from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime
from typing import Any

from autocs_conversation.models import InferenceConfig, TraceEvent
from autocs_rules import mask_location, mask_text


def tenant_ref(tenant: str, salt: str) -> str:
    digest = hmac.new(salt.encode("utf-8"), tenant.encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()[:12]


def mask_args(args: dict[str, Any]) -> dict[str, Any]:
    """工具入参脱敏：位置只保留区县，文本经 mask_text（NFR3.2）。"""
    masked: dict[str, Any] = {}
    for key, value in args.items():
        if key == "location_district" and isinstance(value, str):
            masked[key] = mask_location(value)
        elif isinstance(value, str):
            masked[key] = mask_text(value)
        elif isinstance(value, list):
            masked[key] = [mask_text(item) if isinstance(item, str) else item for item in value]
        else:
            masked[key] = value
    return masked


class TraceRecorder:
    def __init__(
        self,
        *,
        request_id: str,
        turn_id: str,
        tenant: str,
        role: str,
        salt: str,
        inference: InferenceConfig,
        rule_version: str,
        lexicon_version: str,
    ) -> None:
        self._request_id = request_id
        self._turn_id = turn_id
        self._tenant_ref = tenant_ref(tenant, salt)
        self._role = role
        self._inference = inference
        self._rule_version = rule_version
        self._lexicon_version = lexicon_version
        self._started = time.perf_counter()
        self._mark = self._started
        self.events: list[TraceEvent] = []

    def add(
        self,
        step: str,
        result_code: str,
        *,
        tool: str | None = None,
        args: dict[str, Any] | None = None,
        source: str | None = None,
        fetched_at: datetime | None = None,
        receipt_ref: str | None = None,
        route: str | None = None,
        redline_hit: bool | None = None,
        redline_pass: str | None = None,
        with_model: bool = False,
        with_versions: bool = False,
        total_latency: bool = False,
    ) -> None:
        now = time.perf_counter()
        start = self._started if total_latency else self._mark
        latency = max(0, round((now - start) * 1000))
        self._mark = now
        extra: dict[str, Any] = {}
        if with_model:
            extra = {
                "model_id": self._inference.model_id,
                "temperature": self._inference.temperature,
                "prompt_version": self._inference.prompt_version,
            }
        if with_versions:
            extra["rule_version"] = self._rule_version
            extra["lexicon_version"] = self._lexicon_version
        self.events.append(
            TraceEvent.model_validate(
                {
                    "request_id": self._request_id,
                    "turn_id": self._turn_id,
                    "seq": len(self.events) + 1,
                    "step": step,
                    "tenant_ref": self._tenant_ref,
                    "role": self._role,
                    "tool": tool,
                    "masked_args": None if args is None else mask_args(args),
                    "result_code": result_code,
                    "source": source,
                    "fetched_at": fetched_at,
                    "latency_ms": latency,
                    "receipt_ref": receipt_ref,
                    "route": route,
                    "redline_hit": redline_hit,
                    "redline_pass": redline_pass,
                    **extra,
                }
            )
        )

    def record(self, status: str, route: str) -> dict[str, Any]:
        """写入 TraceSink 的整回合记录。"""
        return {
            "request_id": self._request_id,
            "turn_id": self._turn_id,
            "tenant_ref": self._tenant_ref,
            "status": status,
            "route": route,
            "inference": self._inference.model_dump(mode="json", exclude_none=True),
            "events": [event.model_dump(mode="json") for event in self.events],
        }
