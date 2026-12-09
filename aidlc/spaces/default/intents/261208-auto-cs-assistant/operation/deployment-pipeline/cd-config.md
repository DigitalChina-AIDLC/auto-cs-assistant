# 发布配置：本机交付（u1、u2、u3）

依据：本阶段问题文件 `deployment-pipeline-questions.md`（Q1 本机交付、Q2 用 git 标签标记通过评测的提交）、三个单元各自的 `infrastructure-design/infrastructure-specification.md`（只在本机运行、没有云资源）和 `infrastructure-design/cicd-pipeline.md`（本地检查脚本、不搭 CI 服务）、`construction/build-and-test/build-and-test-summary.md`（评测结果与已知限制）。

本项目没有 CD 流水线：没有 CI 服务，也没有云上目标。这一份把已经存在的本地检查和评测串成一条**手动发布流程**，说明什么条件下可以把一个版本标记为"可交付"。本计划没有运行 CI Pipeline 阶段，所以这一阶段通常依赖的 `ci-config`、`quality-gates` 两份制品不存在；它们的作用由下面的"质量门"一节承担，门的内容来自各单元的 `cicd-pipeline.md`。

云上部署不在本次工作里做，将另开一项工作（见"不在本次范围"）。

## 环境与晋级

| 环境 | 位置 | 模式 | 用途 | 进入条件 |
|---|---|---|---|---|
| 本机 | 开发者的机器，监听 `127.0.0.1:8000` | 演示：`APP_MODE=demo`；评测：`APP_MODE=test`（互斥，同一时刻只开一个） | 演示给人看、跑黄金数据集评测 | 通过下面全部质量门 |

只有这一个环境，没有"开发、预发、生产"的晋级链。"晋级"的含义是：一个提交通过质量门后，被标记为可交付版本（git 标签）。

## 质量门（按顺序，任一不过就不标记）

| 序号 | 门 | 命令（在仓库根目录，PowerShell） | 通过条件 | 来源 |
|---|---|---|---|---|
| 1 | U1 与 U2 检查 | `pwsh -NoProfile -File backend/scripts/check.ps1` | 退出码 0（格式、lint、密钥扫描、204 个测试） | u1、u2 的 `cicd-pipeline.md` |
| 2 | U3 检查 | `pwsh -NoProfile -File evaluator/scripts/check.ps1` | 退出码 0（格式、lint、175 个测试） | u3 的 `cicd-pipeline.md` |
| 3 | Bedrock 冒烟 | 设置 `$env:BEDROCK_MODEL_ID` 为当前账号可用的模型后运行 `python backend/scripts/bedrock_smoke.py` | 输出"Bedrock 冒烟通过"，退出码 0 | u1 的 `cicd-pipeline.md` |
| 4 | 黄金数据集评测 | 以测试模式启动后端，运行 `pwsh evaluator/scripts/run.ps1 --output evaluator/results/<名称>.json` | 退出码 0（核心 20 例全部通过） | `build-and-test-summary.md` |
| 5 | 人工确认 | 在浏览器里按 u2 的人工验证清单走一遍 | 清单各项通过 | u2 的 `unit-test-instructions.md` |
| 6 | 审批 | 负责人确认可以标记 | 负责人同意 | 本阶段审批 |

注意：门 4 和门 5 目前有已知的缺口，见 `build-and-test-summary.md` 的"已知限制"：评测基线用的是 Amazon Nova Pro，网页的交互行为没有在浏览器里验证，BUG-001（CORE-14 回复里的风险表述）还没有处理。是否带着这些缺口标记版本，由负责人在门 6 决定。

## 版本与制品

| 项 | 约定 |
|---|---|
| 版本号 | 语义化版本，第一版 `v0.1.0` |
| 制品 | 没有构建产物：仓库里的源码就是制品，运行时从仓库启动 |
| 标记方式 | 通过全部质量门的提交上建 git 标签，例如 `git tag -a v0.1.0 -m '通过黄金数据集核心 20 例'`；标签由负责人在提交之后建，本阶段不替他提交或建标签 |
| 标签说明里记下 | 通过评测所用的模型标识（例如 `us.amazon.nova-pro-v1:0`）和规则版本（`CS-DEC-V1`），因为评测结果取决于模型 |
| 前提 | 当前仓库里这些工作还没有提交（`backend/`、`evaluator/`、`web/`、`aidlc/` 都是未跟踪的文件）。要标记，先由负责人把它们提交 |

## 配置与密钥

| 配置 | 来源 | 说明 |
|---|---|---|
| `APP_MODE` | 启动脚本 `-Mode` 参数 | 见"环境与晋级"；默认是 `production`，该模式没有登录，不能用来演示 |
| `AWS_REGION`、`BEDROCK_MODEL_ID` | 环境变量 | 仓库里的默认模型在当前账号不可用，必须设置；凭证由 boto3 默认凭证链提供，仓库里没有任何密钥 |
| `CS_BASE_URL` | 环境变量或 `--base-url` | 只给评测脚本用 |

## 特性开关

不使用特性开关服务（没有 CloudWatch Evidently 或 AppConfig）。唯一的"开关"是 `APP_MODE`：

| 取值 | 演示接口 | 测试控制接口 | 用途 |
|---|---|---|---|
| `production` | 关闭 | 关闭 | 默认；没有登录，不能建立会话 |
| `demo` | 开启 | 关闭 | 演示给人看 |
| `test` | 开启 | 开启 | 评测；重置会清空会话与工单 |

两个接口默认都关闭，开启时后端启动日志有明确警告。

## 不在本次范围

- 云上部署：已确认另开一项工作做（可以对公网开放，只作为演示，用合成数据）。那项工作需要补云上基础设施设计、容器与基础设施代码、运行角色对 Bedrock 的权限、费用上限，以及演示模式对公网开放的风险处理。
- CI 流水线：本计划没有这一阶段，质量门由手动运行的检查脚本承担。
- 生产登录：第一天范围之外。
