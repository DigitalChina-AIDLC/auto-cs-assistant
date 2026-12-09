# 功能规格：U2 u2-web-chat-ui（网页聊天界面）

## 依据

- `inception/units-generation/unit-of-work.md`：U2 的职责、边界与实现约束（静态文件放在 `web/`，由 U1 托管，不引入构建工具链）。
- `inception/units-generation/unit-of-work-story-map.md`：U2 只承担 FR6.2（界面由 U2 实现，静态页面由 U1 托管）。
- `inception/units-generation/unit-of-work-dependency.md`：U1 提供给 U2 的三个集成点（演示登录 / 身份选择、回合 API、静态托管）。
- `inception/requirements-analysis/requirements.md`：FR6.2（界面与验收）、FR6.1（回合响应字段）、FR5.1 与 FR5.5（可信上下文、切换即新会话）、NFR3（隐私）。
- `inception/domain-design/components.md`：WebChatUI 组件（身份与当前车辆选择、对话展示；不在浏览器中保存完整 VIN 或手机号），只依赖 ChatGateway。

本次没有 `stories.md`，按 FR 编号追踪。U2 是 `ui` 类单元，没有自己的实体和业务规则，因此不产出 `entities.md` 与 `rules.md`；本文件单独规定界面的交互流程和状态转换。组件拆分见同目录的 `frontend-components.md`。

## 范围

**在范围内**
- 页面加载时取可选身份与车辆列表，选择身份和当前车辆后建立会话（FR6.2、FR5.1）。
- 切换身份或车辆时重新登录，丢弃旧会话与旧对话记录（FR5.5）。
- 发送回合消息，展示回复文本、状态、风险等级、引用条款编号和工单号（FR6.2）。

**不在范围内**
- 生产登录（第一天只有演示 / 测试模式下的身份选择，见 `unit-of-work.md`）。
- 调用测试控制接口（`/api/test/*` 只给 U3 用）。
- 任何业务判定：风险等级、拦截、工单都由 U1 给出，界面只展示。
- 展示 trace 明细（见"假设"一节）。

## 与 U1 的接口（只用这三个）

| 用途 | 请求 | 成功响应 | 失败响应 |
|---|---|---|---|
| 取身份与车辆 | `GET /api/demo/identities` | `{"identities":[{"actor_id","role","vehicles":[{"vehicle_ref","model","powertrain"}]}]}` | 404：演示模式与测试模式都关闭，接口不存在 |
| 建立会话 | `POST /api/demo/login`，正文 `{"actor_id", "selected_vehicle"}`，`selected_vehicle` 可为 `null` | `{"session_id"}` | 400 `INVALID_IDENTITY` / `VALIDATION_FAILED` |
| 发送回合 | `POST /api/turn`，正文 `{"session_id", "message"}`，`message` 为 1 至 2000 个字符 | `{"status","result","citations","trace","reply"}`（FR6.1） | 400 `INVALID_SESSION_ID` / `VALIDATION_FAILED`；401 `SESSION_INVALID` |

错误响应的正文统一为 `{"error":{"code","message"}}`。回合请求只带 `session_id` 和 `message`，不带身份、租户、角色或车辆（FR5.1）。

## 界面状态

界面在任一时刻处于下列状态之一：

| 状态 | 含义 | 可做的操作 |
|---|---|---|
| `LOADING_IDENTITIES` | 正在取身份列表 | 无 |
| `DEMO_UNAVAILABLE` | 身份接口返回 404 或网络失败 | 重试 |
| `CHOOSING` | 已有身份列表，还没有会话 | 选身份、选车辆、开始会话 |
| `LOGGING_IN` | 正在调用登录 | 无 |
| `READY` | 有会话，可以发消息 | 输入并发送、切换身份或车辆 |
| `SENDING` | 回合请求进行中 | 切换身份或车辆（会作废这次请求的结果） |
| `SESSION_EXPIRED` | 回合返回 401 | 重新开始会话 |

```mermaid
stateDiagram-v2
    [*] --> LOADING_IDENTITIES
    LOADING_IDENTITIES --> CHOOSING: 取到列表
    LOADING_IDENTITIES --> DEMO_UNAVAILABLE: 404 或网络失败
    DEMO_UNAVAILABLE --> LOADING_IDENTITIES: 重试
    CHOOSING --> LOGGING_IN: 开始会话
    LOGGING_IN --> READY: 拿到 session_id
    LOGGING_IN --> CHOOSING: 登录失败
    READY --> SENDING: 发送消息
    SENDING --> READY: 收到回合响应或可恢复错误
    SENDING --> SESSION_EXPIRED: 401
    SESSION_EXPIRED --> LOGGING_IN: 重新开始会话
    READY --> LOGGING_IN: 切换身份或车辆
    SENDING --> LOGGING_IN: 切换身份或车辆
```

<!-- Text fallback: 页面从 LOADING_IDENTITIES 开始。取到列表进入 CHOOSING，接口 404 或网络失败进入 DEMO_UNAVAILABLE，可重试回到 LOADING_IDENTITIES。CHOOSING 点开始会话进入 LOGGING_IN，拿到 session_id 进入 READY，登录失败回到 CHOOSING。READY 发送消息进入 SENDING，收到响应或可恢复错误回到 READY，收到 401 进入 SESSION_EXPIRED，SESSION_EXPIRED 重新开始会话进入 LOGGING_IN。READY 或 SENDING 时切换身份或车辆都进入 LOGGING_IN。 -->

## 工作流程

### WF1 页面加载

1. 进入 `LOADING_IDENTITIES`，调用 `GET /api/demo/identities`。
2. 成功：按返回顺序填充身份下拉框，显示 `actor_id` 和角色的中文名（车主 / 客服坐席 / 服务顾问）；进入 `CHOOSING`，默认不选中任何身份。
3. 404 或网络失败：进入 `DEMO_UNAVAILABLE`，提示"演示登录未开启：请以演示模式或测试模式启动后端"，提供"重试"按钮。

### WF2 选择身份与车辆并开始会话

1. 用户选身份。车辆下拉框只列出该身份的 `vehicles`，每项显示 `vehicle_ref`、车型和动力类型；另有一项"不指定车辆"，对应 `selected_vehicle = null`。
2. 身份没有名下车辆（客服坐席、服务顾问）时，车辆下拉框只有"不指定车辆"，旁边提示"可在消息里说明车辆，例如 V-A01"。
3. 用户点"开始会话"：进入 `LOGGING_IN`，调用 `POST /api/demo/login`。
4. 成功：把 `session_id` 只存在页面内存里，清空对话区，进入 `READY`，对话区顶部显示当前身份和车辆。
5. 失败：显示错误消息，取自 `error.message`；没有 `error.message` 时显示"登录失败（HTTP 状态码）"；网络失败或 10 秒内没有响应时显示"网络异常，无法开始会话，请稍后重试"。然后回到 `CHOOSING`。

### WF3 切换身份或车辆（FR5.5）

1. 用户在 `READY` 或 `SENDING` 状态改了身份或车辆，再点"开始会话"。在 `READY` / `SENDING` 下，"开始会话"按钮只在选择与当前会话不同时可用；一旦改选，发送按钮变为不可用，直到新会话建立。
2. 界面丢弃旧 `session_id`，清空对话区，会话代号加一（见 WF4 第 5 步），然后执行 WF2 第 3 至 5 步。
3. 旧会话中仍在进行的回合请求即使返回，结果也不显示。

### WF4 发送消息

1. 只在 `READY` 状态可发送。发送的消息是输入框内容去掉首尾空白后的文本。这段文本为空、或超过 2000 个字符时不发送，并在输入框下方提示原因。字符数按 Unicode 码点计数（一个表情符号算一个字符），与 U1 对 `message` 的长度校验一致。
2. 把这段文本作为一条"我"的气泡加入对话区，进入 `SENDING`，发送按钮不可用（防止重复提交）。
3. 调用 `POST /api/turn`，正文只有 `session_id` 和 `message`（去掉首尾空白后的文本）。
4. 收到 200：按"回合结果展示"一节加入一条"客服"气泡，回到 `READY`，输入框清空。
5. 发送前记下当时的会话代号；响应回来时如果会话代号已经变了（用户中途切换过），丢弃这个响应。
6. 收到 401 `SESSION_INVALID`：进入 `SESSION_EXPIRED`，提示"会话已失效，请重新开始会话"。
7. 收到 400 或其他非 200 响应：服务端没有处理这一回合。第 2 步加入的"我"气泡标记为"未送达"；在对话区加一条系统提示，取 `error.message`，没有时显示"请求失败（HTTP 状态码）"。回到 `READY`，保留输入框内容便于重发。
8. 网络失败（请求没有发出）：同第 7 步，"我"气泡标记为"未送达"，系统提示"网络异常，消息未发送，请稍后重试"，保留输入框内容。
9. 30 秒内没有响应（请求已发出，但不知道服务端是否已处理，可能已经登记了工单）："我"气泡标记为"结果未知"，系统提示"等待回复超时，这条消息可能已被处理。如需继续，请发一句新的消息询问进展，不要直接重发原句"。回到 `READY`，清空输入框，不保留原句，避免用户直接重发同一句话、在服务端多走一个相同的回合。这次请求之后才返回的响应丢弃，不显示。

## 回合结果展示（FR6.2）

每个 200 响应在对话区生成一条"客服"气泡，内容如下：

| 显示项 | 来源字段 | 显示规则 |
|---|---|---|
| 回复正文 | `reply` | 按纯文本显示（保留换行），不按 HTML 解析 |
| 状态 | `status` | `completed` → "已完成"，`needs_input` → "需要补充信息"，`blocked` → "已拦截"，`unavailable` → "暂不可用"，`awaiting_confirmation` → "待确认"；其他值原样显示 |
| 风险等级 | `result.risk_level` | `RED` → 红色"高风险"，`YELLOW` → 黄色"中风险"，`GREEN` → 绿色"低风险"；其他值原样显示；为 `null` 时不显示 |
| 安全中断 | `result.safety_interrupt` | 为 `true` 时在气泡顶部显示醒目提示"安全提示：请先确保人身安全" |
| 原因 | `result.reason` | 不为 `null` 时显示原因码，例如 `NOT_ACCESSIBLE` |
| 引用条款 | `citations` | 列出条款编号，例如 `SAF-01`、`CSR-02`；为空数组时不显示 |
| 工单号 | `result.case_id` | 不为 `null` 时显示"工单号：…"，并显示队列（`roadside_priority` → "道路救援（优先）"，`roadside_standard` → "道路救援"，`service_desk` → "服务台"，其他值原样显示）和 `escalated` 为 `true` 时的"已升级" |
| 车况时刻 | `result.fetched_at` | 不为 `null` 时显示"车况时间：…"，按返回字符串原样显示 |

`trace` 字段不展示。FR6.2 的验收（选 OW-A1 与 V-A01，输入 CORE-01 的描述，界面显示含 08:28 车况的答复；同意救援并给出区县后显示工单号）由回复正文、车况时刻和工单号三项共同满足。

## 隐私与安全约束

- 页面不把完整 VIN、手机号或任何回合内容写入 `localStorage`、`sessionStorage`、Cookie 或 URL；`session_id` 只放在页面内存里，刷新页面即丢失，需要重新开始会话（`components.md` 中 WebChatUI 的约束、NFR3）。
- 身份列表本身只含 `vehicle_ref`、车型、动力类型（由 U1 保证）；界面不请求、不显示其他车辆字段。
- 回复、原因码、引用、工单号都以文本节点插入页面，不拼接 HTML，防止回复中的内容被当作脚本执行。
- 页面只请求同源的 `/api/demo/*` 与 `/api/turn`，不请求 `/api/test/*`，不加载外部脚本、字体或样式。

## 静态文件布局

- 入口 `web/index.html`，由 U1 在 `/` 提供。
- 脚本 `web/app.js`、样式 `web/style.css`，在页面中分别以 `/static/app.js`、`/static/style.css` 引用。
- 不使用构建工具，脚本为浏览器原生 JavaScript，可直接被 U1 托管。

## 需求覆盖

`traceability.json` 中 FR6.2 的目标是本文件。`ui` 类单元的覆盖目标只能写文件名，所以对应到哪些章节写在这里：

| 需求 | 本文件中的章节 | 覆盖内容 |
|---|---|---|
| FR6.2 | WF1、WF2、WF3 | 选择登录身份（OW-A1 / OW-A2 / OW-B1 / CS-A / SA-A）和当前车辆，切换后开始新会话 |
| FR6.2 | WF4、回合结果展示 | 显示回复、风险等级、引用条款和工单号；验收中的 08:28 车况和工单号分别由"车况时刻"和"工单号"两项显示 |

## 假设

- 不展示 `trace`：FR6.2 只要求回复、风险等级、引用和工单号；`trace` 面向复盘与评测，已有本地日志和 U3 的评测输出。
- 角色中文名对应关系：`owner` 为车主，`agent` 为客服坐席，`advisor` 为服务顾问；遇到其他值时显示原值。
- 回合请求的 30 秒超时由界面自己设定，长于 U1 的 P95 8 秒目标，只用于避免页面一直卡在发送中。
