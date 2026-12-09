# 代码生成计划：u2-web-chat-ui

## Summary

- Builds: 模拟车主 App 的网页聊天界面：身份与车辆选择、开始或切换会话、发送消息、展示回复、风险等级、引用条款和工单号
- Touches: 新建 `web/index.html`、`web/app.js`、`web/style.css`；新建 `backend/tests/test_web_ui.py`；不改动 U1 的代码，也不改动仓库里已有的文件
- Tests: 约 12 个 pytest 测试（`web/` 静态检查、体积、托管、目录穿越、页面与后端接口约定），不引入前端测试框架；界面的交互行为按人工验证清单核对

依据：`construction/u2-web-chat-ui/functional-design/`（functional-spec.md 的 WF1 至 WF4、界面状态、回合结果展示；frontend-components.md 的组件与文件）、`construction/u2-web-chat-ui/nfr-requirements/`（NFR1.1、NFR3.1 至 NFR3.5、NFR4.1、NFR6.1、NFR7.1 至 NFR7.5、tech-stack-decisions.md）、`construction/u2-web-chat-ui/infrastructure-design/`（infrastructure-specification.md、cicd-pipeline.md 的静态检查项和托管检查）、`inception/units-generation/unit-of-work.md`、`inception/requirements-analysis/requirements.md`。本次没有 stories.md，计划步骤按 FR / NFR 编号追溯；U2 没有 BR 编号的业务规则。

Testing Contract：方法 test-after（org 默认），顺序为"每个可测层先实现、再写并运行该层测试"；测试策略 Minimal（每条需求至少一个可验证测试）；fde-day1 不额外加覆盖率下限，已有的 190 个 U1 测试保持通过。本单元没有数据模型、数据访问和业务逻辑层，只有"前端行为"一层。

## 代码布局

```
web/
  index.html     页面骨架，引用 /static/style.css 与 /static/app.js
  app.js         页面状态、四个区块的渲染、ApiClient
  style.css      布局与风险颜色
backend/tests/
  test_web_ui.py U2 的静态检查与托管测试
```

U1 已经在 `/` 和 `/static/` 托管 `web/` 目录（`backend/cs_backend/app.py`），U2 不改 U1 的任何代码。

## 步骤

### 第一部分：骨架与测试运行器

- [x] **Step 1：页面骨架**（`frontend-components.md` 文件一节；NFR3.3、NFR6.1）
  - 新建 `web/index.html`：声明 `lang="zh-CN"`，引用 `/static/style.css` 与 `/static/app.js`；放四个区块的容器（身份选择区、会话信息栏、消息列表、输入区）；不含任何内联脚本、内联事件属性和外部资源。
  - 交互元素加 `data-testid`：`identity-select`、`vehicle-select`、`start-session`、`retry-identities`、`session-banner`、`message-list`、`message-input`、`char-count`、`send-button`。
- [x] **Step 2：测试运行器就绪**
  - 沿用 U1 已经配置好的 pytest（`backend/pyproject.toml`）；本单元不新增测试框架或前端工具。
  - 本单元的运行命令是 `python -m pytest backend/tests/test_web_ui.py -q`，只运行 U2 的测试文件，记录在 `unit-test-instructions.md`。

### 第二部分：前端行为

- [x] **Step 3：样式**（`functional-spec.md` 回合结果展示；NFR1.1）
  - 新建 `web/style.css`：单列布局；用户气泡与客服气泡区分；风险等级标签颜色（`RED` 红、`YELLOW` 黄、`GREEN` 绿）；顶部安全提示条的醒目样式；"未送达""结果未知"标记样式；不使用外部字体、图片和 `@import`。
- [x] **Step 4：接口模块与页面状态（实现）**（FR6.2；WF1 至 WF3；NFR3.1、NFR3.3、NFR3.4、NFR7.1、NFR7.2）
  - 新建 `web/app.js`，浏览器原生 JavaScript，不使用模块打包。
  - ApiClient：`listIdentities()`、`login(actorId, vehicleRef)`（10 秒超时）、`sendTurn(sessionId, message)`（30 秒超时）；用 `fetch` 和 `AbortController`；只请求同源相对路径 `/api/demo/identities`、`/api/demo/login`、`/api/turn`；返回"成功数据 / 错误（状态码、`error.code`、`error.message`）/ 网络异常 / 超时"四种结果之一，不向外抛出。
  - 页面状态：`phase` 七个状态、`identities`、`selectedActor`、`selectedVehicle`、`sessionId`（只放内存，不使用任何浏览器存储）、`sessionGen`、`messages`。
  - WF1：加载身份列表，404 或网络失败时进入 `DEMO_UNAVAILABLE`，两种情况显示不同提示（404 显示"演示登录未开启：请以演示模式或测试模式启动后端"；网络失败显示"无法连接后端，请确认服务已启动后重试"），提供重试。
  - WF2、WF3：身份与车辆选择联动，开始会话，失败提示（含无 `error.message` 和网络失败的替代文字）；切换身份或车辆时丢弃旧会话、清空对话、`sessionGen` 加一；"开始会话"按钮在 `READY` / `SENDING` 下只有选择与当前会话不同时可用。
- [x] **Step 5：消息发送与结果展示（实现）**（FR6.2；WF4、回合结果展示；NFR1.1、NFR3.2、NFR3.4、NFR4.1、NFR7.3、NFR7.5）
  - 输入校验：发送去掉首尾空白后的文本；为空不发送；超过 2000 个 Unicode 码点（用 `Array.from(text).length` 计数）提示并不发送；显示当前字数；回车发送，Shift+回车换行。
  - 发送：立即加入用户气泡并禁用发送按钮；请求正文只含 `session_id` 与 `message`；响应回来时核对 `sessionGen`，已变化就丢弃。
  - 失败处理：401 进入 `SESSION_EXPIRED`；400 及其他 4xx 标"未送达"、保留输入；5xx 与 30 秒超时都标"结果未知"、提示可能已被处理、清空输入框、之后到达的响应丢弃；请求没发出（网络异常）标"未送达"、保留输入。
  - 展示：客服气泡按 `functional-spec.md` 的回合结果展示表渲染，包括状态、风险等级、`safety_interrupt` 提示条、原因码、引用、工单号与队列与"已升级"、车况时间；状态、风险等级、队列用取值到中文标签的对照表，未知取值原样显示；所有文本只用 `textContent` 或 `createTextNode` 插入，不使用任何解析 HTML 的写法；`reply` 保留换行；`trace` 不展示。
  - 不请求 `/api/test/*`，不加载外部资源。

### 第三部分：测试

- [x] **Step 6：前端行为的测试（写并运行）**（NFR3.1、NFR3.2、NFR3.3、NFR6.1、NFR7.4；托管检查；`cicd-pipeline.md` 步骤 1 与步骤 2）
  - 新建 `backend/tests/test_web_ui.py`，约 12 个测试：
    - 静态检查（读取 `web/` 下 `.html`、`.js`、`.css`）：没有 `localStorage`、`sessionStorage`、`document.cookie`；没有 `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`eval`；没有 `/api/test`；没有作为 `src`、`href`、`fetch` 目标或 `@import`、`url()` 参数的外部地址（`xmlns` 与注释里的 `http://www.w3.org/` 放行）；没有 AWS 密钥模式（沿用 U1 密钥扫描的三个模式）。
    - 体积：三个文件字节数合计不超过 102400。
    - 接口约定：`app.js` 中出现的 `/api/` 路径恰好是三个允许的路径；请求正文构造里只有 `session_id` 与 `message`；状态、风险等级、队列的中文对照表覆盖 `completed`、`needs_input`、`blocked`、`unavailable`、`awaiting_confirmation`，`RED`、`YELLOW`、`GREEN`，`roadside_priority`、`roadside_standard`、`service_desk`。
    - 页面结构：`index.html` 含上面列出的全部 `data-testid`，引用 `/static/app.js` 与 `/static/style.css`，没有内联脚本。
    - 托管：用 FastAPI TestClient 请求 `/`、`/static/app.js`、`/static/style.css` 返回 200 和内容；用百分号编码路径 `/static/..%2f..%2fREADME.md` 请求返回 404；直接调用 `_safe_static_path`，传入 `../` 开头的路径返回空。
  - 运行 `python -m pytest backend/tests/test_web_ui.py -q`，全部通过。

### 第四部分：配置、文档与全量验证

- [x] **Step 7：人工验证清单与说明**（`performance-requirements.md`、`security-requirements.md` 中标注"人工验证"的条目）
  - 在 `unit-test-instructions.md` 写人工验证清单（加载时间、30 秒与 10 秒超时、防重复提交、风险等级与安全提示显示、网络面板中回合请求正文只有两个字段、刷新后需重新开始会话、FR6.2 的 CORE-01 验收演示）。
  - 不改仓库已有的 README。启动与访问方式写在 `code-summary.md`。
- [x] **Step 8：全量检查与追溯**
  - 运行本地检查脚本 `pwsh -NoProfile -File backend/scripts/check.ps1`：U1 原有 190 个测试加上 U2 的测试全部通过，格式与 lint 通过（`ruff` 会检查新增的测试文件）。
  - 写 `code-summary.md`、`source-manifest.json`、`traceability.json`：FR6.2 与 NFR3.x、NFR1.1、NFR4.1、NFR6.1、NFR7.x 各指向对应文件。

## 假设

无。本计划没有新增数据模型、字段或表。

## 追溯

| 要求 | 计划步骤 | 落点 |
|---|---|---|
| FR6.2（选择身份与车辆，显示回复、风险等级、引用、工单号） | Step 1、4、5 | `web/index.html`、`web/app.js` |
| NFR1.1 原样显示风险等级与安全提示 | Step 3、5 | `web/style.css`、`web/app.js` |
| NFR3.1 不使用浏览器存储 | Step 4、6 | `web/app.js`、`backend/tests/test_web_ui.py` |
| NFR3.2 只用文本节点 | Step 5、6 | `web/app.js`、`backend/tests/test_web_ui.py` |
| NFR3.3 只请求三个同源接口 | Step 1、4、6 | `web/index.html`、`web/app.js`、`backend/tests/test_web_ui.py` |
| NFR3.4 回合请求只带两个字段 | Step 4、5、6 | `web/app.js`、`backend/tests/test_web_ui.py` |
| NFR3.5 只显示 U1 返回的车辆字段 | Step 4 | `web/app.js` |
| NFR4.1 车况时间原样显示 | Step 5 | `web/app.js` |
| NFR6.1 前端没有密钥 | Step 6 | `backend/tests/test_web_ui.py` |
| NFR7.1、NFR7.2 超时 | Step 4 | `web/app.js` |
| NFR7.3 发送后即时反馈 | Step 5 | `web/app.js` |
| NFR7.4 加载与体积 | Step 6、7 | `backend/tests/test_web_ui.py`、人工清单 |
| NFR7.5 对话渲染 | Step 5、7 | `web/app.js`、人工清单 |

## Testing Contract

```json
{
  "version": 1,
  "methodology": "test-after",
  "source": "org",
  "ordering": "implement each applicable testable layer, then write and run that layer's tests.",
  "scope": "fde-day1",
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
  "input_sha256": "sha256:419636040e9940d8ae07311fc61a718ce2f14cf9afae1ab14985bbe7178260ba",
  "contract_sha256": "sha256:8ed673d74f2568bbadfa4eb43a74b8d07c816f4d6c50aae1fa909722e2d72fa2"
}
```
