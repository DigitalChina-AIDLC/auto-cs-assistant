# CI 流水线：问题

依据：团队做法（`aidlc/spaces/default/memory/team.md`）写的是"没有 CI 服务和 CI 配置文件""由负责人在本机用命令部署，不建流水线"；但这个计划里有 CI Pipeline 阶段，Testing Contract 也要求"合并前在 CI 里运行所选测试"。两者冲突，需要你来定。

已知事实：远端仓库在 GitHub（`github.com/DigitalChina-AIDLC/auto-cs-assistant`）；工作留在 `yanlu-dev` 分支，不合并回 `main`；本机检查命令是 `backend/scripts/check.ps1`、`evaluator/scripts/check.ps1` 和 `infra/` 的 pytest 命令（Build and Test 已验证）。

## Q1 要不要建 CI

A. 不建 CI，沿用团队做法：本机运行检查脚本作为质量门，本阶段只把本机质量门写成文档；"合并前在 CI 里运行"记为不适用（没有合并，也没有 CI）
B. 建一个最小的 GitHub Actions 工作流：推送到 `yanlu-dev` 时运行后端、评测器、`infra/` 的检查和测试（不部署、不需要 AWS 凭证）；这会在仓库里新增 `.github/workflows/` 下的一个文件，并和团队做法"没有 CI"不一致，需要同时更新团队做法
X. Other (please specify)

[Answer]: A

## Consolidated Summary Confirmation

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
