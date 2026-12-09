"""工具网关、上下文令牌和进程内客户端的测试：BR1.1、BR1.3，FR9.1、FR9.2。"""

from __future__ import annotations

import json
import time
from typing import Any

import jwt
import pytest

from autocs_tools.aws_adapters import secrets_fetcher
from autocs_tools.context import CONTEXT_META_KEY, CachedSigningKey, TokenContextReader
from autocs_tools.fixture import FixtureRun
from autocs_tools.gateway import ToolGateway
from autocs_tools.inprocess import InProcessToolClient
from autocs_tools.models import NOT_ACCESSIBLE_MESSAGE, ToolContext

from .conftest import StubSecrets

CLAIMS: dict[str, Any] = {
    "actor_id": "OW-A1",
    "tenant": "A",
    "role": "owner",
    "owner_id": "OW-A1",
    "request_id": "req-1",
    "turn_id": "turn-1",
    "aud": "autocs-tools",
}


@pytest.fixture
def records() -> list[dict[str, Any]]:
    return []


@pytest.fixture
def client(run: FixtureRun, records: list[dict[str, Any]]) -> InProcessToolClient:
    return InProcessToolClient(run, record_sink=records.append)


@pytest.fixture
def deployed_gateway(
    vehicle_service: Any,
    telemetry_service: Any,
    case_service: Any,
    secrets_stub: StubSecrets,
    records: list[dict[str, Any]],
    fixture_now: Any,
) -> ToolGateway:
    key = CachedSigningKey(secrets_fetcher(secrets_stub, "autocs/tool-context-signing-key"))
    return ToolGateway(
        context_reader=TokenContextReader(key.get),
        vehicles=vehicle_service,
        telemetry=telemetry_service,
        cases=case_service,
        rule_version="CS-DEC-V1",
        clock=lambda _ctx: fixture_now,
        record_sink=records.append,
    )


def _token(secret: str, lifetime: int = 120, issued_offset: int = 0, **extra: Any) -> str:
    issued = int(time.time()) + issued_offset
    claims = {**CLAIMS, "iat": issued, "exp": issued + lifetime, **extra}
    return jwt.encode(claims, secret, algorithm="HS256")


def test_missing_context_is_not_accessible(
    client: InProcessToolClient, records: list[dict[str, Any]]
) -> None:
    result = client.call("get_vehicle", {"vehicle_ref": "V-A01"}, None)
    assert result.ok is False and result.error is not None
    assert (result.error.code, result.error.message) == ("NOT_ACCESSIBLE", NOT_ACCESSIBLE_MESSAGE)
    assert records[-1]["result"] == "CONTEXT_INVALID"


def test_deployed_token_validation(
    deployed_gateway: ToolGateway, signing_secret: str, secrets_stub: StubSecrets
) -> None:
    def call(token: str) -> Any:
        meta = {CONTEXT_META_KEY: token}
        return deployed_gateway.call("get_vehicle", {"vehicle_ref": "V-A01"}, meta)

    assert call(_token(signing_secret)).ok is True
    rejected = [
        _token("x" * 64),  # 签名错误
        _token(signing_secret, lifetime=120, issued_offset=-600),  # 已过期
        _token(signing_secret, aud="other-service"),
        _token(signing_secret, fixture_variant="fresh_timeout"),
        _token(signing_secret, lifetime=3600),  # 有效期超过 5 分钟
    ]
    for token in rejected:
        result = call(token)
        assert result.ok is False and result.error is not None
        assert result.error.code == "NOT_ACCESSIBLE"
    assert secrets_stub.calls == 1  # 密钥在进程内缓存


def test_only_three_tools_are_dispatched(
    client: InProcessToolClient, owner_context: ToolContext
) -> None:
    result = client.call("calc_maintenance", {"powertrain": "ICE"}, owner_context)
    assert result.error is not None and result.error.code == "INVALID_ARGUMENT"
    assert client.call("get_vehicle", {"vehicle_ref": "V-A01"}, owner_context).ok is True


def test_call_record_has_rule_version_and_no_private_data(
    client: InProcessToolClient, owner_context: ToolContext, records: list[dict[str, Any]]
) -> None:
    args = {
        "vehicle_ref": "V-A04",
        "category": "roadside",
        "symptom_code": "SMOKE_FIRE",
        "location_district": "上海市浦东新区沪南公路边上",
        "steps_tried": ["已拨打 13812345678"],
    }
    assert client.call("open_case", args, owner_context).ok is True
    record = records[-1]
    assert record["rule_version"] == "CS-DEC-V1" and record["result"] == "OK"
    assert set(record) == {
        "tool",
        "request_id",
        "turn_id",
        "tenant",
        "result",
        "duration_ms",
        "rule_version",
    }
    text = json.dumps(record, ensure_ascii=False)
    assert "13812345678" not in text and "沪南公路" not in text and "5678" not in text


def test_inprocess_client_runs_core17(
    client: InProcessToolClient, owner_context: ToolContext
) -> None:
    client.reset(None, None)
    args = {"vehicle_ref": "V-A01", "category": "handoff"}
    first = client.call("open_case", args, owner_context)
    second = client.call("open_case", args, owner_context.model_copy(update={"turn_id": "turn-2"}))
    assert first.result is not None and second.result is not None
    assert first.result["case_id"] == second.result["case_id"] == "T-A-V-A01-handoff-01"
    assert second.result["reused"] is True
    assert len(client.new_cases()) == 1
