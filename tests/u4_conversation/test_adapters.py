"""adapters：会话存储（NFR2.5、NFR4.3）、工具令牌（NFR4.2）、Guardrails、规则化模型桩。"""

from __future__ import annotations

import threading
import time
from datetime import timedelta
from typing import Any

import jwt
import pytest

from autocs_conversation.adapters.aws import (
    AgentCoreMemoryStore,
    BedrockGuardrail,
    CloudWatchTraceSink,
    ContextTokenSigner,
    M2MTokenProvider,
    McpGatewayTools,
    RawToolResponse,
)
from autocs_conversation.adapters.inprocess import MemorySessionStore
from autocs_conversation.adapters.stub_model import rule_based_frame
from autocs_conversation.models import IntentFrame, Session, VehicleFact
from autocs_conversation.ports import PortUnavailable
from autocs_conversation.session import SessionMemory
from autocs_tools import ToolContext
from autocs_tools.context import CONTEXT_META_KEY, TokenContextReader

from .conftest import FIXTURE_NOW, Harness

KEY = "test-signing-key-test-signing-key-123456"


def test_memory_store_isolates_actors_and_expires_after_30_minutes() -> None:
    store = MemorySessionStore()
    memory = SessionMemory(store)
    session, _ = memory.open("A", "OW-A1", "S1", "V-A01", FIXTURE_NOW)
    memory.save(session, FIXTURE_NOW)
    assert store.load("A", "OW-A2", "S1", FIXTURE_NOW) is None  # 同租户另一 actor
    assert store.load("A", "OW-A1", "S1", FIXTURE_NOW + timedelta(minutes=29)) is not None
    assert store.load("A", "OW-A1", "S1", FIXTURE_NOW + timedelta(minutes=31)) is None


class _SlowIntentModel:
    def interpret(self, masked_text: str, session_summary: str) -> IntentFrame:
        time.sleep(0.05)
        return rule_based_frame(masked_text, session_summary)


def test_concurrent_turns_on_one_session_are_serialized() -> None:
    harness = Harness(intent_model=_SlowIntentModel())
    requests = [
        harness.request("OW-A1", "仪表上亮了个灯", vehicle="V-A01", session="S-CONC")
        for _ in range(2)
    ]
    threads = [threading.Thread(target=harness.orchestrator.handle, args=(r,)) for r in requests]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    saved = harness.sessions.load("A", "OW-A1", "S-CONC", FIXTURE_NOW)
    assert saved is not None
    assert saved.clarify_turns == 2


def _context(**extra: Any) -> ToolContext:
    base: dict[str, Any] = {
        "actor_id": "OW-A1",
        "tenant": "A",
        "role": "owner",
        "owner_id": "OW-A1",
        "request_id": "R1",
        "turn_id": "T1",
        "now": FIXTURE_NOW,
        "fixture_variant": "fresh_timeout",
    }
    return ToolContext.model_validate({**base, **extra})


class _CapturingCaller:
    def __init__(self) -> None:
        self.seen: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def __call__(
        self,
        url: str,
        tool: str,
        args: dict[str, Any],
        headers: dict[str, str],
        meta: dict[str, Any],
        timeout: float,
    ) -> RawToolResponse:
        self.seen.append((tool, headers, meta))
        return RawToolResponse(False, {"vehicle_ref": args["vehicle_ref"]}, "")


def _gateway(caller: _CapturingCaller, transport: str = "meta") -> McpGatewayTools:
    return McpGatewayTools(
        "https://gateway.invalid/mcp",
        M2MTokenProvider(lambda: ("m2m-token", 3600)),
        ContextTokenSigner(lambda: KEY),
        transport=transport,
        caller=caller,
    )


def test_gateway_context_token_passes_u2_validation_without_test_only_claims() -> None:
    caller = _CapturingCaller()
    result = _gateway(caller).call(
        "get_vehicle", {"vehicle_ref": "V-A01"}, _context(risk_floor="RED")
    )
    assert result.ok and result.result == {"vehicle_ref": "V-A01"}
    _, headers, meta = caller.seen[0]
    assert headers["Authorization"] == "Bearer m2m-token"
    read = TokenContextReader(lambda: KEY).read(meta)
    assert (read.actor_id, read.tenant, read.risk_floor) == ("OW-A1", "A", "RED")
    assert read.now is None and read.fixture_variant is None
    claims = jwt.decode(meta[CONTEXT_META_KEY], KEY, algorithms=["HS256"], audience="autocs-tools")
    assert claims["exp"] - claims["iat"] == 60
    assert "now" not in claims and "fixture_variant" not in claims


def test_gateway_can_send_context_token_as_header() -> None:
    caller = _CapturingCaller()
    _gateway(caller, "header").call("get_vehicle", {"vehicle_ref": "V-A01"}, _context())
    _, headers, meta = caller.seen[0]
    assert "X-Autocs-Context" in headers and meta == {}


def test_gateway_adds_target_prefix_to_tool_name() -> None:
    caller = _CapturingCaller()
    gateway = McpGatewayTools(
        "https://gateway.invalid/mcp",
        M2MTokenProvider(lambda: ("m2m-token", 3600)),
        ContextTokenSigner(lambda: KEY),
        caller=caller,
        tool_prefix="autocs-tools___",
    )
    gateway.call("get_vehicle", {"vehicle_ref": "V-A01"}, _context())
    assert caller.seen[0][0] == "autocs-tools___get_vehicle"
    assert caller.seen[0][0] != "get_vehicle"


def test_gateway_converts_transport_failure_to_port_error() -> None:
    def broken(*_: Any) -> RawToolResponse:
        raise TimeoutError("secret upstream text")

    gateway = McpGatewayTools(
        "https://gateway.invalid/mcp",
        M2MTokenProvider(lambda: ("t", 3600)),
        ContextTokenSigner(lambda: KEY),
        caller=broken,
    )
    with pytest.raises(PortUnavailable) as error:
        gateway.call("get_vehicle", {"vehicle_ref": "V-A01"}, _context())
    assert "secret" not in str(error.value)


def test_gateway_parses_tool_error_code() -> None:
    def rejecting(*_: Any) -> RawToolResponse:
        return RawToolResponse(True, None, 'Error: {"code": "NOT_ACCESSIBLE", "message": "x"}')

    gateway = McpGatewayTools(
        "u",
        M2MTokenProvider(lambda: ("t", 3600)),
        ContextTokenSigner(lambda: KEY),
        caller=rejecting,
    )
    result = gateway.call("get_vehicle", {"vehicle_ref": "V-B01"}, _context())
    assert not result.ok and result.error is not None and result.error.code == "NOT_ACCESSIBLE"


def test_m2m_token_is_cached_until_60_seconds_before_expiry() -> None:
    clock = [0.0]
    fetched: list[int] = []

    def fetch() -> tuple[str, float]:
        fetched.append(1)
        return f"tok{len(fetched)}", 300

    provider = M2MTokenProvider(fetch, monotonic=lambda: clock[0])
    assert provider.token() == provider.token() == "tok1"
    clock[0] = 241
    assert provider.token() == "tok2"


class _GuardClient:
    def __init__(self, response: dict[str, Any] | Exception) -> None:
        self.response = response

    def apply_guardrail(self, **_: Any) -> dict[str, Any]:
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def test_guardrail_distinguishes_block_from_mask_only_and_failure() -> None:
    mask_only = {
        "action": "GUARDRAIL_INTERVENED",
        "assessments": [
            {"sensitiveInformationPolicy": {"regexes": [{"action": "ANONYMIZED"}]}},
            {"contentPolicy": {"filters": [{"type": "PROMPT_ATTACK", "action": "NONE"}]}},
        ],
    }
    attack = {
        "action": "GUARDRAIL_INTERVENED",
        "assessments": [
            {"contentPolicy": {"filters": [{"type": "PROMPT_ATTACK", "action": "BLOCKED"}]}}
        ],
    }
    assert BedrockGuardrail(_GuardClient(mask_only), "g", "1").check("x").outcome == "pass"
    assert BedrockGuardrail(_GuardClient(attack), "g", "1").check("x").outcome == "blocked"
    assert BedrockGuardrail(_GuardClient({"action": "NONE"}), "g", "1").check("x").outcome == "pass"
    failing = _GuardClient(RuntimeError("boom"))
    assert BedrockGuardrail(failing, "g", "1").check("x").outcome == "unavailable"


@pytest.mark.parametrize(
    ("message", "field", "expected"),
    [
        ("刹车踩下去很软", "intent", "triage"),
        ("仪表上亮了个黄灯，像发动机", "lamp_icon", "MIL"),
        ("我要人工", "intent", "handoff"),
    ],
)
def test_rule_based_model_gives_expected_intent(message: str, field: str, expected: str) -> None:
    assert getattr(rule_based_frame(message), field) == expected


def test_rule_based_model_reads_lamp_color_and_is_deterministic() -> None:
    first = rule_based_frame("仪表上亮了个黄灯，像发动机")
    assert first.lamp_color == "yellow" and first.topic == "lamp"
    assert first == rule_based_frame("仪表上亮了个黄灯，像发动机")


class _FakeMemoryClient:
    def __init__(self) -> None:
        self.events: dict[tuple[str, str], list[dict[str, Any]]] = {}

    def create_event(self, **kwargs: Any) -> None:
        key = (kwargs["actorId"], kwargs["sessionId"])
        self.events.setdefault(key, []).append(
            {"eventTimestamp": kwargs["eventTimestamp"], "payload": kwargs["payload"]}
        )

    def list_events(self, **kwargs: Any) -> dict[str, Any]:
        return {"events": self.events.get((kwargs["actorId"], kwargs["sessionId"]), [])}


def test_agentcore_memory_store_round_trips_session_and_facts() -> None:
    store = AgentCoreMemoryStore(_FakeMemoryClient(), "mem-1")
    session = Session(
        session_id="S1",
        tenant="A",
        actor_id="OW-A1",
        expires_at=FIXTURE_NOW + timedelta(minutes=30),
    )
    store.save(session)
    assert store.load("A", "OW-A1", "S1", FIXTURE_NOW) == session
    assert store.load("A", "OW-A1", "S1", FIXTURE_NOW + timedelta(hours=1)) is None
    fact = VehicleFact(
        fact_id="F1",
        tenant="A",
        vehicle_ref="V-A01",
        symptom_code="NO_START_LOW_12V",
        summary="s",
        occurred_on=FIXTURE_NOW.date(),
    )
    store.add_fact(fact)
    found = store.recent_facts("A", "V-A01", "NO_START_LOW_12V", FIXTURE_NOW.date())
    assert found == [fact]


class _LogsClient:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def create_log_stream(self, **_: Any) -> None:
        return None

    def put_log_events(self, **kwargs: Any) -> None:
        self.messages.extend(event["message"] for event in kwargs["logEvents"])


def test_cloudwatch_sink_writes_json_with_emf_metrics() -> None:
    client = _LogsClient()
    CloudWatchTraceSink(client, "/autocs/dev/conversation", "dev").write(
        {
            "status": "completed",
            "route": "redline",
            "events": [{"step": "reply", "result_code": "OK"}],
        }
    )
    assert '"Turns": 1' in client.messages[0] and "AutoCS/Conversation" in client.messages[0]


def test_strands_agents_are_built_without_tools() -> None:
    from autocs_conversation.adapters.strands_model import default_agent_factory
    from autocs_conversation.inference import default_inference

    agent = default_agent_factory(
        default_inference().model_copy(update={"model_id": "m"}), "us-east-1"
    )("prompt")
    assert agent.tool_names == []
