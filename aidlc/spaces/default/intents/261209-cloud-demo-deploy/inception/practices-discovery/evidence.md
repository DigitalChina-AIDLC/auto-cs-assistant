# 证据记录

本稿由牵头代理（aidlc-pipeline-deploy-agent）单独完成，协作者功能关闭，没有支持代理的贡献文件。访谈已完成，决定见下文。

## 检查过的来源

| 来源 | 读到的内容 |
|---|---|
| git 历史与标签 | 提交 `c2d08ab`（HEAD，`yanlu-dev`）、`c2dd79c`（标签 `v0.1.0`）、`cb26696`（`origin/main`，"Add AI-DLC setup for Kiro"）、`ca56bf4`、`beb2057`。标签说明为 `model=us.amazon.nova-pro-v1:0 rule_version=CS-DEC-V1`。数据包目录 `汽车行业智能客服系统/` 已在提交 `c2d08ab` 中入库（16 个文件，约 0.1 MB） |
| `backend/pyproject.toml` | Python 3.11 及以上，依赖精确锁定，ruff 行宽 100，规则 `E, F, W, I, B, UP`，忽略 `E501`；pytest 配置 |
| `backend/scripts/check.ps1` | ruff format 检查、ruff lint、`secret_scan.py`、pytest，任一失败即非零退出 |
| `evaluator/scripts/check.ps1` | ruff format 检查、ruff lint、pytest |
| 上一项工作 `operation/deployment-pipeline/cd-config.md` | 没有 CI 与 CD，6 道手动质量门，git 标签作为发布标记，配置只走环境变量，`APP_MODE` 是唯一开关，云上部署被明确划出范围另开 |
| 上一项工作 `deployment-strategy.md` | 重建策略，冒烟检查 4 项，单人审批 |
| 上一项工作 `operation/deployment-execution/deployment-log.md` | 本机发布 v0.1.0，已知缺口（8 项网页行为未人工确认、BUG-001、NFR7.3 需重测） |
| 上一项工作 `rollback-runbook.md`、`build-and-test-summary.md` | 摘要来自 cd-config 与 deployment-log 的引用；本稿未逐字核对其全文 |
| 记忆文件 `org.md`、`team.md`、`project.md` | `team.md` 与 `project.md` 是空模板，`org.md` 的默认值只是建议 |
| 逆向工程制品 | 本项工作没有 |
| CI 配置 | 仓库里没有 |
| 访谈文件 `practices-discovery-questions.md` | 六道题的回答，见下文 |

## 证据与推断

### 证据（来源里直接写着或直接可见）

- 分支：工作在 `yanlu-dev`，`origin/main` 是基线。
- 测试：逐层实现后补测试（190 后端、14 网页、175 评测器），ruff 检查，密钥扫描，黄金数据集在打标签前运行。
- 发布：上一项工作以 git 标签发布，本地、未推送；本机重建式部署；无 CI。
- 开发 shell 为 Windows PowerShell。
- 配置与凭证：环境变量与 boto3 默认凭证链，仓库里无密钥。

### 推断（由访谈处理）

- test-after 方法：由提交内容和上一项工作的做法推断，团队从未明说。访谈中负责人没有提出异议，所以按 test-after 记录，但这不是负责人明确陈述的。

## 人明确说过的约束（本次工作）

- 公网部署只用演示模式（模拟登录、合成数据），不上没有登录的生产模式。
- 运行角色的 Bedrock 权限只限 us-east-1 的 `us.amazon.nova-pro-v1:0`。
- 没有费用上限，负责人已接受这一风险。这条是已接受的风险，不是工程规则，所以没有写进 `discovered-rules.md`。

## 访谈决定

| 题 | 选择 | 决定 |
|---|---|---|
| Q1 | A，批准时被负责人改动 | 工作留在 `yanlu-dev`，不合并回 `main`（审批时负责人明确改掉了选项里"合并回 main"的部分，集成分支记为 `yanlu-dev`） |
| Q2 | A | 先做最小端到端切片：容器在 AWS 上只通过 `/healthz`，再加入 Bedrock 权限、公网访问和网页 |
| Q3 | B | 基础设施代码不做静态检查，只做部署后的冒烟检查；基础设施不设覆盖率下限 |
| Q4 | A | AWS CDK（Python），负责人用本机命令部署，以推送到远端的 git 标签标记已部署版本 |
| Q5 | A | 一个演示环境，负责人单人审批 |
| Q6 | A | 沿用现有 Python 约定（ruff、行宽 100、中文注释）；基础设施代码在仓库根目录 `infra/`，Dockerfile 在仓库根目录 |

## 未解决的不确定性

- 本稿没有逐字核对 `rollback-runbook.md` 与 `build-and-test-summary.md`，只依据 `cd-config.md` 和 `deployment-log.md` 对它们的引用。
- 上一项工作留下的已知缺口（8 项网页行为未人工确认、BUG-001、NFR7.3 需重测）不是实践问题，留给后续阶段。
