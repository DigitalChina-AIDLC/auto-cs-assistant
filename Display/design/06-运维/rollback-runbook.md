# 回滚手册

依据：`construction/u2-business-tools/infrastructure-design/cicd-pipeline.md`、`construction/u4-conversation/infrastructure-design/cicd-pipeline.md`、`operation/deployment-pipeline/deployment-strategy.md`。

## 何时回滚

满足 deployment-strategy.md“中止条件”中任一条时回滚。决定人：执行发布的操作者；prod 上同时通知技术负责人。

## 步骤

冒烟失败时，DeployDev 或 DeployProd 的 CodeBuild 项目自动执行第 1 至 4 步和第 6 步，并让流水线阶段失败。切换后 15 分钟内发现问题时，手动运行 CodeBuild 项目 `autocs-rollback`（参数 `ENV=dev` 或 `ENV=prod`），它在 AWS 上执行同样的步骤。

1. **确认上一版本**：读 SSM 参数 `/autocs/{env}/previous-versions`，得到两个 Runtime 的上一版本号。
2. **先回滚 U4**：把 `autocs-conversation-{env}` 的 `live` 端点指回上一版本，等端点 READY。
3. **再回滚 U2**（如果这次也发布了 U2）：把 `autocs-tools-{env}` 的 `live` 端点指回上一版本。
4. **恢复配置**：模型标识、Guardrail 版本、提示词版本固定在镜像和 SSM 参数里。把 SSM 参数 `/autocs/{env}/model_id` 等恢复为上一版本记录的值。
5. **知识库**（只在这次改过条款时）：用 U3 导入命令的 `--from-clauses` 重新导入上一版本的 `clauses.json`，等同步作业完成。
6. **验证**：重跑冒烟用例 S1 至 S6，全部通过才算回滚完成。
7. **记录**：回滚项目把时间、原因、回滚到的版本号写入制品桶 `rollback/<env>/<时间>.json`，并发通知到 SNS 主题 `autocs-approvals`。

目标耗时：5 分钟内完成第 2、3 步。

## 不回滚的内容

- DynamoDB 中的工单和 SQS 中的消息保留不动，供人工对账（资料要求）。回滚期间登记的工单由坐席核对。
- AgentCore Memory 中的会话事件不删除。

## 基础设施变更的回滚

如果这次发布改了 CDK 栈（不只是镜像），而 CloudFormation 部署失败，CloudFormation 会自动回滚栈。部署成功但运行有问题时，在代码仓库里还原（revert）这次提交并推送，流水线用上一版代码重新发布。涉及数据存储（DynamoDB 表、S3 桶）的变更，CDK 中设置保留策略 RETAIN，不会因为回滚被删除。

## 升级联系

| 情况 | 联系人 |
|---|---|
| 回滚后冒烟仍失败 | 技术负责人 |
| 出现红线漏判或跨租户披露 | 技术负责人和业务负责人，按 P1 事件处理，事后做复盘 |
| 工单数据需要对账 | 坐席主管 |

联系人的姓名和电话在试点前由客户提供，写入团队的值班表。

## Sources

- `construction/u2-business-tools/infrastructure-design/cicd-pipeline.md`、`construction/u4-conversation/infrastructure-design/cicd-pipeline.md`
- `operation/deployment-pipeline/deployment-strategy.md`
