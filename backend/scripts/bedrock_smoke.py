"""Bedrock 冒烟（NFR6.3）：用配置的区域与模型发起一次最小 Converse 调用。

用法（仓库根目录，需要本机 AWS 凭证）：python backend/scripts/bedrock_smoke.py
失败时输出区域、模型标识与错误码，并返回 1。凭证交给 boto3 默认凭证链。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cs_backend.config import load_settings  # noqa: E402


def main() -> int:
    import boto3
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError

    settings = load_settings()
    region, model_id = settings.aws_region, settings.bedrock_model_id
    client = boto3.client(
        "bedrock-runtime",
        region_name=region,
        config=Config(
            connect_timeout=2, read_timeout=6, retries={"max_attempts": 1, "mode": "standard"}
        ),
    )
    try:
        response = client.converse(
            modelId=model_id,
            messages=[{"role": "user", "content": [{"text": "回复 OK"}]}],
            inferenceConfig={"temperature": 0, "maxTokens": 10},
        )
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        print(f"Bedrock 冒烟失败：region={region} model={model_id} error={code}")
        return 1
    except BotoCoreError as exc:
        print(f"Bedrock 冒烟失败：region={region} model={model_id} error={type(exc).__name__}")
        return 1
    text = "".join(part.get("text", "") for part in response["output"]["message"]["content"])
    print(f"Bedrock 冒烟通过：region={region} model={model_id} reply={text.strip()[:20]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
