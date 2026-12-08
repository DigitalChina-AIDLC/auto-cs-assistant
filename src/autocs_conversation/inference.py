"""推理配置读取。

实现：NFR2.2（temperature=0，model_id、prompt_version 写入 trace）。配置随镜像固定在
inference.json 中（infrastructure-specification.md 评审结论），没有文件时使用离线默认值并标明
model_id=stub。文件位置：环境变量 AUTOCS_INFERENCE_FILE，其次包目录。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from autocs_conversation.models import InferenceConfig

STUB_MODEL_ID = "stub"
PROMPT_VERSION = "intent-v1"


def default_inference() -> InferenceConfig:
    return InferenceConfig(
        model_id=STUB_MODEL_ID, temperature=0.0, max_tokens=1024, prompt_version=PROMPT_VERSION
    )


def load_inference(path: str | Path | None = None) -> InferenceConfig:
    """读取 inference.json；文件不存在时返回离线默认值，文件存在但不合法时抛出 ValueError。"""
    candidate = Path(path) if path is not None else _default_path()
    if not candidate.is_file():
        return default_inference()
    try:
        raw = json.loads(candidate.read_text(encoding="utf-8"))
        return InferenceConfig.model_validate(raw)
    except (OSError, ValueError) as exc:
        raise ValueError(f"inference.json 不合法：{type(exc).__name__}") from exc


def _default_path() -> Path:
    configured = os.environ.get("AUTOCS_INFERENCE_FILE")
    if configured:
        return Path(configured)
    return Path(__file__).with_name("inference.json")
