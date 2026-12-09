"""工具调用记录器。

实现：BR2.4（在 U4 的 ToolPort 外面包一层，记录工具名、实际入参和结果码，按回合分组；
must_call、must_not_call 和全局断言只用这份记录，不用 U4 写出的 trace）、NFR5.1。
"""

from __future__ import annotations

from typing import Any

from autocs_conversation.ports import ToolPort
from autocs_evaluator.models import RecordedCall
from autocs_tools import ToolContext, ToolResult


class ToolRecorder:
    def __init__(self, inner: ToolPort | None = None) -> None:
        self._inner = inner
        self._turn = 0
        self._calls: list[RecordedCall] = []

    def start_turn(self, turn_index: int) -> None:
        self._turn = turn_index

    def record(self, tool: str, args: dict[str, Any], result_code: str) -> None:
        self._calls.append(
            RecordedCall(turn_index=self._turn, tool=tool, args=dict(args), result_code=result_code)
        )

    def call(self, tool: str, args: dict[str, Any], context: ToolContext) -> ToolResult:
        """ToolPort：转给内层端口并记录；内层抛异常时记录后原样抛出。"""
        if self._inner is None:
            self.record(tool, args, "NO_INNER_PORT")
            raise RuntimeError("ToolRecorder 没有内层端口")
        try:
            result = self._inner.call(tool, args, context)
        except Exception:
            self.record(tool, args, "EXCEPTION")
            raise
        code = "OK" if result.ok or result.error is None else str(result.error.code)
        self.record(tool, args, code)
        return result

    def calls_for(self, turn_index: int) -> list[RecordedCall]:
        return [call for call in self._calls if call.turn_index == turn_index]

    def clear(self) -> None:
        self._calls.clear()
        self._turn = 0
