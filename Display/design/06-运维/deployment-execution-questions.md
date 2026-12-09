# 部署执行 - 澄清问题

依据：`operation/deployment-pipeline/cd-config.md`、`deployment-strategy.md`、`rollback-runbook.md`，`construction/build-and-test/test-results.md`。本方案没有 Environment Provisioning 阶段，目标环境以 cd-config.md 为准。

## 部署前检查结果

| 检查 | 结果 |
|---|---|
| AWS 身份 | 成功。账户 ********6954，IAM 用户 wangjlaag@digitalchina.com，区域 us-east-1。这是长期访问密钥的 IAM 用户，不是 cd-config.md 假设的短期角色凭证 |
| CDK 引导 | us-east-1 的 `CDKToolkit` 栈状态 CREATE_COMPLETE |
| 代码仓库 | `https://github.com/DigitalChina-AIDLC/auto-cs-assistant.git`，可以用 CodeConnections 连接 GitHub |
| 本机 Docker | 没有安装。不影响部署：镜像在 CodeBuild 上构建 |
| 本机 CDK CLI | 没有安装，需要用 npm 安装 `aws-cdk` |
| CDK 应用代码 | 还不存在：`CoreStack`、`ToolsStack`、`KnowledgeStack`、`ConversationStack`、`PipelineStack` 都要先写 |
| 数据库迁移 | 不需要：DynamoDB 按需建表，没有迁移脚本 |
| 构建与测试 | 380 个单元测试通过，离线评测 20/20 |

请在 `[Answer]:` 后填写选项字母；选 X 时请写明您的说法。

## Q1. 这次部署到哪个范围？

真实部署会在账户 ********6954 中创建 VPC、4 个接口终端节点、ElastiCache Serverless、DynamoDB、SQS、Secrets Manager、Cognito、Bedrock Guardrail 和 Knowledge Base、两个 AgentCore Runtime、CodePipeline 和 CodeBuild。按 dev 一个环境估算，固定成本约每月 150 至 250 美元（主要是接口终端节点和 ElastiCache Serverless 的最低用量），另加模型调用费用。

A. 只部署 dev：写出 CDK 代码，部署 `PipelineStack`，推送代码让流水线跑到 dev 冒烟和在线评测为止；prod 审批动作保持等待，不批准
B. dev 和 prod 都部署：dev 通过后由技术负责人在 CodePipeline 中批准 prod
C. 只写出 CDK 代码并运行 `cdk synth`，不在 AWS 上创建任何资源
X. Other (please specify)

[Answer]: A

## Q2. dev 和 prod 放在哪个账户？

A. 试点期间都放在 ********6954，用资源名后缀 `-dev`、`-prod` 区分
B. prod 用另一个账户，部署前提供账户号并在该账户执行 `cdk bootstrap --trust`
X. Other (please specify)

[Answer]: A

## Q3. GitHub 连接怎么建立？

CodeConnections 创建后状态为 PENDING，需要有 GitHub 组织 DigitalChina-AIDLC 权限的人在 AWS 控制台里完成一次授权握手，流水线才能拉代码。

A. 我来建连接，你在控制台完成授权后告诉我，再继续推送和运行流水线
B. 改用 S3 源：由我把代码打包上传到源桶，不连接 GitHub
X. Other (please specify)

[Answer]: B

## Q4. 部署窗口

A. 现在就部署，没有时间限制
B. 指定时间段（请在 X 里写明）
X. Other (please specify)

[Answer]: A
