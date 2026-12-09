# 安全需求：U6 u6-demo-web

依据：`inception/requirements-analysis/requirements.md`（NFR3、NFR4、NFR5、NFR6）、`construction/u6-demo-web/functional-design/functional-spec.md`。

演示页只在本地进程内模式使用，身份由页面选择，是测试上下文，不是真实登录。下面的要求限制它不会被误用、不会泄露信息。

| 编号 | 需求 | 来源 | 验证方式 |
|---|---|---|---|
| NFR3.1 | 页面只显示后端返回的脱敏内容（reply、result、trace），不把输入原话写进日志或存储：页面不使用任何浏览器存储和控制台输出。这是页面自己的隐私约束，对应上游 NFR3 的“答复、trace、日志中不出现手机号、精确位置、完整 VIN”；页面不检测内容本身，内容的脱敏由 U4 保证，U5 评测器验证 | NFR3，BR3.4，BR5.2 | 扫描（见 NFR3.3 的扫描方法）：没有 `localStorage`、`sessionStorage`、`indexedDB`、`document.cookie`、任何 `console.` 调用 |
| NFR3.2 | 后端返回的所有文本都按文本节点写入。渲染拆成两层：纯函数把响应整理成“展示数据”（只含字符串和数字），再由唯一的写入函数 `writeText(node, text)` 通过 `textContent` 写入；页面不使用 `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`eval`、`new Function` | NFR3，BR5.3 | 单元测试：用最小的 document 桩（`createElement`、`appendChild`、`textContent` 记录）渲染含 `<script>` 和 `<img onerror>` 的 reply，桩只收到文本写入；扫描见 NFR3.3 |
| NFR3.3 | 页面带内容安全策略：`index.html` 的 meta 标签设置 `default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'`，不允许内联脚本和外部资源。静态扫描作为补充：先去掉注释，再按词边界检查禁用标识符（上面列出的存储、控制台、`XMLHttpRequest`、`sendBeacon`、`WebSocket`、`eval`、`Function(`、`innerHTML` 等）；扫描只作回归保护，不作为唯一防线 | NFR3，NFR5 | 测试：index.html 含该 CSP；对 app.js、catalog.js 去注释后扫描无命中；扫描函数自身有正例和反例测试（含 `window["local"+"Storage"]` 这类写法被 CSP 和代码审查覆盖，列入已知限制） |
| NFR4.1 | 身份只通过请求头 `X-Autocs-Actor` 传给后端，请求体中没有 tenant、role、actor_id；页面不判断权限，权限判断全部在后端 | NFR4，BR1.1 | `node --test`：构造请求的函数输出的请求体不含这三个字段 |
| NFR4.2 | 页面只在本地进程内模式使用：静态文件由 U4 的 `local_app --static` 挂载，只监听 127.0.0.1。本地静态模式下，U4 的登录中间件只对“GET 或 HEAD、路径解析后落在静态目录内、且对应一个存在的文件（含 `/` 对应 index.html）”的请求放行；`/chat`、`/invocations` 以及其他所有路径仍要求身份头，GET `/chat` 也不放行；路径中含 `..` 或解析到静态目录之外时返回 404。`--static` 指向的目录必须只含 `.html`、`.css`、`.js` 文件（启动时检查，含其他类型时拒绝启动）。部署入口不挂载静态文件，也没有这个放行 | NFR4，NFR5 | U4 一侧的测试：静态 GET 无身份头返回 200；GET 和 POST `/chat`、`/invocations` 无身份头都是 401；`/../` 和编码后的穿越路径返回 404；静态目录含 `.py` 文件时拒绝启动；部署模式下静态路径不存在 |
| NFR4.3 | 页面请求地址用相对路径（`/chat`），不写死主机名，也不提供“连接到其他服务器”的设置；CSP 的 `connect-src 'self'` 在浏览器端强制这一点 | NFR4，NFR5 | 测试：app.js 中 `fetch` 的目标只有 `/chat`；CSP 存在；去注释后没有以 `http://` 或 `https://` 开头的字符串字面量（SVG 命名空间等需要时在测试里列白名单） |
| NFR5.1 | 页面没有预约确认按钮，没有调用预约、支付、对外消息或远程控车相关接口的代码；页面只调用 `/chat`；页面中不使用 `window.confirm` 之外的任何“确认”类按钮文案 | NFR5，BR5.1 | 测试：index.html 中没有文案含“确认预约”“预约确认”的元素；app.js 去注释后没有 `appointment`、`payment`、`prepare_appointment` 标识符；`fetch` 目标只有 `/chat` |
| NFR5.2 | 消息长度上限 2000 字符，按 Unicode 码点计数，发送前在页面检查，与后端一致 | NFR5，BR2.2 | `node --test`：2000 个汉字通过，2001 个拒绝；含代理对字符的消息按码点计数 |
| NFR6.1 | 页面显示的 trace 是后端已经脱敏的内容，页面不增加请求头、令牌或身份信息的显示 | NFR6，BR3.4 | `node --test`：trace 渲染函数只输出响应里的字段 |
| NFR6.2 | 错误提示只显示状态码和后端的 error 字段，不显示后端原始文本或堆栈 | NFR6，BR4.1，BR4.2 | `node --test`：构造含敏感文本的错误响应，页面文案只含错误码 |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u6-demo-web/functional-design/functional-spec.md`
