# 基础设施规格：U6 u6-demo-web

依据：
- `inception/domain-design/components.md`（DemoWebUI）
- `inception/units-generation/unit-of-work.md`（U6：只交付静态文件，由 U4 的本地入口挂载，部署后的 AgentCore Runtime 不托管页面）
- `construction/u6-demo-web/functional-design/functional-spec.md`
- `construction/u6-demo-web/nfr-requirements/`（performance-requirements.md、security-requirements.md、tech-stack-decisions.md）

本方案没有执行 NFR Design 阶段，因此本文直接依据 NFR Requirements。

## 结论：没有基础设施

演示页只在使用者本机运行，不部署到 AWS：

| 方面 | 选择 | 理由 |
|---|---|---|
| 计算和托管 | 无。页面是静态文件，由使用者本机上的 `python -m autocs_conversation.local_app --static web/demo` 进程提供 | 单元定义：部署后的 AgentCore Runtime 不托管页面；演示页的身份是测试上下文，部署模式拒绝 |
| 网络 | 只监听 127.0.0.1，由 U4 的本地入口保证；没有公网入口，没有 CloudFront、S3 静态托管或负载均衡 | 避免把测试身份入口暴露到网络上 |
| 存储和数据库 | 无。页面不在浏览器里保存数据 | NFR3.1，BR5.2 |
| 身份 | 无独立身份系统；页面用 `X-Autocs-Actor` 头选择夹具中的五个身份，只在 U4 进程内模式下被接受 | 演示用途；部署模式使用 Cognito，与页面无关 |
| IaC | 无资源，不需要 CDK 栈 | 没有可部署的资源 |
| 成本 | 0 | 不使用 AWS 资源 |

## 为什么不托管成线上页面

- 页面带的身份是测试上下文，U4 的部署入口会拒绝，页面连不上部署后的服务。
- 如果将来要做面向真实车主的前端，是另一个单元：它需要 Cognito 登录和对 Runtime 的正式调用，与演示页不是同一个东西。这不在本期范围内（需求“不在范围内”：小程序、公众号和正式 App 前端）。

## 对其他单元的依赖

| 依赖 | 说明 |
|---|---|
| U4 `local_app --static` | 挂载 `web/demo` 目录；本地静态模式下对静态文件的 GET 放行，`/chat` 仍要求身份头（见 functional-spec.md“对 U4 的跨单元依赖”和 NFR4.2） |
| U2 夹具 | `catalog.js` 与夹具的身份和车辆保持一致，由测试检查 |

## Sources

- `inception/domain-design/components.md`、`inception/units-generation/unit-of-work.md`、`construction/u6-demo-web/functional-design/functional-spec.md`、`construction/u6-demo-web/nfr-requirements/`
