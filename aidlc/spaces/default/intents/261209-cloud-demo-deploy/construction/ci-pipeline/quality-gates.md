# 质量门：云端演示

依据：`ci-config.md`；`construction/build-and-test/build-and-test-summary.md`（目标矩阵）；`infrastructure-design/cicd-pipeline.md`（部署关口）。所有门都在本机执行，没有 CI。

## 部署前的门（本机）

| 门 | 命令 | 通过条件 | Build and Test 的结果 |
|---|---|---|---|
| G1 后端检查 | `pwsh -NoProfile -File backend/scripts/check.ps1` | 退出码 0：格式、lint、密钥扫描、测试全部通过 | 通过，211 个测试 |
| G2 评测器检查 | `pwsh -NoProfile -File evaluator/scripts/check.ps1` | 退出码 0 | 通过，175 个测试 |
| G3 基础设施格式与 lint | `ruff format --check infra --config infra/ruff.toml`；`ruff check infra --config infra/ruff.toml` | 两条都退出码 0 | 通过 |
| G4 基础设施测试与覆盖率 | `python -m pytest infra/tests -q -c infra/pytest.ini --cov=infra/cs_demo --cov=infra/scripts --cov-report=term-missing --cov-fail-under=80` | 退出码 0，行覆盖率不低于 80% | 通过，42 个测试（加入 ALB 出站规则的 Step 11 后），总计 95.58%（`stack.py` 95%、`wsl_docker.py` 97%） |
| G5 后端覆盖率 | `python -m pytest backend/tests -q --cov=backend/cs_backend --cov-report=term --cov-fail-under=80` | 退出码 0，行覆盖率不低于 80% | 通过，94.98% |
| G6 模板合成 | 在 `infra/` 下 `npx aws-cdk@2.1149.0 synth -c slice=bedrock ...` | 退出码 0；模板里 `APP_MODE` 只有 `demo`，没有 `AKIA` 开头的字符串 | 通过 |
| G7 黄金数据集 | 本机测试模式启动后端后 `pwsh evaluator/scripts/run.ps1` | 核心 20 例全部通过 | 第一次部署前运行，20/20 通过（`evaluator/results/pre-cloud-v0.2.0.json`）；之后只改了 `infra/`，后端和数据包没变 |
| G8 工作区干净 | `git status` | 没有未提交的改动 | 部署前执行 |
| G9 数据是合成的 | 人工确认 | 你确认数据包只含合成数据（NFR6.5） | 部署前执行 |

任一门不通过就停下，不部署；不允许为了通过而放宽门限（例如降低 `--cov-fail-under`）。

## 部署中与部署后的门

由 Environment Provisioning 和 Deployment Execution 执行，内容见 `infrastructure-design/cicd-pipeline.md` 的 5a 至 5d 与九项冒烟检查。Build and Test 里 12 个 `Unverified` 的目标在这些门里验证。另外在 5b、5c、5d 之后各做一次 `infra/README.md` 里的只读检查，确认 ALB 安全组上的出站 443 规则还在；规则丢失就停下，不继续部署。

## 审批

只有你一个审批人（团队做法）。不设第二审批人。
