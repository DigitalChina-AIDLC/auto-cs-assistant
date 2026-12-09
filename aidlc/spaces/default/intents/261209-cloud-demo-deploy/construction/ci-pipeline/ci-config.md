# CI 配置：云端演示

依据：`ci-pipeline-questions.md` 的 Q1 = A（不建 CI）；团队做法（`aidlc/spaces/default/memory/team.md`：没有 CI 服务，本机命令部署）；`construction/build-and-test/build-instructions.md`、`build-and-test-summary.md` 与 `test-results.md`；`construction/code-generation/code-summary.md`（要检查的文件与锁定的版本）。

## 决定

不建 CI 服务，仓库里不新增 CI 配置文件。"CI"就是你在本机按顺序执行的检查命令，作为部署前的质量门（见 `quality-gates.md`）。

| 项 | 内容 |
|---|---|
| CI 工具 | 无；本机 Windows PowerShell |
| 触发 | 人工：每次准备部署前，在要部署的提交上运行 |
| 分支 | `yanlu-dev`，不合并回 `main`，没有拉取请求 |
| 制品 | 容器镜像由 CDK 在部署时构建并推送到 CDK 引导的共享 ECR 仓库；没有独立的制品仓库 |
| 版本 | git 标签，在冒烟检查通过后打在实际部署的提交上并推送（`infrastructure-design/cicd-pipeline.md`） |
| 密钥 | 本机检查不需要任何 AWS 凭证 |

## 本机检查的执行顺序

从仓库根目录运行，任一条非零退出就停下，不部署：

1. `pwsh -NoProfile -File backend/scripts/check.ps1`
2. `pwsh -NoProfile -File evaluator/scripts/check.ps1`
3. `ruff format --check infra --config infra/ruff.toml`
4. `ruff check infra --config infra/ruff.toml`
5. `python -m pytest infra/tests -q -c infra/pytest.ini --cov=infra/cs_demo --cov=infra/scripts --cov-report=term-missing --cov-fail-under=80`
6. `python -m pytest backend/tests -q --cov=backend/cs_backend --cov-report=term --cov-fail-under=80`
7. 在 `infra/` 下：`npx aws-cdk@2.1149.0 synth -c slice=bedrock -c vpc_id=<vpc-id> -c public_subnet_ids=<subnet-a>,<subnet-b> --quiet`
8. 本机测试模式启动后端，运行 `pwsh evaluator/scripts/run.ps1`，核心 20 例全部通过（团队做法：发布前必跑；需要 Bedrock 凭证与 `BEDROCK_MODEL_ID=us.amazon.nova-pro-v1:0`）

第 1 至 7 条在 Build and Test 阶段已全部通过（`test-results.md`）。第 8 条在部署前运行，Build and Test 没有运行它。

## 与 Testing Contract 的关系

Testing Contract 的"合并前在 CI 里运行所选测试"在这里不适用：工作不合并，项目也不建 CI（Q1 = A）。所选测试改为在部署前按上面的顺序在本机运行。这是你在本阶段做出的决定。
