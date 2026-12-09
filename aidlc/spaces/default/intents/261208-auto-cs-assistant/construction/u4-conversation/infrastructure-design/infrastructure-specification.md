# 基础设施规格：U4 u4-conversation

依据：
- `inception/domain-design/components.md`（ChatApi、IntentInterpreter、ReplyComposer、SessionMemory、TraceRecorder 的外部依赖）
- `construction/u4-conversation/functional-design/functional-spec.md`（端口及部署实现）
- `construction/u4-conversation/nfr-requirements/`（全部 6 份）
- `construction/u2-business-tools/infrastructure-design/infrastructure-specification.md`（共享的 VPC、Gateway 和签名密钥）
- `construction/u3-knowledge/infrastructure-design/cicd-pipeline.md`（知识库导入要用的 Knowledge Base 和数据源桶，由本单元定义）

本方案没有执行 NFR Design 阶段，因此本文直接依据 NFR Requirements。区域为 us-east-1。

## 部署

| 方面 | 选择 | 理由 |
|---|---|---|
| 计算 | Amazon Bedrock AgentCore Runtime，HTTP 协议，托管对话服务容器（arm64，`POST /invocations`、`GET /ping`，端口 8080） | 约束要求；按会话隔离（NFR4.6） |
| 入站身份 | Amazon Cognito 用户池 `autocs-users-{env}`；Runtime 配置入站 JWT 授权（discovery URL 和允许的 client_id 指向该用户池），并通过请求头白名单把 `Authorization` 转发给容器，容器再校验一次（NFR4.1） | 失败即关闭 |
| 网络 | 使用 U2 `CoreStack` 的 VPC 和私有子网，Runtime 以 VPC 模式运行。新增 VPC 终端节点：`bedrock-runtime`、`bedrock-agent-runtime`、`bedrock-agentcore`、`cognito-idp`；S3 网关终端节点（ECR 镜像层、知识库数据源） | 不开放公网出口 |
| IaC | AWS CDK（Python），新增 `ConversationStack` 和 `KnowledgeStack`，依赖 U2 的 `CoreStack` 和 `ToolsStack` 的输出 | 与 U2 一致 |
| 环境 | dev、prod，同一套代码参数化 | 与 U2 一致 |

## 基础设施服务

| 服务 | 角色 | 配置 | 说明 |
|---|---|---|---|
| AgentCore Runtime `autocs-conversation-{env}` | 计算 | 镜像来自 ECR；环境变量只放资源标识，不放密钥 | 每次发布生成新版本 |
| Bedrock 模型推理 | 第三方 API | 默认使用 us-east-1 的 Claude 系列跨区推理配置；模型标识写入 SSM 参数 `/autocs/{env}/model_id`，在 dev 环境验证可用后再写入 prod | 需求“待定问题” |
| Bedrock Guardrail `autocs-input-{env}` | 输入防护 | 开启提示词攻击过滤（高）、敏感信息过滤（手机号、VIN 正则，动作为 MASK）；不开启话题拒绝，以免误拦红线描述（NFR1.4）。代码按 ApplyGuardrail 返回的评估明细区分“拦截”和“仅脱敏”：只有提示词攻击过滤的动作为 BLOCKED 时才按拦截处理 | Guardrail ID 和版本写入 SSM |
| Bedrock Knowledge Base `autocs-kb-{env}` | 检索 | 向量存储使用 Amazon S3 Vectors；嵌入模型 Titan Text Embeddings V2；数据源为 S3 桶 `autocs-kb-source-{env}-{account}`，前缀 `clauses/`；分块策略为“不分块”（U3 已按条款切片） | 成本低，试点规模只有 13 条条款 |
| S3 桶 `autocs-kb-source-{env}-{account}` | 存储 | 阻止公共访问；SSE-S3；开启版本控制 | U3 的导入命令写入 |
| AgentCore Memory `autocs_memory_{env}` | 会话与长期事实 | 只用短期事件存储，事件保留 120 天（长于 BR7.2 的 90 天窗口）；不配置自动抽取长期记忆的策略（NFR4.5）。会话事件的 actorId 为 tenant 加 actor_id，长期事实的 actorId 为 tenant 加 vehicle_ref，只用字母、数字和连字符 | 30 分钟过期和 90 天过滤由代码判断 |
| Secrets Manager `autocs/trace-salt` | 密钥 | trace 中 tenant_ref 的 HMAC 盐（NFR6.2） | 新增 |
| Secrets Manager `autocs/tool-context-signing-key` | 密钥 | 由 U2 定义，本单元读取并签名 | 共享 |
| CloudWatch Logs `/autocs/{env}/conversation` | 日志 | 保留 30 天；KMS 加密 | trace 和 EMF 指标 |
| Cognito 应用客户端 `autocs-gateway-m2m` | 机器身份 | 客户端凭证授权；U4 用它换取访问令牌调用 AgentCore Gateway | 解决 U2 遗留的待确认项，见下方 |

## U2 待确认项的结论：Gateway 入站授权

U2 基础设施规格留下一个问题：Gateway 入站授权用 U4 签发的令牌（需要改 RS256 和 JWKS），还是另走一层。本单元选定后一种：

1. AgentCore Gateway 的入站授权配置为 CUSTOM_JWT，discovery URL 指向 Cognito 用户池，只允许 `autocs-gateway-m2m` 客户端。U4 用客户端凭证换取访问令牌（缓存到过期前 60 秒），放在 MCP 请求的 `Authorization` 头里。
2. 车主身份和回合上下文仍放在 MCP 请求的 `_meta.autocs_context` 中，用 HS256 签名（NFR4.2），由 U2 校验。U2 已经按这种方式实现。

不选 RS256 加 JWKS 的理由：需要 U4 发布 JWKS 并管理私钥，增加一套密钥轮换；而 Gateway 只需要确认调用方是 U4。

## 共享基础设施

| 共享资源 | 所属单元 | 本单元的用法 |
|---|---|---|
| VPC、私有子网、已有终端节点 | U2 `CoreStack` | 新增本文列出的终端节点，安全组独立 |
| AgentCore Gateway | U2 `ToolsStack` | 作为 MCP 客户端调用；Gateway 的入站授权按上一节修改 |
| 签名密钥 | U2 | 只读 |
| Knowledge Base 和数据源桶 | 本单元 | U3 的导入命令写入桶并启动同步作业 |

## IAM（最小权限）

- **对话服务的运行时角色**：
  - `bedrock:InvokeModel` 和 `bedrock:InvokeModelWithResponseStream`，只限 SSM 中配置的推理配置及其底层模型
  - `bedrock:ApplyGuardrail`，只限本单元的 Guardrail
  - `bedrock:Retrieve`，只限本单元的 Knowledge Base
  - AgentCore Memory 的事件读写（`bedrock-agentcore:CreateEvent`、`ListEvents`、`GetEvent`、`DeleteEvent`），只限本单元的 Memory
  - `secretsmanager:GetSecretValue`，只限签名密钥和 trace 盐两个密钥
  - `ssm:GetParameter`，只限 `/autocs/{env}/` 前缀
  - 获取 Cognito M2M 客户端密钥：存放在 Secrets Manager `autocs/gateway-m2m-client`，同样只读
  - CloudWatch Logs 写入本单元的日志组；`kms:Decrypt` 和 `kms:GenerateDataKey` 只限日志组和密钥使用的 KMS 密钥
- **知识库导入角色**（供 U3 导入命令和流水线使用）：数据源桶的 `s3:ListBucket`、`s3:GetObject`、`s3:PutObject`、`s3:DeleteObject`；对 Knowledge Base 的 `bedrock:StartIngestionJob`、`bedrock:GetIngestionJob`
- **Knowledge Base 服务角色**：读数据源桶，调用嵌入模型，写 S3 Vectors 索引

## 成本估算（试点，每月）

| 项目 | 估算 |
|---|---|
| 模型推理（按 2 万回合、每回合约 3 千输入和 500 输出 token） | 主要成本，按所选模型单价计算，在 dev 验证后填写实际数字 |
| AgentCore Runtime | 按会话使用时长计费，试点量级很低 |
| Knowledge Base（S3 Vectors 加嵌入） | 13 条条款，可以忽略 |
| Guardrails | 按文本单元计费，与回合数成正比 |
| VPC 接口终端节点（新增 4 个，跨 2 个可用区） | 约 60 美元 |

## 待确认项

- 模型型号和 Guardrails 配置在 dev 环境验证后确认（需求“待定问题”）。
- 以下各项在部署流水线阶段编写 CDK 时确认，并在 dev 验证：AgentCore Gateway 是否原样转发 MCP 请求的 `_meta`（不转发时改为请求头传递上下文令牌，需同步修改 U2）；Gateway 入站授权改为 IAM（SigV4）是否可行，可行时不再需要 Cognito M2M 和 `/oauth2/token` 的网络出口；需要补充的 VPC 终端节点（`ssm`、`ecr.api`、`ecr.dkr`、Gateway 所需端点）；Runtime 使用命名端点发布和回滚，推理配置随镜像版本固定而不是每次读 SSM；Cognito 访问令牌中 actor_id 的来源（令牌生成前触发器，或用户名等于 actor_id）；runtimeSessionId 的长度要求和组成（tenant、actor_id、session_id 的哈希）。
- 车主 App 的正式登录对接 Cognito 的方式，试点前与客户确认；试点期间演示页使用 Cognito 托管登录页，用户与夹具中的身份一一对应。

## Sources

- `inception/domain-design/components.md`、`construction/u4-conversation/functional-design/functional-spec.md`、`construction/u4-conversation/nfr-requirements/`
- `construction/u2-business-tools/infrastructure-design/infrastructure-specification.md`、`construction/u3-knowledge/infrastructure-design/cicd-pipeline.md`
