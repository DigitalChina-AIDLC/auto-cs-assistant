# 安全需求：U2 u2-business-tools

依据：
- `inception/requirements-analysis/requirements.md`（NFR1 至 NFR8）
- `construction/u2-business-tools/functional-design/rules.md`（BR1.1 至 BR5.2）
- `construction/u2-business-tools/functional-design/functional-spec.md`

| ID | 需求 | 来源 | 验收方式 |
|---|---|---|---|
| NFR1.1 | 红线工单按服务端规则进入 roadside_priority。U1 已判为红线、但症状码为 OTHER 的情况，由调用上下文中的 `risk_floor=RED` 传入，不改动 MCP 入参 schema，以便 BR1.2 的严格校验仍然成立。这条修订针对功能设计评审中提出的 risk_hint 与 schema 冲突的问题 | NFR1，BR4.5 | 单元测试：SMOKE_FIRE 进入 priority；OTHER 加 risk_floor=RED 也进入 priority |
| NFR3.1 | 工具返回值、工单消息和 trace 中，不出现完整 VIN、手机号和区县以下的位置。保存的救援位置先经过 U1 `mask_location` 处理 | NFR3，BR2.2，BR4.4，BR4.7 | 单元测试：CORE-06 的位置保存为“上海市浦东新区” |
| NFR4.1 | 租户只取自 ToolContext。缓存键、未关闭工单的唯一键、读取计数都带租户。跨租户访问和车辆不存在，统一返回 NOT_ACCESSIBLE | NFR4，BR1.1，BR2.1 | 单元测试：OW-A1 访问 V-B01、CS-A 访问 V-B01，都返回 NOT_ACCESSIBLE |
| NFR4.2 | 部署模式下，ToolContext 来自 U4 签发的短期令牌：使用 HS256 签名，有效期不超过 60 秒，签名密钥存放在 Secrets Manager。签名或有效期校验失败时，返回 NOT_ACCESSIBLE；`fixture_variant` 和 `now` 一律拒绝 | NFR4，BR1.1 | 单元测试：过期令牌、篡改令牌、部署模式下携带 now，都被拒绝 |
| NFR5.1 | 每个用户回合、每台车最多实时读取一次车况。计数键为 (tenant, turn_id, vehicle_ref)，按功能设计评审意见改正：同一回合的第二台车不会复用第一台车的结果 | NFR5，BR3.2 | 单元测试：同回合两次读取同一台车只读取一次；读取另一台车会再读取一次 |
| NFR5.2 | 本单元不向外部发送任何消息（短信、推送等），不发起支付，不下发远程控车指令 | NFR5 | 代码审查；没有相关接口 |
| NFR8.1 | 进程内模式下，夹具、内存缓存和内存队列不需要 AWS 凭证 | NFR8，BR5.1 | 无网络环境下 `pytest` 通过 |

## 威胁与控制

| 威胁 | 控制措施 |
|---|---|
| 模型在工具入参中伪造租户或角色 | schema 中没有这两个字段，且拒绝额外字段；租户和角色只从 ToolContext 读取 |
| 绕过 U4，直接调用 Gateway | Gateway 校验入站身份；U2 再校验一次令牌签名 |
| 通过错误码枚举其他车辆 | 车辆不存在和无权访问返回同一个 NOT_ACCESSIBLE |
| 工单消息泄露个人信息 | 消息只包含脱敏后的字段（BR4.7） |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u2-business-tools/functional-design/rules.md`、`construction/u2-business-tools/functional-design/functional-spec.md`
