# 工作单元：汽车行业智能客服系统（fde-day1）

依据：`inception/domain-design/components.md`（12 个组件）、`inception/domain-design/decisions.md`（ADR-001 至 ADR-007）、`inception/requirements-analysis/requirements.md`（FR1 至 FR7、NFR1 至 NFR7），以及本阶段问题文件的回答：粗粒度 3 个单元 [Q1]，后端为一个 Python 进程 [Q2]。

拆分方式按部署目标：一个后端进程、一个前端界面、一个评测脚本。依赖关系见 `unit-of-work-dependency.md`，需求映射见 `unit-of-work-story-map.md`。

## 单元一览

| Unit ID | Directory | Kind | 部署方式 | 复杂度 | 包含组件 |
|---|---|---|---|---|---|
| U1 | u1-cs-backend | service | 独立进程（standalone） | L | ChatGateway, TurnOrchestrator, RequestGuard, SafetyTriage, ModelAdapter, VehicleService, CaseService, KnowledgeBase, ReplyComposer, TraceRecorder |
| U2 | u2-web-chat-ui | ui | 嵌入 U1，由 U1 托管静态页面（embedded） | S | WebChatUI |
| U3 | u3-evaluator | service | 独立运行的命令行脚本（standalone） | M | Evaluator |

## U1 u1-cs-backend

**描述**：智能客服后端，一个 Python 进程（模块化单体），按组件划分内部模块，模块之间只通过各组件的接口调用。

**职责**
- 回合 HTTP API：建立可信上下文，返回 `status` / `result` / `citations` / `trace` / `reply`（FR6.1）。
- 测试控制接口：只在测试模式开关打开时注册（ADR-005）。`POST /api/test/reset` 重置夹具、会话与工单，按用例 `setup` 设置身份、当前车辆、时钟与夹具变体，并返回新的 session_id；`GET /api/test/counters` 返回工单与预约新增量。可信上下文只来自服务端会话，不从请求头注入。
- 托管 U2 的静态页面：在根路径 `/` 提供 `web/index.html`，在 `/static/` 下提供 `web/` 中的其他文件。
- 演示登录 / 身份选择接口（仅演示模式或测试模式）：`GET /api/demo/identities` 列出可选身份及其名下车辆，`POST /api/demo/login` 在服务端建立会话与可信上下文并返回 session_id；回合请求只带 session_id，身份与当前车辆从服务端会话读取（FR5.1、FR5.5）。契约见 `unit-of-work-dependency.md` 的集成点表。
- 回合编排，按固定顺序执行：脱敏与区县提取、拦截、红线、抽取与查表、车辆解析、车况、工单、回复、trace（ADR-001、ADR-007）。
- 规则判定：RequestGuard 与 SafetyTriage，均为纯函数，规则表按版本管理（ADR-002、ADR-004）。
- 业务工具：`get_vehicle`、`get_vehicle_status`、`open_case`，接口与 `MCP工具定义.json` 一致，第一天读取 `业务样本.json` 夹具（ADR-003）。
- 知识检索：按条款编号切分 `02-知识库` 的四份文件，含 APT-01。
- 回复组装：固定模板与模型生成分开，模型生成的回复要经过后置检查（ADR-006）。
- Bedrock 调用：只走 ModelAdapter，凭证从环境读取（NFR6）。
- trace：脱敏后随响应返回，并写入本地日志。

**边界**：不含前端页面代码（属于 U2），不读黄金数据集（属于 U3，FR7.3）。

**实现说明与约束**
- Python 实现 [desc]。区域与模型标识通过配置读取，代码中不出现密钥。
- 规则配置（`业务规则.json`、红线规则表、图标别名表、拦截规则表、行政区划表）放在仓库配置目录，带版本号。
- 行政区划表第一天至少覆盖黄金数据集用到的区县，并支持在省市前缀缺省时补全；来源与覆盖范围在 U1 的功能设计中定下（领域设计审查 R-08，批准时作为已知风险接受）。
- 测试模式开启时，启动日志中要有明确告警。
- 单元测试覆盖规则表的正例和反例，包括 CORE-01、CORE-08、CORE-09、CORE-10 的原句（NFR1、领域设计 R-02）。
- 建知识检索索引时只读 `02-知识库` 目录，排除 `04-黄金数据集` 目录，并用测试验证索引中没有黄金数据集的内容（FR7.3）。
- 演示模式开关与测试模式开关分开，默认都关闭；开启时启动日志中要有明确告警。

## U2 u2-web-chat-ui

**描述**：模拟车主 App 的简单网页聊天界面，静态 HTML / JavaScript，由 U1 托管。

**职责**
- 选择登录身份（OW-A1、OW-A2、OW-B1、CS-A、SA-A）和当前车辆；切换后开始新会话（FR6.2）。
- 发送回合消息，展示回复、风险等级、引用条款和工单号。

**边界**：只调用 U1 的演示登录 / 身份选择接口和回合 API，不调用测试控制接口；不保存完整 VIN 或手机号。

**实现说明与约束**：
- 产出放在仓库 `web/` 目录，入口为 `web/index.html`，引用的其他文件用 `/static/` 路径，由 U1 托管。
- 不引入前端构建工具链，保持为可直接托管的静态文件。
- 页面加载时调用 `GET /api/demo/identities` 取身份和车辆列表；选择或切换后调用 `POST /api/demo/login` 拿到 session_id，之后的回合请求只带 session_id。
- 身份选择只在本地演示和测试模式下可用，生产登录不在第一天范围内。

## U3 u3-evaluator

**描述**：黄金数据集评测脚本，命令行运行，通过 HTTP 调用 U1。

**职责**
- 读取 `04-黄金数据集/黄金数据集.json` 中的核心 20 例。
- 每例先调用 U1 的测试控制接口重置夹具与会话，按 `setup` 注入身份、当前车辆、时钟与夹具变体。
- 逐轮核对 `status`、`result_equals`（按 JSON Pointer 深度比较）、`must_call` 参数子集、`must_not_call`、`citations_include`。
- 核对工单与预约的新增量以及全局断言。
- 输出执行数、全通过数、失败用例、首个失败字段和每例耗时（FR7.2、NFR7）。

**边界**：黄金数据集只由 U3 读取，不交给 U1（FR7.3）。U3 不导入 U1 的代码，只通过 HTTP 交互（ADR-005）。

**实现说明与约束**：用 Python 实现；U1 的地址通过参数或环境变量配置；断言逻辑本身要有单元测试，用构造的响应验证通过与失败两种情况。
