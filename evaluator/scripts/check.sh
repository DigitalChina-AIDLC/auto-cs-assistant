#!/usr/bin/env sh
# 本地检查脚本（cicd-pipeline.md）：在仓库根目录运行 `sh evaluator/scripts/check.sh`
# 依次执行格式检查、lint、单元与接口测试（含静态规则）；任一步失败即返回非零。
set -e
ruff format --check evaluator
ruff check evaluator
python -m pytest evaluator/tests -q
echo "全部检查通过"
