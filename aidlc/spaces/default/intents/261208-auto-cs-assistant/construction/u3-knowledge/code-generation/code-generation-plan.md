# 代码生成计划：U3 u3-knowledge

## Summary

- Builds: 知识库包 `autocs_knowledge`，包含按二级标题切片的导入命令（本地模式和 Bedrock 模式），以及按车型元数据过滤的检索接口（本地实现和 Bedrock 实现）
- Touches: `pyproject.toml`（加入新包和可选依赖 aws）、`src/autocs_knowledge/`（含 `data/clauses.json`）、`tests/u3_knowledge/`
- Tests: 约 14 个 pytest 单元测试，Bedrock 和 S3 调用都用注入的桩

## 依据

- 功能设计：`construction/u3-knowledge/functional-design/`，包括 entities.md、rules.md（BR1.1 至 BR2.4）、functional-spec.md
- NFR 需求：`construction/u3-knowledge/nfr-requirements/`，包括 security-requirements.md（NFR2.1 至 NFR8.1）、tech-stack-decisions.md
- 基础设施：`construction/u3-knowledge/infrastructure-design/cicd-pipeline.md`
- 单元定义：`inception/units-generation/unit-of-work.md`（U3）；需求：FR5.1、FR10.1
- Testing Contract：test-after，Minimal，express

## 实现步骤

- [ ] **Step 1：项目结构与配置**
  - 修改 `pyproject.toml`：在包列表中加入 `autocs_knowledge`；新增 `[project.optional-dependencies] aws = ["boto3>=1.34"]`；把 `data/*.json` 声明为 `autocs_knowledge` 的包数据。
  - 新建 `src/autocs_knowledge/__init__.py` 和 `py.typed`。
- [ ] **Step 2：测试运行器**
  - 新建 `tests/u3_knowledge/__init__.py` 和 `conftest.py`。conftest 提供两个 fixture：一个是知识库源目录（资料中的 `02-知识库/`），另一个是用临时目录构造的测试文档。
  - 测试命令：`python -m pytest tests/u3_knowledge -q`。
- [ ] **Step 3：数据模型与导入（实现）**
  - `src/autocs_knowledge/models.py`：定义 KnowledgeClause、RetrievalQuery、RetrievalHit，以及 RetrievalResult。RetrievalResult 包含 `hits`、`error`（取值为 None 或 RETRIEVAL_UNAVAILABLE）、`source`（取值为 local 或 bedrock）和 `latency_ms`。前三个实体来自 entities.md；RetrievalResult 是 functional-spec.md 对外接口中 `search` 的返回值，本步把它的字段写明。
  - `src/autocs_knowledge/ingest.py`：
    - `parse_document(path)`：按 BR1.1 切片。标题用正则 `^##\s+([A-Z]{3}-\d{2})\s*·\s*(.+)$` 匹配，允许“·”两侧有空格。一级标题和第一个二级标题之前的前言不算条款。同一文件中条款号重复、标题没有条款号、正文为空，这三种情况都抛出 `IngestError`，报错信息带文件名和行号。
    - `ingest(source_dir, metadata_map=None)`：
      - BR1.2：跨文件检查条款号唯一。
      - BR1.3：元数据映射文件是一个可选的 JSON，结构为 `{clause_id: {brand, model, model_year, powertrain, topics}}`；没有映射的条款，四项元数据都填 `*`，`topics` 留空。
      - BR1.4：路径中含 `04-黄金数据集` 时直接拒绝。
      - NFR3.1：正文中出现大陆手机号（1 开头的 11 位数字）或 17 位 VIN（不含 I、O、Q 的大写字母和数字）时，导入失败。
    - 命令行 `python -m autocs_knowledge.ingest --source <dir> --target local|bedrock [--from-clauses <file>]`：
      - `local` 模式写出 `clauses.json`。
      - `bedrock` 模式（BR1.5）逐条上传 `<clause_id>.txt` 和 `<clause_id>.txt.metadata.json`。上传前列出数据源前缀下的现有对象，删除已不存在的旧条款及其元数据文件，然后调用 `start_ingestion_job` 并轮询，直到作业完成或失败。失败时以非零状态退出。
      - `--from-clauses` 直接使用已有的 `clauses.json`，供回滚时使用。
      - Knowledge Base ID、数据源 ID、桶名和前缀从环境变量 `AUTOCS_KB_ID`、`AUTOCS_KB_DATA_SOURCE_ID`、`AUTOCS_KB_BUCKET`、`AUTOCS_KB_PREFIX` 读取。
  - `src/autocs_knowledge/data/clauses.json`：对资料 `02-知识库/` 运行一次本地导入后生成，共 13 条条款。
- [ ] **Step 4：数据模型与导入（测试）**
  - `tests/u3_knowledge/test_ingest.py`，包含以下测试：
    1. 资料中的 4 份文档切出 13 条条款，条款号集合正确。
    2. 标题中“·”两侧有无空格都能解析。
    3. 两个文件中有相同的条款号时导入失败。
    4. 正文为空时导入失败。
    5. 路径中含 `04-黄金数据集` 时被拒绝。
    6. 正文含手机号时导入失败。
    7. 没有元数据映射时，四项元数据都是 `*`。
    8. 包内的 `clauses.json` 与重新导入的结果一致。
    9. bedrock 模式使用桩客户端：上传了元数据文件，删除了旧条款，同步作业失败时以非零状态退出。
- [ ] **Step 5：检索（实现）**
  - `src/autocs_knowledge/retriever.py`：
    - `Retriever` 协议，包含 `search(query) -> RetrievalResult` 和 `get_clause(clause_id)` 两个方法（BR2.4）。
    - `LocalRetriever`：
      - 按 BR2.1 过滤：每一项元数据要么等于查询值，要么是 `*`；查询中为空的项只匹配 `*`。
      - 按 BR2.2 打分：查询文本与条款的 title、body、topics 做字符二元组重合度打分。分数低于 0.05 的条款不返回。分数相同时按 clause_id 排序。最多返回 top_k 条。
      - 默认从包内的 `clauses.json` 加载条款；文件缺失时抛出 `KnowledgeUnavailableError`，不返回空库。
    - `BedrockRetriever`：
      - 调用 `bedrock-agent-runtime.retrieve`，带元数据过滤条件；client 由调用方注入。
      - 超时由 boto3 的 `read_timeout=2` 控制，单次请求，不重试。
      - 出错时返回 `hits=[]` 和 `error=RETRIEVAL_UNAVAILABLE`（BR2.3）。
      - 从返回结果的元数据中读取 clause_id。
  - 查询文本的脱敏不在本单元做。调用方 U4 必须先调用 U1 的 `mask_text` 再组装查询；这一约定写在 `retriever.py` 的 docstring 中。
- [ ] **Step 6：检索（测试）**
  - `tests/u3_knowledge/test_retriever.py`，包含以下测试：
    1. “早上打不着火 仪表很暗”能命中 TRI-02。
    2. 查询中的车型为 XX 品牌时，构造的 YY 品牌条款不会返回；没有车辆时只返回通用条款。
    3. 低于分数阈值的条款不返回。
    4. 同一查询运行 3 次，结果一致。
    5. `get_clause("TRI-01")` 返回条款正文；不存在的条款号返回 None。
    6. 本地检索 13 条条款的耗时小于 50 毫秒。
    7. BedrockRetriever 使用桩：超时或异常时返回空结果和 RETRIEVAL_UNAVAILABLE；正常返回时能解析出 clause_id。
  - 运行 `python -m pytest tests/u3_knowledge -q`、`python -m ruff check src/autocs_knowledge tests/u3_knowledge`、`python -m mypy src/autocs_knowledge`。
- [ ] **Step 7：文档与追溯**
  - 在每个模块的 docstring 中写明它实现的 BR 编号。
  - 编写 code-summary.md 和 traceability.json。

## 不在本单元内

- Knowledge Base、数据源桶和 IAM 资源的定义：由 U4 的基础设施规格负责。
- API 接口层和前端：本单元是库，不涉及。

## Assumptions

- Step 3 中 RetrievalResult 的 `error`、`source`、`latency_ms` 三个字段，是为了满足 BR2.3 的降级要求和 U4 写 trace 的需要而增加的。它们只是返回值，不持久化。

## Testing Contract

```json
{
  "version": 1,
  "methodology": "test-after",
  "source": "org",
  "ordering": "implement each applicable testable layer, then write and run that layer's tests.",
  "scope": "express",
  "test_strategy": "minimal",
  "project_type": "greenfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. The specific\nmethodology (TDD, BDD, ATDD, or classic test-after) is affirmed at\npractices-discovery and recorded in `team.md` under this heading with explicit\n`Methodology` and `Ordering` fields; Code Generation resolves those fields\nindependently from coverage, tooling, and scope notes.\n\nWhen no posture has been affirmed, our default per scope is:\n- **Methodology**: test-after\n- **Ordering**: implement each applicable testable layer, then write and run\n  that layer's tests.\n- `mvp`, `enterprise`, `feature`, `infra` add an 80% line-coverage\n  floor and CI execution before merge.\n- `bugfix`, `security-patch` add a targeted regression for the specific\n  bug/vulnerability and require the existing suite to remain green.\n- `express` uses the Minimal strategy: requirement-driven unit tests (one per\n  requirement, with a happy-path floor per component); existing tests remain\n  green.\n- `poc`, `refactor`, `workshop`, `classic` add no extra new-test floor and require the\n  existing suite to remain green.\n\nThe active `Test Strategy` still applies in every scope and determines test\nvolume/types. Scope floors are additive; they never reduce or replace the\nselected strategy.\n\nBuild and Test verifies defined coverage floors and affirmed quality targets;\nthey may not be weakened to make a step pass.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    }
  ],
  "obligations": {
    "strategy": "minimal",
    "strategy_volume": [
      "One verifiable test per requirement at the narrowest effective level.",
      "At least one happy-path unit test per component.",
      "Unit tests are the default; a bugfix/security scope floor may require an integration or E2E regression when that is the narrowest level that reproduces the defect."
    ],
    "scope_floor": [
      "Keep the existing test suite green.",
      "This scope adds no extra new-test floor beyond the selected test strategy."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "test-after",
    "runner_step": "Bootstrap the minimal test runner/configuration and record the exact unit-scoped command.",
    "runner_ready_before_first_test": true,
    "testable_layers": [
      "Data model / database behavior",
      "Repository / data access",
      "Business logic",
      "API / endpoint",
      "Frontend behavior"
    ],
    "steps": [
      "Project structure and production configuration skeleton.",
      "Bootstrap the minimal test runner/configuration and record the exact unit-scoped command.",
      "Data model / database behavior - implement.",
      "Data model / database behavior - write and run its tests after implementation.",
      "Repository / data access - implement.",
      "Repository / data access - write and run its tests after implementation.",
      "Business logic - implement.",
      "Business logic - write and run its tests after implementation.",
      "API / endpoint - implement.",
      "API / endpoint - write and run its tests after implementation.",
      "Frontend behavior - implement.",
      "Frontend behavior - write and run its tests after implementation.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:ce2f02ea46044b6608f869d46a335f95f0cb02f9f57ff69f9bb9eec3eaffe578",
  "contract_sha256": "sha256:84a5a3e61887c7d1c1b47e52b3e4f07013bf47372f8d52d0a6cb13a845efc046"
}
```
