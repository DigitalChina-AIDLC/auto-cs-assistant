## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T00:00:00Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | web/demo/app.js > init 中 identity 的 change 处理函数和 send 函数 | 请求处理中（state.busy 为真）时，只禁用了输入框和发送按钮，身份、车辆下拉框和“新会话”按钮仍可操作。用户在请求未返回时切换身份，switchIdentity 会清空聊天区并换新 session_id，随后旧身份的响应返回，send 仍会调用 render，把旧身份（例如 OW-A1）的答复、result 和 trace 写进新身份（例如 OW-B1）刚清空的视图。这违反 BR1.3/BR1.4“切换身份即开始新会话、不带上一身份内容”，且在以租户隔离为卖点的演示里会误导观众。js 测试里没有覆盖“处理中切换身份”的用例。 | 处理中同时禁用身份、车辆下拉框和“新会话”按钮（setBusy 里处理），或在 send 发出请求时记下会话标识，响应返回后若 state.sessionId 已变化则丢弃响应；并补一个 node 测试：请求挂起时切换身份，响应返回后聊天区仍为空。 | New |
| R-02 | Minor | src/autocs_conversation/local_app.py > make_static_public_check | 放行函数本身不检查文件后缀，.html/.css/.js 的限制只在启动时由 check_static_dir 检查一次。服务运行期间若往静态目录里放入其他文件（例如 .env、.json），它们会被无身份头放行。测试 test_static_dir_has_only_allowed_files 只检查启动时的 web/demo。 | 在放行函数里同时要求 resolved.suffix.lower() 属于 STATIC_SUFFIXES，并补一个对应用例（目录里有 secret.txt 时放行函数返回 False）。 | New |
| R-03 | Minor | tests/u6_demo_web/test_static.py > test_traversal_and_unknown_paths_return_no_content；tests/u6_demo_web/test_mount.py > test_public_check_decides_on_raw_scope | 穿越路径的端到端用例经 httpx TestClient 发出，客户端会先规整 `..` 和 `%2e%2e`，请求大概率到不了服务端，只断言 401 或 404，实际验证力有限（code-summary 偏差 2 已承认）。直接对放行函数的原始 scope 测试覆盖了 `..`、反斜杠、`//`、尾部 `/`，但没有覆盖空字符、符号链接、单点段 `/./app.js`、`/chat` 大小写和 Windows 盘符路径（`/C:/...`）。当前实现按代码阅读是安全的（空字符、盘符都会被拒绝，符号链接经 resolve 后落在目录外会被拒绝），只是没有测试锁定。 | 补充原始 scope 用例：`x00`、`/./app.js`、`/C:/Windows/win.ini`、指向目录外文件的符号链接（不支持符号链接的平台上跳过）。 | New |
| R-04 | Minor | web/demo/index.html > meta Content-Security-Policy | CSP 本身足够严格（default-src 'self'、script-src 'self'、style-src 'self'、connect-src 'self'、base-uri 'none'、form-action 'none'、无内联脚本和样式），但通过 meta 标签提供，meta 不支持 frame-ancestors，也没有 X-Content-Type-Options 等响应头，页面可被他页嵌入。仅限本机 127.0.0.1 的演示页，风险低。 | 在 code-summary 的已知限制里写明，或让 StaticFiles 挂载处加响应头（frame-ancestors 'none'、nosniff）；本次不要求。 | New |
| R-05 | Minor | tests/u6_demo_web/test_static.py > FORBIDDEN 和 find_forbidden | 扫描函数区分大小写、不覆盖 setAttribute("onclick"…)、srcdoc、字符串拼接出的标识符（如 window["inner"+"HTML"]）和正则字面量；但它去注释、按词边界匹配、字符串内容也参与扫描（偏保守），自检用例覆盖了注释、词边界和字符串内的 `//`，作为防回归扫描是合格的。它不能证明“没有 HTML 汇点”，真正的保证来自 writeText 是唯一写文本的函数和 render.test.js 的行为测试。 | 可选：把 `setAttribute`、`srcdoc` 加入禁用清单。 | New |
| R-06 | Minor | web/demo/app.js > render 中 bubble 的 click 监听 | 回合切换只能用鼠标点击，答复气泡是 div，没有 tabindex、role 和键盘事件，键盘用户无法切换详情。FR11.3 和 BR3.5 没有要求键盘可达，仅为演示体验。 | 可选：给气泡加 tabindex=0、role="button" 和 Enter 键处理。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| python -m pytest tests/u6_demo_web -q | 41 passed | 全部通过；用例均有实质断言，未发现恒真断言 |
| node --test tests/u6_demo_web/js/ | 20 pass, 0 fail, 0 skipped | 页面逻辑和渲染行为通过 |
| python -m pytest -q | 358 passed | 全量通过，U4 回归用例 test_create_app_without_public_check_keeps_every_path_behind_login 有效（未传 public_check 时 /、/app.js 等均为 401） |

### Summary

页面与真实 /chat 契约一致：身份只放请求头，请求体只有 session_id、message、selected_vehicle；5 个身份和 5 辆车与 U2 夹具由 test_catalog 锁定；reply、result、citations、工单回执、trace 均有，且没有预约确认控件。所有文本只经 writeText 写入 textContent，无 HTML 汇点，也不使用浏览器存储，CSP 严格。U4 静态放行很窄：只放行 GET 和 HEAD、规整后路径等于原路径、落在静态目录内且已存在的文件，/chat 和 /invocations 排除在外，不传 public_check 时行为不变，deployed 模式没有静态路由；实现经阅读未发现穿越路径。需要在合入前关注的是处理中切换身份导致旧响应写入新视图的竞态（Major，单项不阻塞），其余为 Minor。code-summary 中 5 项偏差均可接受；traceability 的目标文件均存在且与内容相符；test_js 在没有 Node 时会跳过并写明“页面逻辑未验证”。
