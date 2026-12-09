## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T13:39:26Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/infrastructure-design/traceability.json > upstream_ids 与 coverage | NFR 需求的 traceability.json 把 NFR7 拆成 NFR7.1 至 NFR7.10 共 10 条，但本阶段的 upstream_ids 只列了 NFR7.3、7.4、7.5、7.6、7.10，漏掉了 observability-requirements.md 中的 NFR7.1（trace 字段）、NFR7.2（trace 随响应返回并写本地 JSON 日志、日志级别可配）、NFR7.7（日志字段名与 trace 一致）、NFR7.8（status 与 result_code 健康指标、`GET /healthz`）、NFR7.9（错误只记错误码与耗时）。monitoring-design.md 的“日志与 trace”一节其实覆盖了这些需求，但追溯文件里没有对应行，覆盖检查不会发现这一缺口，看起来像全部覆盖 | 在 upstream_ids 和 coverage 中补上 NFR7.1、7.2、7.7、7.8、7.9，分别指向 monitoring-design.md 的日志与 trace 条目、infrastructure-specification.md 的本地日志文件行和 `LOG_LEVEL` 开关、`/healthz` 探测 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/infrastructure-design/infrastructure-specification.md > 基础设施服务 > Amazon Bedrock Runtime 行的配置列 | 只写了“连接超时 2 秒，读取超时按 NFR7.10 计算，上限 6 秒”，没有规定 boto3 的重试次数。botocore 默认会重试（legacy 模式最多 5 次尝试，standard 模式 3 次），一次超时可能变成 12 至 30 秒，违反 NFR7.4“单次调用超时上限 6 秒”，也打破 performance-requirements.md 的 8 秒回合预算（NFR7.3）。另外连接 2 秒加读取 6 秒最坏是 8 秒，也超过 6 秒上限。botocore 的超时配在客户端上，设计没说明每次调用的读取超时怎样按剩余预算变化（例如按超时值缓存多个客户端，或用总时长截止控制） | 在 Bedrock Runtime 行写明：关闭自动重试（`max_attempts` 为 1）或给出计入回合预算的重试上限；说明单次调用“连接加读取”的总时长不超过 6 秒和 NFR7.10 算出的值；说明按调用设置读取超时的方式 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/infrastructure-design/infrastructure-specification.md > 基础设施服务 > AWS 凭证行 | 最小权限写的是 `bedrock:InvokeModel`，资源“限定为配置的模型或推理配置文件”。按这个写法：用 `us.` 跨区域推理配置文件时，策略除了推理配置文件 ARN，还要允许该配置文件路由到的各区域的基础模型 ARN，否则调用会被拒绝；配置了 `BEDROCK_GUARDRAIL_ID` 时还需要对该 Guardrail 的 `bedrock:ApplyGuardrail`。设计也没说明这个最小权限落在哪个身份上：默认凭证链通常拿到开发者本机的宽权限凭证，最小权限并没有落地 | 在凭证行补上推理配置文件和目标区域基础模型两类资源，以及可选的 `bedrock:ApplyGuardrail`；写明使用一个只带这些权限的专用 profile 或角色（例如通过 `AWS_PROFILE` 指定），冒烟脚本用该身份运行 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/infrastructure-design/infrastructure-specification.md > 运行模式与开关 > `APP_MODE` 行 | unit-of-work.md 的 U1 实现约束写的是“演示模式开关与测试模式开关分开，默认都关闭”，本设计改成一个三值枚举，`test` 会同时打开演示接口，不能只开测试控制接口而不开演示登录接口。NFR3.6 的默认关闭和 WARNING 要求仍然满足，但与已批准的单元约束不一致，且未说明理由 | 改为两个独立开关（例如 `DEMO_MODE`、`TEST_MODE`），或在设计中写明合并的理由并说明它与 unit-of-work.md 约束的关系，让审批人确认 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/infrastructure-design/cicd-pipeline.md > 本地检查脚本 > 顺序 4 接口测试 | 这一步写的是“以 `APP_MODE=test` 启动应用”，同时又要断言“默认模式下测试接口返回 404”。同一个应用实例无法同时验证这两件事；按 NFR3.6，默认（`production`）模式下 `/api/test/*` 与 `/api/demo/*` 都必须返回 404，需要单独以默认配置创建应用来测 | 写明接口测试分别以默认模式和 `test` 模式各建一个应用实例，默认实例断言 `/api/test/*` 和 `/api/demo/*` 都返回 404 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/infrastructure-design/cicd-pipeline.md > 本地检查脚本 > 顺序 2 密钥扫描 | 没有指定扫描工具或匹配规则，也没有说明扫描范围（只扫工作区，还是包括暂存区和提交历史）。检查脚本只靠开发者“每次提交前”自觉运行，没有 git pre-commit 钩子等强制手段，NFR6.1“仓库中不出现 AWS 访问密钥”只能靠自觉保证 | 写明扫描工具或正则规则（至少覆盖 `AKIA`/`ASIA` 开头的访问密钥 ID 和 `aws_secret_access_key`），并考虑把检查脚本注册成 pre-commit 钩子；不加钩子时把这一点作为已知风险记下 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/infrastructure-design/traceability.json > coverage > NFR1.1 | NFR1.1 标为 N/A，理由里却写“由 cicd-pipeline 单元测试步骤验证”；同样由单元测试步骤验证的 NFR1.2 标为 OK。同一类证据给了两种状态 | 统一处理：要么 NFR1.1 改为 OK 并指向 cicd-pipeline 单元测试步骤（以及手动评测步骤），要么 N/A 的理由里去掉验证步骤，只写“无基础设施资源” | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 无 | 阶段定义未声明验证工具 | 以上发现来自对设计文件与 NFR 需求、unit-of-work.md、components.md 的人工对照 |

### Summary

设计符合第一天“本地单进程，只有 Bedrock 在 AWS 上”的范围：部署、服务、开关和监控都用表格表达，与技术选型和 NFR 需求基本一致，凭证不进仓库。批准前主要应看两点：追溯文件漏掉了 NFR7.1、7.2、7.7、7.8、7.9 五条可观测性需求；Bedrock 调用没有限制 boto3 自动重试，可能突破 6 秒单次上限和 8 秒回合预算。IAM 最小权限和运行模式开关的偏差是次要问题。
