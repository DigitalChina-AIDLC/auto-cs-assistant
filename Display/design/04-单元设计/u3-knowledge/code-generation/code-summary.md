# 代码摘要：U3 u3-knowledge

依据：`code-generation-plan.md`（已批准）、`unit-test-instructions.md`、`construction/u3-knowledge/functional-design/`、`construction/u3-knowledge/nfr-requirements/`。Testing Contract 为 `sha256:84a5a3e6...c046`（test-after，Minimal）。

## 文件

| 文件 | 内容 |
|---|---|
| `pyproject.toml`（修改） | 加入 `autocs_knowledge` 包和包数据，新增可选依赖 `aws = ["boto3>=1.34"]` |
| `src/autocs_knowledge/__init__.py`、`py.typed` | 公共接口导出、类型标记 |
| `src/autocs_knowledge/models.py` | KnowledgeClause、RetrievalQuery、RetrievalHit、RetrievalResult |
| `src/autocs_knowledge/ingest.py` | 切片、校验、导入命令行（本地模式和 Bedrock 模式）、`--from-clauses` 回滚；覆盖 BR1.1 至 BR1.5、NFR3.1、NFR5.1 |
| `src/autocs_knowledge/retriever.py` | Retriever 协议、LocalRetriever、BedrockRetriever、元数据过滤条件构造；覆盖 BR2.1 至 BR2.4 |
| `src/autocs_knowledge/data/clauses.json` | 从资料导入的 13 条条款 |
| `tests/u3_knowledge/`（4 个文件） | test_ingest 16 个测试，test_retriever 11 个测试 |
| `src/autocs.egg-info/`（重新生成） | 重新执行 `pip install -e` 后生成 |

## 关键实现决定

- **导入命令行**：增加了 `--out` 参数，默认输出到 `src/autocs_knowledge/data/clauses.json`。`--source` 和 `--from-clauses` 两个参数互斥，不能同时使用。
- **Bedrock 同步**：步骤依次为：
  1. 列出数据源前缀下的已有对象；
  2. 删除旧条款及其元数据文件；
  3. 上传条款文件 `.txt` 和元数据文件 `.txt.metadata.json`；
  4. 启动同步作业，每 5 秒轮询一次，最多轮询 120 次。

  作业状态不是 COMPLETE，或者有任何文档同步失败，都按同步失败处理，退出码为 1。
- **本地打分**：分数等于查询与条款共有的二元组数量除以查询的二元组数量，结果保留 6 位小数，阈值为 0.05。用真实条款测试，“早上打不着火 仪表很暗”只命中 TRI-02，得分 0.25。
- **BedrockRetriever**：
  - 请求只发一次，`read_timeout` 为 2 秒，不重试。
  - `get_clause` 从包内条款目录读取，因为 Knowledge Base 不支持按条款号取文档。
  - 返回结果如果没有 clause_id 元数据，直接跳过；重复的 clause_id 只保留一条。
- **boto3 延迟导入**：boto3 只在 AWS 代码路径中延迟导入，类型标注为 Any。不安装 boto3 也能通过 mypy strict。
- **元数据映射校验**：映射里出现未知字段，或者出现文档中不存在的条款号，导入都会失败。

## 测试结果

| 命令 | 结果 |
|---|---|
| `python -m pytest tests/u3_knowledge -q` | 27 passed |
| `python -m pytest -q`（全部测试） | 95 passed（U1 68 个，U3 27 个） |
| `python -m ruff check src/autocs_knowledge tests/u3_knowledge` | All checks passed |
| `python -m mypy src/autocs_knowledge` | Success: no issues found in 4 source files |

## 写了但这一阶段没有运行的测试

本单元没有这类测试。另外，Bedrock 和 S3 的调用只在桩上测试过，没有调用真实的 AWS 服务。真实接口要等部署后的知识同步那一步（cicd-pipeline.md 第 6 步）才能验证。

## 与计划的差异和遗留问题

- **元数据映射没有命令行入口**：计划里的命令行没有 `--metadata` 参数，所以元数据映射只能通过 Python 接口传入。等以后有分车型的手册时，需要按计划变更流程补上这个参数。
- **构建元数据在版本控制中**：`src/autocs.egg-info/` 被 git 跟踪了。建议把它加入 `.gitignore`，`.gitignore` 的改动由你决定。
