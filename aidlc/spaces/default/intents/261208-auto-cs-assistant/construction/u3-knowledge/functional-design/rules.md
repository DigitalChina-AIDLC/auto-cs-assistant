# 业务规则：U3 u3-knowledge

依据：`inception/requirements-analysis/requirements.md`（FR5.1、FR10.1）、`inception/domain-design/components.md`、`inception/units-generation/unit-of-work.md`（U3），项目资料 README.md 与 `02-知识库/`。

```yaml
rules:
  - id: BR1.1
    statement: 知识文档按二级标题切片，每个二级标题对应一条条款。
    category: constraint
    applies_to: KnowledgeClause
    trigger: 执行导入
    logic: 遇到以“## ”开头的行时开始一条新条款；标题中“·”之前的部分是 clause_id，之后的部分是 title；直到下一个二级标题或文件结尾的内容都是 body
    violation: 标题里没有合法的条款号，或者 body 为空时，导入失败，报出文件名和行号
    source: FR10.1
  - id: BR1.2
    statement: 条款号在整个知识库中唯一。
    category: validation
    applies_to: KnowledgeClause
    trigger: 执行导入
    logic: 如果两个文件中出现相同的 clause_id，导入失败
    violation: 导入失败，并列出重复的条款号
    source: FR10.1
  - id: BR1.3
    statement: 每条条款都带上车型元数据；没有指定车型的条款标记为通用（*）。
    category: policy
    applies_to: KnowledgeClause
    trigger: 执行导入
    logic: 从元数据映射文件中读取 clause_id 对应的 brand、model、model_year、powertrain；映射文件中没有的条款，四项都填 *
    violation: 不适用
    source: FR10.1
  - id: BR1.4
    statement: 黄金数据集不进入检索库。
    category: constraint
    applies_to: 导入范围
    trigger: 执行导入
    logic: 导入只读取 02-知识库/ 目录；如果路径中出现 04-黄金数据集，直接拒绝
    violation: 导入失败
    source: FR10.1
  - id: BR1.5
    statement: 部署环境下，导入的条款以 JSON 文件（每条条款一个文件，并附带元数据）上传到 S3，由 Bedrock Knowledge Bases 同步。本地环境只生成切片文件。
    category: policy
    applies_to: KnowledgeIngestor
    trigger: 执行导入
    logic: 指定了 --target bedrock 时上传并触发同步；默认只把切片写入本地目录
    violation: 上传或同步失败时报错退出，不产生部分成功的结果
    source: FR10.1
  - id: BR2.1
    statement: 检索只按车辆档案的元数据过滤，并且总是包含通用条款。
    category: policy
    applies_to: RetrievalQuery
    trigger: 每次检索
    logic: 条款的每一项元数据都必须满足“等于查询值或为 *”；查询中某一项为空时，该项只匹配 *；车主口述的车型不作为过滤条件
    violation: 不适用
    source: FR5.1
  - id: BR2.2
    statement: 检索结果按相关度排序，最多返回 top_k 条，并返回条款号。
    category: calculation
    applies_to: RetrievalHit
    trigger: 每次检索
    logic: >
      本地实现：对查询文本和条款的 title、body、topics 做字符二元组重合度打分；
      分数相同时按 clause_id 字母顺序排列，保证结果确定。
      Bedrock 实现：使用 Knowledge Bases 的 retrieve 接口，带元数据过滤，返回结果中的 clause_id 元数据。
    violation: 不适用
    source: FR5.1
  - id: BR2.3
    statement: 检索失败不阻断答复：返回空结果并给出错误码，必需引用仍由 U1 的路由对照表提供。
    category: policy
    applies_to: KnowledgeRetriever
    trigger: Bedrock 调用失败或超时
    logic: 捕获异常，返回 hits=[]，error=RETRIEVAL_UNAVAILABLE；不重试超过 1 次
    violation: U4 的答复只使用固定话术和规则结论，不编造手册内容
    source: FR5.1
  - id: BR2.4
    statement: 检索可以按条款号直接取正文，供 U4 把必需引用的条款原文交给答复生成。
    category: policy
    applies_to: KnowledgeRetriever
    trigger: U4 需要某条条款的原文时
    logic: get_clause(clause_id) 返回对应条款；条款不存在时返回 None
    violation: 不适用
    source: FR5.1
```

## 规则汇总

| 规则 | 要点 |
|---|---|
| BR1.1 至 BR1.2 | 按二级标题切片，条款号唯一 |
| BR1.3 | 车型元数据，没有指定时标为通用 |
| BR1.4 | 黄金数据集不进入检索库 |
| BR1.5 | 部署时上传到 S3 并同步到 Bedrock KB；本地只生成切片 |
| BR2.1 | 按车辆档案元数据过滤，通用条款始终包含在内 |
| BR2.2 | 确定性的本地打分，或调用 Bedrock retrieve |
| BR2.3 | 检索失败时降级处理，不编造内容 |
| BR2.4 | 按条款号直接取正文 |

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`、`inception/units-generation/unit-of-work.md`
- 项目资料：`汽车行业智能客服系统资料包/README.md`、`02-知识库/`
