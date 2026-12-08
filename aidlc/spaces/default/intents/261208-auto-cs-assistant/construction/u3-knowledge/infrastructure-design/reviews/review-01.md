## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T05:52:10Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/infrastructure-design/cicd-pipeline.md > 流水线阶段 第 6 步 | 第 6 步只写了把条款上传到 S3 再同步。部署模式下按 brand、model、model_year、powertrain 过滤（tech-stack-decisions.md 中 `retrieve` 带元数据过滤，NFR4.1）要求每个条款文件旁边有 Bedrock 能识别的元数据文件（`<文件名>.metadata.json`）。文中没有说明上传这些元数据文件，也没有说明清理旧条款时连同元数据文件一起删除。缺了它们，部署后的车型过滤不起作用，而 NFR4.1 只在本地实现上做了单元测试，流水线发现不了。 | 在第 6 步写明每条条款同时上传对应的元数据文件（字段与 KnowledgeClause 的车型字段一致，通用条款的标记方式也写清），清理旧文件时一并处理；在通过条件里加一项部署后检查，例如用一个构造的车型查询验证过滤生效。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/infrastructure-design/cicd-pipeline.md > 发布与回滚 | 回滚做法是“用上一个版本的 clauses.json 重新执行第 6 步”。但 functional-spec.md 中导入接口是 `ingest(source_dir, ...)`，WF1 从 `02-知识库/*.md` 读取并重新切片，没有以现成 clauses.json 作为输入的方式。按现有接口，回滚只能检出上一版本的源文档重新切片，和文中说法不一致，开发者无法照着实现。 | 二选一并写明：为导入命令增加以 clauses.json 为输入直接上传的方式（并同步更新功能规格的接口说明），或者把回滚改成检出上一个发布版本的源码后重新执行第 6 步。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/infrastructure-design/cicd-pipeline.md > 知识同步的身份与权限 | 导入角色只有 `s3:PutObject` 和 `s3:DeleteObject`。“发布与回滚”要求先找出数据源前缀下已经不存在的旧条款文件再删除，这需要列出前缀下的对象，即对该桶（限定前缀）的 `s3:ListBucket`。按现有权限清理这一步会被拒绝。 | 在导入角色权限中加入限定到数据源前缀的 `s3:ListBucket`，或者改为不需要列举的清理方式（例如按上一版本清单删除）并写明。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/infrastructure-design/cicd-pipeline.md > 流水线阶段 第 6 步、知识同步的身份与权限 | 第 6 步需要 Knowledge Base ID、数据源 ID（`start_ingestion_job` 必填）和桶名，这些都由 U4 的基础设施规格定义，但文中没有说明它们怎么传给导入命令（例如读取 U4 部署输出、环境变量或参数）。同时 traceability.json 中 NFR4.1 的目标“Retrieve permission scoped to one Knowledge Base”落在 U4 的产出上，本单元无法核对。这是与 U4 的集成点，本次审查未打开 U4 内容。 | 写明第 6 步从哪里取得 Knowledge Base ID、数据源 ID 和桶名，以及导入角色由哪个单元创建；在 U4 的基础设施设计审查时核对 Knowledge Base、数据源桶、导入角色和 `bedrock:Retrieve` 范围确实已定义。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/infrastructure-design/cicd-pipeline.md > 流水线阶段 第 6 步 | 知识同步安排在 U4 部署成功之后。新版本 U4 上线到同步完成之间，以及同步失败时（Knowledge Base 保留上一次内容），新代码会面对旧条款，文中没有说明这种不一致是否可以接受。 | 说明这个时间窗口可以接受的理由，或者把知识同步移到 U4 切换流量之前（Knowledge Base 首次创建后），同步失败时不继续发布。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/infrastructure-design/cicd-pipeline.md > 流水线阶段 第 4 步 | 通过条件写死为“共 13 条条款”。知识库文档一旦增减条款，流水线就会失败，需要改流水线配置。 | 把条件改为与源文档二级标题数量一致且条款号无重复，或者说明 13 是有意固定的检查值以及修改时的流程。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| linter | 未运行 | 产出中没有 TypeScript 或 JavaScript 片段，不适用 |
| type-check | 未运行 | 产出中没有 TypeScript 或 JavaScript 片段，不适用 |

### Summary

构建、测试和打包步骤清楚，可离线运行，导入与检索身份分离合理。需要在批准前权衡的是部署模式下元数据文件缺失会让车型过滤失效，以及回滚做法与导入接口不一致；另有清理权限缺 ListBucket 和与 U4 的 ID 传递未写明等小问题。
