"""TraceRecorder：NFR3.2、NFR6.1 至 NFR6.3、NFR6.7、NFR7.1。"""

from __future__ import annotations

import json
from typing import Any

from autocs_conversation.trace import tenant_ref
from autocs_tools import ToolContext, ToolResult

from .conftest import TEST_PHONE, TEST_VIN, Harness


class _Leaky:
    def call(self, tool: str, args: dict[str, Any], context: ToolContext) -> ToolResult:
        raise RuntimeError(f"upstream said: phone {TEST_PHONE} 沪南公路")


def test_triage_turn_trace_has_required_fields() -> None:
    harness = Harness()
    out = harness.ask("OW-A1", "车子无法启动，仪表很暗", vehicle="V-A01")
    steps = [event.step for event in out.trace]
    assert steps[0] == "session" and steps[-1] == "reply"
    assert {"redline_lexicon", "intent", "vehicle", "triage", "telemetry", "retrieval"} <= set(
        steps
    )
    assert [event.seq for event in out.trace] == list(range(1, len(out.trace) + 1))
    for event in out.trace:
        assert event.request_id and event.turn_id and event.role == "owner"
        assert event.tenant_ref != "A" and len(event.tenant_ref) == 12
        assert event.latency_ms >= 0
    telemetry = next(e for e in out.trace if e.step == "telemetry")
    assert telemetry.tool == "get_vehicle_status" and telemetry.source == "live"
    assert telemetry.fetched_at is not None
    lexicon = next(e for e in out.trace if e.step == "redline_lexicon")
    assert lexicon.redline_hit is False and lexicon.rule_version and lexicon.lexicon_version
    intent = next(e for e in out.trace if e.step == "intent")
    assert (intent.model_id, intent.temperature) == ("stub", 0.0) and intent.prompt_version
    guardrail = next(e for e in out.trace if e.step == "guardrail")
    assert guardrail.result_code == "OK"
    assert out.trace[-1].route == "no_start_triage"
    assert harness.traces.records[-1]["events"] == [e.model_dump(mode="json") for e in out.trace]


def test_redline_turn_trace_records_hit() -> None:
    out = Harness().ask("OW-A1", "车冒烟了", vehicle="V-A01")
    lexicon = next(e for e in out.trace if e.step == "redline_lexicon")
    assert lexicon.redline_hit is True and lexicon.redline_pass == "lexicon"


def test_tenant_ref_is_hmac_prefix_not_raw_tenant() -> None:
    assert tenant_ref("A", "salt1") != tenant_ref("A", "salt2")
    assert tenant_ref("A", "salt1") == tenant_ref("A", "salt1")


def test_trace_and_reply_contain_no_private_text() -> None:
    harness = Harness()
    message = f"我的手机 {TEST_PHONE}，车架号 {TEST_VIN}，我在上海市浦东新区沪南公路边上，车冒烟了"
    first = harness.ask("OW-A1", message, vehicle="V-A04")
    second = harness.ask(
        "OW-A1", f"好的请登记救援，我在上海市浦东新区沪南公路边上 {TEST_PHONE}", vehicle="V-A04"
    )
    seen = [json.dumps(r, ensure_ascii=False) for r in harness.traces.records]
    for out in (first, second):
        blob = out.reply + json.dumps(out.to_dict(), ensure_ascii=False)
        for secret in (TEST_PHONE, TEST_VIN, "沪南公路"):
            assert secret not in blob
    for blob in seen:
        for secret in (TEST_PHONE, TEST_VIN, "沪南公路"):
            assert secret not in blob
    # 发给模型的文本也已脱敏（NFR3.1）
    for text, _summary in harness.intent_model.calls:  # type: ignore[attr-defined]
        assert TEST_PHONE not in text and TEST_VIN not in text and "沪南公路" not in text


def test_upstream_exception_text_never_reaches_trace() -> None:
    harness = Harness(tools=_Leaky())
    out = harness.ask("OW-A1", "车子无法启动", vehicle="V-A01")
    blob = json.dumps(out.to_dict(), ensure_ascii=False) + json.dumps(harness.traces.records)
    assert TEST_PHONE not in blob and "沪南公路" not in blob and "upstream said" not in blob
    vehicle_event = next(e for e in out.trace if e.step == "vehicle")
    assert vehicle_event.result_code == "UPSTREAM_UNAVAILABLE"
