## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T15:41:22Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > 回合结果展示 > 状态 | 状态一行只列出五个中文标签，没有写出它们分别对应后端的哪个取值。后端 `backend/cs_backend/models.py` 的 `Status` 取值是 `completed`、`needs_input`、`blocked`、`unavailable`、`awaiting_confirmation`，开发者只能按顺序去猜；遇到未知取值时怎么显示也没写。 | 把对应关系写成"取值 → 标签"的形式（例如 `blocked` 对应"已拦截"），并补一句未知取值原样显示。 | Resolved (reviewer) |
| R-02 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > 回合结果展示 > 工单号（队列）以及风险等级 | 队列只给了 `roadside_priority` 和 `service_desk` 的中文名，但后端 `Queue` 还有 `roadside_standard`（黄色风险的救援工单会用到），界面会显示英文原值或者不知道该显示什么。同样，风险等级为 `GREEN` 时按"其他值原样显示"会给车主看到英文 `GREEN`。 | 为 `roadside_standard` 补中文名（例如"道路救援"），为 `GREEN` 补"低风险"之类的标签，或明确写出这两个值原样显示是有意为之。 | Resolved (reviewer) |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > WF4 发送消息 第 8 步 | 30 秒超时后界面提示"网络异常"并保留输入框内容，但这次回合可能已在服务端处理完成（例如已登记工单、会话里的追问计数已推进）。用户照提示重发，等于在服务端多走一个回合，界面上也会再出现一条相同的"我"气泡。 | 超时提示改为说明"请求可能已被处理"，或说明重发前用户应先看后续回复；同时写明失败时第 2 步加入的"我"气泡是保留、标记为未送达还是移除。 | Resolved (reviewer) |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > WF2 第 5 步与 WF4 第 1 步 | 有两处边界情况没写清楚：(1) 登录时网络失败没有 `error.message`，第 5 步没有给出替代文字（WF4 第 7、8 步给了）；(2) 消息校验没说发送的是去掉首尾空白后的文本还是原文，也没说 2000 字是按什么计数。浏览器的 `length` 按 UTF-16 计数，后端 `TurnRequest.message` 按字符计数，消息里有表情符号时两边结果不一致（界面只会多拒绝，不会让后端报错）。 | 为登录的网络失败补一句提示文字；写明发送的是去掉首尾空白后的文本，以及 2000 字按什么计数。 | Resolved (reviewer) |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/frontend-components.md > IdentityPanel > 开始会话按钮 | WF3 第 1 步说改选后"开始会话"按钮才变为可用，而 IdentityPanel 写的是只要选了身份、且不处于 `LOADING_IDENTITIES` / `LOGGING_IN` 就可用（也就是在 `READY` 下没改选也能点）。两份文件写法不同，实现时只能二选一。 | 统一成一种写法：要么没改选时也允许点（重新开始当前会话），要么在 `READY` / `SENDING` 下只有改选后才可用。 | Resolved (reviewer) |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/traceability.json | 本次没有运行 traceability 检查工具（无法确认它对审查者是只读的），只人工读了这个文件。文件格式正确：FR6.2 是 U2 唯一的上游编号（与 `unit-of-work-story-map.md` 一致），状态 `OK`，目标为 `functional-spec.md`。目标是整个文件，不是具体章节。 | 可选：把目标写到章节一级（例如"functional-spec.md 回合结果展示、WF2"），并在门禁前让工具跑一次确认通过。 | Unresolved |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > WF4 发送消息 第 7 步 | 第 7 步把"400 或其他非 200 响应"都当作"服务端没有处理这一回合"，标记"未送达"并保留输入框内容。400（`VALIDATION_FAILED`、`INVALID_SESSION_ID`）确实是在处理前就拒绝的。但 5xx（例如回合处理途中出现未捕获的异常，或前面有代理时返回 502/504）不能保证服务端没处理，可能已经登记了工单。这和第 9 步超时要避免的重发问题是同一种。 | 把第 7 步限定为 4xx；5xx 按第 9 步处理（标记"结果未知"，提示可能已处理，不保留原句）。或者写明 5xx 也按"未送达"处理是有意为之。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-web-chat-ui/functional-design/functional-spec.md > WF1 页面加载 第 3 步 | 身份接口 404 和网络失败都进入 `DEMO_UNAVAILABLE`，都提示"演示登录未开启：请以演示模式或测试模式启动后端"。网络失败（后端没启动或断网）时这句提示会让人误以为是启动模式不对。后端 `app.py` 只在 `demo_enabled` 关闭时不注册这个接口，这时返回的才是 404。 | 网络失败时改用另一句提示，例如"无法连接后端，请确认服务已启动后重试"，404 时保留现在的提示。 | New |

> R-01 Reviewer note: 回合结果展示的状态一行已写成"取值 → 标签"，五个取值与 `backend/cs_backend/models.py` 的 `Status` 一致，并写明其他值原样显示。

> R-02 Reviewer note: 队列补了 `roadside_standard` → "道路救援"，风险等级补了 `GREEN` → 绿色"低风险"，与 `Queue`、`RiskLevel` 的全部取值一致；`frontend-components.md` 的样式说明也加了绿色。

> R-03 Reviewer note: WF4 把"请求没发出"（第 8 步，保留输入）和"30 秒无响应"（第 9 步，气泡标"结果未知"、提示可能已处理、清空输入、丢弃迟到响应）分开写了；第 7、8 步写明"我"气泡标记"未送达"。Composer 的写法与之一致。

> R-04 Reviewer note: WF2 第 5 步补了网络失败与 10 秒超时的提示文字；WF4 第 1 步写明发送去掉首尾空白后的文本，按 Unicode 码点计数。这与后端 `TurnRequest.message` 的 `max_length=2000`（Python 按码点计数）一致。

> R-05 Reviewer note: WF3 第 1 步与 IdentityPanel 统一为：`READY` / `SENDING` 下只有改选后按钮才可用，`CHOOSING` / `SESSION_EXPIRED` 下选了身份即可用，`LOADING_IDENTITIES` / `LOGGING_IN` 下不可用。

> R-06 Reviewer note: 文件内容没有问题：FR6.2 是唯一的上游编号，状态 `OK`，目标 `functional-spec.md`，符合 ui 单元"目标只写文件名"的规则，章节对应已写进 functional-spec.md 的"需求覆盖"一节，所以原建议里写到章节一级的部分已经不需要。但本次审查要跑的 `aidlc engine sensor-traceability ...` 被审查者的权限规则拦下（"Blocked by a permission rule ... Source: subagent-profile"），工具仍然没有跑。门禁前需由主流程或检查器确认它通过。

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| traceability（`aidlc engine sensor-traceability --stage functional-design --output-path .../u2-web-chat-ui/functional-design/traceability.json`） | 未运行：被审查者的权限规则拦下（Source: subagent-profile） | 人工核对结果：格式正确，FR6.2 与 `unit-of-work-story-map.md` 一致，目标是单独的文件名，符合 ui 单元规则。仍需在门禁前由工具确认（见 R-06）。 |
| required-sections / upstream-coverage | 未运行（审查者没有可用的命令） | 人工核对：两份文件都有依据、范围、接口、状态、流程、需求覆盖、假设等章节，五个上游文件都有引用。 |
| linter / type-check | 不适用 | 本阶段只有设计文档，还没有 `web/` 代码。 |
| 接口形状人工核对（`backend/cs_backend/app.py`、`models.py`） | 一致 | 三个接口的路径、请求字段（`actor_id`、`selected_vehicle`、`session_id`、`message`）、错误码（400 `INVALID_IDENTITY` / `VALIDATION_FAILED` / `INVALID_SESSION_ID`，401 `SESSION_INVALID`）、错误正文 `{"error":{"code","message"}}`、`TurnResult` 和 `ResultFields` 中界面用到的字段（`risk_level`、`safety_interrupt`、`reason`、`case_id`、`queue`、`escalated`、`fetched_at`），以及 `/` 与 `/static/{path}` 的静态托管，都与规格一致。 |

### Summary

上一轮的五个规格问题（R-01 至 R-05）都已修正，接口形状和枚举取值与后端代码逐项一致，开发者可以照这份设计实现，不需要再找人确认。剩下的两个新问题都是 Minor 级的错误处理写法：5xx 响应能不能重发，以及网络失败时的提示文字。另外 traceability 工具还要在门禁前由主流程跑一次。
