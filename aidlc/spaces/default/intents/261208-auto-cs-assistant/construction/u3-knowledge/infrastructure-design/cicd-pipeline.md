# 构建与交付流水线：U3 u3-knowledge

依据：
- `inception/domain-design/components.md`（KnowledgeIngestor、KnowledgeRetriever，外部依赖 Bedrock Knowledge Bases 和 S3）
- `construction/u3-knowledge/functional-design/functional-spec.md`（WF1 导入、WF2 检索）
- `construction/u3-knowledge/nfr-requirements/security-requirements.md`
- `construction/u3-knowledge/nfr-requirements/tech-stack-decisions.md`

本方案跳过了 NFR Design，所以没有安全设计和逻辑组件文档，这里以 NFR Requirements 的产出为依据。

U3 是一个库，随 U4 一起打包。它用到的 Knowledge Base、S3 数据源桶以及各自的 IAM 权限，在 U4 的基础设施规格中统一定义。原因是 U4 是唯一调用检索的服务。本文只描述 U3 自身的构建、测试，以及知识导入这一步怎么放进交付流程。

## 流水线阶段

| 顺序 | 阶段 | 内容 | 通过条件 |
|---|---|---|---|
| 1 | 代码检查 | `ruff check` 和 `ruff format --check`，范围为 `src/autocs_knowledge`、`tests/u3_knowledge` | 无错误 |
| 2 | 类型检查 | `mypy --strict src/autocs_knowledge` | 无错误 |
| 3 | 单元测试 | `pytest tests/u3_knowledge`。覆盖切片、条款号唯一、黄金集路径拒绝（NFR5.1）、个人信息检查（NFR3.1）、元数据过滤（NFR4.1）、结果确定（NFR2.1）、本地耗时（NFR7.1）、Bedrock 超时降级（使用桩） | 全部通过，无网络 |
| 4 | 本地切片产物 | 运行 `python -m autocs_knowledge.ingest --target local`，生成 `clauses.json` | 共 13 条条款 |
| 5 | 打包 | 与 U1 同一个 wheel（同一 `pyproject.toml`），`clauses.json` 作为包数据一起打包 | 构建成功 |
| 6 | 知识同步（部署后） | 部署流水线在 U4 部署成功后运行 `python -m autocs_knowledge.ingest --target bedrock`，上传到 S3 并启动 Knowledge Base 同步，然后等待同步完成 | 同步作业状态为 COMPLETE，失败条款数为 0 |

第 1 步到第 5 步不需要 AWS 凭证（NFR8.1）。只有第 6 步需要。

## 知识同步的身份与权限

- 第 6 步使用部署流水线中单独的导入角色，权限只有两项：
  - 对数据源桶前缀的 `s3:PutObject` 和 `s3:DeleteObject`；
  - 对指定 Knowledge Base 的 `bedrock:StartIngestionJob` 和 `bedrock:GetIngestionJob`。
- 检索使用 U4 运行时角色上的 `bedrock:Retrieve`，只能访问该 Knowledge Base。导入和检索不共用同一个身份。

## 发布与回滚

- 知识条款的版本跟随包版本一起发布。回滚时，用上一个版本的 `clauses.json` 重新执行第 6 步。
- 第 6 步在上传前先清空数据源前缀下已经不存在的旧条款文件，避免已删除的条款继续被检索到。同步失败时，流水线报错停止，Knowledge Base 保留上一次成功同步的内容。

## 密钥管理

本单元不保存任何密钥。第 6 步通过流水线角色的临时凭证访问 AWS，不使用长期访问密钥。

## Sources

- `inception/domain-design/components.md`、`construction/u3-knowledge/functional-design/functional-spec.md`、`construction/u3-knowledge/nfr-requirements/security-requirements.md`、`construction/u3-knowledge/nfr-requirements/tech-stack-decisions.md`
