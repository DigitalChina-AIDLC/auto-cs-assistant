# 技术选型：U3 u3-knowledge

依据：
- `inception/requirements-analysis/requirements.md`：Python [Q4]、us-east-1 [Q5]、Bedrock Knowledge Bases
- `construction/u3-knowledge/functional-design/functional-spec.md`
- `construction/u3-knowledge/functional-design/rules.md`

| 项目 | 选择 | 理由 |
|---|---|---|
| 语言 | Python 3.12 | 与 U1 一致，需求约束 Q4 |
| 包 | `autocs_knowledge`，放在同一个 `pyproject.toml` 下，src 布局 | 与 U1 共用构建和测试配置 |
| 数据模型 | pydantic v2 | 与 U1 一致 |
| 本地检索 | 纯 Python 实现，用字符二元组重合度打分 | 13 条条款规模很小，不需要向量库；结果确定，可以离线运行 |
| 部署检索 | boto3 `bedrock-agent-runtime.retrieve`，带元数据过滤，区域 us-east-1 | 需求约束中的 Bedrock Knowledge Bases |
| 导入上传 | boto3 `s3.put_object` 加 `bedrock-agent.start_ingestion_job` | Knowledge Base 从 S3 数据源同步 |
| 可选依赖 | `boto3` 放在 `[project.optional-dependencies] aws` | 本地开发和测试不依赖 AWS SDK |
| 测试 | pytest；Bedrock 和 S3 调用通过注入的客户端桩替代 | 测试可以离线运行 |

## 不采用的方案

- **本地向量库（例如 FAISS）**：条款数量太少，引入后需要嵌入模型，结果也不再确定。
- **只用 Bedrock KB、不做本地实现**：评测和演示都要依赖 AWS，不符合 NFR8。

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u3-knowledge/functional-design/functional-spec.md`、`construction/u3-knowledge/functional-design/rules.md`
