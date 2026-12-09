# 功能规格：U6 u6-demo-web

依据：`inception/units-generation/unit-of-work.md`（U6）、`inception/units-generation/unit-of-work-story-map.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/requirements-analysis/requirements.md`（FR11.3）、`inception/domain-design/components.md`（DemoWebUI）。组件见 `frontend-components.md`。

本单元覆盖需求 FR11.3：网页聊天演示页能切换登录身份（OW-A1、OW-A2、CS-A、SA-A、OW-B1）和当前车辆，显示每轮的 reply、result、citations、工单回执和 trace；这次不包含预约确认按钮。

## 边界

- 只交付静态文件。页面由 U4 的 `local_app --static <目录>` 挂载，只在本地进程内模式下提供；部署后的 AgentCore Runtime 不托管页面。
- 页面调用同源的 `POST /chat`。请求头 `X-Autocs-Actor` 携带所选身份（U4 的进程内登录中间件按它生成 ActorContext），请求体为 `session_id`、`message`、`selected_vehicle`（可空）。
- 部署模式拒绝这种测试上下文（BR1.1 对应 U4 的规则），页面不尝试连接部署地址。
- 页面不做任何判定：风险等级、状态和条款号都显示后端返回的值，不在前端计算或补全。

## 对 U4 的跨单元依赖

U4 现有的登录中间件包着整个应用，只放行 `/ping`。浏览器加载 `/`、`app.js`、`app.css`、`catalog.js` 时不带 `X-Autocs-Actor`，会全部返回 401。所以页面能工作，要求 U4 的本地入口做一处小改动：

- 本地静态模式（`local_app --static`）下，对静态文件路径的 GET 请求放行（不要求身份头）；`/chat` 和 `/invocations` 仍然要求身份头。
- 这个放行只在 `mode=inprocess` 且指定了 `--static` 时生效；部署入口 `deployed_app` 不挂载静态文件，也没有这个放行。
- 这是对 U4 `auth.py` 和 `local_app.py` 的最小改动，在 U6 的代码生成阶段完成，并在 U4 一侧补测试：静态 GET 无身份头返回 200；`/chat` 无身份头仍返回 401；部署模式下静态路径不存在。

## 页面规则

```yaml
rules:
  - id: BR1.1
    statement: 页面提供五个登录身份的选择，选择结果通过请求头 X-Autocs-Actor 传给后端。
    category: constraint
    applies_to: IdentityPicker
    trigger: 发送消息
    logic: 身份取自 catalog.js；页面不在请求体中放 tenant、role 或 actor_id
    source: FR11.3
  - id: BR1.2
    statement: 页面提供当前车辆的选择，包括“未选择”；选择结果作为 selected_vehicle 发送，未选择时发送空值。
    category: constraint
    applies_to: VehiclePicker
    trigger: 发送消息
    logic: 车辆清单列出夹具中的全部车辆，不按身份过滤，以便演示越权访问（返回 NOT_ACCESSIBLE）和未选车辆（VEHICLE_REQUIRED）
    source: FR11.3
  - id: BR1.3
    statement: 切换身份或点击“新会话”时开始新会话。
    category: policy
    applies_to: SessionControls
    trigger: 切换身份、点击新会话
    logic: 生成新的 session_id（随机串），清空聊天记录和详情面板；只切换当前车辆时不换会话，让后端按 FR1.3 清空上一车辆的事实
    source: FR11.3
  - id: BR2.1
    statement: 每轮显示车主原话和系统 reply，并标注 status。
    category: policy
    applies_to: ChatLog
    trigger: 收到响应
    logic: reply 按纯文本显示（逐字，不解析为 HTML）；status 为 blocked 或 unavailable 时用提示色；result.risk_level 为 RED 时用醒目色
    source: FR11.3
  - id: BR2.2
    statement: 发送前做最小的输入检查。
    category: validation
    applies_to: MessageInput
    trigger: 点击发送
    logic: 空白消息不发送；超过 2000 字符时不发送并提示；发送期间禁用输入
    source: FR11.3
  - id: BR3.1
    statement: 显示 result 中全部已确定的字段。
    category: policy
    applies_to: ResultPanel
    trigger: 收到响应
    logic: 按键值表逐项显示；字段缺失不显示，也不显示 null；fetched_at 原样显示后端返回的字符串
    source: FR11.3
  - id: BR3.2
    statement: 显示 citations 的条款号列表。
    category: policy
    applies_to: CitationList
    trigger: 收到响应
    logic: 空列表显示“无”
    source: FR11.3
  - id: BR3.3
    statement: result 含 case_id 时显示工单回执卡片。
    category: policy
    applies_to: CaseReceiptCard
    trigger: 收到响应
    logic: 显示 case_id、queue、risk_level、escalated、reused；卡片文案为“已登记”，不出现“已到达”或到达时间；reused 为真时注明“已有工单，未重复登记”
    source: FR11.3
  - id: BR3.4
    statement: 显示后端返回的脱敏 trace。
    category: policy
    applies_to: TracePanel
    trigger: 收到响应
    logic: 按 seq 排序，逐步显示 step、route、result_code、latency_ms、tool、masked_args；页面只显示后端返回的内容，不补充请求头或令牌
    source: FR11.3
  - id: BR4.1
    statement: 请求失败时只显示错误码。
    category: policy
    applies_to: ErrorBanner
    trigger: 网络错误或非 200 响应
    logic: 显示状态码和后端 error 字段（例如 message_too_long）；网络错误显示“无法连接本地服务”；不显示后端的原始响应文本或堆栈
    source: FR11.3
  - id: BR4.2
    statement: 错误显示的细节。
    category: policy
    applies_to: ErrorBanner
    trigger: 非 200 响应或响应不是 JSON
    logic: 401 单独提示“身份无效，请重新选择身份”；响应不是 JSON 时显示状态码；消息长度按字符（Unicode 码点）计数，与后端一致，不按 UTF-16 单元
    source: FR11.3
  - id: BR3.5
    statement: 详情面板的展示细节。
    category: policy
    applies_to: ResultPanel, TracePanel
    trigger: 收到响应
    logic: masked_args 对象转成紧凑的 JSON 文本显示；trace 每一步显示 step、route、result_code、latency_ms、tool、masked_args、source、fetched_at、receipt_ref；聊天区里每条系统答复可以点击，右侧详情面板切换为那一轮的响应，这样红线两轮演示可以对照；页面不自己补充“请补充信息”之类的文字，status 为 needs_input 时只用提示色标注
    source: FR11.3
  - id: BR1.4
    statement: 切换身份时车辆重置为“未选择”。
    category: policy
    applies_to: IdentityPicker, VehiclePicker
    trigger: 切换身份
    logic: 重置车辆并开始新会话，避免带着上一个身份的车辆发出请求
    source: FR11.3
  - id: BR6.1
    statement: 登录身份和车辆清单来自夹具，并有测试防漂移。
    category: constraint
    applies_to: catalog.js
    trigger: 构建和测试
    logic: catalog.js 的内容与 U2 夹具 cs_ops_v1.json 的 actors 和 vehicles 一致；一个 Python 测试读取两者，比较身份编号、角色、租户和车辆引用，不一致时失败
    source: FR11.3
  - id: BR6.2
    statement: 页面逻辑可单独验证。
    category: constraint
    applies_to: app.js
    trigger: 测试
    logic: 纯逻辑（构造请求、消息长度检查、错误文案、把响应整理成展示数据）放在可单独调用的函数里，用 `node --test` 测试；没有 Node 时这部分测试跳过并在报告中说明；另有 Python 测试对静态文件做字符串扫描（没有 innerHTML、localStorage、sessionStorage、cookie、预约相关接口名），并用 Starlette TestClient 验证挂载冒烟
    source: FR11.3
  - id: BR5.1
    statement: 页面不包含预约确认功能。
    category: constraint
    applies_to: DemoWebUI
    trigger: 设计约束
    logic: 没有预约确认按钮，页面代码中没有调用预约相关接口；预约请求由后端按角色返回 ROLE_DENIED 或“本期未开放”，页面只显示该回复
    source: FR11.3
  - id: BR5.2
    statement: 页面不在浏览器中保存任何数据。
    category: policy
    applies_to: DemoWebUI
    trigger: 页面运行
    logic: 不使用 localStorage、sessionStorage 和 cookie；刷新页面即开始新会话；聊天记录只在页面内存中
    source: FR11.3
  - id: BR5.3
    statement: 页面所有文本按文本节点插入，不用 innerHTML。
    category: constraint
    applies_to: DemoWebUI
    trigger: 渲染
    logic: 后端返回的 reply、result、trace 都当作不可信文本，用 textContent 写入
    source: FR11.3
```

## 流程

```mermaid
sequenceDiagram
  participant U as 使用者
  participant P as 演示页
  participant A as local_app 的 /chat
  U->>P: 选择身份和车辆
  U->>P: 输入消息并发送
  P->>A: POST /chat 带身份头 session_id message selected_vehicle
  A-->>P: status result citations trace reply
  P->>P: 更新聊天区和详情面板
```

<!-- Text fallback: 使用者在页面选择身份和车辆，输入消息发送；页面带身份头向本地服务的 /chat 发 POST；服务返回 status、result、citations、trace、reply；页面据此更新聊天区和详情面板。 -->

## 状态显示对照

| status | 页面表现 |
|---|---|
| completed | 正常样式；RED 时用醒目色 |
| needs_input | 提示色，聊天区末尾提示“请补充信息” |
| blocked | 提示色，显示 reason |
| unavailable | 提示色，显示 reason |

## 实体关系

页面只有内存中的一份状态：当前身份、当前车辆、session_id、聊天记录和最近一次响应。没有持久化实体。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-story-map.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`
- U4 `src/autocs_conversation/api.py`、`src/autocs_conversation/auth.py`
