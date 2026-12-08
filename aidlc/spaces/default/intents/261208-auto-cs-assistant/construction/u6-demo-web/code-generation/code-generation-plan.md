# 代码生成计划：U6 u6-demo-web

## Summary

- Builds: 网页聊天演示页（`web/demo/` 下的 `index.html`、`app.css`、`app.js`、`catalog.js`，不使用框架和构建工具），以及 U4 本地入口为放行静态文件所做的最小改动（`auth.py`、`local_app.py`、`api.py`）
- Touches: `web/demo/`（新建）、`tests/u6_demo_web/`（新建，含 `js/`）、`src/autocs_conversation/auth.py`、`src/autocs_conversation/local_app.py`、`tests/u4_conversation/test_api.py`（补充静态放行的测试）
- Tests: 约 40 个测试：Python（挂载、扫描、目录一致性）和 `node --test`（页面逻辑和渲染，用 document 桩和 fetch 桩）；不新增第三方依赖，不读取黄金数据集

## 依据

- 功能设计：`construction/u6-demo-web/functional-design/functional-spec.md`（BR1.1 至 BR6.2、对 U4 的跨单元依赖）、`frontend-components.md`（组件）
- NFR 需求：`construction/u6-demo-web/nfr-requirements/`（performance、security、tech-stack-decisions）
- 基础设施：`construction/u6-demo-web/infrastructure-design/`（没有基础设施；流水线阶段）
- 单元定义：`inception/units-generation/unit-of-work.md`（U6）；需求：FR11.3
- 依赖的已构建单元：U4 `autocs_conversation`（`api.py` 的 `/chat` 契约、`auth.py` 的 `AuthMiddleware` 和 `HeaderAuthenticator`、`local_app.py` 的静态挂载）；U2 夹具 `cs_ops_v1.json`（身份和车辆）
- Testing Contract：test-after，Minimal，express

## 本计划对评审问题的处理

| 评审问题 | 处理 |
|---|---|
| 页面按现有 U4 代码打不开：中间件把静态文件请求也拦成 401 | Step 7 对 U4 做最小改动：`AuthMiddleware` 增加可选的静态放行规则，只放行“GET 或 HEAD、路径解析后落在静态目录内且是已存在文件（含 `/` 对应 index.html）”的请求；GET `/chat`、`/invocations` 和其他路径仍要求身份头；穿越路径返回 404；静态目录只能含 `.html`、`.css`、`.js`，否则拒绝启动。只有 `local_app --static` 启用，部署入口不挂载 |
| catalog.js 防漂移 | Python 测试读取 `catalog.js` 和夹具，比较身份编号、角色、租户、车辆引用和车型 |
| 静态页验证办法 | 页面逻辑拆成纯函数加单一的 `writeText`，用 `node --test` 加 document 桩测试；Python 侧做去注释后的标识符扫描、CSP 检查、挂载冒烟 |
| 没有 Node 时测试落空 | `test_js.py` 无 Node 时跳过并写明“页面逻辑未验证”；流水线要求 Node |
| 渲染文本安全 | 只用 `textContent`；index.html 带 CSP meta（`default-src 'self'` 等） |
| 错误显示、trace 展示细节、详情切换、身份切换重置车辆 | 按 functional-spec.md 的 BR1.4、BR3.5、BR4.2 实现 |

## 实现步骤

- [ ] **Step 1：项目结构与配置**
  - 新建 `web/demo/index.html`：页面骨架（顶栏：IdentityPicker、VehiclePicker、新会话按钮；聊天区；输入区；详情面板），包含 CSP meta：`default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'`；只引用 `app.css`、`catalog.js`、`app.js`（相对路径，没有内联脚本和内联样式）。
  - 新建 `web/demo/catalog.js`：五个身份（OW-A1、OW-A2、CS-A、SA-A、OW-B1，含角色和租户）和夹具中全部车辆（V-A01、V-A02、V-A03、V-A04、V-B01，含车型），内容取自 U2 `cs_ops_v1.json`。
  - 不修改 `pyproject.toml` 的包列表（页面不进入 wheel）。
- [ ] **Step 2：测试运行器**
  - 新建 `tests/u6_demo_web/__init__.py` 和 `conftest.py`（静态目录路径、夹具加载、最小的 document 桩和 fetch 桩的 JS 辅助文件 `js/helpers.js`）。
  - 测试命令：`python -m pytest tests/u6_demo_web -q` 和 `node --test tests/u6_demo_web/js/`。
- [ ] **Step 3：页面逻辑（实现）**
  - `web/demo/app.js` 前半部分是纯函数，末尾以 `if (typeof module !== "undefined") module.exports = {...}` 导出：
    - `buildRequest(state, text)`：返回 `{ headers: {"X-Autocs-Actor": ...}, body: {session_id, message, selected_vehicle} }`，请求体不含 tenant、role、actor_id（BR1.1、NFR4.1）。
    - `countChars(text)`：按 Unicode 码点计数（`Array.from`）；`checkMessage(text)`：空白消息、超过 2000 字符的判断（BR2.2、NFR5.2）。
    - `errorText(status, body)`：401 单独文案，其他只含状态码和 `error` 字段，响应不是 JSON 时只含状态码（BR4.1、BR4.2、NFR6.2）。
    - `newSession(state)`：新 session_id（`crypto.randomUUID` 不可用时用随机串）、清空记录；`switchIdentity(state, actorId)`：车辆重置为未选择并开始新会话（BR1.3、BR1.4）。
    - `toView(response)`：把响应整理成“展示数据”：status 样式、RED 标识、result 键值对（缺失字段不显示，不显示 null）、条款号列表、工单回执卡片（含 reused 文案，只写“已登记”）、trace 步骤行（masked_args 转紧凑 JSON 文本）（BR2.1、BR3.1 至 BR3.5）。
- [ ] **Step 4：页面逻辑（测试）**
  - `tests/u6_demo_web/js/logic.test.js`：
    1. buildRequest 的请求体没有 tenant、role、actor_id；身份只在请求头；未选车辆时 selected_vehicle 为 null。
    2. 2000 个汉字通过，2001 个拒绝；含代理对字符（表情符号）的消息按码点计数；空白消息拒绝。
    3. 401、413、400 和网络错误的文案只含状态码和 error 字段；含敏感文本的错误响应不泄露原文；非 JSON 响应只显示状态码。
    4. 切换身份后车辆重置、会话更换；只换车辆不换会话。
    5. toView：缺失字段不出现，没有 null；RED 回合带醒目标记；有 case_id 时有回执卡片，文案含“已登记”，不含“已到达”，reused 为真时有“已有工单，未重复登记”；masked_args 转成文本。
- [ ] **Step 5：渲染与交互（实现）**
  - `web/demo/app.js` 后半部分是浏览器绑定：
    - `writeText(node, text)` 是唯一写文本的函数，内部只用 `node.textContent = text`；所有渲染都经过它；整个文件不使用 `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`eval`、`new Function`、浏览器存储、`console.`。
    - `render(view, doc)`：向聊天区增量追加新的一轮（不重绘已有记录）；点击某条系统答复时详情面板切换为那一轮的响应（BR3.5）。
    - `send(state, doc, fetchFn)`：发送期间禁用输入并显示“处理中”，只发一次 `fetch("/chat", ...)`，第二次发送在处理中被忽略（NFR7.1）；成功后渲染，失败时在错误条显示 `errorText` 的结果。
    - `init()`：在 DOMContentLoaded 后创建选择器并绑定事件（只在浏览器里运行，`node` 引入时不运行）。
  - `web/demo/app.css`：布局（顶栏、聊天区、详情面板）、status 样式、RED 醒目色；只用系统字体，没有外部引用。
- [ ] **Step 6：渲染与交互（测试）**
  - `tests/u6_demo_web/js/render.test.js`（document 桩和 fetch 桩）：
    1. 含 `<script>alert(1)</script>` 和 `<img onerror=...>` 的 reply 渲染后，桩只记录到文本写入，没有 HTML 写入。
    2. 一次发送恰好调用一次 fetch，目标是 `/chat`；处理中第二次发送被忽略；失败后输入恢复可用。
    3. 聊天记录已有 200 条时再渲染一次响应，document 桩的写入次数不超过 `50 + 新响应的字段数`。
    4. 点击较早的答复，详情面板切换为那一轮；trace 渲染只含响应里的字段，不含请求头或身份头。
    5. 预约相关：页面渲染的控件里没有预约确认按钮（桩记录的 createElement 里没有对应控件）。
  - `tests/u6_demo_web/test_js.py`：有 Node 时运行 `node --test tests/u6_demo_web/js/` 并断言退出码为 0；没有 Node 时 `pytest.skip("页面逻辑未验证：没有 Node")`。
- [ ] **Step 7：U4 静态放行（实现）**
  - 修改 `src/autocs_conversation/auth.py`：`AuthMiddleware` 增加可选参数 `public_check: Callable[[Scope], bool] | None`，`/ping` 仍在 `PUBLIC_PATHS` 中；`public_check` 返回真时放行，返回假时仍走认证。
  - 修改 `src/autocs_conversation/local_app.py`：`--static` 的目录先做检查（必须存在、是目录、只含 `.html`、`.css`、`.js`，否则 `SystemExit` 并说明）；构造静态放行规则：方法为 GET 或 HEAD，路径用 `posixpath.normpath` 规整并拒绝含 `..`，解析后必须落在静态目录内并对应已存在的文件（`/` 对应 `index.html`）；`/chat`、`/invocations` 不在规则内。把规则交给 `create_app`，由其传给 `AuthMiddleware`。
  - 修改 `src/autocs_conversation/api.py`：`create_app` 增加可选参数 `public_check` 并传给 `AuthMiddleware`；其余不变。部署入口不传。
  - 穿越路径（含编码后的 `..`）返回 404，不泄露目录结构。
- [ ] **Step 8：U4 静态放行与挂载（测试）**
  - `tests/u6_demo_web/test_mount.py`（Starlette TestClient，U4 规则化模型桩）：
    1. 无身份头 GET `/`、`/app.js`、`/app.css`、`/catalog.js` 返回 200，内容类型正确。
    2. 无身份头 GET 和 POST `/chat`、`/invocations` 返回 401；带身份头 POST `/chat` 返回 5 个字段。
    3. `/../`、`/%2e%2e/`、`/app.js/../../pyproject.toml` 返回 404 或 401，不返回文件内容。
    4. 静态目录含 `.py` 文件时 `build_local_app` 拒绝启动。
    5. 不传 `--static` 时 GET `/` 返回 401（没有放行）；部署入口（`create_app(mode="deployed")` 且无 public_check）无静态路径。
  - 在 `tests/u4_conversation/test_api.py` 补一个回归：`create_app` 不传 `public_check` 时行为与改动前完全相同。
- [ ] **Step 9：静态检查测试**
  - `tests/u6_demo_web/test_static.py`：
    1. index.html 含 CSP meta，包含 `default-src 'self'` 和 `connect-src 'self'`；没有内联 `<script>` 内容和 `style=`。
    2. 去掉注释后，app.js 和 catalog.js 不含禁用标识符（`localStorage`、`sessionStorage`、`indexedDB`、`document.cookie`、`console.`、`innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`eval`、`new Function`、`XMLHttpRequest`、`sendBeacon`、`WebSocket`、`appointment`、`payment`、`prepare_appointment`）；扫描函数自己的正反例（注释里出现不算，代码里出现算）。
    3. `fetch` 的目标只有 `/chat`；没有以 `http://` 或 `https://` 开头的字符串字面量。
    4. index.html 中没有文案含“确认预约”“预约确认”。
    5. `web/demo` 只含 `.html`、`.css`、`.js`，文件大小合计不超过 200 KB。
  - `tests/u6_demo_web/test_catalog.py`：catalog.js 的身份和车辆与 `cs_ops_v1.json` 一致（编号、角色、租户、车型）。
  - 运行 `python -m pytest tests/u6_demo_web -q`、`node --test tests/u6_demo_web/js/`、`python -m ruff check tests/u6_demo_web src/autocs_conversation`、`python -m mypy src/autocs_conversation`，以及全量 `python -m pytest -q`，确认 U1 至 U5 的测试仍然通过。
- [ ] **Step 10：真实运行核对**
  - 用 `python -m autocs_conversation.local_app --static web/demo --stub-model --port 8765` 在后台启动，用 HTTP 请求核对：GET `/` 返回 200，POST `/chat` 带身份头的往返正常；核对完成后停止进程。没有浏览器，所以页面的点击交互由 `node --test` 的桩测试覆盖，浏览器里的实际演示由使用者手动验证。
- [ ] **Step 11：构建配置**
  - 页面没有构建步骤，也不部署。确认 `pyproject.toml` 的包列表没有包含 `web`；wheel 里不会出现页面文件（用 `python -m pip wheel . --no-deps` 的结果或包列表检查确认，不写入 wheel 以外的位置）。
- [ ] **Step 12：文档与追溯**
  - `app.js` 和 `catalog.js` 的文件头注释写明它实现的 BR、FR 和 NFR 编号；在 `local_app.py` 的 docstring 中补充静态放行规则对应的 NFR4.2。
  - 编写 code-summary.md 和 traceability.json。

## 不在本单元内

- 部署页面、正式的车主前端、Cognito 登录：不在范围内（需求“不在范围内”）。
- 浏览器自动化测试：本期用 `node --test` 加桩替代。
- 预约确认按钮：本期不做（FR11.3）。

## Assumptions

- 本机有 Node（v26），流水线需要 Node 18 或更高版本；没有 Node 的环境里页面逻辑测试会被跳过并标注。
- U4 的改动只增加可选参数，不改变没有传入时的行为，由回归测试保证。
- 页面中的车辆清单列出夹具里全部车辆，不按身份过滤，用于演示越权访问。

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
