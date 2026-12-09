# 基础设施规格：U2 u2-business-tools

依据：
- `inception/domain-design/components.md`（ToolGateway、VehicleService、TelemetryService、CaseService、BackendAdapters 的外部依赖）
- `inception/units-generation/unit-of-work-dependency.md`（ActorContext 传递契约）
- `construction/u2-business-tools/functional-design/functional-spec.md`
- `construction/u2-business-tools/nfr-requirements/`（全部 6 份）

本方案没有执行 NFR Design 阶段，因此 NFR Design 的各项产出都不存在，本文直接依据 NFR Requirements。区域为 us-east-1。

## 部署

| 方面 | 选择 | 理由 |
|---|---|---|
| 计算 | Amazon Bedrock AgentCore Runtime，以 MCP 协议托管工具服务容器（arm64） | 无服务器，按会话隔离；AgentCore Gateway 可以把它作为 MCP 目标 |
| 对外暴露 | AgentCore Gateway：配置一个 MCP 目标指向上面的 Runtime；入站使用 JWT 授权（CUSTOM_JWT） | 资料要求“AgentCore Gateway 通过 MCP 提供业务工具” |
| 网络 | 新建 VPC，跨 2 个可用区，只建私有子网。Runtime 以 VPC 模式运行。访问 ElastiCache 走安全组；访问 DynamoDB、SQS、Secrets Manager、CloudWatch Logs、ECR 走 VPC 终端节点；不建 NAT 网关 | ElastiCache 只能在 VPC 内访问；不开放公网出口，降低风险 |
| 存储 | 工单表和回合读取计数放在 DynamoDB（见下表）；车况缓存放在 ElastiCache | 部署模式下需要原子写入，以保证工单幂等和每回合读取上限（针对 NFR 评审 Major 3） |
| 环境 | dev、prod 两个环境，使用同一套 CDK 代码，参数化区分 | 试点规模较小 |
| IaC | AWS CDK（Python），独立的 `ToolsStack`；网络和数据放在 `CoreStack`，与 U4 共用 | 与项目语言一致 |
| 规格 | Runtime 由服务托管，无需选规格；ElastiCache Serverless（Valkey）；DynamoDB 按需计费 | 试点流量低且不规律，按用量付费成本最低 |

## 基础设施服务

| 服务 | 角色 | 配置 | 说明 |
|---|---|---|---|
| DynamoDB 表 `autocs-cases-{env}` | 数据库 | 分区键 `pk = tenant#vehicle_ref#category`，排序键 `sk = case_id`；按需计费；开启时间点恢复；KMS 加密 | 开放工单的唯一性用条件写入 `attribute_not_exists` 加 `status=open` 来保证 |
| DynamoDB 表 `autocs-turn-counters-{env}` | 数据库 | 分区键 `pk = tenant#turn_id`；TTL 1 小时；条件更新 `fetch_count < 1` | 每回合最多实时读取一次车况，范围是同一回合内所有车辆合计，与 NFR5 和 FR4.3 一致。NFR5.1 中“每台车一次”的写法与需求冲突，已按需求改为每回合合计一次 |
| ElastiCache Serverless（Valkey） | 缓存 | 键 `telemetry:{tenant}:{vehicle_ref}`；值包含快照和 fetched_at；TTL 24 小时，用来保留历史快照；开启传输中加密（TLS）和静态加密 | 15 分钟的有效期由代码按 fetched_at 判断，不依赖 TTL |
| SQS 队列 `autocs-cases-{env}` 及死信队列 | 队列 | 标准队列；可见性超时 60 秒；消息在死信队列保留 14 天；SSE-KMS | 坐席和救援调度从这里消费 |
| SQS 补发：DynamoDB Streams 加补发 Lambda | 队列 | 工单记录上 `notify_pending=true` 时，Streams 触发 Lambda 重新发送消息，最多重试 3 次，之后转入死信队列 | 实现“至少送达一次”，不依赖车主再次提交（针对 NFR 评审 Major 4） |
| Secrets Manager `autocs/tool-context-signing-key` | 密钥 | 存放 U4 签名、U2 校验所用的密钥；每 90 天轮换 | 先确认 Gateway 入站授权的方式，再决定签名算法（见下方“待确认项”） |
| CloudWatch Logs `/autocs/{env}/tools` | 日志 | 保留 30 天 | 只写入结构化的调用记录 |

## 共享基础设施

| 共享资源 | 所属单元 | 使用单元 | 访问边界 |
|---|---|---|---|
| VPC 和终端节点 | U2（`CoreStack`） | U2、U4 | 各自使用独立的安全组 |
| Secrets Manager 中的签名密钥 | U2 | U4 读取并签名；U2 读取并校验 | 两个服务的运行时角色都只有 `secretsmanager:GetSecretValue` 权限，并且只能访问这一个密钥 |
| AgentCore Gateway | U2 | U4 调用 | U4 的运行时角色可以向 Gateway 发起调用 |

## IAM（最小权限）

- **工具服务的运行时角色**：
  - 两张 DynamoDB 表的 `GetItem`、`PutItem`、`UpdateItem`、`Query`
  - 对 SQS 队列的 `sqs:SendMessage`
  - 对签名密钥的 `secretsmanager:GetSecretValue`
  - 访问 ElastiCache 的网络连接（通过安全组控制）
  - CloudWatch Logs 写入
- **补发 Lambda 的角色**：
  - 读取工单表的 DynamoDB Streams
  - 对 SQS 队列的 `sqs:SendMessage`
  - 对工单表的 `UpdateItem`，用于清除 `notify_pending`

## 待确认项

- **令牌签名算法**：AgentCore Gateway 的入站 JWT 授权要求签发方提供 OIDC discovery URL，所以 U4 签发的令牌不能用 HS256，需要改为非对称签名（RS256），并由 U4 发布 JWKS。另一种做法是让 Gateway 只负责校验车主或坐席的 Cognito 令牌，由 U2 在 `_meta` 中再校验一次 U4 的 HS256 上下文签名。U4 基础设施设计时要定下来用哪一种；代码生成阶段先实现“`_meta` 中带 HS256 签名的上下文”这一层校验。

## Sources

- `inception/domain-design/components.md`、`inception/units-generation/unit-of-work-dependency.md`、`construction/u2-business-tools/functional-design/functional-spec.md`、`construction/u2-business-tools/nfr-requirements/`
