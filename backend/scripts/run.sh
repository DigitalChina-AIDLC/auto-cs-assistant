#!/usr/bin/env sh
# 启动脚本：在仓库根目录运行 `sh backend/scripts/run.sh demo 8000`
# 只监听 127.0.0.1；第一个参数取 production（默认）、demo 或 test。
set -e
MODE="${1:-production}"
PORT="${2:-8000}"
case "$MODE" in
  production|demo|test) ;;
  *) echo "未知模式：$MODE（可选 production、demo、test）"; exit 2 ;;
esac
APP_MODE="$MODE" PORT="$PORT" exec python -m uvicorn cs_backend.app:create_app --factory \
  --host 127.0.0.1 --port "$PORT" --app-dir backend
