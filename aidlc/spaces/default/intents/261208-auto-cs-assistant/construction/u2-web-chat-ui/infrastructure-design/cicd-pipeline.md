# 构建与检查流程：u2-web-chat-ui

依据：`construction/u2-web-chat-ui/nfr-requirements/tech-stack-decisions.md`（原生静态文件，无构建步骤，静态检查与人工验证）、`security-requirements.md`（NFR3.1、NFR3.2、NFR3.3、NFR6.1）、`performance-requirements.md`；U1 已有的本地检查脚本见 `construction/u1-cs-backend/infrastructure-design/cicd-pipeline.md`（不搭 CI 服务）。本阶段没有向你提问。

U2 没有构建、打包或部署步骤：`web/` 里的文件改完就是交付物，由 U1 在启动时托管。

## 检查步骤

U2 的检查并入 U1 已有的本地检查脚本（`backend/scripts/check.ps1`、`check.sh`），作为 pytest 里的一组测试，不新增脚本，也不引入前端工具。

| 顺序 | 步骤 | 内容 | 失败条件 |
|---|---|---|---|
| 1 | 静态检查 | pytest 里一组测试读取 `web/` 下的文件，核对下表各项 | 任一匹配或超出 |
| 2 | 托管检查 | pytest 用 FastAPI TestClient 请求 `/` 和 `/static/app.js`、`/static/style.css`，确认返回 200 和对应内容。目录穿越防护有两个测试：一个用百分号编码的路径（如 `/static/..%2f..%2fREADME.md`）请求，确认返回 404；一个直接调用 U1 的 `_safe_static_path`，传入 `../` 开头的路径，确认返回空。这样即使 HTTP 客户端提前归一化了路径，防护逻辑也被真正覆盖 | 任一不符 |
| 3 | 人工验证清单 | 按 `performance-requirements.md` 和 `security-requirements.md` 中标注"人工验证"的条目逐项核对：加载时间（NFR7.4）、超时（NFR7.1、NFR7.2）、重复提交（NFR7.3）、风险等级显示（NFR1.1）、网络面板中的请求正文（NFR3.4）、刷新后需重新开始会话（NFR3.1）。体积由步骤 1 自动核对，不放在人工清单里 | 任一不符；记录在 U2 的构建与测试报告里 |

### 步骤 1 的静态检查项

| 检查 | 对应要求 | 规则 |
|---|---|---|
| 浏览器存储 | NFR3.1 | `web/` 下所有 `.html`、`.js`、`.css` 文件中不出现 `localStorage`、`sessionStorage`、`document.cookie` |
| 解析 HTML 的写法 | NFR3.2 | 不出现 `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`eval` |
| 测试接口 | NFR3.3 | 不出现 `/api/test` |
| 外部地址 | NFR3.3 | 不出现作为 `src`、`href`、`fetch` 目标，或 `@import`、`url()` 参数的以 `http://`、`https://`、`//` 开头的地址。放行规则：只允许 XML 或 SVG 命名空间（`http://www.w3.org/` 开头）出现在 `xmlns` 属性里，以及出现在注释里 |
| 密钥模式 | NFR6.1 | `web/` 下的文本文件中没有 AWS 访问密钥 ID 模式、`aws_secret_access_key` 字样或凭证文件路径拼接，使用与 U1 密钥扫描相同的三个模式 |
| 总体积 | NFR7.4 | `web/` 下三个文件（`index.html`、`app.js`、`style.css`）的字节数合计不超过 100 KB（102400 字节） |

### 密钥扫描由谁负责

U1 的密钥扫描脚本（`backend/scripts/secret_scan.py`）只扫 `backend/` 目录，并且只读 `.py`、`.json` 等后缀，不含 `.html`、`.js`、`.css`，所以覆盖不到 `web/`。`web/` 的密钥扫描因此由上表"密钥模式"这一项负责，不重复 U1 的脚本，也不改动它的范围。两个检查都在同一个 pytest 和检查脚本流程里运行。

## 交付与回滚

- 交付方式：与 U1 一起从仓库启动（`APP_MODE=demo` 用于演示）；`web/` 随仓库提交。
- 回滚：回到上一个通过检查的 git 提交，刷新浏览器。没有数据迁移，也没有缓存要清理。

## 密钥与配置

- 页面没有任何配置项和密钥；服务地址用同源相对路径（NFR6.1）。

## 以后接入 CI

第二天之后如需 CI，把步骤 1 和 2 放进 U1 的 CI 即可，不需要 AWS 凭证。
