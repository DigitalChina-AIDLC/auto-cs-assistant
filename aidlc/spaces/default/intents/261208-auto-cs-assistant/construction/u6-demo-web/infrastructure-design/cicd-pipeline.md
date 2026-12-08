# 构建与交付流水线：U6 u6-demo-web

依据：
- `construction/u6-demo-web/infrastructure-design/infrastructure-specification.md`
- `construction/u6-demo-web/nfr-requirements/tech-stack-decisions.md`、`security-requirements.md`、`performance-requirements.md`
- `construction/u6-demo-web/functional-design/functional-spec.md`
- `construction/u4-conversation/infrastructure-design/cicd-pipeline.md`

U6 只有静态文件，没有构建步骤，也不部署。流水线只做检查，保证页面符合安全和范围约束。

## 流水线阶段

| 顺序 | 阶段 | 内容 | 通过条件 |
|---|---|---|---|
| 1 | Python 测试 | `pytest tests/u6_demo_web`：挂载冒烟（TestClient 请求 `/` 和三个静态文件）、catalog.js 与 U2 夹具一致、静态文件扫描（NFR3.1、NFR3.3、NFR4.3、NFR5.1）、CSP 存在、静态目录只含 `.html`、`.css`、`.js` | 全部通过 |
| 2 | 页面逻辑测试 | JavaScript 测试文件放在 `tests/u6_demo_web/js/`（文件名 `*.test.js`），不放进 `web/demo/`（该目录只放页面文件，会被服务并计入大小）。命令 `node --test tests/u6_demo_web/js/`，流水线固定使用当前的 Node LTS 版本（不低于 20）：构造请求、长度检查、错误文案、展示数据整理、document 桩渲染、fetch 桩 | 全部通过；流水线环境必须安装 Node，缺少时本阶段失败，不允许跳过（tech-stack-decisions.md） |
| 2b | 代码检查 | `ruff check tests/u6_demo_web` 和 `ruff format --check tests/u6_demo_web`（页面本身没有 Python 代码） | 无错误 |
| 3 | 页面大小和外部地址检查 | 外部地址扫描由阶段 1 的测试完成（NFR4.3、NFR8.1）；本阶段 | 统计 `web/demo` 所有文件大小 | 合计不超过 200 KB（NFR7.2） |
| 4 | 全量回归 | `pytest -q` | U1 至 U5 的测试仍然通过；U4 为放行静态文件所做的改动有自己的测试（NFR4.2） |
| 5 | 包内容检查 | `python -m build --wheel` 之后，列出 wheel 内的文件名，不得出现 `web/demo`、`app.js`、`catalog.js`、`index.html`；U4 镜像上下文只复制 `src`（由 U4 流水线的镜像构建阶段保证，本阶段只检查 wheel） | 没有命中（页面不进入部署包） |

## 交付

- 页面随源码一起提交，没有制品，不发布到 S3、CloudFront 或其他位置。
- 使用者本地演示的命令：`python -m autocs_conversation.local_app --static web/demo --stub-model`（离线）或去掉 `--stub-model`（接 Bedrock，需要 AWS 凭证和环境变量 `AUTOCS_MODEL_ID`）；然后在浏览器里打开 `http://127.0.0.1:8000/`。

## 回滚

没有部署，也就没有回滚；回退对应的提交即可。

## 密钥管理

页面不使用任何密钥，也不保存任何凭证。需要 AWS 凭证的只有 U4 的在线模型调用，见 U4 的流水线文档。

## Sources

- `construction/u6-demo-web/infrastructure-design/infrastructure-specification.md`、`construction/u6-demo-web/nfr-requirements/`、`construction/u6-demo-web/functional-design/functional-spec.md`
- `construction/u4-conversation/infrastructure-design/cicd-pipeline.md`
