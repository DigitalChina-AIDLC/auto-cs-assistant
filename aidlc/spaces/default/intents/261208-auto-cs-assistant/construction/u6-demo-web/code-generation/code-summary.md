# 代码摘要：U6 u6-demo-web

## 结果

- 演示页 `web/demo/`：`index.html`（含 CSP）、`app.css`、`app.js`（纯逻辑函数加浏览器绑定）、`catalog.js`（五个身份和夹具中的全部车辆）。没有框架，没有构建步骤，不使用浏览器存储和控制台输出，所有文本经唯一的 `writeText` 以 `textContent` 写入。
- U4 的最小改动（放行静态文件）：`auth.py` 的 `AuthMiddleware` 增加可选参数 `public_check`；`api.py` 的 `create_app` 增加同名可选参数；`local_app.py` 新增 `check_static_dir`（目录必须存在，且只含 `.html`、`.css`、`.js`）和 `make_static_public_check`（GET 或 HEAD、路径规整后落在目录内且对应已存在的文件，`/` 对应 `index.html`）。不传参数时行为不变，有回归测试。
- 测试：`tests/u6_demo_web/` 41 个 Python 测试（含调用 `node --test` 的 `test_js.py`）；`node --test` 20 个；U4 回归 1 个。全量 `python -m pytest -q` 为 358 passed（原有 316 个不受影响）。
- `ruff check`、`ruff format --check` 通过；`mypy src/autocs_conversation` 无问题。
- 真实运行核对：`local_app --static web/demo --stub-model --port 8765` 启动后，GET `/` 及三个静态文件返回 200；无身份头 POST `/chat` 返回 401；带 `X-Autocs-Actor: OW-A1` 的 POST `/chat` 返回 200 和 5 个字段。核对后进程已停止。

## 与计划的差异

1. 穿越路径无身份头时返回 401（放行规则对它们返回假），带身份头时由静态文件服务返回 404；两种情况都不泄露文件内容，在计划 Step 8 允许的范围内。
2. `/../` 在客户端就被规整成 `/`，所以改为直接用原始请求范围单独测试放行规则。
3. 放行规则还拒绝含 `//`、反斜杠、空字符和结尾 `/` 的路径。
4. Step 11 按“包列表检查”确认页面不进入 wheel（包列表只含 `src` 下的包，不含 `web`），没有真正构建 wheel。
5. 中断前已有的 `web/demo` 四个文件和测试辅助文件经完整阅读核对后原样保留。

## 已知限制

- 没有浏览器实测：页面的点击交互由 `node --test` 的桩测试覆盖，实际演示需要使用者在浏览器中手动验证。
- 页面中的车辆清单是静态数据，与夹具的一致性由测试检查，夹具改动后需要同步 `catalog.js`。
- 流水线需要 Node 18 或更高版本；没有 Node 时页面逻辑测试被跳过，并输出“页面逻辑未验证”。
- `git status` 中被 git 跟踪的 `__pycache__/*.pyc` 会随测试运行变化。
