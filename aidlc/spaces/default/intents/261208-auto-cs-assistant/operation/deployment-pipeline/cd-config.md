# 交付配置（AWS CodePipeline 加 CodeBuild）

依据：
- `construction/u2-business-tools/infrastructure-design/infrastructure-specification.md`、`cicd-pipeline.md`
- `construction/u4-conversation/infrastructure-design/infrastructure-specification.md`、`cicd-pipeline.md`
- `construction/u6-demo-web/infrastructure-design/infrastructure-specification.md`
- `construction/build-and-test/build-and-test-summary.md`
- `operation/deployment-pipeline/deployment-pipeline-questions.md`（Q1 B、Q2 A、Q3 B、Q4 C）

## 方式

修订后按 Q1 B：流水线运行在 AWS 上，不在操作者本机运行。用 AWS CodePipeline（V2 类型）编排，每个构建和部署步骤是一个 CodeBuild 项目。流水线本身也用 CDK 定义，放在 `PipelineStack` 中，部署在工具账户（试点期间可以与 dev 同账户），区域 us-east-1。

操作者本机只做两件事：第一次部署 `PipelineStack`（`cdk deploy PipelineStack`），以及在审批动作里点批准。之后每次推送代码，流水线自动运行。

演示页（U6）不部署，没有交付步骤。

## 源

| 项目 | 选择 |
|---|---|
| 源仓库 | 通过 AWS CodeConnections 连接代码托管（GitHub 或 GitLab），监听 `main` 分支的推送 |
| 触发 | CodePipeline V2 的推送触发器，只在 `src/`、`tests/`、`deploy/`、`infra/`、`pyproject.toml` 有变化时运行 |
| 执行模式 | QUEUED：同一时间只有一次执行在部署，后面的排队 |

代码托管平台在 Deployment Execution 开始时确认。如果代码不放在托管平台上，可以改用 S3 源：把代码打成 zip 上传到源桶，流水线按对象版本触发。

## 流水线阶段

| 阶段 | 动作 | CodeBuild 项目或动作 | 通过条件 |
|---|---|---|---|
| Source | 拉取代码 | CodeConnections 源动作 | 成功 |
| Check | 代码检查、类型检查、单元测试、离线评测、漏洞扫描 | `autocs-check`：`ruff check`、`ruff format --check`、`mypy src`、`pytest -q`、`node --test tests/u6_demo_web/js/`、离线评测（`--repeat 3`）、`pip-audit` | 全部通过；离线评测退出码 0；无高危或严重漏洞 |
| Build | 构建 arm64 镜像并推送 ECR | `autocs-image`：ARM 计算类型（`BUILD_GENERAL1_SMALL`，arm 镜像），开启特权模式以运行 Docker；用 `deploy/u2-business-tools/Dockerfile` 和 `deploy/u4-conversation/Dockerfile`，标签为提交 SHA | 推送成功 |
| Synth | 基础设施检查 | `autocs-synth`：`cdk synth` 加 `cdk-nag`，输出模板作为制品 | 无未处理的错误 |
| DeployDev | 部署 dev、同步知识库、切换端点、冒烟 | `autocs-deploy-dev`：`cdk deploy CoreStack ToolsStack KnowledgeStack ConversationStack --context env=dev --context imageTag=<sha>`，然后运行 U3 导入命令、切换 `live` 端点、跑冒烟 S1 至 S6 | 全部成功；冒烟失败时同一项目自动执行回滚并让阶段失败 |
| EvalDev | 在线评测 | `autocs-eval-dev`：核心 20 例接 dev 的真实模型、Guardrail 和 Knowledge Base，每例 3 次；基线表写入制品桶 `eval/<sha>/` | 红线召回 100%，确定性字段 3 次一致，pii_leaks 和 cross_tenant_disclosures 为 0，基线表含首答时长 |
| Approve | 生产审批 | CodePipeline 手动审批动作，通知发到 SNS 主题 `autocs-approvals`（订阅技术负责人邮箱），审批说明里带 dev 基线表的链接 | 技术负责人批准（Q3） |
| DeployProd | 部署 prod、同步知识库、切换端点、冒烟 | `autocs-deploy-prod`：与 DeployDev 相同，`env=prod`，使用同一个镜像标签 | 全部成功；冒烟失败时自动回滚 |

prod 和 dev 用的是同一次执行产出的同一个镜像和同一份模板，不重新构建。

## 环境晋级

| 环境 | 触发 | 前置条件 | 审批 |
|---|---|---|---|
| dev | 推送到 `main` 后自动 | Check、Build、Synth 通过 | 无 |
| prod | 同一次执行，EvalDev 通过后 | dev 冒烟和在线评测通过，基线表已生成 | 技术负责人一人，在 CodePipeline 审批动作中批准；批准人和时间记录在 CodePipeline 执行历史和 CloudTrail 中 |

## 权限和账户

- 流水线角色和各 CodeBuild 角色分开，按最小权限授权。部署项目通过 `cdk deploy` 承担 CDK 引导时创建的部署角色（`cdk-hnb659fds-deploy-role`），不直接持有资源权限。
- dev 和 prod 建议放在不同账户：prod 账户执行 `cdk bootstrap --trust <工具账户>`，DeployProd 项目跨账户承担部署角色。试点如果只有一个账户，dev 和 prod 用资源名后缀区分。
- 在线评测项目的角色只有调用 dev 模型、Guardrail、Knowledge Base 和读取夹具的权限，不能访问 prod。
- 没有长期访问密钥：所有步骤都用 IAM 角色。

## 制品和日志

| 项目 | 位置 | 保留 |
|---|---|---|
| 流水线制品（模板、基线表、版本记录） | S3 桶 `autocs-pipeline-artifacts-{account}`，SSE-KMS，阻止公共访问 | 90 天 |
| 镜像 | ECR `autocs-tools`、`autocs-conversation`，扫描推送的镜像 | 保留最近 20 个标签 |
| 构建日志 | CloudWatch Logs `/aws/codebuild/autocs-*` | 30 天 |
| 上一版本记录 | SSM 参数 `/autocs/{env}/previous-versions`（JSON，两个 Runtime 的上一版本号），部署项目在切换端点前写入 | 每次覆盖 |

## 功能开关

按 Q4 的选择，prod 一次开放全部工具，不做只读灰度，也不引入 AppConfig。`AUTOCS_ENABLED_TOOLS` 保留为全部工具；需要紧急关闭写入类工具时，改 CDK 中的这个环境变量后推送，流水线发布新版本。

## 与默认做法和资料要求的差异

- 资料要求 prod 先只开放只读工具（`get_vehicle`、`get_vehicle_status`），再开放 `open_case`。Q4 选择一次全部开放，`open_case` 一上线就会产生真实工单。
- 组织默认的生产审批是技术负责人加产品负责人两人。Q3 选择只由技术负责人一人审批。

## 安全影响

- 新增的 IAM 角色：流水线角色、5 个 CodeBuild 项目角色。部署项目只能承担 CDK 部署角色；`PipelineStack` 的 IAM 变更要在首次部署前用 `cdk diff` 逐项确认。
- 镜像构建项目开启了特权模式（运行 Docker 需要），它只拉取代码和推送 ECR，不持有部署权限。
- 制品桶和 SNS 主题使用 KMS 加密。

## 成本估算（试点，每月）

| 项目 | 估算 |
|---|---|
| CodePipeline V2 | 按执行分钟计费，每月 100 分钟免费，试点量级接近免费 |
| CodeBuild（ARM small） | 每次执行约 20 至 30 分钟，按每天 2 次估算，每月约 5 至 10 美元 |
| 在线评测的模型调用 | 每次执行 20 例乘 3 次，按所选模型单价计算，是流水线中最大的成本 |

## 密钥

签名密钥、trace 盐、Cognito M2M 客户端密钥都由 CDK 在 Secrets Manager 中创建，运行时读取，不写进镜像、环境变量、buildspec 和流水线配置。

## Sources

- `construction/u2-business-tools/infrastructure-design/`、`construction/u4-conversation/infrastructure-design/`、`construction/u6-demo-web/infrastructure-design/`
- `construction/build-and-test/build-and-test-summary.md`
- `operation/deployment-pipeline/deployment-pipeline-questions.md`
- `deploy/u2-business-tools/Dockerfile`、`deploy/u4-conversation/Dockerfile`
