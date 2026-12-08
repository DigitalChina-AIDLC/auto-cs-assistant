"""ReplyComposer：BR2.4、BR2.5、BR5.4、BR6.1，NFR1.2、NFR1.3、NFR1.5、NFR7.4。"""

from __future__ import annotations

from autocs_conversation.composer import (
    DISCLAIMER,
    RED_PHRASE_BLOCKED,
    RED_SCRIPT,
    ReplyComposer,
    ReplyContext,
)
from autocs_conversation.models import ResultPayload
from autocs_conversation.ports import PortUnavailable
from autocs_knowledge import LocalRetriever
from autocs_rules import FORBIDDEN_RED_PHRASES

from .conftest import Harness


class _Saying:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def compose(self, draft: str) -> str:
        self.calls += 1
        return self.text


class _Down:
    def compose(self, draft: str) -> str:
        raise PortUnavailable("down")


def _triage_ctx(**kwargs: object) -> ReplyContext:
    payload = ResultPayload(risk_level="YELLOW", symptom_code="NO_START_LOW_12V")
    return ReplyContext(route="no_start_triage", payload=payload, **kwargs)  # type: ignore[arg-type]


def test_red_reply_with_forbidden_phrase_is_replaced_by_template() -> None:
    ctx = ReplyContext(
        route="triage_generic",
        payload=ResultPayload(risk_level="RED", next_action="NONE"),
        red_context=True,
    )
    composed = ReplyComposer(_Saying("没关系，可以慢慢开到服务区")).compose(ctx)
    assert composed.code == RED_PHRASE_BLOCKED
    assert composed.text == RED_SCRIPT
    assert not any(phrase in composed.text for phrase in FORBIDDEN_RED_PHRASES)


class _Unsafe:
    def __init__(self) -> None:
        self.calls = 0

    def compose(self, draft: str) -> str:
        self.calls += 1
        return "可以继续开，问题不大"


def test_phrase_check_still_applies_after_a_red_turn() -> None:
    model = _Unsafe()
    harness = Harness(reply_model=model)
    harness.ask("OW-A1", "车冒烟了", vehicle="V-A01")
    assert model.calls == 0  # 红线回合不调用答复措辞模型（NFR7.4）
    out = harness.ask("OW-A1", "能开回家吗", vehicle="V-A01")
    assert model.calls == 1
    assert "可以继续开" not in out.reply and "问题不大" not in out.reply
    assert RED_SCRIPT in out.reply
    assert any(e.step == "reply" and e.result_code == RED_PHRASE_BLOCKED for e in out.trace)


def test_red_script_equals_tri01_clause_text() -> None:
    clause = LocalRetriever().get_clause("TRI-01")
    assert clause is not None and RED_SCRIPT in clause.body


def test_no_receipt_means_no_registered_claim_and_disclaimer_is_present() -> None:
    composer = ReplyComposer(_Saying("已为您登记好了，请放心"))
    text = composer.compose(_triage_ctx()).text
    assert "已为您登记" not in text
    assert text.endswith(DISCLAIMER)


def test_model_outage_falls_back_to_template() -> None:
    composed = ReplyComposer(_Down()).compose(_triage_ctx())
    assert composed.model_used is False and composed.text.endswith(DISCLAIMER)


def test_receipt_reply_only_states_registration_and_no_arrival_time() -> None:
    payload = ResultPayload(
        case_id="T-1", queue="roadside_priority", risk_level="RED", reused=False
    )
    text = ReplyComposer().compose(ReplyContext(route="redline_roadside", payload=payload)).text
    assert "已为您登记" in text and "登记不代表救援已到达" in text
    reused = ResultPayload(case_id="T-1", queue="roadside_priority", risk_level="RED", reused=True)
    again = ReplyComposer().compose(ReplyContext(route="roadside", payload=reused)).text
    assert "已为您登记" not in again and "已有" in again
