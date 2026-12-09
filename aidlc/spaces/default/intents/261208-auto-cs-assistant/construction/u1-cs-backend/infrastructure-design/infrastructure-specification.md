# 基础设施规格：u1-cs-backend

依据：`inception/domain-design/components.md`（组件与外部依赖）、`construction/u1-cs-backend/functional-design/functional-spec.md`（回合流程、演示与测试接口）、`construction/u1-cs-backend/nfr-requirements/`（NFR1.x 至 NFR7.x、tech-stack-decisions.md）、`inception/units-generation/unit-of-work.md`（单个 Python 进程）。本 fde-day1 计划没有 NFR Design 阶段，所以直接以 NFR 需求为输入。

第一天是本地演示与评测：只有 Bedrock 在 AWS 上，其他依赖都在进程内或仓库文件中。

## 部署

| 方面 | 选择 | 理由 |
|---|---|---|
| 计算形态 | 本机运行一个 Python 进程（Uvicorn 运行 FastAPI 应用），回合接口为同步 `def`，由线程池执行 | 单元定义为单进程模块化单体；boto3 同步调用不阻塞事件循环（NFR5.4） |
| 网络 | 只监听 `127.0.0.1`，默认端口 8000（可配置）；出站只访问 Bedrock Runtime 的 HTTPS 端点 | 演示与评测都在本机；不对外暴露测试与演示接口（NFR3.6） |
| 存储 | 会话、工单：进程内存储，经接口访问；规则、区划表、夹具、知识库：仓库内只读文件 | 第一天无持久化需求，进程重启即重置（NFR5.2） |
| 环境 | 只有本地开发环境；运行模式由环境变量 `APP_MODE` 取 `production`（默认）、`demo` 或 `test` | 第一天不建 staging 与 production 云环境 |
| IaC | 第一天无云资源需要声明，不写 IaC；之后迁到 AgentCore Runtime 时再用 CDK（Python） | 避免为不存在的资源写模板 |
| 资源规模 | 本机 1 个进程，Uvicorn 线程池默认大小；并发目标 5 个会话（NFR5.4） | 演示与评测规模 |
| 依赖管理 | `pyproject.toml` 声明依赖并锁定版本；Python 3.11 及以上 | 可复现安装 |

## 基础设施服务

| 服务 | 角色 | 配置 | 说明 |
|---|---|---|---|
| Amazon Bedrock Runtime（Converse API） | 模型推理（抽取与生成） | 区域 `AWS_REGION`，默认 us-east-1；模型 `BEDROCK_MODEL_ID`，默认 `anthropic.claude-3-5-haiku-20241022-v1:0`，按需不可用时用 `us.` 前缀的推理配置文件；temperature 0；连接超时 2 秒，读取超时按 NFR7.10 计算，上限 6 秒 | 区域与模型是开发默认值，待环境负责人确认（NFR7.3、NFR2.7） |
| Amazon Bedrock Guardrails（可选） | 额外的输入与输出防护 | `BEDROCK_GUARDRAIL_ID` 和版本配置后才附带 | 未配置时不用（需求假设） |
| AWS 凭证 | 调用 Bedrock 的身份 | boto3 默认凭证链（环境变量或本机 AWS 配置），最小权限只需 `bedrock:InvokeModel`（Converse 对应权限），资源限定为配置的模型或推理配置文件 | 代码不引用凭证文件路径（NFR6.1） |
| 会话存储 | ConversationSession | 进程内字典加锁，闲置 30 分钟过期（NFR3.9） | 接口抽象，之后可换 DynamoDB |
| 工单存储 | Case 与开放工单唯一键 | 进程内字典加锁，键 (tenant_id, vehicle_ref, category) | 接口抽象 |
| 夹具与规则文件 | 车辆、车况、变体、业务规则、红线规则表、图标别名表、拦截规则、上海 16 区区划表 | 启动时加载，格式校验失败即退出（NFR2.6） | 只读 |
| 知识库文件 | 条款检索 | 启动时只从 `02-知识库` 目录加载并按条款编号切分（NFR3.7） | 只读 |
| 本地日志文件 | trace 与结构化日志 | 一行一条 JSON，写入 `logs/` 目录（已加入 .gitignore），按天滚动，保留 7 天 | 之后改为 CloudWatch Logs（NFR7.2） |

## 运行模式与开关

| 环境变量 | 取值 | 作用 |
|---|---|---|
| `APP_MODE` | `production` / `demo` / `test` | `demo` 打开演示接口，`test` 打开演示接口和测试控制接口；非 `production` 时启动日志输出 WARNING |
| `AWS_REGION` | 区域 | Bedrock 区域 |
| `BEDROCK_MODEL_ID` | 模型或推理配置文件标识 | 模型 |
| `BEDROCK_GUARDRAIL_ID`、`BEDROCK_GUARDRAIL_VERSION` | 可选 | Guardrails |
| `LOG_LEVEL` | `INFO` 等 | 日志级别 |

共享基础设施：U2 的静态页面由本单元托管（`/` 与 `/static/`），U3 经 HTTP 访问；单元之间不共享数据存储，所以没有共享资源表。
