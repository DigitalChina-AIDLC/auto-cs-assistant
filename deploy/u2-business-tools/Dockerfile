# U2 业务工具服务（autocs_tools）的 MCP 服务器镜像，供 AgentCore Runtime 托管（arm64）。
# 在仓库根目录构建：docker build --platform linux/arm64 -f deploy/u2-business-tools/Dockerfile .
# 运行时所需的表名、队列地址、Valkey 地址和签名密钥名由部署流水线以环境变量注入，镜像中不含任何密钥。
FROM --platform=linux/arm64 python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AUTOCS_MODE=deployed

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src
RUN pip install ".[aws]"

RUN useradd --create-home --uid 10001 autocs
USER autocs

EXPOSE 8000

CMD ["python", "-m", "autocs_tools.server"]
