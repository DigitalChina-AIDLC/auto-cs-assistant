# U4 对话服务（autocs_conversation）镜像，供 AgentCore Runtime 托管（arm64，HTTP 协议）。
# 在仓库根目录构建：docker build --platform linux/arm64 -f deploy/u4-conversation/Dockerfile .
# 构建前由流水线生成 deploy/u4-conversation/inference.json（model_id、temperature=0、max_tokens、
# prompt_version、guardrail_id、guardrail_version）；文件不存在时构建失败，推理配置随镜像版本回滚。
# 资源标识（用户池、Gateway 地址、密钥名、Guardrail、Memory、Knowledge Base、日志组）由部署流水线
# 以环境变量注入，镜像中不含任何密钥。
FROM --platform=linux/arm64 python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AUTOCS_MODE=deployed \
    AUTOCS_INFERENCE_FILE=/app/inference.json
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY deploy/u4-conversation/inference.json /app/inference.json
RUN pip install ".[aws]"
RUN useradd --create-home --uid 10001 autocs
USER autocs
EXPOSE 8080
CMD ["uvicorn", "autocs_conversation.api:deployed_app", "--host", "0.0.0.0", "--port", "8080"]
