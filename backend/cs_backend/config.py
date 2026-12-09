"""环境变量与路径配置（NFR6.2）。

AWS 凭证不在这里读取：Bedrock 调用完全交给 boto3 默认凭证链（NFR6.1）。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_DATA_PACK_DIR = REPO_ROOT / "汽车行业智能客服系统" / "汽车行业智能客服系统资料包"
DEFAULT_CONFIG_DIR = BACKEND_DIR / "config"
DEFAULT_LOG_DIR = BACKEND_DIR / "logs"
DEFAULT_WEB_DIR = REPO_ROOT / "web"

APP_MODES = ("production", "demo", "test")
DEFAULT_REGION = "us-east-1"
DEFAULT_MODEL_ID = "anthropic.claude-3-5-haiku-20241022-v1:0"


class ConfigError(ValueError):
    """启动配置无效。"""


@dataclass(frozen=True)
class Settings:
    app_mode: str = "production"
    aws_region: str = DEFAULT_REGION
    bedrock_model_id: str = DEFAULT_MODEL_ID
    bedrock_guardrail_id: str | None = None
    bedrock_guardrail_version: str | None = None
    log_level: str = "INFO"
    data_pack_dir: Path = DEFAULT_DATA_PACK_DIR
    config_dir: Path = DEFAULT_CONFIG_DIR
    log_dir: Path | None = DEFAULT_LOG_DIR
    web_dir: Path = DEFAULT_WEB_DIR
    port: int = 8000

    @property
    def demo_enabled(self) -> bool:
        return self.app_mode in ("demo", "test")

    @property
    def test_enabled(self) -> bool:
        return self.app_mode == "test"

    @property
    def knowledge_dir(self) -> Path:
        return self.data_pack_dir / "02-知识库"

    @property
    def implementation_dir(self) -> Path:
        return self.data_pack_dir / "03-实现资料"


def _optional(env: Mapping[str, str], key: str) -> str | None:
    value = env.get(key, "").strip()
    return value or None


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """从环境变量读取配置；取值无效时抛出 ConfigError。"""
    env = os.environ if env is None else env
    mode = env.get("APP_MODE", "production").strip().lower() or "production"
    if mode not in APP_MODES:
        raise ConfigError(f"APP_MODE 取值无效：{mode!r}，可选 {', '.join(APP_MODES)}")
    port_text = env.get("PORT", "8000").strip() or "8000"
    if not port_text.isdigit():
        raise ConfigError(f"PORT 必须是整数：{port_text!r}")
    data_pack = _optional(env, "DATA_PACK_DIR")
    return Settings(
        app_mode=mode,
        aws_region=_optional(env, "AWS_REGION") or DEFAULT_REGION,
        bedrock_model_id=_optional(env, "BEDROCK_MODEL_ID") or DEFAULT_MODEL_ID,
        bedrock_guardrail_id=_optional(env, "BEDROCK_GUARDRAIL_ID"),
        bedrock_guardrail_version=_optional(env, "BEDROCK_GUARDRAIL_VERSION"),
        log_level=(_optional(env, "LOG_LEVEL") or "INFO").upper(),
        data_pack_dir=Path(data_pack) if data_pack else DEFAULT_DATA_PACK_DIR,
        port=int(port_text),
    )
