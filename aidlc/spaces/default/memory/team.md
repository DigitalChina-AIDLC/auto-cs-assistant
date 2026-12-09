# Team-Level Rules

> This team's affirmed practices and corrections. Loaded after `org.md` as
> strict-additive guidance.
> Populated by the practices-discovery affirmation gate. Edit at the gate,
> not directly.

## Way of Working
- **Integration branch**: yanlu-dev
- 我们的工作留在 `yanlu-dev` 分支上，不为本次云上部署另开分支。
- `yanlu-dev` 不合并回 `main`；`main` 保持为 AI-DLC 配置的基线提交。
- 开发者是单人，开发 shell 是 Windows PowerShell，没有 CI 服务和 CI 配置文件。

## Walking Skeleton
- 是。先做一个最小的端到端切片：一个容器在 AWS 上启动，只要求通过 `/healthz`。
- 切片跑通后，再依次加入 Bedrock 权限、公网访问和网页。

## Testing Posture
- **Methodology**: test-after
- **Ordering**: 先实现每一个可测试的层，再为该层编写并运行测试。
- **Methodology evidence**: 上一项工作逐层实现后补写测试，最终有 190 个后端测试、14 个网页测试和 175 个评测器测试；没有证据显示测试先于实现编写。访谈中负责人对 test-after 没有提出异议，据此确认。
- 云上基础设施代码不做静态检查，也不设覆盖率下限；只在部署之后做冒烟检查。
- 后端和评测器沿用现有检查脚本：`backend/scripts/check.ps1`（ruff format 检查、ruff lint、`secret_scan.py` 密钥扫描、pytest）和 `evaluator/scripts/check.ps1`（ruff format 检查、ruff lint、pytest）。
- 版本发布前仍跑黄金数据集评测（核心 20 例全部通过）。

## Guard Policy

<!-- Affirmed by the team. Mode: strict, relaxed, or off. Strict here holds for every intent, whatever one person asks in chat; relaxed or off here applies to every intent whose policy came from its scope, unless project.md or the person sets another; changing this line changes it. A section under the retired Change Control heading, written by an earlier release, is still read. -->

## Deployment
- 基础设施用 Python 编写的 AWS CDK 描述，由负责人在本机用命令部署，不建流水线。
- 以 git 标签标记已部署的版本，标签推送到远端。
- 只有一个演示环境，没有预发环境；部署由负责人单人审批。
- 公网部署只用演示模式（`APP_MODE=demo`，模拟登录、合成数据）；运行角色只允许调用 us-east-1 的 `us.amazon.nova-pro-v1:0`；没有费用上限，负责人已接受该风险。
- 配置只通过环境变量传入（`APP_MODE`、`AWS_REGION`、`BEDROCK_MODEL_ID`），仓库里没有密钥，凭证由 boto3 默认凭证链提供。
- 回滚方式沿用重新部署旧标签的做法，细节见上一项工作的 `rollback-runbook.md`。

## Code Style
- Python 3.11 及以上，行宽 100，ruff 规则集 `E, F, W, I, B, UP`，忽略 `E501`；沿用现有 Python 约定，配置在 `backend/pyproject.toml`。
- 依赖版本锁定为精确版本，升级时同步跑检查脚本。
- 源码注释与文档使用中文。
- 基础设施代码放在仓库根目录的 `infra/`，Dockerfile 放在仓库根目录。
## Forbidden

<!-- Team-specific forbidden patterns -->

## Mandated

<!-- Team-specific mandates -->

## Corrections

<!-- Self-learning loop appends here. -->
