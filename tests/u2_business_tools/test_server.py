"""MCP 服务器的测试：BR1.3，工具列表与入参 schema。"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from autocs_tools.fixture import FixtureRun
from autocs_tools.inprocess import InProcessToolClient
from autocs_tools.schemas import TOOL_SCHEMAS
from autocs_tools.server import AutocsMCP, ToolCallRejected


@pytest.fixture
def server(run: FixtureRun) -> AutocsMCP:
    return AutocsMCP(InProcessToolClient(run).gateway, host="127.0.0.1")


def test_server_lists_exactly_three_tools(
    server: AutocsMCP, source_tools: dict[str, dict[str, Any]]
) -> None:
    tools = asyncio.run(server.list_tools())
    assert [tool.name for tool in tools] == ["get_vehicle", "get_vehicle_status", "open_case"]
    for tool in tools:
        assert tool.inputSchema == TOOL_SCHEMAS[tool.name] == source_tools[tool.name]["inputSchema"]
    assert server.settings.streamable_http_path == "/mcp" and server.settings.stateless_http


def test_mcp_session_passes_meta_context_to_gateway(server: AutocsMCP) -> None:
    from mcp.shared.memory import create_connected_server_and_client_session

    context = {
        "actor_id": "OW-A1",
        "tenant": "A",
        "role": "owner",
        "owner_id": "OW-A1",
        "request_id": "req-1",
        "turn_id": "turn-1",
    }

    async def scenario() -> tuple[Any, Any, Any]:
        async with create_connected_server_and_client_session(server) as session:
            ok = await session.call_tool(
                "get_vehicle", {"vehicle_ref": "V-A01"}, meta={"autocs_context": context}
            )
            extra = await session.call_tool(
                "open_case",
                {"vehicle_ref": "V-A01", "category": "roadside", "risk_hint": "RED"},
                meta={"autocs_context": context},
            )
            missing = await session.call_tool("get_vehicle", {"vehicle_ref": "V-A01"})
            return ok, extra, missing

    ok, extra, missing = asyncio.run(scenario())
    assert ok.isError is False and ok.structuredContent["vin_masked"] == "****5678"
    assert extra.isError is True and "INVALID_ARGUMENT" in extra.content[0].text
    assert missing.isError is True and "NOT_ACCESSIBLE" in missing.content[0].text


def test_server_call_without_meta_is_rejected(server: AutocsMCP) -> None:
    with pytest.raises(ToolCallRejected) as caught:
        asyncio.run(server.call_tool("get_vehicle", {"vehicle_ref": "V-A01"}))
    assert json.loads(str(caught.value))["code"] == "NOT_ACCESSIBLE"
