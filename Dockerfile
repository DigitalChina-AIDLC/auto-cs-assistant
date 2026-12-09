# 云端演示镜像（FR1）。构建上下文是仓库根目录，平台固定为 linux/amd64。
# 运行模式、区域、模型 ID 等全部由部署配置通过环境变量传入，镜像里不写任何配置值或凭证。
FROM --platform=linux/amd64 python:3.11.13-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 目录布局与 backend/cs_backend/config.py 的默认路径一致（仓库根目录 = /app），
# 所以不需要另设 DATA_PACK_DIR。
WORKDIR /app

# 先装依赖（精确锁定版本，不装 dev 额外依赖）；包本身以可编辑方式安装，
# 这样 config.py 里按源码位置推算的路径仍指向 /app。
COPY backend/pyproject.toml backend/pyproject.toml
COPY backend/cs_backend backend/cs_backend
RUN pip install -e backend

COPY backend/config backend/config
COPY web web
COPY ["汽车行业智能客服系统/汽车行业智能客服系统资料包", "汽车行业智能客服系统/汽车行业智能客服系统资料包"]

# 非 root 运行；backend/logs 供回合记录写本地文件，必须可写。
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p backend/logs \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# 单进程：回合状态在进程内存里（见 reliability-design.md）。
CMD ["uvicorn", "cs_backend.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--app-dir", "backend"]
