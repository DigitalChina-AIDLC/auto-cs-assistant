# 单元依赖关系

依据：`inception/domain-design/components.md` 的组件依赖，以及 `inception/units-generation/unit-of-work.md` 的分组。本文只描述依赖拓扑，不给出构建顺序建议。

## 依赖边

- **U2 u2-business-tools 依赖 U1 u1-domain-rules**：车辆、车况、工单三个服务调用 RuleEngine 和 AccessPolicy。
- **U4 u4-conversation 依赖 U1 u1-domain-rules**：编排器调用 SafetyGuard、TriageService 和 AccessPolicy，ReplyComposer 和 TraceRecorder 调用 PrivacyFilter。
- **U4 u4-conversation 依赖 U2 u2-business-tools**：编排器通过 MCP 调用三个工具。本地运行时还要在进程内装配工具服务。
- **U4 u4-conversation 依赖 U3 u3-knowledge**：编排器调用 KnowledgeRetriever。
- **U5 u5-golden-evaluator 依赖 U4 u4-conversation**：评测器在进程内运行编排器。
- **U5 u5-golden-evaluator 依赖 U2 u2-business-tools**：评测器通过 BackendAdapters 重置夹具、设置变体和时钟，并读取最终工单数。
- **U6 u6-demo-web 依赖 U4 u4-conversation**：演示页调用对话 API，页面也由 U4 的 HTTP 服务提供。

```yaml
units:
  - name: u1-domain-rules
    kind: library
    depends_on: []
  - name: u2-business-tools
    kind: service
    depends_on: [u1-domain-rules]
  - name: u3-knowledge
    kind: library
    depends_on: []
  - name: u4-conversation
    kind: service
    depends_on: [u1-domain-rules, u2-business-tools, u3-knowledge]
  - name: u5-golden-evaluator
    kind: library
    depends_on: [u2-business-tools, u4-conversation]
  - name: u6-demo-web
    kind: ui
    depends_on: [u4-conversation]
```

```mermaid
graph TD
  u2[u2-business-tools] --> u1[u1-domain-rules]
  u4[u4-conversation] --> u1
  u4 --> u2
  u4 --> u3[u3-knowledge]
  u5[u5-golden-evaluator] --> u4
  u5 --> u2
  u6[u6-demo-web] --> u4
```

<!-- Text fallback: u2 依赖 u1；u4 依赖 u1、u2、u3；u5 依赖 u4 和 u2；u6 依赖 u4。u1 和 u3 不依赖其他单元。 -->

## 集成点

| 提供方 | 使用方 | 集成方式 | 内容 |
|---|---|---|---|
| U1 | U2, U4 | Python 包导入（同步调用） | RuleSet、ActorContext、权限判定、脱敏、红线与分诊结果 |
| U2 | U4 | MCP（部署后经 AgentCore Gateway，本地走进程内 MCP 客户端） | get_vehicle、get_vehicle_status、open_case，以及错误码 NOT_ACCESSIBLE、CONSENT_REQUIRED、STALE、RATE_LIMITED、LOCATION_REQUIRED；ActorContext 按下文“ActorContext 传递契约”随每次调用传递 |
| U2 | U5 | Python 接口（进程内） | 夹具重置、变体与时钟设置、新增工单数查询 |
| U3 | U4 | Python 接口（同步，部署后后端为 Bedrock Knowledge Bases） | 按车型元数据过滤的条款检索，返回 clause_id |
| U4 | U5 | Python 接口（进程内） | 单回合处理：输入身份上下文、会话、当前车辆、消息；输出 status、result、citations、trace、reply |
| U4 | U6 | HTTP JSON | 对话 API，以及静态页面 |

## ActorContext 传递契约（U4 到 U2）

U4 的 ChatApi 根据登录身份生成 ActorContext，每次调用 MCP 工具时都要随调用一起传给 U2。工具入参只包含业务参数（例如 vehicle_ref），不包含租户和角色，模型也无法填写这两项。

- **字段**：
  - `actor_id`、`tenant`、`role`、`owner_id`
  - `request_id`、`turn_id`（用于 trace 关联）
  - 测试运行时另外带 `fixture_variant`、`now`（只在进程内模式下接受）
- **部署模式**：
  - 载体：U4 调用 AgentCore Gateway 时，附带由 U4 签发的短期令牌。令牌的声明（claims）中携带上述字段。
  - 验证：Gateway 先校验入站令牌，再把令牌声明转发给 U2。U2 再验证一次签名和有效期，然后从声明中读取 ActorContext。
  - 禁止：部署模式下拒绝 `fixture_variant` 和 `now`。
- **进程内模式**（本地评测和演示）：进程内 MCP 客户端把 ActorContext 放进请求元数据（MCP 请求的 `_meta` 字段），U2 从中读取。
- **失败处理**：缺少 ActorContext、令牌校验失败，或者 `tenant` 与目标车辆的租户不一致时，U2 返回 `NOT_ACCESSIBLE`，不透露车辆是否存在；同时在 trace 中记录结果码 `CONTEXT_INVALID`，便于定位问题。

## 可以并行构建的单元

- U1 与 U3 之间没有依赖，可以同时构建。
- U5 与 U6 之间没有依赖，可以同时构建。
- 可以有多种合法的拓扑顺序，例如 U1、U3、U2、U4、U5、U6，或 U3、U1、U2、U4、U6、U5。

每个单元的代码和测试，只依赖它所依赖的单元和项目当前的状态，就能通过。

## 走通骨架

本方案不适用（`skeleton: off`）。
