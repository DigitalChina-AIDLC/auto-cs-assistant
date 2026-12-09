# 前端组件：U2 u2-web-chat-ui

依据：同目录 `functional-spec.md`（状态与工作流程 WF1 至 WF4）、`inception/units-generation/unit-of-work.md`（静态文件、无构建工具链）、`inception/domain-design/components.md`（WebChatUI 只依赖 ChatGateway）、`inception/requirements-analysis/requirements.md`（FR6.2）。

页面是一个单页，由浏览器原生 JavaScript 实现，不使用前端框架。下面的"组件"指页面上的功能区块和对应的脚本模块，不是框架组件。

## 组件层次

```
+-----------------------------------------------+
| ChatPage                                      |
|  +-----------------------------------------+  |
|  | IdentityPanel                           |  |
|  |   身份下拉框 / 车辆下拉框 / 开始会话按钮  |  |
|  +-----------------------------------------+  |
|  | SessionBanner                           |  |
|  +-----------------------------------------+  |
|  | MessageList                             |  |
|  |   UserBubble / AssistantBubble /        |  |
|  |   SystemNotice                          |  |
|  +-----------------------------------------+  |
|  | Composer                                |  |
|  |   输入框 / 字数提示 / 发送按钮           |  |
|  +-----------------------------------------+  |
+-----------------------------------------------+
ApiClient（无界面，负责三个 HTTP 调用）
```

## 页面状态（ChatPage 持有）

| 字段 | 类型 | 说明 |
|---|---|---|
| `phase` | 枚举 | `functional-spec.md` 中的七个界面状态之一 |
| `identities` | 列表 | `GET /api/demo/identities` 的结果 |
| `selectedActor` | 文本或空 | 当前选中的 `actor_id` |
| `selectedVehicle` | 文本或空 | 当前选中的 `vehicle_ref`，"不指定车辆"为空 |
| `sessionId` | 文本或空 | 只在内存中，不写任何浏览器存储 |
| `sessionGen` | 整数 | 每次开始新会话加一，用于丢弃旧会话的迟到响应（WF3、WF4 第 5 步） |
| `messages` | 列表 | 当前会话的气泡，切换会话时清空 |

## 组件说明

### IdentityPanel
- **输入**：`identities`、`selectedActor`、`selectedVehicle`、`phase`。
- **行为**：身份下拉框显示 `actor_id（角色中文名）`；改选身份时把车辆重置为"不指定车辆"，并按该身份的 `vehicles` 重建车辆下拉框（每项 `vehicle_ref · 车型 · 动力类型`）。没有名下车辆时显示提示"可在消息里说明车辆"。
- **开始会话按钮**：与 `functional-spec.md` WF3 第 1 步一致：
  - 在 `CHOOSING` / `SESSION_EXPIRED` 下，选了身份即可用；
  - 在 `READY` / `SENDING` 下，只有身份或车辆与当前会话不同时才可用；
  - 在 `LOADING_IDENTITIES` / `LOGGING_IN` 下不可用。
  点击后触发 WF2 第 3 步；在已有会话时点击即 WF3。
- **DEMO_UNAVAILABLE**：整块替换为提示文字和"重试"按钮。

### SessionBanner
- 显示当前会话的身份、角色和车辆（无车辆时显示"未指定车辆"）。
- 身份或车辆下拉框已改但还没开始新会话时，显示"已修改选择，点'开始会话'后生效"。
- `SESSION_EXPIRED` 时显示"会话已失效，请重新开始会话"。

### MessageList
- **UserBubble**：用户发送的文本（去掉首尾空白后）。发送失败时带"未送达"标记，超时时带"结果未知"标记。
- **AssistantBubble**：按 `functional-spec.md` 的"回合结果展示"表渲染：安全提示条（`safety_interrupt`）、回复正文、状态标签、风险标签、原因码、引用条款列表、工单区块（工单号、队列、已升级）、车况时间。值为 `null` 或空数组的项不渲染。
- **SystemNotice**：错误与提示，灰色小字，不计入对话。
- 所有文本用文本节点插入，回复正文保留换行；新消息加入后滚动到底部。

### Composer
- 输入框 + "发送"按钮；回车发送，Shift+回车换行。
- **校验**：对去掉首尾空白后的文本校验并发送这段文本；为空时不发送；超过 2000 个字符时显示"消息不能超过 2000 字"并不发送；下方显示当前字数。字符数按 Unicode 码点计数（一个表情符号算一个），与 U1 的长度校验一致（`functional-spec.md` WF4 第 1 步）。
- `phase` 不是 `READY`，或身份 / 车辆已改但未开始新会话时，发送按钮不可用。
- 非 200 或网络异常（消息未送达）时保留输入框内容；成功时清空；30 秒超时（结果未知）时也清空，避免直接重发同一句（`functional-spec.md` WF4 第 7 至 9 步）。

### ApiClient
- `listIdentities()`：`GET /api/demo/identities`。
- `login(actorId, vehicleRef)`：`POST /api/demo/login`，正文 `{"actor_id": actorId, "selected_vehicle": vehicleRef 或 null}`，10 秒超时。
- `sendTurn(sessionId, message)`：`POST /api/turn`，正文 `{"session_id": sessionId, "message": message}`，30 秒超时。
- 统一返回四种结果之一，不抛出到界面之外：成功数据；错误（HTTP 状态码、`error.code`、`error.message`）；网络异常（请求未发出）；超时（请求已发出、结果未知）。
- 只请求同源相对路径，不请求 `/api/test/*`。

## 交互流程与组件的对应

| 工作流程 | 涉及组件 |
|---|---|
| WF1 页面加载 | ChatPage → ApiClient.listIdentities → IdentityPanel |
| WF2 开始会话 | IdentityPanel → ApiClient.login → SessionBanner、MessageList（清空） |
| WF3 切换身份或车辆 | IdentityPanel → ChatPage（`sessionGen` 加一、清空 `messages`）→ WF2 |
| WF4 发送消息 | Composer → MessageList（UserBubble）→ ApiClient.sendTurn → MessageList（AssistantBubble 或 SystemNotice） |

## 文件

| 文件 | 内容 |
|---|---|
| `web/index.html` | 页面骨架，引用 `/static/style.css` 与 `/static/app.js` |
| `web/app.js` | ChatPage 状态、四个区块的渲染、ApiClient |
| `web/style.css` | 布局与风险颜色（红色高风险、黄色中风险、绿色低风险） |
