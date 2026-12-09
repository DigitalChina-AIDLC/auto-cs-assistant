# 技术选型：U5 u5-golden-evaluator

依据：`inception/requirements-analysis/requirements.md`（约束：Python）、`inception/units-generation/unit-of-work.md`（U5 是库，命令行评测器）、`construction/u5-golden-evaluator/functional-design/functional-spec.md`。

| 项目 | 选择 | 理由 |
|---|---|---|
| 语言与包 | Python 3.12，包名 `autocs_evaluator`，与 U1 至 U4 共用 `pyproject.toml`；入口 `python -m autocs_evaluator` | 统一构建与测试 |
| 命令行 | 标准库 `argparse` | 选项很少，不引入新依赖 |
| 数据模型 | pydantic v2（与其他单元一致）；数据集和断言结果都用有类型的对象 | 结构校验和序列化 |
| JSON Pointer | 自己实现取值函数（约 20 行，按 RFC 6901 转义 `~0` 和 `~1`） | 需要区分“路径缺失”和“null”，现成库多数返回默认值 |
| 对话与工具 | 直接引用 U4 的 `ConversationOrchestrator` 及其进程内适配器，和 U2 的 `InProcessToolClient`、`FixtureRun` | 单元边界决定评测器在同一进程内装配 |
| 在线模式 | 引用 U4 的 `StrandsIntentModel`、`StrandsReplyModel` 和 `BedrockGuardrail`；boto3 来自可选依赖 `aws` | 与 U4 一致，不重复实现 |
| 输出 | `baseline.md`（Markdown 表格）和 `baseline.json`；失败用例的 trace 为 JSON 文件 | 人读和机读各一份 |
| 哈希 | 标准库 `hashlib.sha256` | 数据版本 |
| 依赖分组 | 不新增第三方依赖 | 评测器只用已有依赖 |
| 测试 | pytest；评测器的断言逻辑用小型自写数据集和编排器桩测试 | NFR8.3 |

## 不采用的方案

- **用 jsonpointer 或 jsonpath 库**：多数库在路径缺失时抛异常或返回默认值，需要额外封装才能区分缺失和 null，自己实现更直接。
- **把评测器做成 pytest 插件**：失败信息和基线表的格式不好控制，也不便把评测器当作单独的验收命令交给客户。
- **评测器通过 HTTP 调用 `/chat`**：多一层网络和身份头，无法重置夹具和注入时钟，不符合单元边界。

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`、`construction/u5-golden-evaluator/functional-design/functional-spec.md`
