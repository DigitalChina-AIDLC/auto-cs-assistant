# 单元测试说明：U6 u6-demo-web

## 测试框架与配置

- Python 测试：pytest，配置沿用仓库根目录 `pyproject.toml`。测试文件放在 `tests/u6_demo_web/`。
- JavaScript 测试：Node 内置 `node --test`，测试文件放在 `tests/u6_demo_web/js/`（文件名 `*.test.js`），不放进 `web/demo/`。需要 Node 18 或更高版本（本机为 v26）。
- 环境准备：在仓库根目录执行一次 `python -m pip install -e ".[dev]"`。不新增任何第三方依赖，没有 `package.json`，没有 `npm install`。

## 运行本单元的测试

在仓库根目录执行：

```bash
python -m pytest tests/u6_demo_web -q
node --test tests/u6_demo_web/js/
```

`tests/u6_demo_web/test_js.py` 会在有 Node 时调用上面的 `node --test`，没有 Node 时标为跳过并输出“页面逻辑未验证”。流水线必须安装 Node，缺少时失败。

代码检查：

```bash
python -m ruff check tests/u6_demo_web src/autocs_conversation
python -m mypy src/autocs_conversation
```

全量回归（确认 U1 至 U5 不受影响，含 U4 为放行静态文件所做的改动）：

```bash
python -m pytest -q
```

## 测试范围

| 测试文件 | 覆盖内容 |
|---|---|
| test_catalog.py | BR6.1：`catalog.js` 与 U2 夹具的身份和车辆一致 |
| test_static.py | NFR3.1、NFR3.3、NFR4.3、NFR5.1、NFR7.2、NFR8.1：CSP、禁用标识符扫描（去注释后，含扫描函数自己的正反例）、外部地址、预约相关标识符、目录只含 `.html`、`.css`、`.js`、文件大小合计 |
| test_mount.py | NFR4.2：静态 GET 无身份头返回 200；GET 和 POST `/chat`、`/invocations` 无身份头返回 401；穿越路径返回 404；目录含 `.py` 时拒绝启动；`/chat` 带身份头的往返；部署模式无静态路径 |
| test_js.py | 调用 `node --test`（无 Node 时跳过） |
| js/logic.test.js | BR1.1、BR1.3、BR1.4、BR2.2、BR4.1、BR4.2、NFR4.1、NFR5.2、NFR6.2：构造请求、码点计数、错误文案、会话和车辆重置 |
| js/render.test.js | BR2.1、BR3.1 至 BR3.5、BR5.3、NFR3.2、NFR6.1、NFR7.1、NFR7.3：用 document 桩和 fetch 桩测试展示数据整理、文本写入、详情切换、增量渲染、发送期间状态 |

## 覆盖率目标

express 范围没有项目级的行覆盖率下限。

## 模拟与桩

- document 桩只实现 `createElement`、`appendChild`、`textContent`、`classList`、`setAttribute`、`addEventListener` 的记录；fetch 桩返回预设的 Response 或错误。不引入 jsdom 和浏览器。
- U4 一侧的测试用 Starlette TestClient 和 U4 的规则化模型桩，不访问网络。

## 测试数据

- 测试响应由测试自己编写，字段结构与 U4 的 TurnResult 一致；不读取黄金数据集。
- 夹具数据取自 U2 `cs_ops_v1.json`。
