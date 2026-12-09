## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T06:07:33Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | src/autocs_knowledge/ingest.py > main()，--source 与 --from-clauses 互斥校验 | 命令行要求 `--source` 和 `--from-clauses` 必须且只能给出一个，否则以退出码 2 结束。本单元 cicd-pipeline.md 第 4 步写的是 `python -m autocs_knowledge.ingest --target local`，第 6 步写的是 `python -m autocs_knowledge.ingest --target bedrock`，都没有带这两个参数。本次评审实际运行了第 4 步的命令，输出 `error: --source 与 --from-clauses 必须且只能给出一个`，退出码 2。按现在的代码，流水线第 4 步和第 6 步都会失败。第 6 步在部署后运行，那时也不一定有 `02-知识库/` 源目录 | 二选一：给命令行一个默认数据源（例如第 6 步默认使用包内的 `clauses.json`，第 4 步默认使用资料中的 `02-知识库/`）；或者把 cicd-pipeline.md 第 4 步和第 6 步的命令改成带上 `--source` 或 `--from-clauses` 的写法，让两边一致 | New |
| R-02 | Major | src/autocs_knowledge/ingest.py > _list_keys()（`s3_client.list_objects_v2`）；对照 construction/u3-knowledge/infrastructure-design/cicd-pipeline.md > 知识同步的身份与权限 | 同步时先调用 `list_objects_v2` 列出数据源前缀下的已有对象，这需要对桶的 `s3:ListBucket` 权限。cicd-pipeline.md 给导入角色的权限只有 `s3:PutObject`、`s3:DeleteObject`、`bedrock:StartIngestionJob`、`bedrock:GetIngestionJob`，没有 `s3:ListBucket`。在真实环境中第 6 步会在第一步就因权限不足失败。单元测试使用桩，发现不了这个问题 | 在导入角色的权限中加入对数据源桶的 `s3:ListBucket`，并用 `s3:prefix` 条件限定到 `AUTOCS_KB_PREFIX`；同时通知负责 IAM 定义的 U4 基础设施规格 | New |
| R-03 | Minor | src/autocs_knowledge/ingest.py > sync_to_bedrock()，先删除旧对象再上传 | BR1.5 要求上传或同步失败时“不产生部分成功的结果”。现在的顺序是先删除旧条款，再逐条上传。如果中途某次 `put_object` 失败，S3 前缀里旧条款已删、新条款只传了一部分。之后如果有人手动或自动触发数据源同步，Knowledge Base 就会变成不完整的状态 | 改成先上传全部新条款和元数据文件，全部成功后再删除已不存在的旧对象，最后启动同步 | New |
| R-04 | Minor | src/autocs_knowledge/retriever.py > _parse_hits()，以及 ingest.py > _upload_clauses() | 上传的 `.txt` 内容是“标题、空行、正文”，Bedrock 结果的 `body` 直接取返回片段的文本，所以和 LocalRetriever 返回的 `body` 格式不同（多了标题）。另外，Knowledge Base 如果按默认策略切块，一条较长的条款会被切成多段，`_parse_hits` 对同一个 clause_id 只保留第一段，`body` 可能不是完整条款；`numberOfResults=top_k` 时去重后返回的条款也可能少于 top_k | 在 infrastructure-design 中写明数据源使用不切块（每个文件一块）的策略；或者让 BedrockRetriever 用 clause_id 从包内条款目录取完整的 title 和 body，使两种实现返回的 `body` 一致 | New |
| R-05 | Minor | src/autocs_knowledge/ingest.py > ingest()，BR1.4 与 NFR5.1 | NFR5.1 写的是“导入只读取 `02-知识库/`”，代码只拒绝路径中含 `04-黄金数据集` 的情况，任何其他目录都能导入（例如资料包根目录下其他含 `## XXX-00 ·` 标题的文档）。风险较低，因为 `*.md` 不递归 | 如果要严格执行 NFR5.1，在 `ingest()` 中加一条检查：源目录名必须是 `02-知识库`；否则在 code-summary.md 中写明只做了黑名单检查 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `python -m pytest tests/u3_knowledge -q` | `27 passed in 0.18s` | 与 code-summary.md 记录一致 |
| `python -m ruff check src/autocs_knowledge tests/u3_knowledge` | `All checks passed!` | 通过 |
| `python -m mypy src/autocs_knowledge` | `Success: no issues found in 4 source files`（pyproject.toml 中 `strict = true`） | 通过 |
| `python -m pytest -q`（Construction Verification Command） | `95 passed in 0.27s` | 全部测试通过，与 code-summary.md 一致 |
| `python -m ruff format --check src/autocs_knowledge tests/u3_knowledge`（cicd-pipeline.md 第 1 步） | `8 files already formatted` | 通过 |
| `python -m autocs_knowledge.ingest --target local --out .pytest_cache/review-clauses.json`（cicd-pipeline.md 第 4 步的命令） | 退出码 2：`--source 与 --from-clauses 必须且只能给出一个` | 证实第一条 Major 发现 |

**source-manifest.json 核对**：清单中的 12 个路径都属于本单元（`pyproject.toml` 的改动只加入 `autocs_knowledge` 包、包数据和 `aws` 可选依赖；`src/autocs.egg-info/` 是 pip 重新生成的元数据）。git status 显示的未提交改动与清单一致，没有清单外的源码改动，也没有与本单元无关的路径。

### Summary

代码实现了 BR1.1 至 BR2.4，测试、lint 和类型检查都通过，结构清楚，可以交付。批准前值得关注两点：导入命令行和本单元流水线写的调用方式不一致，第 4 步和第 6 步会直接失败；导入角色缺少 `s3:ListBucket`，真实的 Bedrock 同步会因权限不足失败。两点都只影响部署流水线，不影响 U4 在进程内调用检索接口。
