# 技术选型：云端演示

依据：`aidlc/spaces/default/memory/team.md` 的 `## Deployment` 与 `## Code Style`；`inception/requirements-analysis/requirements.md` 的 C1 至 C7、OQ1、OQ2、OQ5；`backend/pyproject.toml`。

这一阶段只定语言、框架和工具，不选运行应用的 AWS 服务：那是 Infrastructure Design 的事，选择条件写在下面。

## 已定

| 项 | 选择 | 理由 | 出处 |
|---|---|---|---|
| 后端语言与运行时 | Python 3.11 及以上 | 后端已经是 Python 3.11+，不改 | `pyproject.toml`；C7 |
| 后端框架与依赖 | FastAPI 0.165.2、Starlette 1.10.0、uvicorn 0.56.0、pydantic 2.11.7、boto3 1.42.7（精确锁定，沿用） | 后端已验证的版本；镜像构建不升级（NFR5.2） | `pyproject.toml` |
| 模型调用 | Amazon Bedrock，us-east-1，`us.amazon.nova-pro-v1:0`，经 boto3 的 Converse 类调用 | 上一项工作已验证；账号里 Claude 系列模型受地区限制不可用 | 人定约束；FR7 |
| 基础设施描述 | AWS CDK（Python），代码在 `infra/` | 团队已确认；与后端同一种语言 | 团队做法；C1 |
| 部署方式 | 在本机用命令部署，不建流水线 | 团队已确认 | 团队做法；C5 |
| 打包 | 容器镜像，Dockerfile 在仓库根目录 | 团队已确认；FR1 | 团队做法；FR1 |
| 版本标记 | git 标签，推送远端 | 团队已确认；FR8 | 团队做法 |
| 代码风格 | ruff（行宽 100，规则 `E, F, W, I, B, UP`）、中文注释；基础设施代码也遵守 | 沿用现有约定 | 团队做法；C6 |
| 部署人本机环境 | Windows PowerShell | 团队已确认；部署命令必须能在那里运行（C5） | 团队做法 |

## 待 Infrastructure Design 决定

选择运行应用的 AWS 服务时，必须同时满足这些条件（来自需求）：

- 公网 HTTPS，不使用自己的域名，浏览器不报不安全（FR4，需求分析 Q1）。
- 只运行一个实例，不能自动扩成多个（NFR2.1，FR3.2）。
- 容器启动命令可自定，监听所有网络接口，而不是 127.0.0.1（FR1.2）。
- 入口响应超时不小于 35 秒（NFR3.2）。
- 标准输出日志送到云端日志服务，保留 3 天（NFR4.6）。
- 运行角色最小权限（NFR1.7）。
- 一条命令删除全部资源（FR10，NFR2.3）。

## 待确认的环境前提

- **OQ1**：本机是否有容器构建工具。没有的话，要换一种把代码放上云的办法。
- **OQ5**：AWS 账号是否已为 CDK 做过引导，用哪个凭证配置。
- CDK 的版本：在 Infrastructure Design 里选定并写进 `infra/` 的依赖文件，精确锁定，与后端依赖一样不用"最新版"。

## 没有选的

不引入数据库、缓存、消息队列、API 网关之外的新框架：系统没有持久数据（NFR6.3），也不需要。不引入基础设施静态检查工具（C6）。
