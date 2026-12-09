# 功能规格：U3 u3-knowledge

依据：`inception/units-generation/unit-of-work.md`（U3）、`inception/units-generation/unit-of-work-story-map.md`（FR5.1、FR10.1）、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`。实体以 `entities.md` 为准，规则以 `rules.md` 为准。

## 对外接口（示意）

```text
ingest(source_dir, metadata_map=None, target="local", out_dir=...) -> list[KnowledgeClause]   # BR1.1 至 BR1.5
class Retriever(Protocol):
    def search(query: RetrievalQuery) -> RetrievalResult                    # BR2.1 至 BR2.3
    def get_clause(clause_id: str) -> KnowledgeClause | None                # BR2.4
LocalRetriever(clauses)        # 本地实现，进程内模式使用
BedrockRetriever(kb_id, region) # 部署模式使用
```

## 工作流

### WF1 导入（命令行 `python -m autocs_knowledge.ingest`）

1. 读取 `02-知识库/*.md`。按 BR1.4，路径中包含 `04-黄金数据集` 时直接拒绝。
2. 按 BR1.1 切片，按 BR1.2 校验条款号是否重复。
3. 按 BR1.3 附上元数据。
4. 写出 `clauses.json`。本地模式下，这个文件就是 LocalRetriever 的数据源。
5. 使用 `--target bedrock` 时，按 BR1.5 上传到 S3，并触发 Knowledge Base 的数据源同步。

预期结果：资料中的 4 份文档共切出 13 条条款，分别是 TRI-01 至 TRI-03、MNT-01 至 MNT-03、CSR-01 至 CSR-04、APT-01 至 APT-03。

### WF2 检索

1. U4 根据车辆档案组装 RetrievalQuery。没有车辆时，元数据字段留空。
2. 按 BR2.1 过滤，按 BR2.2 打分排序，返回 top_k 条。
3. 调用失败时，按 BR2.3 返回空结果和错误码。

```mermaid
flowchart TD
  A[RetrievalQuery] --> B{元数据过滤}
  B --> C[候选条款: 匹配车型或通用]
  C --> D[打分排序]
  D --> E[返回 top_k 及 clause_id]
  B -.调用失败.-> F[空结果加 RETRIEVAL_UNAVAILABLE]
```

<!-- Text fallback: 检索请求先按元数据过滤，留下匹配车型的条款和通用条款，再打分排序，返回前 top_k 条及其条款号；调用失败时返回空结果和 RETRIEVAL_UNAVAILABLE。 -->

## 实体关系（由 entities.md 派生）

```mermaid
erDiagram
  KnowledgeClause ||--o{ RetrievalHit : returned_as
  RetrievalQuery ||--o{ RetrievalHit : produces
```

<!-- Text fallback: 一条 KnowledgeClause 可以作为多条 RetrievalHit 返回；一次 RetrievalQuery 产生多条 RetrievalHit。 -->

## 规则汇总（由 rules.md 派生）

| 规则 | 要点 |
|---|---|
| BR1 | 按二级标题切片；条款号唯一；附车型元数据；黄金集不入库；部署时同步到 Bedrock KB |
| BR2 | 按车辆元数据过滤并包含通用条款；本地打分结果确定；检索失败时降级；可按条款号取正文 |

## 边界情况

- 车主没有选择车辆：只检索通用条款。目前全部条款都是通用条款，所以结果与有车辆时相同。
- 资料新增分车型条款后，其他车型的条款不会被检索到。这一点已有单元测试覆盖，测试使用构造出的条款。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-story-map.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`
