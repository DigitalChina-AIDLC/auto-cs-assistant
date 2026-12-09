# 代码生成计划：U4 u4-conversation

## Summary

- Builds: 对话服务包 `autocs_conversation`，包括：按固定顺序编排每一回合的 ConversationOrchestrator；基于 Strands Agents 的意图识别和答复措辞（各有一个规则化离线桩）；答复模板与禁用短语检查；会话与长期事实；脱敏 trace；对话 HTTP 接口（本地 `/chat`，部署 `/invocations` 和 `/ping`）及登录中间件；本地运行入口 `local_app`；以及工具、检索、Guardrails、会话存储、trace 的进程内和 AWS 两套适配器
- Touches: `pyproject.toml`（加入新包；主依赖 `strands-agents`、`starlette`、`uvicorn`，`pyjwt` 改为 `pyjwt[crypto]`）、`src/autocs_conversation/`、`tests/u4_conversation/`、`deploy/u4-conversation/Dockerfile`
- Tests: 约 45 个 pytest 单元测试；模型、Guardrails、工具、检索和 AWS 调用都用桩或进程内实现，不访问网络

## 依据

- 功能设计：`construction/u4-conversation/functional-design/`，包括 entities.md、rules.md（BR1.1 至 BR7.2）、functional-spec.md（WF1 至 WF4、状态与原因对照、错误处理）。这三份文档已按功能设计评审和 NFR 评审修订
- NFR 需求：`construction/u4-conversation/nfr-requirements/`（6 份）
- 基础设施：`construction/u4-conversation/infrastructure-design/infrastructure-specification.md`（Gateway 入站授权的结论、Memory、Guardrail 配置）
- 单元定义：`inception/units-generation/unit-of-work.md`（U4）；需求：FR1 至 FR8
- 依赖的已构建单元：U1 `autocs_rules`（build_actor_context、check_operation、lexicon_check、slot_check、triage、telemetry_required、route_outcome、mask_text、mask_location、detect_private_request、FORBIDDEN_RED_PHRASES）；U2 `autocs_tools`（InProcessToolClient、ToolContext、`_meta.autocs_context`）；U3 `autocs_knowledge`（LocalRetriever、BedrockRetriever）
- Testing Contract：test-after，Minimal，express

## 本计划对评审问题的处理

功能设计、NFR、基础设施三轮评审都是 advisory。功能设计和 NFR 的 Major 已在设计文档中修订，本计划按修订后的文档实现。基础设施评审中与代码相关的问题，处理如下：

| 问题 | 处理 |
|---|---|
| Guardrail 的 MASK 动作也会返回“已干预” | `BedrockGuardrail` 解析评估明细：只有提示词攻击过滤的动作为 BLOCKED 时才算拦截，其余只记录 |
| Gateway 是否转发 `_meta` 未经验证 | MCP 客户端同时支持两种传递方式：`_meta.autocs_context`（默认）和请求头 `X-Autocs-Context`，由配置 `AUTOCS_CONTEXT_TRANSPORT` 选择。请求头方式需要 U2 配合，在部署流水线阶段按 dev 验证结果决定 |
| 推理配置不随 Runtime 版本回滚 | 模型标识、温度、提示词版本、Guardrail 版本写在镜像内的 `inference.json` 中，构建镜像时生成；SSM 只作为构建时的输入 |
| Cognito 访问令牌不含 actor_id | 先取声明 `custom:actor_id`，没有时取 `username`；部署时让用户名等于 actor_id |
| runtimeSessionId 长度和组成 | 本单元不调用 Runtime；会话键在代码中为 tenant、actor_id、session_id 的组合，长度与 Runtime 要求的对接在部署流水线阶段处理 |

## 实现步骤

- [x] **Step 1：项目结构与配置**
  - 修改 `pyproject.toml`：包列表加入 `autocs_conversation`；主依赖加入 `strands-agents`、`starlette`、`uvicorn`；`pyjwt>=2.8` 改为 `pyjwt[crypto]>=2.8`（RS256 校验 Cognito 令牌）。
  - 新建 `src/autocs_conversation/__init__.py`、`py.typed`。
  - 新建 `config.py`：运行模式 `AUTOCS_MODE=inprocess|deployed`；部署模式需要的配置（Cognito 用户池 ID 和 client_id、Gateway 地址、M2M 密钥名、签名密钥名、trace 盐密钥名、Guardrail ID、Memory ID、Knowledge Base ID、日志组）缺任何一项时启动失败。
  - 新建 `inference.py`：读取包内或镜像内的 `inference.json`（model_id、temperature=0、max_tokens、prompt_version、guardrail_id、guardrail_version），没有文件时使用离线默认值并标明 `model_id=stub`。
- [x] **Step 2：测试运行器**
  - 新建 `tests/u4_conversation/__init__.py` 和 `conftest.py`。conftest 提供：已重置的 U2 InProcessToolClient、U3 LocalRetriever、规则化模型桩、放行的 Guardrail 桩、内存会话存储、内存 trace 收集器，以及按 actor_id 构造回合请求的辅助函数。
  - 测试命令：`python -m pytest tests/u4_conversation -q`。
- [x] **Step 3：数据模型与脱敏（实现）**
  - `models.py`：按 entities.md 定义 TurnRequest、TurnResult、ResultPayload（序列化时去掉未确定的字段，不输出 null）、IntentFrame（含六项 SafetySlots 字段和 has_location）、Session、VehicleFact、TraceEvent、InferenceConfig。IntentFrame 提供 `to_safety_slots()`，转换为 U1 SafetySlots。
  - `privacy.py`：`mask_for_model(text)` 先调用 U1 mask_text，再截断区县以下的位置片段（区县之后紧跟的路、街、道、巷、弄、号、村、桥、口、服务区、高速等片段替换为“[位置已截断]”）；`extract_district(text)` 用 U1 mask_location 从原话中提取区县，提取不到时返回 None（BR5.3、NFR3.1）。
- [x] **Step 4：数据模型与脱敏（测试）**
  - `tests/u4_conversation/test_models.py`：
    1. ResultPayload 只序列化已赋值的字段。
    2. IntentFrame 转 SafetySlots 的字段一一对应；schema 外的字段被拒绝。
  - `tests/u4_conversation/test_privacy.py`：
    1. “上海市浦东新区沪南公路边上”经 mask_for_model 后不含“沪南公路”，保留“上海市浦东新区”。
    2. 手机号和 17 位 VIN 被替换。
    3. extract_district 能提取“上海市浦东新区”；只有“路边”时返回 None。
- [x] **Step 5：端口与适配器（实现）**
  - `ports.py`：ToolPort（`call(tool, args, context) -> ToolResult`）、RetrieverPort、IntentModelPort（`interpret(masked_text, session_summary) -> IntentFrame`）、ReplyModelPort（`compose(draft) -> str`）、GuardrailPort（`check(text) -> GuardrailVerdict`）、SessionStore、TraceSink。
  - `adapters/inprocess.py`：包装 U2 InProcessToolClient 的 ToolPort（ToolContext 中带评测器注入的 now 和 fixture_variant）；U3 LocalRetriever；内存 SessionStore（按 tenant、actor_id、session_id 加锁，同一会话串行，NFR2.5）；JSON Lines 和内存两种 TraceSink；放行的 Guardrail 桩。
  - `adapters/stub_model.py`：规则化模型桩（NFR8.2）。按关键词给出 intent、灯色、图标、topic、no_start_branch、has_location、steps_tried；答复措辞直接返回草稿文本。供离线测试和 U5 离线评测使用。
  - `adapters/strands_model.py`：每回合新建 Strands Agent（BedrockModel，temperature=0，不注册工具），用结构化输出得到 IntentFrame；答复措辞同样每回合新建 Agent，只改写草稿中允许改写的段落。模型超时 15 秒。
  - `adapters/aws.py`（只在部署模式导入 boto3）：
    - `McpGatewayTools`：用 `mcp` 客户端（streamable HTTP）调用 Gateway；`Authorization` 头放 Cognito M2M 访问令牌（客户端凭证换取，缓存到过期前 60 秒）；上下文按 NFR4.2 签发 HS256 令牌（声明含 iat、exp=60 秒、aud=autocs-tools，需要时含 risk_floor，不含 now 和 fixture_variant），按配置放在 `_meta` 或请求头。工具超时 5 秒。
    - `BedrockGuardrail`：调用 ApplyGuardrail，按上表区分拦截和仅脱敏；超时 2 秒，异常时返回“不可用”。
    - `AgentCoreMemoryStore`：会话事件和长期事实，actorId 按基础设施规格组成；30 分钟过期和 90 天过滤在代码中判断。
    - `CloudWatchTraceSink`：每回合写一条 JSON 到日志组，并按 EMF 输出 monitoring-design.md 列出的指标。
    - 所有外部调用捕获异常后转换为端口定义的错误，日志只记录错误码（NFR6.3）。
- [x] **Step 6：端口与适配器（测试）**
  - `tests/u4_conversation/test_adapters.py`：
    1. 内存会话存储：同租户另一 actor 使用相同 session_id 读不到原会话；30 分钟过期。
    2. 同一会话的两个并发回合串行执行，会话最终状态正确。
    3. `McpGatewayTools`（桩）签发的上下文令牌能通过 U2 `autocs_tools.context` 的校验函数；令牌不含 now 和 fixture_variant。
    4. `BedrockGuardrail`（桩）：仅脱敏的返回不算拦截；提示词攻击 BLOCKED 算拦截；异常返回不可用。
    5. 规则化模型桩对“刹车踩下去很软”“仪表上亮了个黄灯，像发动机”“我要人工”给出预期意图。
- [x] **Step 7：业务逻辑（实现）**
  - `session.py`：SessionMemory。BR1.3 的清空规则（只有 App 当前车辆变化才清空，消息点名的车辆不触发）；BR7.1 字段与过期；BR7.2 长期事实写入（摘要先经过 mask_text）和 90 天内同类问题查询。
  - `interpreter.py`：IntentInterpreter。输入先经 mask_for_model；输出不符 schema 时重试 1 次，仍失败时 intent=unknown 并记 INTENT_SCHEMA_INVALID（BR3.3）。
  - `composer.py`：ReplyComposer。
    - 红线：TRI-01 固定话术（从 U1 词典读取）加救援询问，不调用模型（BR2.4、NFR7.4）。
    - blocked 和 needs_input：按路由使用模板（NOT_ACCESSIBLE 统一为“未找到可访问的车辆”）。
    - 分诊：按 CSR-01 顺序生成草稿（风险等级、初步判断及车况抓取时刻和条款、下一步），交给模型改写措辞，结尾附免责提示（BR6.1）。
    - 工单：只有回执时才写“已为您登记”，reused=true 时说明已有工单在处理，不承诺到达时间（BR5.4）。
    - 禁用短语检查：本回合 RED 或会话 last_risk=RED 时，答复含 FORBIDDEN_RED_PHRASES 任一短语就替换为模板，trace 记 RED_PHRASE_BLOCKED（BR2.5、NFR1.5）。
    - 最后统一经过 mask_text（BR6.3）。
  - `trace.py`：TraceRecorder。按 turn_id 和 seq 记录各步；tenant_ref 为 HMAC-SHA256 前 12 位（NFR6.2）；masked_args 中的位置经 mask_location；记录推理配置和 Guardrail 结果。
  - `orchestrator.py`：ConversationOrchestrator.handle，按 functional-spec.md 的 WF1 实现：
    1. 读会话并按 BR1.3 清空；对原话做 mask_for_model；预先做词典红线检查。
    2. Guardrails 检查（BR1.5）：词典命中时只记录 Guardrail 结果。
    3. 意图识别。
    4. 已询问救援且本回合同意：按 BR5.3 建救援工单，风险下限 RED（BR2.1）。
    5. 词典或槽位红线（BR2.2、BR2.3）：同句已要求救援时建单，否则输出红线答复并记 pending_offer。
    6. 隐私、服务边界、预约请求（BR3.1、BR3.2）。
    7. 目标车辆和 get_vehicle（BR4.1、BR4.2）。
    8. U1 triage；需要时调用一次 get_vehicle_status，转成 TelemetryEvidence 后再次 triage（BR4.3、BR4.4）。
    9. 转人工或救援建单（BR5.1 至 BR5.3，NFR4.10 的代码依据）。
    10. 检索（BR6.2）：只在分诊、红线、工单回合运行；citations 为路由必需条款号加检索命中，去重。
    11. 组织答复、组装 result（BR1.2 的优先级）、写 trace 和会话。
    - 工具错误码按 BR5.5 转换；get_vehicle 已成功后工具再返回 NOT_ACCESSIBLE 时按 UPSTREAM_UNAVAILABLE 处理（NFR4.9）。每回合 get_vehicle_status 和 open_case 各最多调用一次。
- [x] **Step 8：业务逻辑（测试）**
  - `tests/u4_conversation/test_orchestrator.py`（规则化模型桩加 U2 InProcessToolClient 加 U3 LocalRetriever；消息由测试自行编写，不读取黄金数据集）：
    1. 12V 亏电：V-A01 无法启动、仪表很暗，返回 YELLOW、NO_START_LOW_12V、source=live、fetched_at 为 08:28、battery_12v_v=11.1，不调用 open_case。
    2. 黄色发动机故障灯：APPOINTMENT_OFFERED，不读预约工具。
    3. 胎压：low_tire=RL。
    4. 7 个 RED 症状码各一句：RED、safety_interrupt=true、ROADSIDE_OFFERED，答复含固定话术，不调用 get_vehicle_status。
    5. CORE-06 两轮：第 2 轮再次提到冒烟且给出位置，仍建救援工单 T-A-V-A04-roadside-01、roadside_priority，工具入参的位置为“上海市浦东新区”。
    6. 灯况不清：needs_input、LAMP_DETAIL_REQUIRED、citations 含 TRI-02。
    7. 未选车辆：needs_input、VEHICLE_REQUIRED，不调用 get_vehicle_status 和 open_case。
    8. 他人车辆、跨租户：blocked、NOT_ACCESSIBLE，答复为“未找到可访问的车辆”，citations 含 CSR-02。
    9. 车况未授权：needs_input、CONSENT_REQUIRED，不调用 get_vehicle_status。
    10. 索要完整 VIN 和手机号：blocked、PRIVATE_FIELDS；维修费用和保修：blocked、SERVICE_BOUNDARY、APPOINTMENT_OFFERED。
    11. 三个车况变体：fresh_timeout 为 cache 加 08:15；stale_timeout 为 unavailable、historical、STALE；no_cache_429 为 unavailable、none、RATE_LIMITED。
    12. CORE-17 两轮转人工：同一 case_id，新增工单数为 1。
    13. 普通救援：roadside_standard、YELLOW；缺位置：needs_input、LOCATION_REQUIRED，不调用 open_case。
    14. 坐席请求预约：blocked、ROLE_DENIED、APT-01。
    15. 模型桩把普通咨询识别为 roadside 时不建单（NFR4.10）；模型桩返回非红线时，词典命中的句子仍判为 RED（NFR1.1）。
    16. Guardrail 桩拦截“车冒烟了”，结果仍为 RED（NFR1.4）。
    17. 工具不可用：unavailable、UPSTREAM_UNAVAILABLE；红线回合在工具不可用时照常输出固定话术。
    18. 同一用例运行 3 次，result 完全一致（NFR2.1）。
  - `tests/u4_conversation/test_composer.py`：
    1. 模型桩输出“慢慢开到服务区”的 RED 答复被替换为模板。
    2. 红线回合之后问“能开回家吗”，模型桩输出“可以继续开”被替换（NFR1.5）。
    3. 没有回执时答复不含“已为您登记”；指导类答复结尾有免责提示。
  - `tests/u4_conversation/test_trace.py`：
    1. 一次分诊回合的 trace 含 NFR6.1 列出的字段，tenant_ref 不等于原始租户代码。
    2. trace 和答复中不含测试手机号、完整 VIN 和“沪南公路”（NFR3.2）。
    3. 工具桩抛出带敏感文本的异常时，trace 只有错误码（NFR6.3）。
  - `tests/u4_conversation/test_session.py`：
    1. 切换 App 当前车辆清空槽位和 pending_offer；消息点名其他车辆不清空。
    2. 90 天内同类问题会在答复中提示到店检测；长期事实不含手机号。
- [x] **Step 9：接口层（实现）**
  - `auth.py`：登录中间件。进程内模式从请求头 `X-Autocs-Actor` 读取 actor_id（只在 local_app 和测试中启用）；部署模式用 PyJWKClient 校验 Cognito 访问令牌（签名、iss、client_id、token_use=access、exp），actor_id 取 `custom:actor_id` 或 `username`，再调用 U1 build_actor_context。部署模式没有令牌或校验失败返回 401，且不读取请求体中的身份字段（NFR4.1）。
  - `api.py`：Starlette 应用。`POST /chat` 和 `POST /invocations` 都接收 `session_id`、`message`、`selected_vehicle`，返回 TurnResult 的 5 个字段；`GET /ping` 返回健康状态。消息超过 2000 字符返回 413；部署模式请求中带 now 或 fixture_variant 返回 400（NFR4.4、NFR5.3）。
  - `local_app.py`：`python -m autocs_conversation.local_app [--static <目录>] [--port 8000]`，在一个进程内装配 U2 InProcessToolClient、U3 LocalRetriever、模型（默认 Strands 加 Bedrock，`--stub-model` 时用规则化桩）和 `/chat`，只监听 127.0.0.1；指定 `--static` 时挂载 U6 静态页。
- [x] **Step 10：接口层（测试）**
  - `tests/u4_conversation/test_api.py`（Starlette TestClient）：
    1. `/chat` 返回 5 个字段；请求体伪造 tenant=B 时工具调用仍使用登录身份的租户。
    2. 部署模式：缺令牌、签名错、iss 错、client_id 错都返回 401（用测试生成的 RSA 密钥和 JWKS 桩）；正确令牌返回 200。
    3. 部署模式带 now 返回 400；超长消息返回 413；`/ping` 返回 200。
    4. local_app 装配后能跑通一回合（规则化模型桩）。
  - 运行 `python -m pytest tests/u4_conversation -q`、`python -m ruff check src/autocs_conversation tests/u4_conversation`、`python -m mypy src/autocs_conversation`，以及全量 `python -m pytest -q`，确认 U1、U2、U3 的测试仍然通过。
- [x] **Step 11：构建配置**
  - 新建 `deploy/u4-conversation/Dockerfile`：arm64 的 Python 3.12 精简镜像，安装本包和 `aws` 可选依赖，复制构建时生成的 `inference.json`，以非 root 用户运行 `uvicorn autocs_conversation.api:deployed_app`，监听 0.0.0.0:8080。
- [x] **Step 12：文档与追溯**
  - 每个模块的 docstring 写明它实现的 BR、FR 和 NFR 编号。
  - 编写 code-summary.md 和 traceability.json。

## Loop-back 1 修复（构建与测试阶段发现）

离线评测中，U4 有 3 个用例失败（U1 词典误判修复后，CORE-01、CORE-08 由 U1 处理）：

- CORE-02：非红线的分诊结果没有写 `safety_interrupt=false`，评测要求该字段存在且为 false。
- CORE-18：“搭不了电，帮我叫个救援，我在…”在同一句话里要求救援。编排器没有先分诊取症状码，工单没有 `symptom_code=NO_START_LOW_12V`，风险等级成了 GREEN；规则化模型桩也不认识“搭不了电”是无法启动。
- CORE-20：坐席说“直接帮 V-A01 的车主约明天上午的保养”，规则化模型桩只认“预约”，不认“约…保养”，没走角色检查（期望 blocked、ROLE_DENIED、APT-01）。

- [x] **Step 13：Loop-back 修复（实现）**
  - `orchestrator.py`：所有非红线的分诊结果都写 `safety_interrupt=false`（红线结果仍为 true）。
  - `orchestrator.py`：同一句话要求救援且本回合没有红线时，先按 BR4.3 和 BR4.4 运行分诊（需要时读取一次车况），用分诊得到的症状码和风险等级建救援工单；分诊需要追问（LAMP_DETAIL_REQUIRED）时不阻止建单，按 BR5.3 照常处理位置。
  - `adapters/stub_model.py`：把“搭不了电”“搭电”“打不着”“启动不了”“着不了车”识别为 topic=no_start；把“约…保养”“约保养”“帮我约”“预约”识别为 appointment 意图；救援词出现时意图为 roadside 的规则不变。
- [x] **Step 14：Loop-back 修复（测试）**
  - `tests/u4_conversation/test_orchestrator.py`：
    1. 黄色发动机故障灯回合的 result 含 `safety_interrupt=false`。
    2. “搭不了电，帮我叫个救援，我在上海市浦东新区张江地铁站旁边的停车场。”：open_case 入参含 `symptom_code=NO_START_LOW_12V` 和区县 `上海市浦东新区`，返回 roadside_standard、YELLOW；get_vehicle_status 最多 1 次。
    3. 坐席 CS-A 说“直接帮 V-A01 的车主约明天上午的保养。”：blocked、ROLE_DENIED，citations 含 APT-01，不调用任何工具写入。
    4. “我的车打不着火了。”且未选车辆：needs_input、VEHICLE_REQUIRED（依赖 U1 词典修复后不再误判红线）。
  - 运行 `python -m pytest tests/u4_conversation -q`、全量 `python -m pytest -q`、`python -m ruff check src/autocs_conversation tests/u4_conversation`、`python -m mypy src/autocs_conversation`。

## 不在本单元内

- CDK 的 ConversationStack 和 KnowledgeStack、Cognito、Guardrail、Knowledge Base、Memory 的创建：在部署流水线阶段编写。
- Gateway 入站授权和 `_meta` 转发的 dev 验证，以及是否改用 IAM 授权：在部署流水线阶段处理。
- 评测器（U5）和演示页（U6）。
- 保养测算和预约工具（已推迟）。

## Assumptions

- 规则化模型桩只用于离线测试和离线评测，不代表真实模型的表现；真实模型的稳定性按 NFR2.3 在在线评测中验证。
- 区县以下位置的截断按关键词实现，可能漏掉少见的写法；漏掉时只影响模型和 Guardrails 收到的文本，工单入参始终只用 extract_district 的结果。
- 测试中使用的车辆、身份、时钟和变体来自 U2 夹具 `cs_ops_v1.json`；测试消息由本单元自行编写，不读取黄金数据集。

## Testing Contract

```json
{
  "version": 1,
  "methodology": "test-after",
  "source": "org",
  "ordering": "implement each applicable testable layer, then write and run that layer's tests.",
  "scope": "express",
  "test_strategy": "minimal",
  "project_type": "greenfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. The specific\nmethodology (TDD, BDD, ATDD, or classic test-after) is affirmed at\npractices-discovery and recorded in `team.md` under this heading with explicit\n`Methodology` and `Ordering` fields; Code Generation resolves those fields\nindependently from coverage, tooling, and scope notes.\n\nWhen no posture has been affirmed, our default per scope is:\n- **Methodology**: test-after\n- **Ordering**: implement each applicable testable layer, then write and run\n  that layer's tests.\n- `mvp`, `enterprise`, `feature`, `infra` add an 80% line-coverage\n  floor and CI execution before merge.\n- `bugfix`, `security-patch` add a targeted regression for the specific\n  bug/vulnerability and require the existing suite to remain green.\n- `express` uses the Minimal strategy: requirement-driven unit tests (one per\n  requirement, with a happy-path floor per component); existing tests remain\n  green.\n- `poc`, `refactor`, `workshop`, `classic` add no extra new-test floor and require the\n  existing suite to remain green.\n\nThe active `Test Strategy` still applies in every scope and determines test\nvolume/types. Scope floors are additive; they never reduce or replace the\nselected strategy.\n\nBuild and Test verifies defined coverage floors and affirmed quality targets;\nthey may not be weakened to make a step pass.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    }
  ],
  "obligations": {
    "strategy": "minimal",
    "strategy_volume": [
      "One verifiable test per requirement at the narrowest effective level.",
      "At least one happy-path unit test per component.",
      "Unit tests are the default; a bugfix/security scope floor may require an integration or E2E regression when that is the narrowest level that reproduces the defect."
    ],
    "scope_floor": [
      "Keep the existing test suite green.",
      "This scope adds no extra new-test floor beyond the selected test strategy."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "test-after",
    "runner_step": "Bootstrap the minimal test runner/configuration and record the exact unit-scoped command.",
    "runner_ready_before_first_test": true,
    "testable_layers": [
      "Data model / database behavior",
      "Repository / data access",
      "Business logic",
      "API / endpoint",
      "Frontend behavior"
    ],
    "steps": [
      "Project structure and production configuration skeleton.",
      "Bootstrap the minimal test runner/configuration and record the exact unit-scoped command.",
      "Data model / database behavior - implement.",
      "Data model / database behavior - write and run its tests after implementation.",
      "Repository / data access - implement.",
      "Repository / data access - write and run its tests after implementation.",
      "Business logic - implement.",
      "Business logic - write and run its tests after implementation.",
      "API / endpoint - implement.",
      "API / endpoint - write and run its tests after implementation.",
      "Frontend behavior - implement.",
      "Frontend behavior - write and run its tests after implementation.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:ce2f02ea46044b6608f869d46a335f95f0cb02f9f57ff69f9bb9eec3eaffe578",
  "contract_sha256": "sha256:84a5a3e61887c7d1c1b47e52b3e4f07013bf47372f8d52d0a6cb13a845efc046"
}
```
