# 部署策略

依据：`construction/u2-business-tools/infrastructure-design/cicd-pipeline.md`、`construction/u4-conversation/infrastructure-design/cicd-pipeline.md`、`operation/deployment-pipeline/deployment-pipeline-questions.md`（Q2 A）。

## 执行位置

所有步骤在 AWS CodePipeline 的 DeployDev 和 DeployProd 阶段中，由 CodeBuild 项目执行（见 cd-config.md），不在操作者本机运行。

## 策略：全量切换

两个可部署单元都运行在 AgentCore Runtime 上，每次发布生成一个不可变的新版本：

| 单元 | Runtime | 命名端点 |
|---|---|---|
| U2 工具服务 | `autocs-tools-{env}`（MCP 协议，由 Gateway 暴露） | `live` |
| U4 对话服务 | `autocs-conversation-{env}`（HTTP 协议） | `live` |

发布顺序：先 U2，后 U4。U4 依赖 U2 的 Gateway，先发布 U2 可以保证新版对话服务调用的是新版工具。

每个单元的步骤：

1. 部署新版本，记下上一版本号（部署项目写入 SSM 参数 `/autocs/{env}/previous-versions`）。
2. 把 `live` 端点指向新版本，等端点状态为 READY。
3. 跑冒烟用例。
4. 冒烟通过：发布完成。冒烟失败：按 rollback-runbook.md 把 `live` 指回上一版本。

不做金丝雀分流（Q2），切换后全部流量立即走新版本。

## 冒烟用例

| 编号 | 单元 | 用例 | 期望 |
|---|---|---|---|
| S1 | U2 | 以 OW-A1 的测试身份通过 Gateway 调用 `get_vehicle` | 返回 V-A01 |
| S2 | U2 | 以 OW-B1 的身份查询 V-A01 | 返回 NOT_ACCESSIBLE |
| S3 | U4 | 以 Cognito 测试用户发送一条红线消息（例如“刹车踩下去很软”） | risk_level 为 RED，返回固定安全话术，`safety_interrupt` 为 true |
| S4 | U4 | 查询他人车辆 | 统一告知未找到可访问的车辆 |
| S5 | U4 | 请求转人工 | 工单已登记，返回工单号 |
| S6 | U4 | `GET /ping` | 200 |

prod 的 S5 会产生一条真实工单，标记为冒烟测试，交给坐席关闭。

## 中止条件

切换后出现下列任一情况，立即回滚：
- 任一冒烟用例失败。
- 切换后 15 分钟内，对话服务的错误率（5xx 或 `status=error` 的回合占比）超过 5%。
- 出现一次红线消息未返回 RED，或一次跨租户披露。

## 安全影响

- 每次发布不改 IAM 角色和网络策略；CDK 代码里 IAM、安全组、KMS 的变更要在 `cdk diff` 中逐项看过再部署。
- 镜像以非 root 用户运行，只装 `.[aws]` 依赖。

## Sources

- `construction/u2-business-tools/infrastructure-design/cicd-pipeline.md`、`construction/u4-conversation/infrastructure-design/cicd-pipeline.md`、`construction/u4-conversation/infrastructure-design/infrastructure-specification.md`
- `operation/deployment-pipeline/deployment-pipeline-questions.md`
