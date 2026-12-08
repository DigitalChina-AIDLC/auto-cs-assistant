# 实体模型：U3 u3-knowledge

依据：
- `inception/units-generation/unit-of-work.md`（U3）
- `inception/domain-design/components.md`（KnowledgeIngestor、KnowledgeRetriever）
- `inception/requirements-analysis/requirements.md`（FR5.1、FR10.1）
- 项目资料 `02-知识库/` 下的 4 份文档

```yaml
entities:
  - name: KnowledgeClause
    description: 知识库中的一条条款，按文档的二级标题切出。
    attributes:
      - { name: clause_id, type: string, required: true, unique: true, constraints: "取二级标题中“·”之前的条款号，形如 TRI-01、CSR-04；正则 ^[A-Z]{3}-\\d{2}$" }
      - { name: title, type: string, required: true, constraints: "二级标题中“·”之后的文字" }
      - { name: body, type: string, required: true, constraints: "二级标题下的正文，去掉首尾空白，非空" }
      - { name: source_doc, type: string, required: true, constraints: "来源文件名，例如 01-安全红线与故障分诊.md" }
      - { name: brand, type: string, required: true, default: "*", constraints: "\"*\" 表示适用于所有品牌" }
      - { name: model, type: string, required: true, default: "*" }
      - { name: model_year, type: string, required: true, default: "*" }
      - { name: powertrain, type: string, required: true, default: "*", allowed: ["*", ICE, HEV, PHEV, BEV, FCEV] }
      - { name: topics, type: "list<string>", required: false, constraints: "检索时用到的关键词，例如 无法启动、胎压、救援" }
    constraints:
      - clause_id 在整个知识库中唯一
    relationships: []

  - name: RetrievalQuery
    description: 一次检索请求。
    attributes:
      - { name: text, type: string, required: true, constraints: "由 U4 组装：意图、症状码和车主原话" }
      - { name: brand, type: string, required: false, constraints: "取自车辆档案；为空时只检索通用条款" }
      - { name: model, type: string, required: false }
      - { name: model_year, type: string, required: false }
      - { name: powertrain, type: string, required: false }
      - { name: top_k, type: integer, required: true, default: 4, min: 1, max: 10 }

  - name: RetrievalHit
    description: 检索返回的一条结果。
    attributes:
      - { name: clause_id, type: string, required: true }
      - { name: title, type: string, required: true }
      - { name: body, type: string, required: true }
      - { name: score, type: decimal, required: true, min: 0 }
    relationships:
      - { to: KnowledgeClause, cardinality: "多对一", direction: "RetrievalHit 指向 KnowledgeClause" }
```

## 实体概览

- **KnowledgeClause**：切片后的条款。资料目前只有 4 份通用文档，没有按车型拆分的用户手册，所以全部条款的车型元数据都是 `*`，表示通用（需求的假设部分有说明）。主机厂核定的分车型手册接入后，只需给新条款填写具体的元数据，检索规则不用改。
- **RetrievalQuery、RetrievalHit**：检索的输入和输出。条款号作为引用来源返回。按设计，必需引用由 U1 的路由对照表 BR6.1 决定，检索结果只用来补充引用（见 rules.md BR2.3）。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/domain-design/components.md`、`inception/requirements-analysis/requirements.md`
- 项目资料：`汽车行业智能客服系统资料包/README.md`（按二级标题切片并保留条款号），`02-知识库/` 下的 4 份文档
