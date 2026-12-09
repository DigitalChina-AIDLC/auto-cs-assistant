#!/usr/bin/env sh
# 启动脚本：在仓库根目录运行 `sh evaluator/scripts/run.sh --output evaluator/results/baseline.json`
# 把 evaluator 放进模块搜索路径，运行 python -m cs_evaluator；参数原样转交，退出码原样返回。
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}" exec python -m cs_evaluator "$@"
