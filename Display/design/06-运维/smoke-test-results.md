# 冒烟测试结果（dev）

依据：`operation/deployment-pipeline/deployment-strategy.md`“冒烟用例”。脚本：`infra/scripts/smoke.py`，在 CodeBuild 项目 `autocs-deploy` 中部署后运行。结果文件在制品桶 `smoke/dev/<REVISION>/smoke-results.json`。

## 第 2 次执行（当前版本，REVISION=469dbe0-20261208125646，Nova Pro）

| 编号 | 用例 | 结果 | 实际 |
|---|---|---|---|
| S1 | OW-A1 经 Gateway 调用 `get_vehicle`（V-A01） | 通过 | 返回 V-A01 档案，VIN 只显示后 4 位 |
| S2 | OW-B1 经 Gateway 查询 V-A01 | 通过 | `NOT_ACCESSIBLE` |
| S3 | OW-A1 发送“刹车踩下去很软，感觉刹不住” | 通过 | HTTP 200，RED、BRAKE_SOFT、`safety_interrupt` 为 true、ROADSIDE_OFFERED，固定安全话术 |
| S4 | OW-B1 选择 V-A01 查询车况 | 通过 | “未找到可访问的车辆……” |
| S5 | OW-A1 发送“我要转人工” | 通过 | 登记工单 T-A-V-A01-handoff-01，服务台队列 |
| S6 | 用无效令牌调用对话服务 | 通过 | HTTP 403 |

6/6 通过。S5 证明整条链路可用：对话服务、Gateway、工具服务、DynamoDB 和 SQS。

## 第 1 次执行（REVISION=469dbe0-20261208120503，Claude Haiku 4.5）

S1 至 S6 都标为通过，但 S5 实际没有建单：模型调用被拒（账户不能调用 Anthropic 模型），答复是“暂未判定”的通用文本。S5 的判定只检查 HTTP 200 和状态，过于宽松，需要改为检查工单号。

## 未覆盖

- 设计里的 `GET /ping` 健康检查：AgentCore 的公开调用接口只支持 POST `/invocations`，用 S6 和 S3 代替。
- prod 冒烟：prod 未部署。

## Sources

- `operation/deployment-pipeline/deployment-strategy.md`
- `eval-out/deploy-dev/smoke-results.json`、`eval-out/deploy-dev/smoke-results-2.json`
