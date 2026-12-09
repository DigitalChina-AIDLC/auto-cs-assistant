# 部署日志：本机发布 v0.1.0

## 依据

- `operation/deployment-pipeline/deployment-strategy.md`（重建策略、发布步骤）
- `operation/deployment-pipeline/cd-config.md`（质量门、标签约定）
- `construction/build-and-test/test-results.md`（门 1 至 5 的证据）
- 本阶段问题与回答：`deployment-execution-questions.md`（Q1 同意发布，Q2 打标签）

## 发布记录

| 项 | 内容 |
|---|---|
| 目标 | 本机（127.0.0.1:8000），没有云环境 |
| 提交 | `c2dd79cebd0ed6687282b5826107896f0a1ac8b9`，分支 `yanlu-dev` |
| 标签 | `v0.1.0`（本地，未推送），标签说明：`model=us.amazon.nova-pro-v1:0 rule_version=CS-DEC-V1` |
| 模式 | `demo` |
| 模型 | `us.amazon.nova-pro-v1:0`（`BEDROCK_MODEL_ID` 由环境变量设置，仓库默认值仍是 Claude 3.5 Haiku） |
| 策略 | 重建：没有旧进程在运行，直接启动新进程 |

## 步骤与结果

| 序号 | 步骤 | 结果 |
|---|---|---|
| 1 | 设置 `BEDROCK_MODEL_ID`，运行 `python backend/scripts/bedrock_smoke.py` | 通过 |
| 2 | 门 6：负责人同意带着门 4、门 5 的已知缺口发布（Q1 = A） | 已记录 |
| 3 | `pwsh backend/scripts/run.ps1 -Mode demo` 后台启动 | 启动成功，日志有演示接口警告，无堆栈 |
| 4 | 冒烟检查（见 `smoke-test-results.md`） | 4 项均满足通过条件，其中第 3 项带一条内容问题 |
| 5 | 停止后端进程 | 已停止 |
| 6 | `git tag -a v0.1.0`（Q2 = A） | 已创建在 `c2dd79c` |

## 已知缺口（发布时带入）

- 门 4：8 项只能在浏览器里确认的 U2 页面行为未人工确认。
- 门 5：BUG-001（CORE-14 回复措辞与规则结果不一致）未修复；发布时的演示回合又复现了同类问题，见 `smoke-test-results.md`。
- 数据包 `汽车行业智能客服系统/` 没有提交到仓库，后端按 `DATA_PACK_DIR` 默认路径读取。干净检出该标签后，需要把数据包放到同一路径才能运行。
- U1 的 NFR7.3 需要在最终模型上重新测量，基线数字来自 Nova Pro。

## 回滚

未触发。回滚按 `operation/deployment-pipeline/rollback-runbook.md`。这是首个标签，没有更早的标签可回退。
