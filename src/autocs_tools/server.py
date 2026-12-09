"""MCP 服务器：用 mcp 的 FastMCP 注册三个工具，交给 ToolGateway 处理。

实现：BR1.3（工具列表只有 get_vehicle、get_vehicle_status、open_case，入参 schema 与
MCP工具定义.json 一致）、BR1.1（处理函数从 tools/call 请求的 _meta 取上下文）。对应 FR9.1。
`python -m autocs_tools.server` 以 streamable HTTP 方式启动，监听 0.0.0.0:8000/mcp，
无状态模式（AgentCore Runtime 的 MCP 约定）。部署模式下车辆档案与车况仍来自夹具数据，
后续由 ISV 适配器替换（BR5.2）。

工具出错时抛出 ToolCallRejected，MCP SDK 把它转换为 isError=true 的结果，正文是 ToolError 的 JSON。
"""

from __future__ import annotations

import copy
import logging
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

import anyio.to_thread
from mcp.server.fastmcp import FastMCP
from mcp.types import ContentBlock, ToolAnnotations
from mcp.types import Tool as MCPTool

from autocs_rules import load_rules
from autocs_rules.models import BEIJING_TZ
from autocs_tools.aws_adapters import (
    DynamoCaseRepository,
    DynamoTurnCounter,
    SqsCaseQueue,
    ValkeySnapshotCache,
    build_boto3_client,
    build_valkey_client,
    secrets_fetcher,
)
from autocs_tools.config import ConfigError, ToolsConfig, load_config
from autocs_tools.context import CachedSigningKey, TokenContextReader
from autocs_tools.fixture import FixtureTelemetry, FixtureVehicleRecords, load_fixture
from autocs_tools.gateway import ToolGateway
from autocs_tools.inprocess import InProcessToolClient
from autocs_tools.models import ToolContext, ToolError
from autocs_tools.schemas import TOOL_DEFINITIONS
from autocs_tools.services.case import CaseService
from autocs_tools.services.telemetry import TelemetryService
from autocs_tools.services.vehicle import VehicleService

SERVER_NAME = "autocs-tools"
_LOG = logging.getLogger("autocs_tools.server")


class ToolCallRejected(Exception):
    """工具返回了 ToolError；异常文本是 ToolError 的 JSON。"""

    def __init__(self, error: ToolError) -> None:
        super().__init__(error.model_dump_json())
        self.error = error


def tool_list() -> list[MCPTool]:
    """三个核心工具的 MCP 定义，入参 schema 取自 schemas.TOOL_DEFINITIONS。"""
    return [
        MCPTool(
            name=tool["name"],
            description=tool["description"],
            inputSchema=copy.deepcopy(tool["inputSchema"]),
            annotations=ToolAnnotations(**tool["annotations"]),
        )
        for tool in TOOL_DEFINITIONS
    ]


class AutocsMCP(FastMCP):
    """覆盖 FastMCP 的工具列表和工具调用，原样使用资料中的 schema，并把 _meta 交给网关。"""

    def __init__(self, gateway: ToolGateway, *, host: str = "0.0.0.0", port: int = 8000) -> None:
        super().__init__(
            name=SERVER_NAME,
            host=host,
            port=port,
            streamable_http_path="/mcp",
            stateless_http=True,
        )
        self._gateway = gateway

    async def list_tools(self) -> list[MCPTool]:
        return tool_list()

    async def call_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> Sequence[ContentBlock] | dict[str, Any]:
        meta = self._request_meta()
        result = await anyio.to_thread.run_sync(self._gateway.call, name, arguments, meta)
        if result.ok and result.result is not None:
            return result.result
        error = result.error or ToolError(code="INVALID_ARGUMENT", message="调用失败")
        raise ToolCallRejected(error)

    def _request_meta(self) -> Mapping[str, Any]:
        try:
            request_context = self.get_context().request_context
        except ValueError:
            return {}
        meta = request_context.meta
        return {} if meta is None else meta.model_dump()


def _require(value: str | None, name: str) -> str:
    if not value:
        raise ConfigError(f"部署模式缺少配置 {name}")
    return value


def _system_clock(_ctx: ToolContext) -> datetime:
    return datetime.now(BEIJING_TZ)


def build_deployed_gateway(config: ToolsConfig) -> ToolGateway:
    """部署模式的网关：DynamoDB、Valkey、SQS、Secrets Manager，时钟取系统时间。"""
    rules = load_rules()
    data = load_fixture()
    dynamo = build_boto3_client("dynamodb", config.region)
    vehicles = VehicleService(FixtureVehicleRecords(data))
    telemetry = TelemetryService(
        vehicles,
        FixtureTelemetry(data, track_attempts=False),
        ValkeySnapshotCache(build_valkey_client(_require(config.valkey_url, "valkey_url"))),
        DynamoTurnCounter(dynamo, _require(config.turn_counter_table, "turn_counter_table")),
        rules,
    )
    cases = CaseService(
        vehicles,
        DynamoCaseRepository(dynamo, _require(config.cases_table, "cases_table")),
        SqsCaseQueue(build_boto3_client("sqs", config.region), config.queue_urls),
        rules,
    )
    secret_id = _require(config.signing_secret_id, "signing_secret_id")
    signing_key = CachedSigningKey(
        secrets_fetcher(build_boto3_client("secretsmanager", config.region), secret_id)
    )
    return ToolGateway(
        context_reader=TokenContextReader(signing_key.get),
        vehicles=vehicles,
        telemetry=telemetry,
        cases=cases,
        rule_version=rules.version,
        clock=_system_clock,
    )


def build_server(config: ToolsConfig) -> AutocsMCP:
    """按运行模式组装服务器；进程内模式用于本地演示。"""
    if config.mode == "deployed":
        return AutocsMCP(build_deployed_gateway(config))
    return AutocsMCP(InProcessToolClient().gateway, host="127.0.0.1")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    server = build_server(load_config())
    settings = server.settings
    _LOG.info("autocs-tools MCP 服务器启动，监听 %s:%s/mcp", settings.host, settings.port)
    server.run(transport="streamable-http")


if __name__ == "__main__":
    main()
