"""IntentInterpreter：调用意图识别模型并校验 schema。

实现：BR3.3（输出不符合 IntentFrame schema 时重试 1 次，仍失败则 intent=unknown、
redline_suspected=false，记 INTENT_SCHEMA_INVALID）、NFR7.3（每回合最多 2 次意图识别调用）、
NFR2.4 与 NFR7.6（模型不可用或超时按 unknown 处理，不重试）。输入必须已由 mask_for_model 脱敏
（NFR3.1），本类不接触原始文本。
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from autocs_conversation.models import IntentFrame
from autocs_conversation.ports import IntentModelPort, PortUnavailable, SchemaInvalid

OK = "OK"
SCHEMA_INVALID = "INTENT_SCHEMA_INVALID"
MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"


@dataclass(frozen=True)
class InterpretResult:
    frame: IntentFrame
    code: str


class IntentInterpreter:
    def __init__(self, model: IntentModelPort) -> None:
        self._model = model

    def interpret(self, masked_text: str, session_summary: str) -> InterpretResult:
        for _attempt in range(2):
            try:
                frame = self._model.interpret(masked_text, session_summary)
            except (SchemaInvalid, ValidationError):
                continue
            except PortUnavailable:
                return InterpretResult(IntentFrame(intent="unknown"), MODEL_UNAVAILABLE)
            if isinstance(frame, IntentFrame):
                return InterpretResult(frame, OK)
        return InterpretResult(IntentFrame(intent="unknown"), SCHEMA_INVALID)
