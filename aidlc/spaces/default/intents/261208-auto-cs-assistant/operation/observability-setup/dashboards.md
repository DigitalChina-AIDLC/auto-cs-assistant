# 仪表盘（本机）

依据：U1、U2、U3 的 `monitoring-design.md`。本机没有仪表盘服务，评测脚本的汇总输出代替仪表盘；按 Q1 的回答，云端仪表盘不在这里创建。

| 视图 | 位置 | 看什么 | 对应目标 |
|---|---|---|---|
| 评测汇总 | `pwsh evaluator/scripts/run.ps1` 的控制台输出 | 执行数、通过数、失败用例及首个失败字段、不稳定用例数 | 核心 20 例全部通过，不稳定用例为 0 |
| 延迟统计 | 评测结果文件的 `latency_stats`（`--output` 保存） | 每个路由和"调用模型的回合"的 P50、P95、样本数，样本不足 40 时带备注 | 见 `slo-config.md` |
| 回合分布 | `log-queries.md` 查询 1 | `result_code` 分布 | 观察上游错误比例 |
| 健康探测 | `GET http://127.0.0.1:8000/healthz` | `status`、`rule_version` | 启动后和发布后冒烟 |
| 页面可用性 | 人工在浏览器打开 `/` | 2 秒内可选身份、30 秒内回到可输入、控制台错误为 0 | U2 的 NFR7.1、7.4 |

## 日常使用

1. 改了后端或规则：运行两个检查脚本（`backend/scripts/check.ps1`、`evaluator/scripts/check.ps1`）。
2. 要对比模型：用 `pwsh evaluator/scripts/run.ps1 --repeat 3 --output evaluator/results/<名字>.json` 保存结果，再跑查询 5。
3. 打标签前：门 1 至 6 见 `operation/deployment-pipeline/cd-config.md`。

## 没有的东西

没有实时刷新的面板、没有历史趋势、没有跨运行的自动对比。各次评测结果文件各自保存，对比靠人。
