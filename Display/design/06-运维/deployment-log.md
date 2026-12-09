# 部署记录（dev）

依据：
- `operation/deployment-pipeline/cd-config.md`、`deployment-strategy.md`、`rollback-runbook.md`
- `construction/build-and-test/test-results.md`
- `operation/deployment-execution/deployment-execution-questions.md`（Q1 A 只部署 dev、Q2 A 同一账户、Q3 B S3 源、Q4 A 现在部署）

账户 ********6954，区域 us-east-1，操作者身份为 IAM 用户 wangjlaag@digitalchina.com（长期访问密钥；只用于首次部署流水线栈和上传源包，应用栈由流水线角色部署）。下文的资源名中 `<account>` 表示账户号。

## 部署前检查

| 检查 | 结果 |
|---|---|
| AWS 身份 | `aws sts get-caller-identity` 成功 |
| CDK 引导 | `CDKToolkit` 栈 CREATE_COMPLETE |
| 构建与测试 | 本地 380 个单元测试通过（本阶段新增 1 个后为 381 个），离线评测 20/20 |
| 数据库迁移 | 不需要：DynamoDB 按需建表，没有迁移 |
| 依赖服务 | 无外部依赖；车辆档案和车况仍来自夹具（BR5.2） |
| 部署窗口 | 立即部署，无时间限制（Q4） |

## 本阶段写出的代码

| 文件 | 内容 |
|---|---|
| `infra/app.py`、`infra/cdk.json`、`infra/requirements.txt`、`infra/package.json` | CDK 应用（Python，aws-cdk-lib 2.278.0） |
| `infra/stacks/core.py` | `AutocsCore-<env>`：VPC（us-east-1a、1b，1 个 NAT 网关，S3 和 DynamoDB 网关终端节点）、工单表、回合计数表、3 个工单队列加死信队列、ElastiCache Serverless（Valkey 8）、签名密钥、trace 盐 |
| `infra/stacks/tools.py` | `AutocsTools-<env>`：Cognito 用户池（托管域名、资源服务器、M2M 客户端、App 客户端）、M2M 密钥、U2 工具服务 Runtime（MCP，VPC 模式）和 `live` 端点、AgentCore Gateway（CUSTOM_JWT）和 MCP 目标（GATEWAY_IAM_ROLE） |
| `infra/stacks/knowledge.py` | `AutocsKnowledge-<env>`：数据源桶、S3 Vectors 桶和索引（1024 维、cosine）、Knowledge Base（Titan Embeddings V2，不分块）、输入 Guardrail 及版本 1 |
| `infra/stacks/conversation.py` | `AutocsConversation-<env>`：AgentCore Memory（事件保留 120 天）、日志组、U4 对话服务 Runtime（HTTP，入站 JWT）和 `live` 端点 |
| `infra/stacks/pipeline.py` | `AutocsPipeline`：源桶、制品桶、两个 ECR 仓库、SNS 审批主题、5 个 CodeBuild 项目、CodePipeline V2 |
| `infra/buildspecs/*.yml` | check、image（ARM，特权模式）、deploy、eval、rollback |
| `infra/scripts/*.py` | 打包上传源码、读取栈输出、记录和回滚 `live` 端点版本、冒烟测试 |
| `src/autocs_conversation/config.py`、`adapters/aws.py` | 新增 `AUTOCS_GATEWAY_TOOL_PREFIX`：Gateway 把工具名改为“目标名___工具名”，U4 调用时加上前缀 `autocs-tools___` |
| `tests/u4_conversation/test_adapters.py` | 新增前缀的回归测试 |
| `.gitignore` | 忽略 `cdk.out/`、`eval-out/`、生成的 `inference.json` |

## 执行过程

| 时间（UTC） | 步骤 | 结果 |
|---|---|---|
| 12:02 至 12:04 | 本机 `cdk deploy AutocsPipeline`（一次性） | 成功，46 个资源 |
| 12:05 | 上传源包 REVISION=469dbe0-20261208120503 | 流水线第 1 次执行 |
| 12:05 至 12:39 | Source、Check、Build、DeployDev | 全部成功；4 个应用栈创建完成，知识库同步完成，冒烟 6/6 |
| 12:40 | EvalDev | 失败：20 例只通过 6 例，66 个回合降级 |
| 12:47 | 本机排查 | Bedrock 返回“Access to Anthropic models is not allowed from unsupported countries, regions, or territories”：本账户不能调用 Anthropic 模型 |
| 12:49 至 12:55 | 本机用两个 Amazon Nova 模型各跑 1 次在线评测 | Nova 2 Lite 8/20，Nova Pro 10/20 |
| 12:55 | `modelId` 改为 `us.amazon.nova-pro-v1:0`，更新流水线栈 | 成功 |
| 12:56 | 上传源包 REVISION=469dbe0-20261208125646 | 流水线第 2 次执行 |
| 12:56 至 13:17 | Check、Build、DeployDev | 全部成功；两个 Runtime 生成版本 2，`live` 端点切到版本 2，上一版本记录到 SSM |
| 13:17 至 13:22 | EvalDev（Nova Pro，每例 3 次） | 失败：8 通过、11 失败、4 不稳定；红线召回 12/12，pii_leaks 和 cross_tenant_disclosures 为 0 |
| — | Approve | 保持等待，未批准（Q1 A） |

## 当前部署状态

| 资源 | 状态 |
|---|---|
| `autocs_tools_dev` Runtime，`live` 端点 | READY，版本 2 |
| `autocs_conversation_dev` Runtime，`live` 端点 | READY，版本 2 |
| Gateway `autocs-tools-dev` | READY |
| 回滚记录 `/autocs/dev/previous-versions` | 两个 Runtime 的上一版本都是 1 |
| 模型 | `us.amazon.nova-pro-v1:0`，temperature 0 |
| prod | 未部署 |

## 与设计的差异

| 设计 | 实际 | 原因 |
|---|---|---|
| 模型为 Claude 系列（U4 infrastructure-specification.md） | Amazon Nova Pro | 本账户不能调用 Anthropic 模型；Nova Pro 在两个 Nova 模型中通过数最多 |
| 不建 NAT 网关，只用 VPC 接口终端节点 | 1 个 NAT 网关加 S3、DynamoDB 网关终端节点 | Runtime 要访问 Cognito 托管域名换取令牌，接口终端节点无法覆盖；成本也低于 8 个以上接口终端节点 |
| U4 Runtime 以 VPC 模式运行 | PUBLIC 模式 | U4 不访问 VPC 内资源 |
| 自建 KMS 密钥加密日志、SQS | AWS 托管密钥 | 简化 dev |
| `cdk-nag` 检查，`pip-audit` 有高危即阻断 | 没有运行 `cdk-nag`；`pip-audit` 只出报告 | 为尽快完成首次部署；需要补上 |
| 补发 Lambda（DynamoDB Streams 触发） | 未部署 | 需要打包依赖；`notify_pending` 的工单暂时不会自动补发 |
| 冒烟用例 S5 判定 | 只检查 HTTP 200 和状态，没有检查工单号 | 判定条件过松；第 1 次执行时 S5 实际没有建单也算通过，第 2 次确实建了单 |

## 安全影响

- 新增 IAM 角色：2 个 Runtime 角色、Gateway 角色、Knowledge Base 角色、流水线角色和 5 个 CodeBuild 角色，都按资源限定权限。CodeBuild 部署项目只能承担 CDK 引导角色。
- Gateway 只接受 M2M 客户端的令牌；U4 Runtime 只接受 App 客户端的令牌；无效令牌返回 403（冒烟 S6）。
- 镜像构建项目开启了特权模式，只有 ECR 推送权限。
- Cognito 中为冒烟测试建了用户 OW-A1、OW-B1，密码每次随机生成且不保存。

## 回滚

两个 `live` 端点可以用 `python infra/scripts/versions.py rollback dev` 或 CodeBuild 项目 `autocs-rollback` 指回版本 1（版本 1 使用 Claude 模型，在本账户无法调用模型，只有确定性路径可用）。销毁 dev 的方法：按 Conversation、Knowledge、Tools、Core 的顺序执行 `cdk destroy`；工单表设置了保留，需要手动删除。

## Sources

- `operation/deployment-pipeline/cd-config.md`、`deployment-strategy.md`、`rollback-runbook.md`
- `construction/build-and-test/test-results.md`
- `operation/deployment-execution/deployment-execution-questions.md`
- 流水线执行记录、CloudFormation 栈事件、`eval-out/deploy-dev/`
