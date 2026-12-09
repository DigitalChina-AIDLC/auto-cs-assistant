import json

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError

from cs_backend.model_adapter import BedrockModelAdapter, ComposeRequest, call_timeout
from cs_backend.models import Intent, ResultCode


class FakeClient:
    def __init__(self, reply=None, error=None):
        self.reply = reply
        self.error = error
        self.requests = []

    def converse(self, **kwargs):
        self.requests.append(kwargs)
        if self.error:
            raise self.error
        return {"output": {"message": {"content": [{"text": self.reply}]}}}


def _adapter(loaded_rules, client, timeouts=None, **kwargs):
    def factory(read_timeout):
        if timeouts is not None:
            timeouts.append(read_timeout)
        return client

    return BedrockModelAdapter(
        loaded_rules.rules,
        region="us-east-1",
        model_id="anthropic.claude-3-5-haiku-20241022-v1:0",
        client_factory=factory,
        **kwargs,
    )


def test_extract_uses_temperature_0_and_configured_model(loaded_rules):
    client = FakeClient(json.dumps({"intent": "roadside", "symptom_code": "NO_START_LOW_12V"}))
    result = _adapter(loaded_rules, client).extract("搭不了电，帮我叫个救援", 6.0)
    request = client.requests[0]
    assert request["inferenceConfig"]["temperature"] == 0
    assert request["modelId"] == "anthropic.claude-3-5-haiku-20241022-v1:0"
    assert "guardrailConfig" not in request
    assert result.intent == Intent.ROADSIDE
    assert result.symptom_code == "NO_START_LOW_12V"
    assert result.result_code == ResultCode.OK


def test_guardrail_attached_when_configured(loaded_rules):
    client = FakeClient("{}")
    _adapter(loaded_rules, client, guardrail_id="gr-1", guardrail_version="1").extract("x", 6.0)
    assert client.requests[0]["guardrailConfig"] == {
        "guardrailIdentifier": "gr-1",
        "guardrailVersion": "1",
    }


@pytest.mark.parametrize(
    ("client", "code"),
    [
        (
            FakeClient(error=ReadTimeoutError(endpoint_url="https://bedrock")),
            ResultCode.MODEL_TIMEOUT,
        ),
        (
            FakeClient(error=ClientError({"Error": {"Code": "ThrottlingException"}}, "Converse")),
            ResultCode.MODEL_ERROR,
        ),
        (FakeClient("这不是 JSON"), ResultCode.MODEL_PARSE_ERROR),
    ],
)
def test_extract_failures_return_unknown_with_result_code(loaded_rules, client, code):
    result = _adapter(loaded_rules, client).extract("胎压灯亮了", 6.0)
    assert result.result_code == code
    assert result.intent is None and result.symptom_code is None and result.lamp_icon is None


def test_out_of_enum_values_are_dropped(loaded_rules):
    reply = json.dumps(
        {
            "intent": "buy_car",
            "lamp_color": "purple",
            "lamp_icon": "UFO",
            "symptom_code": "ENGINE_BOOM",
        }
    )
    result = _adapter(loaded_rules, FakeClient(reply)).extract("x", 6.0)
    assert (result.intent, result.lamp_color, result.lamp_icon, result.symptom_code) == (
        None,
        None,
        None,
        None,
    )


def test_generation_timeout_truncated_by_remaining_budget(loaded_rules):
    assert call_timeout(0.0) == 6.0
    assert call_timeout(5.5) == 2.0
    timeouts: list[float] = []
    adapter = _adapter(loaded_rules, FakeClient("好的"), timeouts)
    result = adapter.compose(ComposeRequest(facts={}, clauses=[], draft="d"), call_timeout(5.5))
    assert timeouts == [2.0]
    assert result.text == "好的"


def test_generation_skipped_when_less_than_1_second_remains():
    assert call_timeout(6.6) is None


def test_compose_timeout_returns_no_text(loaded_rules):
    client = FakeClient(error=ReadTimeoutError(endpoint_url="https://bedrock"))
    result = _adapter(loaded_rules, client).compose(
        ComposeRequest(facts={}, clauses=[], draft="d"), 2.0
    )
    assert result.text is None and result.result_code == ResultCode.MODEL_TIMEOUT
