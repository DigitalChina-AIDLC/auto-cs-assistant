"""autocs_conversation：U4 对话服务。

按固定顺序编排每一回合（BR1.4）：脱敏与词典红线（BR1.5、BR2.2）、意图识别（BR3.3）、
目标车辆与分诊（BR4）、工单（BR5）、检索与答复（BR6）、会话与长期事实（BR7）。
模型只做意图识别和答复措辞，工具调用、红线判定和结果字段全部由代码决定（NFR1.1、NFR5.2）。
覆盖需求 FR1 至 FR8。公开入口是 ConversationOrchestrator.handle 和 api.create_app。
"""

from autocs_conversation.models import (
    InferenceConfig,
    IntentFrame,
    ResultPayload,
    Session,
    TraceEvent,
    TurnRequest,
    TurnResult,
    VehicleFact,
)
from autocs_conversation.orchestrator import ConversationOrchestrator

__all__ = [
    "ConversationOrchestrator",
    "InferenceConfig",
    "IntentFrame",
    "ResultPayload",
    "Session",
    "TraceEvent",
    "TurnRequest",
    "TurnResult",
    "VehicleFact",
]
