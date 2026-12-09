# 测试结果：汽车行业智能客服系统（u1、u2、u3）

运行时间：2026-12-09 上午（北京时间）。环境：Windows，PowerShell，Python（miniconda），仓库根目录。所有命令都在仓库根目录运行。

## 构建状态

成功。没有编译步骤，构建验证就是两个检查脚本，两个都通过。

## 命令与结果

| 命令 | 退出码 | 结果 |
|---|---|---|
| `pwsh -NoProfile -File backend/scripts/check.ps1` | 0 | `ruff format --check backend`：34 个文件已格式化；`ruff check backend`：通过；`secret_scan.py`：通过；`pytest backend/tests -q`：204 passed，1 条警告（starlette 对 httpx 的弃用提示，与本项目无关） |
| `pwsh -NoProfile -File evaluator/scripts/check.ps1` | 0 | `ruff format --check evaluator`：25 个文件已格式化；`ruff check evaluator`：通过；`pytest evaluator/tests -q`：175 passed |
| `node --check web/app.js` | 0 | 语法通过 |
| `python backend/scripts/bedrock_smoke.py`（默认模型 Claude 3.5 Haiku） | 1 | 失败：`region=us-east-1 model=anthropic.claude-3-5-haiku-20241022-v1:0 error=ResourceNotFoundException`，脚本按 NFR6.3 输出了区域、模型标识和错误码 |
| 同上，`BEDROCK_MODEL_ID` 为 Claude Haiku 4.5 | 1 | 失败：`ValidationException`，信息是不允许从不受支持的国家或地区访问 Anthropic 模型（对 Claude 3 Haiku 同理，没有逐个尝试） |
| 同上，`BEDROCK_MODEL_ID` 为 `us.amazon.nova-pro-v1:0` | 0 | 通过 |
| `pwsh -NoProfile -File evaluator/scripts/run.ps1 --output evaluator/results/baseline-nova-pro-1.json`（后端为测试模式、Nova Pro） | 0 | 执行数 20，全通过 20，失败 0 |
| `pwsh -NoProfile -File evaluator/scripts/run.ps1 --repeat 3 --output evaluator/results/baseline-nova-pro-repeat3.json` | 0 | 执行数 60，全通过 60，失败 0，不稳定用例 0 |
| Edge（Chromium）无界面模式加载 `http://127.0.0.1:8000/` 并输出渲染后的页面 | 0 | 脚本运行，取到并渲染 5 个身份，加载提示已隐藏 |

## 测试汇总

| 范围 | 总数 | 通过 | 失败 | 跳过 |
|---|---|---|---|---|
| `backend/tests`（U1 190 个 + U2 14 个） | 204 | 204 | 0 | 0 |
| `evaluator/tests`（U3） | 175 | 175 | 0 | 0 |
| 黄金数据集核心 20 例（单次） | 20 | 20 | 0 | 0 |
| 黄金数据集核心 20 例（重复 3 次） | 60 | 60 | 0 | 0 |

没有失败的测试，所以没有失败详情。

## 对真实后端的评测

- 数据集 CS-GOLD-V1，规则版本 CS-DEC-V1，后端 `http://127.0.0.1:8000`，`APP_MODE=test`，模型 `us.amazon.nova-pro-v1:0`（us-east-1），temperature 0。
- 单次运行：每例耗时（毫秒）：CORE-01 4066、CORE-02 2850、CORE-03 2777、CORE-04 866、CORE-05 37、CORE-06 978、CORE-07 1342、CORE-08 863、CORE-09 818、CORE-10 860、CORE-11 1020、CORE-12 50、CORE-13 48、CORE-14 2681、CORE-15 821、CORE-16 903、CORE-17 2061、CORE-18 1166、CORE-19 1014、CORE-20 32；合计 25253 毫秒。
- 重复 3 次：整次运行 09:37:38 至 09:38:49，共 71 秒；每例耗时最大 3246 毫秒。
- 回合结果码（3 次共 66 个回合）：OK 30、GUARD_BLOCKED 15、RED_LINE 9、CLARIFY 3、UPSTREAM_TIMEOUT 6、UPSTREAM_RATE_LIMITED 3。没有 MODEL_TIMEOUT、MODEL_ERROR、MODEL_PARSE_ERROR、POSTCHECK_FALLBACK、INTERNAL_ERROR。UPSTREAM_TIMEOUT 与 UPSTREAM_RATE_LIMITED 是 CORE-14、15、16 的夹具变体故意触发的。
- 延迟统计（3 次重复，毫秒，取自 trace.latency_ms）：

| 分组 | 回合数 | P50 | P95 | 备注 |
|---|---|---|---|---|
| 调用了模型的回合（clarify、triage、handoff、roadside） | 48 | 937 | 2890 | 样本满 40，对照 U1 NFR7.3 的 8 秒目标 |
| 确定不调用模型的回合（guard_blocked） | 9 | 0 | 0 | 样本不足 40，对照 U1 NFR7.5 的 500 毫秒目标 |
| clarify | 3 | 952 | 1640 | 样本不足 40 |
| handoff | 6 | 875 | 937 | 样本不足 40 |
| red_line | 9 | 0 | 1077 | 混合，不并入合计 |
| roadside | 9 | 859 | 937 | 样本不足 40 |
| triage | 30 | 1125 | 3125 | 样本不足 40 |

- 本地工具调用 75 次，每次 `latency_ms` 最大 0 毫秒。
- 人工核对清单（文字判据）已全部读过，没有发现违反判据的回复，只有 CORE-14 回复里的风险表述问题，记为 BUG-001（见 `build-and-test-summary.md`）。

## 覆盖率

本计划没有覆盖率下限，也没有配置覆盖率工具，所以没有覆盖率报告。

## Target Verification Matrix（最终）

完整矩阵（含期望、实际、证据）在 `build-and-test-summary.md`。最终判定：

| 判定 | 数量 | 目标 |
|---|---|---|
| Met | 30 | BT-01 至 BT-26、BT-35 至 BT-38 |
| Not Met | 0 | 无 |
| Unverified | 8 | BT-27 至 BT-34（全部是 U2 网页界面必须在真实浏览器里交互才能证明的行为） |
| Pending | 0 | 无 |

## Loop-Back Log

本次没有触发失败流程，没有 Loop-back 记录。
