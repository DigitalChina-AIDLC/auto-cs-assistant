## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T15:32:13Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > 回合结果展示 > 状态 | 状态一行只列出五个中文标签，没有写出它们分别对应后端的哪个取值。后端 `backend/cs_backend/models.py` 的 `Status` 取值是 `completed`、`needs_input`、`blocked`、`unavailable`、`awaiting_confirmation`，开发者只能按顺序去猜；遇到未知取值时怎么显示也没写。 | 把对应关系写成"取值 → 标签"的形式（例如 `blocked` 对应"已拦截"），并补一句未知取值原样显示。 | New |
| R-02 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > 回合结果展示 > 工单号（队列）以及风险等级 | 队列只给了 `roadside_priority` 和 `service_desk` 的中文名，但后端 `Queue` 还有 `roadside_standard`（黄色风险的救援工单会用到），界面会显示英文原值或者不知道该显示什么。同样，风险等级为 `GREEN` 时按"其他值原样显示"会给车主看到英文 `GREEN`。 | 为 `roadside_standard` 补中文名（例如"道路救援"），为 `GREEN` 补"低风险"之类的标签，或明确写出这两个值原样显示是有意为之。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > WF4 发送消息 第 8 步 | 30 秒超时后界面提示"网络异常"并保留输入框内容，但这次回合可能已在服务端处理完成（例如已登记工单、会话里的追问计数已推进）。用户照提示重发，等于在服务端多走一个回合，界面上也会再出现一条相同的"我"气泡。 | 超时提示改为说明"请求可能已被处理"，或说明重发前用户应先看后续回复；同时写明失败时第 2 步加入的"我"气泡是保留、标记为未送达还是移除。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > WF2 第 5 步与 WF4 第 1 步 | 有两处边界情况没写清楚：(1) 登录时网络失败没有 `error.message`，第 5 步没有给出替代文字（WF4 第 7、8 步给了）；(2) 消息校验没说发送的是去掉首尾空白后的文本还是原文，也没说 2000 字是按什么计数。浏览器的 `length` 按 UTF-16 计数，后端 `TurnRequest.message` 按字符计数，消息里有表情符号时两边结果不一致（界面只会多拒绝，不会让后端报错）。 | 为登录的网络失败补一句提示文字；写明发送的是去掉首尾空白后的文本，以及 2000 字按什么计数。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/frontend-components.md > IdentityPanel > 开始会话按钮 | WF3 第 1 步说改选后"开始会话"按钮才变为可用，而 IdentityPanel 写的是只要选了身份、且不处于 `LOADING_IDENTITIES` / `LOGGING_IN` 就可用（也就是在 `READY` 下没改选也能点）。两份文件写法不同，实现时只能二选一。 | 统一成一种写法：要么没改选时也允许点（重新开始当前会话），要么在 `READY` / `SENDING` 下只有改选后才可用。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/traceability.json | 本次没有运行 traceability 检查工具（无法确认它对审查者是只读的），只人工读了这个文件。文件格式正确：FR6.2 是 U2 唯一的上游编号（与 `unit-of-work-story-map.md` 一致），状态 `OK`，目标为 `functional-spec.md`。目标是整个文件，不是具体章节。 | 可选：把目标写到章节一级（例如"functional-spec.md 回合结果展示、WF2"），并在门禁前让工具跑一次确认通过。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| sensor-traceability | 未运行（无法确认是否只读） | 人工核对：上游编号 FR6.2 有覆盖行，状态与目标都合法，没有遗漏 |
| 接口形状人工核对（`backend/cs_backend/app.py`、`models.py`） | 一致 | 三个接口的路径、请求字段（`actor_id`、`selected_vehicle` 可为空、`session_id`、`message` 1 至 2000）、响应字段（`identities[].actor_id/role/vehicles[].vehicle_ref/model/powertrain`、`session_id`、`status/result/citations/trace/reply`）、错误码（`INVALID_IDENTITY`、`VALIDATION_FAILED`、`INVALID_SESSION_ID`、401 `SESSION_INVALID`）和错误正文 `{"error":{"code","message"}}` 都与规格一致；演示模式关闭时身份接口未注册，返回 404，与 `DEMO_UNAVAILABLE` 的处理一致；`/` 与 `/static/` 托管路径一致 |
| 依赖与边界核对（`unit-of-work-dependency.md`、`components.md`） | 一致 | 只用 U1 的三个集成点，不调用 `/api/test/*`；`session_id` 只存在内存中，不写浏览器存储，符合 WebChatUI 的隐私约束；没有循环依赖 |

### Summary

界面状态机完整（七个状态都能到达，没有死路），会话代号机制能丢弃切换身份后迟到的回合响应，与 U1 已实现的接口形状逐项一致，开发者可以直接照着实现。剩下的都是 Minor：后端枚举值到中文标签的对应关系写得不全（状态、`roadside_standard`、`GREEN`），超时重发和登录网络失败等边界情况的提示文字没写，两份文件对"开始会话"按钮何时可用的写法不一致。建议在 Code Generation 时补上。
