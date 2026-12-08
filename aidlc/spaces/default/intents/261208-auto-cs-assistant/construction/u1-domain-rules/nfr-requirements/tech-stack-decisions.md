# 技术选型：U1 u1-domain-rules

依据：`inception/requirements-analysis/requirements.md`（约束：Python [Q4]）、`construction/u1-domain-rules/functional-design/functional-spec.md`（纯函数库）、`construction/u1-domain-rules/functional-design/rules.md`。

| 项目 | 选择 | 理由 |
|---|---|---|
| 语言 | Python 3.12 | 需求约束 Q4；与 Strands Agents、AgentCore 的 Python SDK 一致 |
| 数据模型 | pydantic v2 | 对规则文件和槽位做强类型校验；加载失败时给出明确错误（BR1.1） |
| 规则与词典文件 | JSON（`业务规则.json` 原样读取，词典另存为 `redline_lexicon.json`） | 规则直接沿用资料中的版本，不复制数值；词典单独版本化，便于法务签字后替换 |
| 文本匹配 | Python 标准库（`unicodedata` 做归一化，`re` 做匹配） | 不引入额外依赖；匹配结果确定 |
| 时间 | 标准库 `datetime` 与 `zoneinfo`（Asia/Shanghai） | 时区统一按北京时间处理（BR1.3） |
| 测试 | pytest | 用于单元测试和参数化的红线口语测试集 |
| 代码检查 | ruff（含格式化）、mypy（strict 模式） | 遵循 org.md 的 Code Style：使用语言默认的格式化和代码检查工具 |
| 打包 | 同一仓库中的 Python 包 `autocs_rules`，用 `pyproject.toml` 管理 | U2 和 U4 直接导入使用，不单独部署 |

## 不采用的方案

- **规则引擎框架（例如 durable-rules）**：规则数量少，逻辑简单，引入框架会增加依赖，也会让判定过程更难追踪。
- **用模型分类红线**：不符合 ADR-002 和 FR2.1，判定结果也无法复现。

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/domain-design/decisions.md`（ADR-002）、`construction/u1-domain-rules/functional-design/functional-spec.md`、`construction/u1-domain-rules/functional-design/rules.md`
