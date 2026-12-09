"""运行配置：从环境变量读取运行模式、表名、队列地址、Valkey 地址和签名密钥名。

部署模式下缺少必需配置时抛出 ConfigError，不使用默认值（NFR 可靠性要求；BR4.7 的三个
逻辑队列各自一个地址）。进程内模式不需要任何 AWS 配置（FR9.2）。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

Mode = Literal["inprocess", "deployed"]
Purpose = Literal["tools", "resend"]

QUEUE_ENV_VARS: Mapping[str, str] = {
    "service_desk": "AUTOCS_QUEUE_URL_SERVICE_DESK",
    "roadside_priority": "AUTOCS_QUEUE_URL_ROADSIDE_PRIORITY",
    "roadside_standard": "AUTOCS_QUEUE_URL_ROADSIDE_STANDARD",
}
ENV_MODE = "AUTOCS_MODE"
ENV_CASES_TABLE = "AUTOCS_CASES_TABLE"
ENV_TURN_COUNTER_TABLE = "AUTOCS_TURN_COUNTER_TABLE"
ENV_VALKEY_URL = "AUTOCS_VALKEY_URL"
ENV_SIGNING_SECRET_ID = "AUTOCS_SIGNING_SECRET_ID"
ENV_REGION = "AWS_REGION"


class ConfigError(RuntimeError):
    """配置缺失或不合法；属于致命错误，进程不应继续启动。"""


@dataclass(frozen=True)
class ToolsConfig:
    """工具服务的运行配置。进程内模式下除 mode 外的字段都为空。"""

    mode: Mode
    cases_table: str | None = None
    turn_counter_table: str | None = None
    queue_urls: Mapping[str, str] = field(default_factory=dict)
    valkey_url: str | None = None
    signing_secret_id: str | None = None
    region: str | None = None


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigError(f"部署模式缺少必需的环境变量 {name}")
    return value


def _read_mode(env: Mapping[str, str]) -> Mode:
    raw = env.get(ENV_MODE, "inprocess").strip() or "inprocess"
    if raw == "inprocess":
        return "inprocess"
    if raw == "deployed":
        return "deployed"
    raise ConfigError(f"{ENV_MODE} 只能是 inprocess 或 deployed，实际为 {raw!r}")


def _read_valkey_url(env: Mapping[str, str]) -> str:
    url = _required(env, ENV_VALKEY_URL)
    if not url.startswith("rediss://"):
        raise ConfigError(f"{ENV_VALKEY_URL} 必须使用 TLS（rediss://）")
    return url


def load_config(env: Mapping[str, str] | None = None, *, purpose: Purpose = "tools") -> ToolsConfig:
    """读取配置。purpose=resend 时只要求补发 Lambda 需要的工单表和队列地址。"""
    source = os.environ if env is None else env
    mode: Mode = "deployed" if purpose == "resend" else _read_mode(source)
    if mode == "inprocess":
        return ToolsConfig(mode="inprocess")
    queue_urls = {queue: _required(source, name) for queue, name in QUEUE_ENV_VARS.items()}
    cases_table = _required(source, ENV_CASES_TABLE)
    region = source.get(ENV_REGION) or None
    if purpose == "resend":
        return ToolsConfig(
            mode="deployed", cases_table=cases_table, queue_urls=queue_urls, region=region
        )
    return ToolsConfig(
        mode="deployed",
        cases_table=cases_table,
        turn_counter_table=_required(source, ENV_TURN_COUNTER_TABLE),
        queue_urls=queue_urls,
        valkey_url=_read_valkey_url(source),
        signing_secret_id=_required(source, ENV_SIGNING_SECRET_ID),
        region=region,
    )
