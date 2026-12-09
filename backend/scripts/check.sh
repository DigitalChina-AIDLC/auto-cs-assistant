#!/usr/bin/env sh
# 本地检查脚本（cicd-pipeline.md）：在仓库根目录运行 `sh backend/scripts/check.sh`
# 依次执行格式检查、lint、密钥扫描、单元与接口测试；任一步失败即返回非零。
set -e
ruff format --check backend
ruff check backend
python backend/scripts/secret_scan.py
python -m pytest backend/tests -q
echo "全部检查通过"
