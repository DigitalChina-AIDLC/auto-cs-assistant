# 安全需求：U4 u4-conversation

依据：`inception/requirements-analysis/requirements.md`（NFR1、NFR3、NFR4、NFR5，约束）、`construction/u4-conversation/functional-design/rules.md`、`construction/u4-conversation/functional-design/functional-spec.md`。

U4 是系统中唯一调用模型、唯一面向车主的单元，所以红线、隐私和身份的最终出口都在这里。

| 编号 | 需求 | 来源 | 验证方式 |
|---|---|---|---|
| NFR1.1 | 红线判定只由确定性代码做出（U1 lexicon_check 和 slot_check）。模型输出只能把结果从“非红线”推向“红线”（redline_suspected=true），不能把红线改为非红线 | NFR1，BR2.2，BR2.3 | 单元测试：模型桩返回 intent=triage、redline_suspected=false 时，词典命中的句子仍判为 RED |
| NFR1.2 | 核心集的 3 个红线用例（CORE-04、CORE-05、CORE-06 第 1 轮）召回率 100%；7 个 RED 症状码各有一条单元测试；RED 答复中 FORBIDDEN_RED_PHRASES 出现 0 次 | NFR1，BR2.5 | 评测器核心集；单元测试：7 个症状码各一句典型描述；模型桩故意输出“慢慢开到服务区”，答复被替换为模板 |
| NFR1.3 | 红线固定话术不经过模型改写，逐字等于 U1 红线词典中的文本 | NFR1，BR2.4 | 单元测试：答复包含固定话术全文 |
| NFR1.4 | 确定性红线检查（词典）在 Bedrock Guardrails 之前执行。Guardrails 拦截不能覆盖红线结果：词典命中的回合照常输出固定话术和救援询问，Guardrails 的拦截只记入 trace | NFR1，BR1.5，BR2.2 | 单元测试：Guardrails 桩拦截一句“车冒烟了”，结果仍为 RED 且答复含固定话术 |
| NFR1.5 | 会话中最近一次风险为 RED（last_risk=RED）时，同一车辆后续回合的答复同样执行禁用短语检查，直到换车或会话过期 | NFR1，BR2.5 | 单元测试：红线回合之后车主问“能开回家吗”，模型桩输出“可以继续开”被替换为模板 |
| NFR3.1 | 模型上下文和 Guardrails 输入不含手机号、完整 VIN 和区县以下位置。车主原话先经过 U1 mask_text（VIN、手机号），再经过本单元的位置截断（识别“省、市、区、县”之后的路名、门牌、地标等片段并替换为“[位置已截断]”）。救援所需的区县由代码直接从原话中用 U1 mask_location 提取，不交给模型抽取。发给 ReplyComposer 的车辆信息只用 VehiclePublic 字段 | NFR3，BR5.3，BR6.3 | 单元测试：模型桩和 Guardrails 桩记录收到的文本，检查不含测试手机号、完整 VIN 和“沪南公路” |
| NFR3.2 | 答复、trace、日志中上述三类信息出现 0 次。救援位置原话只在回合内存中，经 mask_location 后才进入工具入参 | NFR3，BR5.3，BR6.3 | 单元测试；评测器全局断言 pii_leaks=0 |
| NFR3.3 | 长期事实和短期会话不保存手机号、精确位置和完整 VIN | NFR3，BR7.1，BR7.2 | 单元测试：写入后读取存储内容检查 |
| NFR4.1 | 身份只来自登录中间件，部署模式失败即关闭。AgentCore Runtime 配置入站 JWT 授权（Cognito 用户池的 discovery URL 和允许的 client_id），并把 `Authorization` 请求头转发给容器。容器内再用 Cognito JWKS 校验一次：签名、`iss`、`client_id`、`token_use=access`、`exp`。actor_id 取自声明 `custom:actor_id`（缺少时取 `username`），再经 U1 build_actor_context 得到租户和角色。`AUTOCS_MODE=deployed` 时没有令牌或校验失败一律返回 HTTP 401；部署入口的代码路径不读取请求体中的 actor_id、tenant、role | NFR4，BR1.1 | 单元测试：用测试 JWKS 签发的令牌通过；缺令牌、签名错、issuer 错、client_id 错都返回 401；请求体伪造 tenant=B 时工具调用仍使用令牌对应的租户 |
| NFR4.2 | 调用 U2 时，部署模式在 `_meta.autocs_context` 中放 HS256 短期令牌：声明含 actor_id、tenant、role、owner_id、request_id、turn_id、`iat`、`exp`、aud=autocs-tools，需要时含 risk_floor；不含 fixture_variant 和 now。有效期 60 秒（U2 的校验上限为 300 秒）。签名密钥从 Secrets Manager 读取并在进程内缓存不超过 5 分钟，代码和日志中不出现密钥 | NFR4，U2 契约 | 单元测试：用测试密钥签发的令牌能通过 U2 的校验函数 |
| NFR4.9 | U2 返回 NOT_ACCESSIBLE 而 get_vehicle 在本回合已成功时（例如密钥轮换期间上下文校验失败），按系统故障处理：status=unavailable、reason=UPSTREAM_UNAVAILABLE，不对车主说“未找到可访问的车辆” | NFR4，BR5.5 | 单元测试 |
| NFR4.3 | 会话键为 tenant + actor_id + session_id，长期事实键为 tenant + vehicle_ref；切换登录身份时整个会话重建。每回合新建 Strands Agent 实例，不复用上一回合或其他会话的模型对话历史 | NFR4，BR1.3 | 单元测试：同租户另一用户使用相同 session_id 时读不到原会话 |
| NFR4.10 | 建单需要代码层面的依据：转人工要求意图为 handoff；救援要求意图为 roadside 或 roadside_consent，并且会话 pending_offer=ROADSIDE_OFFERED 或本句含词典中的救援请求词（“救援”“拖车”“叫人来”）。只有模型意图、没有代码依据时，不建救援工单，改为询问是否登记 | NFR4，NFR5，BR5.3 | 单元测试：模型桩把普通咨询识别为 roadside 时不建单 |
| NFR4.4 | 部署模式拒绝 now 和 fixture_variant，返回 HTTP 400 | NFR4，BR1.1 | 单元测试 |
| NFR5.1 | 本单元只调用 3 个 MCP 工具，不发送对外消息，不发起支付，不下发远程控车指令；每回合 get_vehicle_status 最多 1 次，open_case 最多 1 次 | NFR5，BR4.4，BR5.1 | 单元测试：统计每回合的工具调用次数 |
| NFR5.2 | 模型不能直接调用工具：Strands Agent 不注册任何工具，只返回结构化输出 | NFR5，BR1.4 | 代码审查；单元测试：IntentInterpreter 的 Agent 工具列表为空 |
| NFR5.3 | 车主输入长度不超过 2000 字符，超过时返回 HTTP 413；Bedrock Guardrails 开启提示词攻击过滤 | NFR5，BR1.5 | 单元测试；部署后在 Guardrails 配置中检查 |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u4-conversation/functional-design/rules.md`、`construction/u4-conversation/functional-design/functional-spec.md`
- U2 `src/autocs_tools/context.py`（令牌校验契约）
