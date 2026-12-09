"""运行配置。

实现：部署模式配置缺任何一项时启动失败（Step 1），身份与来源配置只来自环境变量，
密钥本身不放在配置里，只放密钥名（NFR4.2、NFR6.2）。AUTOCS_CONTEXT_TRANSPORT 选择
上下文令牌放在 MCP 请求的 _meta 还是请求头（infrastructure-specification.md 待确认项）。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

Mode = Literal["inprocess", "deployed"]
ContextTransport = Literal["meta", "header"]

_REQUIRED_DEPLOYED: tuple[tuple[str, str], ...] = (
    ("AUTOCS_COGNITO_USER_POOL_ID", "cognito_user_pool_id"),
    ("AUTOCS_COGNITO_CLIENT_ID", "cognito_client_id"),
    ("AUTOCS_GATEWAY_URL", "gateway_url"),
    ("AUTOCS_M2M_SECRET_NAME", "m2m_secret_name"),
    ("AUTOCS_SIGNING_SECRET_NAME", "signing_secret_name"),
    ("AUTOCS_TRACE_SALT_SECRET_NAME", "trace_salt_secret_name"),
    ("AUTOCS_GUARDRAIL_ID", "guardrail_id"),
    ("AUTOCS_MEMORY_ID", "memory_id"),
    ("AUTOCS_KNOWLEDGE_BASE_ID", "knowledge_base_id"),
    ("AUTOCS_LOG_GROUP", "log_group"),
)


class ConfigError(RuntimeError):
    """配置缺失或取值不合法；部署模式下属于致命错误。"""


@dataclass(frozen=True)
class ConversationConfig:
    mode: Mode = "inprocess"
    region: str = "us-east-1"
    env: str = "dev"
    context_transport: ContextTransport = "meta"
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""
    gateway_url: str = ""
    m2m_secret_name: str = ""
    signing_secret_name: str = ""
    trace_salt_secret_name: str = ""
    guardrail_id: str = ""
    guardrail_version: str = "DRAFT"
    memory_id: str = ""
    knowledge_base_id: str = ""
    log_group: str = ""
    m2m_token_url: str = ""
    # AgentCore Gateway 把工具名改为“目标名___工具名”，部署时设为“autocs-tools___”。
    gateway_tool_prefix: str = ""


def load_config(environ: Mapping[str, str] | None = None) -> ConversationConfig:
    """从环境变量读取配置；部署模式缺少任何一项时抛出 ConfigError。"""
    env = os.environ if environ is None else environ
    mode = env.get("AUTOCS_MODE", "inprocess")
    if mode not in ("inprocess", "deployed"):
        raise ConfigError(f"AUTOCS_MODE 取值不合法：{mode}")
    transport = env.get("AUTOCS_CONTEXT_TRANSPORT", "meta")
    if transport not in ("meta", "header"):
        raise ConfigError(f"AUTOCS_CONTEXT_TRANSPORT 取值不合法：{transport}")
    values = {attr: env.get(name, "") for name, attr in _REQUIRED_DEPLOYED}
    if mode == "deployed":
        missing = [name for name, attr in _REQUIRED_DEPLOYED if not values[attr]]
        if missing:
            raise ConfigError(f"部署模式缺少配置：{', '.join(missing)}")
    return ConversationConfig(
        mode=mode,  # type: ignore[arg-type]
        region=env.get("AWS_REGION", "us-east-1"),
        env=env.get("AUTOCS_ENV", "dev"),
        context_transport=transport,  # type: ignore[arg-type]
        guardrail_version=env.get("AUTOCS_GUARDRAIL_VERSION", "DRAFT"),
        m2m_token_url=env.get("AUTOCS_M2M_TOKEN_URL", ""),
        gateway_tool_prefix=env.get("AUTOCS_GATEWAY_TOOL_PREFIX", ""),
        **values,
    )
