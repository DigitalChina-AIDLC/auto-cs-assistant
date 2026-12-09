"""autocs_tools：U2 业务工具服务。

通过 MCP 提供 get_vehicle、get_vehicle_status、open_case 三个工具（BR1.3），包括
车辆（BR2）、车况（BR3）、工单（BR4）三个服务，端口与夹具适配器（BR5），进程内调用客户端，
HS256 上下文令牌校验（BR1.1），以及部署模式下的 DynamoDB、Valkey、SQS 适配器和工单补发
Lambda。覆盖需求 FR2.4、FR4.1 至 FR4.4、FR6.1 至 FR6.4、FR7.1、FR7.3、FR9.1、FR9.2。

本模块只导出不依赖 AWS SDK 的公开接口；部署模式的适配器在 autocs_tools.aws_adapters 中。
"""

from autocs_tools.gateway import ToolGateway, ToolResult
from autocs_tools.inprocess import InProcessToolClient
from autocs_tools.models import (
    Case,
    CaseReceipt,
    TelemetrySnapshot,
    ToolContext,
    ToolError,
    VehiclePublic,
)

__all__ = [
    "Case",
    "CaseReceipt",
    "InProcessToolClient",
    "TelemetrySnapshot",
    "ToolContext",
    "ToolError",
    "ToolGateway",
    "ToolResult",
    "VehiclePublic",
]
