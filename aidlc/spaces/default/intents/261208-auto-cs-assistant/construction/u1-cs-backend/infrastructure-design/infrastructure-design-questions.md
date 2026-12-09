# 基础设施设计 - u1-cs-backend - 澄清问题

第一天后端是本地单进程（Units Generation [Q2]），只有模型调用走 Amazon Bedrock（需求 [Q2]），AgentCore、ElastiCache、SQS 等都在范围外。所以基础设施只剩一件事要定：构建和测试在哪里自动执行。

## Q1. [开发] 第一天的 CI 怎么做

A. 不搭 CI 服务：仓库里提供一个本地检查脚本（Ruff 检查、pytest 单元测试与接口测试，不调用 Bedrock），每次提交前在本机运行；评测脚本单独手动运行
B. GitHub Actions：推送和合并请求时自动跑 Ruff 与 pytest（模型调用用桩，不需要 AWS 凭证）
C. AWS CodeBuild / CodePipeline：在目标 AWS 账号里跑同样的检查
X. Other (please specify)

[Answer]: A
