"""回合 trace 记录与本地日志（BR7.1、NFR7.1、NFR7.2、NFR7.7、NFR7.8、NFR7.9）。

每回合一行 JSON，字段与 TurnTrace 一致，写入 logs/turns-YYYYMMDD.jsonl，保留 7 天。
参数在写入前脱敏；上游错误只记错误码与耗时。
"""

from __future__ import annotations

import hashlib
import logging
import sys
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from .clock import to_beijing
from .models import DataSource, ResultCode, Role, Route, Status, ToolCall, TurnTrace
from .request_guard import mask_output

logger = logging.getLogger(__name__)
RETENTION_DAYS = 7


def mask_args(args: dict) -> dict:
    """工具参数脱敏：字符串经 mask_output 处理，列表逐项处理。"""
    masked: dict = {}
    for key, value in args.items():
        if isinstance(value, str):
            masked[key] = mask_output(value)
        elif isinstance(value, list):
            masked[key] = [mask_output(v) if isinstance(v, str) else v for v in value]
        else:
            masked[key] = value
    return masked


def tenant_ref(tenant_id: str) -> str:
    """匿名租户引用，不是租户原名。"""
    return "tn-" + hashlib.sha256(f"tenant:{tenant_id}".encode()).hexdigest()[:10]


class TraceRecorder:
    def __init__(self, log_dir: Path | None, rule_version_label: str) -> None:
        self._log_dir = log_dir
        self._rule_version_label = rule_version_label
        self._lock = threading.Lock()

    def build(
        self,
        *,
        turn_id: int,
        session_id: str,
        tenant_id: str,
        role: Role,
        route: Route,
        status: Status,
        red_line_hit: bool,
        tool_calls: list[ToolCall],
        data_source: DataSource | None,
        fetched_at: str | None,
        latency_ms: int,
        result_code: ResultCode,
        receipt_refs: list[str],
    ) -> TurnTrace:
        return TurnTrace(
            trace_id=uuid.uuid4().hex,
            request_id=uuid.uuid4().hex,
            turn_id=turn_id,
            session_id=session_id,
            tenant_ref=tenant_ref(tenant_id),
            role=role,
            route=route,
            status=status,
            red_line_hit=red_line_hit,
            tool_calls=tool_calls,
            data_source=data_source,
            fetched_at=fetched_at,
            rule_version=self._rule_version_label,
            latency_ms=max(0, latency_ms),
            result_code=result_code,
            receipt_refs=receipt_refs,
        )

    def write(self, trace: TurnTrace, now: datetime) -> None:
        json_line = trace.model_dump_json()
        # FR12：每回合同一行 JSON 同时写标准输出（云上由容器日志收集）。
        # 必须在日志目录检查之前，目录未配置时标准输出仍有这一行；失败只记异常类型。
        try:
            sys.stdout.write(json_line + "\n")
            sys.stdout.flush()
        except (OSError, ValueError) as exc:
            logger.error("trace stdout failed: %s", type(exc).__name__)
        if self._log_dir is None:
            return
        day = to_beijing(now)
        path = self._log_dir / f"turns-{day:%Y%m%d}.jsonl"
        line = json_line + "\n"
        try:
            with self._lock:
                self._log_dir.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(line)
                self._prune(day)
        except OSError as exc:
            logger.error("trace write failed: %s", type(exc).__name__)

    def _prune(self, day: datetime) -> None:
        cutoff = (day - timedelta(days=RETENTION_DAYS)).strftime("%Y%m%d")
        for old in self._log_dir.glob("turns-*.jsonl"):
            stamp = old.stem.removeprefix("turns-")
            if stamp.isdigit() and stamp < cutoff:
                old.unlink(missing_ok=True)
