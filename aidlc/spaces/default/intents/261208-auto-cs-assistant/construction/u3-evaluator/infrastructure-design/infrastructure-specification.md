# 基础设施规格：u3-evaluator

依据：`inception/units-generation/unit-of-work.md`（U3 是独立运行的命令行脚本，standalone）、`inception/domain-design/components.md`（Evaluator 只依赖 ChatGateway）、`construction/u3-evaluator/functional-design/functional-spec.md`（命令行、与 U1 的四个接口）、`construction/u3-evaluator/nfr-requirements/`（NFR3.1 至 NFR3.3、NFR6.1、NFR7.2、NFR7.8、tech-stack-decisions.md）。

U3 是开发者在本机运行的命令行脚本，没有常驻进程、云资源或数据存储。本单元没有向你提问，所有选择都由上面的依据决定，下面只记录。

## Deployment

| Facet | Choice | Rationale |
|---|---|---|
| 计算模型 | 无服务。开发者在本机用 Python 3.11 以上运行一个一次性的命令行进程，跑完退出 | `unit-of-work.md` 规定 U3 是独立运行的命令行脚本 |
| 运行位置 | 与被测的 U1 同一台机器，或能访问 U1 地址的任意机器；默认地址 `http://127.0.0.1:8000`，可用 `--base-url` 或环境变量 `CS_BASE_URL` 改 | `unit-of-work.md`：U1 的地址通过参数或环境变量配置 |
| 网络 | 只出站访问 U1 的四个路径：`/healthz`、`/api/test/reset`、`/api/turn`、`/api/test/counters`；不访问其他地址，不监听任何端口 | NFR3.1、NFR3.2 |
| 前置条件 | U1 以测试模式启动（`APP_MODE=test`）；U3 运行前的试探重置会确认这一点（BR2.5）。启动方式见 U1 的启动脚本 | ADR-005 |
| 存储 | 无。唯一的写入是可选的 `--output` 结果文件，路径由使用者指定；建议放在 `evaluator/results/`，该目录由 `evaluator/.gitignore` 忽略，不改仓库根目录已有的 `.gitignore` | NFR7.14；NFR3.5 |
| 代码位置 | 仓库根目录下的 `evaluator/`，与 `backend/` 平级，有自己的 `pyproject.toml`（无运行时依赖）、`cs_evaluator/` 包、`tests/` 和 `scripts/` | `tech-stack-decisions.md`；NFR3.2 |
| 环境 | 只有本机一个环境。第二天对同一个 U1 反复运行，基线与复测使用同一数据版本和推理配置，差异由使用者在"成绩记录"表里手填 | NFR7.15 |
| IaC | 不需要 | 没有云资源 |
| 资源规格 | 内存：核心 20 例重复 10 次不超过 50 MB（NFR7.9）；不需要 GPU 或额外磁盘 | NFR7.9 |
| 云依赖 | 无。不使用 AWS 凭证，不调用 Bedrock；模型调用发生在 U1 一侧 | NFR6.1 |
| 对数据文件的访问 | 只读：黄金数据集 `黄金数据集.json`（只有 U3 读取）和业务样本 `业务样本.json`（用于取其他租户的标识），路径可用 `--dataset`、`--fixtures` 改；不修改资料包里的任何文件 | FR7.3；BR5.3 |

## Infrastructure Services

| Service | Role | Configuration | Notes |
|---|---|---|---|
| 无 | 不需要数据库、缓存、队列、搜索、CDN、DNS 或负载均衡 | 不适用 | 一个本机运行的评测脚本，不需要这些服务 |

## Shared Infrastructure

| Shared Resource | Owner Unit | Consumer Units | Access Boundary |
|---|---|---|---|
| 测试控制接口 `/api/test/reset`、`/api/test/counters`（只在测试模式注册） | U1（u1-cs-backend） | U3（u3-evaluator） | 只通过 HTTP 调用；重置是全局的，同一个后端同一时刻只能有一个评测进程（NFR7.8） |
| 回合接口 `/api/turn`、健康检查 `/healthz` | U1（u1-cs-backend） | U2（u2-web-chat-ui）、U3（u3-evaluator） | 只通过 HTTP 调用 |
| 业务样本 `业务样本.json`（资料包 `03-实现资料/`） | 资料包（只读，不属于任何单元） | U1（作为夹具）、U3（取其他租户标识） | 两个单元都只读，不修改 |
| 黄金数据集 `黄金数据集.json`（资料包 `04-黄金数据集/`） | 资料包（只读，不属于任何单元） | 只有 U3 | U1 和 U2 不读取（FR7.3） |

## 对 U1 的要求

U3 的运行依赖 U1 已经提供的行为，没有新增要求：测试模式下 `/api/test/reset` 返回新的 `session_id`、`/api/test/counters` 返回新增量、回合响应含 `trace.tool_calls`、`trace.route`、`trace.latency_ms`、`trace.trace_id`。
