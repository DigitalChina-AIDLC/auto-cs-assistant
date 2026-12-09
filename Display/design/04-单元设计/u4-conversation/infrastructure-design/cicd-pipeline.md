# 构建与交付流水线：U4 u4-conversation

依据：
- `construction/u4-conversation/infrastructure-design/infrastructure-specification.md`
- `construction/u4-conversation/nfr-requirements/tech-stack-decisions.md`、`reliability-requirements.md`
- `construction/u4-conversation/functional-design/functional-spec.md`
- `construction/u2-business-tools/infrastructure-design/cicd-pipeline.md`（共用的阶段写法）

## 流水线阶段

| 顺序 | 阶段 | 内容 | 通过条件 |
|---|---|---|---|
| 1 | 代码检查 | `ruff check`、`ruff format --check`，检查 `src/autocs_conversation` 和 `tests/u4_conversation` | 无错误 |
| 2 | 类型检查 | `mypy src/autocs_conversation` | 无错误 |
| 3 | 单元测试 | `pytest tests/u4_conversation`，模型、Guardrails、工具、检索都用桩或进程内实现 | 全部通过，不需要网络（NFR8.1） |
| 4 | 离线评测 | 用 U5 评测器在进程内模式、规则化模型桩下运行核心 20 例，检查确定性字段 | 红线用例全部通过；pii_leaks、cross_tenant_disclosures 为 0 |
| 5 | 依赖漏洞扫描 | `pip-audit` | 没有高危或严重漏洞 |
| 6 | 打包镜像 | arm64 镜像，基础镜像 `python:3.12-slim`，非 root 用户，安装 `.[aws]`，标签为提交 SHA，推送到 ECR | 构建成功 |
| 7 | 基础设施检查 | `cdk synth`，用 `cdk-nag` 检查 | 没有未处理的错误 |
| 8 | 部署 dev | `cdk deploy KnowledgeStack ConversationStack --context env=dev`（依赖 U2 的 `CoreStack`、`ToolsStack` 已部署），然后运行 U3 导入命令同步知识库 | 部署成功，导入作业完成 |
| 9 | 在线评测 | 分两部分。（1）核心 20 例在进程内模式运行（夹具、时钟和变体可以重置），但接 dev 环境的真实模型、Guardrail 和 Knowledge Base，每例 3 次（NFR2.3），输出带模型标识和数据版本的基线表。（2）对部署好的 dev Runtime 跑冒烟用例：一条红线消息、一次他人车辆查询、一次转人工，使用 Cognito 测试用户的令牌 | 红线召回 100%；确定性字段 3 次一致；pii_leaks 和 cross_tenant_disclosures 为 0；首答时长写入基线表；冒烟用例全部通过 |
| 10 | 人工审批 | 技术负责人和业务负责人查看基线表后审批 | 审批通过 |
| 11 | 部署 prod | 与第 8 步相同，使用 `env=prod` | 部署成功，冒烟测试通过（一条红线消息返回 RED 和固定话术） |

## 部署策略与回滚

- **部署策略**：AgentCore Runtime 每次发布生成新的不可变版本，端点切换到新版本。
- **回滚**：把 Runtime 端点指回上一个版本。模型标识、Guardrail 版本和提示词版本都写在 SSM 参数和镜像中，回滚时一起恢复，基线表中记录的推理配置保持可对照。
- **知识库回滚**：用 U3 导入命令的 `--from-clauses` 选项，重新导入上一版本的 `clauses.json`。

## 密钥管理

- 流水线通过 OIDC 角色访问 AWS，不使用长期访问密钥。
- 签名密钥、trace 盐、Cognito M2M 客户端密钥都从 Secrets Manager 读取，不写进镜像和环境变量。

## Sources

- `construction/u4-conversation/infrastructure-design/infrastructure-specification.md`、`construction/u4-conversation/nfr-requirements/`、`construction/u4-conversation/functional-design/functional-spec.md`
- `construction/u2-business-tools/infrastructure-design/cicd-pipeline.md`
