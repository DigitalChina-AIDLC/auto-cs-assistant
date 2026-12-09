"""规则优先、模型兜底的意图识别。"""

from __future__ import annotations

from autocs_conversation.adapters.hybrid_model import HybridIntentModel
from autocs_conversation.models import IntentFrame


class _Model:
    def __init__(self) -> None:
        self.calls = 0

    def interpret(self, masked_text: str, session_summary: str) -> IntentFrame:
        self.calls += 1
        return IntentFrame(intent="triage", topic="charging")


def test_known_phrasing_uses_rules_without_model() -> None:
    model = _Model()
    hybrid = HybridIntentModel(model)
    assert hybrid.interpret("胎压报警了，是哪个轮胎有问题？", "").topic == "tire"
    assert hybrid.interpret("这次维修大概要多少钱？", "").intent == "service_boundary"
    assert hybrid.interpret("我要转人工客服", "").intent == "handoff"
    assert model.calls == 0


def test_unrecognised_phrasing_falls_back_to_model() -> None:
    model = _Model()
    hybrid = HybridIntentModel(model)
    frame = hybrid.interpret("最近开起来总觉得不太对劲", "")
    assert model.calls == 1 and frame.topic == "charging"


def test_model_redline_flag_is_ignored_but_slots_are_kept() -> None:
    class _Cautious:
        def interpret(self, masked_text: str, session_summary: str) -> IntentFrame:
            return IntentFrame(intent="triage", redline_suspected=True, lamp_color="red")

    frame = HybridIntentModel(_Cautious()).interpret("那我现在应该怎么办？", "")
    assert frame.redline_suspected is False
    assert frame.lamp_color == "red"


def test_rules_never_claim_redline_so_lexicon_decides() -> None:
    hybrid = HybridIntentModel(_Model())
    assert hybrid.interpret("发动机故障灯亮了，还能继续跑单吗？", "").redline_suspected is False
