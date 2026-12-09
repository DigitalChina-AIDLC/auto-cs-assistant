"""规则优先、模型兜底的意图识别（演示机用）。

先用关键词规则（rule_based_frame，确定、零耗时）；规则识别出明确意图（不是普通分诊）或明确话题时
直接采用，否则再调用模型。这样常见问法不必等模型，模型只处理规则认不出的说法。
红线判定不依赖这里：红线词典和槽位规则在编排器中照常执行。
"""

from __future__ import annotations

from autocs_conversation.adapters.stub_model import rule_based_frame
from autocs_conversation.models import IntentFrame
from autocs_conversation.ports import IntentModelPort


def rules_are_confident(frame: IntentFrame) -> bool:
    return frame.intent != "triage" or frame.topic not in (None, "other")


class HybridIntentModel:
    def __init__(self, model: IntentModelPort) -> None:
        self._model = model
        self.model_calls = 0

    def interpret(self, masked_text: str, session_summary: str) -> IntentFrame:
        frame = rule_based_frame(masked_text, session_summary)
        if rules_are_confident(frame):
            return frame
        self.model_calls += 1
        model_frame = self._model.interpret(masked_text, session_summary)
        # 转人工会建单：没有“人工、客服、转接、坐席”这类说法时，不采用模型的转人工判断
        # （例如“大概多久能到”曾被认成转人工）。
        if model_frame.intent == "handoff" and not any(
            word in masked_text for word in ("人工", "客服", "转接", "坐席", "真人")
        ):
            model_frame = model_frame.model_copy(update={"intent": "unknown"})
        # Nova 对“那我该怎么办”这类追问也常标为疑似红线，导致误报 RED。演示模式下红线只由确定性规则
        # （红线词典，以及模型抽取的灯色和图标槽位）判定，不采用模型的“疑似红线”标记。
        return model_frame.model_copy(update={"redline_suspected": False})
