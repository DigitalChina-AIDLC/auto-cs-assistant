## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 派发说明未给出 `Date for this review:` 行，日期留空
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u6-demo-web/functional-design/functional-spec.md > 边界（页面由 local_app --static 挂载）和 frontend-components.md > 文件 | 页面按现有 U4 代码无法打开。`src/autocs_conversation/api.py` 的 `create_app` 把静态挂载放进 `extra_routes`，同一个应用外面包着 `AuthMiddleware`。`auth.py` 里 `PUBLIC_PATHS` 只有 `/ping`。浏览器直接请求 `/`、`/app.js`、`/app.css`、`/catalog.js` 时没有 `X-Autocs-Actor` 头，也不可能带这个头（地址栏导航和 script、link 标签都不能加自定义头），`HeaderAuthenticator` 会抛 `AuthError`，中间件返回 401 `unauthorized`。规格只写了"由 U4 挂载"，没有发现这一点，所以页面既加载不出来，也无从选择身份。 | 在功能规格里写明静态资源的访问方式，并把它记为对 U4 的跨单元依赖。可行做法：让 U4 的进程内模式对非 `/chat`、`/invocations` 的 GET 静态路径放行（只在 `local_app --static` 时生效，部署模式不放行），`/chat` 仍然必须带身份头。同时补一条验收：不带身份头 GET `/` 返回 200，不带身份头 POST `/chat` 仍返回 401。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u6-demo-web/functional-design/frontend-components.md > 文件（catalog.js）和 functional-spec.md > BR1.1、BR1.2 | `catalog.js` 是手写的硬编码清单，来源写成"U2 夹具"，但没有任何机制保证和 `src/autocs_tools/data/cs_ops_v1.json` 一致。夹具里现有 5 个身份（OW-A1、OW-A2、CS-A、SA-A、OW-B1）和 5 辆车（V-A01、V-A02、V-A04、V-A03、V-B01，含车主和车型）。夹具一改，页面就会请求不存在的身份（401）或漏掉车辆。规格还说要显示"角色和租户"，但没说这些值怎么与夹具对齐。 | 规格里增加一条漂移检查：用一个 Python 测试读取夹具的 `actors` 和 `vehicles`，与 `catalog.js` 的内容逐项比对（身份 id、角色、租户、vehicle_ref、车型）。或者改成由脚本从夹具生成 `catalog.js`，并写明生成命令和校验方式。 | New |
| R-03 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u6-demo-web/functional-design/functional-spec.md > 页面规则（BR5.2、BR5.3、BR2.2）和 frontend-components.md | 没有说明这个无构建、无框架的静态页如何验证。BR5.2（不用 localStorage、sessionStorage、cookie）、BR5.3（不用 innerHTML）、BR5.1（代码里没有预约接口调用）、BR2.2（2000 字符校验）和 BR4.1（错误码显示）都是只能靠代码或浏览器行为确认的约束，规格没有给出测试办法。结果代码生成阶段要么没有测试，要么临时引入测试框架。 | 增加"可测性"小节：约定 `app.js` 把纯逻辑（请求体构造、错误码映射、2000 字符校验、状态到样式的映射）放进可单独调用的函数，用 Node 自带的 `node --test` 或 Python 侧的测试覆盖；用静态扫描测试断言页面文件中不出现 `innerHTML`、`localStorage`、`sessionStorage`、`document.cookie`、`appointment` 和 `/appointment` 等字样；另用 Starlette 的 TestClient 做一次挂载冒烟测试（见上面 Critical 修复后，GET `/` 为 200，POST `/chat` 的 200、400、401、413 路径）。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u6-demo-web/functional-design/functional-spec.md > BR4.1 | 错误处理只写"显示状态码和 error 字段"。真实契约里有 400（`invalid_json`、`invalid_body`、`invalid_message`、`invalid_session_id`、`invalid_selected_vehicle`）、413 `message_too_long`、401 `unauthorized`。没有说明：响应体不是 JSON 时（例如静态服务的 404 或代理错误页）`res.json()` 会抛异常，页面应显示什么；出错后用户的这条消息是否保留在聊天区、输入框是否恢复可用。另外 JS 的 `length` 按 UTF-16 单元计数，后端按字符数计数，含表情的消息在页面上会被提前拦下。 | 补充：非 JSON 响应按"状态码加通用提示"显示；出错后恢复输入并保留文本；字符数用 `Array.from(text).length` 与后端一致；401 单独给一句"身份未登记或缺失"。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u6-demo-web/functional-design/functional-spec.md > BR3.4、frontend-components.md > TracePanel | 真实 `TraceEvent.masked_args` 是对象（`dict[str, Any]`），规格要求"用 textContent 写入"但没说对象怎么变成文本；`tenant_ref`、`role`、`redline_hit`、`redline_pass`、`rule_version` 等字段是否显示也没有定义，"等"字留给实现者猜。 | 写明 `masked_args` 用 `JSON.stringify` 后以 textContent 显示，并列出 trace 要显示的全部字段（或明确说"所有字段按键值对显示，缺失不显示"）。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u6-demo-web/functional-design/functional-spec.md > BR1.3 和 实体关系 | 演示流程细节有空缺。(1) 切换身份时车辆选择是否重置为"未选择"没有写，保留的话 OW-A2 会带着 OW-A1 的车辆发出请求，容易被误当成缺陷（虽然这正是越权演示场景，应明确写成是有意保留还是重置）。(2) 详情面板只显示"最近一次响应"，红线两轮演示（第一轮追问、第二轮补全）看不到上一轮的 result 和 trace，无法对比。(3) `needs_input` 时页面自己追加"请补充信息"，与"页面不做任何判定、只显示后端返回值"的边界有冲突。 | 明确切换身份时车辆回到"未选择"；聊天区每条系统答复可点击，切换详情面板到对应那一轮；删除页面自加提示，直接显示 `reply` 和 `result.reason`。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u6-demo-web/functional-design/traceability.json > coverage | 追溯文件只有 FR11.3 一行，目标是整个 `functional-spec.md`，没有指向具体的规则 id。FR11.3 包含身份切换、车辆切换、reply、result、citations、工单回执、trace、无预约按钮几项，规格里 BR1.1 到 BR5.3 与它们的对应关系只在 `source: FR11.3` 里间接体现，复核时无法确认逐项覆盖。 | 把 `target` 写成具体的规则 id（例如 `BR1.1, BR1.2, BR1.3, BR2.1, BR3.1, BR3.2, BR3.3, BR3.4, BR5.1`），并在规格里说明各项对应关系；隐私与安全约束（BR5.2、BR5.3）若不对应上游 id，放入 `reverse` 并写明是技术约束。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 与真实 U4 契约核对（api.py、auth.py、local_app.py、models.py） | 请求体字段 session_id、message、selected_vehicle 与 `_parse_body` 一致；响应 5 个字段与 `TurnResult` 一致；`/chat` Route 先于根挂载匹配，POST `/chat` 不受静态挂载影响；静态路径被 `AuthMiddleware` 拦成 401 | 契约本身可用，唯一阻断点是静态文件的认证（Critical） |
| 与夹具核对（cs_ops_v1.json） | 5 个身份、5 辆车，规格列出的身份名称一致；车辆未按身份过滤的设计与越权演示一致 | 当前一致，但没有防漂移机制（Major） |
| FR11.3 覆盖 | 五个身份、车辆切换、reply、result、citations、工单回执、trace 均有对应规则；无预约确认按钮（BR5.1） | 覆盖完整；覆盖项的可验证性见 Major 与 Minor |
| 隐私与不可信文本渲染 | BR5.2（不存浏览器）、BR5.3（textContent）、BR3.4（只显示后端脱敏 trace）设计正确 | 设计合理；缺测试手段（Major） |

### Summary

规格的 U4 请求、响应契约和 FR11.3 覆盖都对得上，隐私和文本渲染的设计也正确。阻断点是静态页面会被 U4 的 `AuthMiddleware` 以 401 拦下，需要先在规格里写明并和 U4 约定放行方式。另外需要补上目录与夹具的漂移检查和静态页的测试办法。本次评审为参考性质，结论供审批时权衡。
