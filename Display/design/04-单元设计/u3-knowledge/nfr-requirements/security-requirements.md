# 安全需求：U3 u3-knowledge

依据：
- `inception/requirements-analysis/requirements.md`（NFR1 至 NFR8）
- `construction/u3-knowledge/functional-design/rules.md`（BR1.1 至 BR2.4）
- `construction/u3-knowledge/functional-design/functional-spec.md`

| ID | 需求 | 来源 | 验收方式 |
|---|---|---|---|
| NFR2.1 | 本地检索的结果是确定的：相同的条款集和查询，输出的条款号顺序必须相同；分数相同时按 clause_id 排序 | NFR2，BR2.2 | 单元测试：同一查询运行 3 次，结果一致 |
| NFR3.1 | 导入时不处理任何个人信息。条款正文来自知识库文档，导入前检查正文中有没有手机号或 17 位 VIN 格式的字符串；发现就让导入失败 | NFR3，BR1.1 | 单元测试：正文含手机号的文档导入失败 |
| NFR4.1 | 检索只按车辆档案的元数据过滤。查询中没有车型时，只返回通用条款（`*`），其他车型的条款不出现在结果中 | NFR4，BR2.1 | 单元测试：用构造的 YY 品牌条款验证，XX 品牌查询不会返回它 |
| NFR5.1 | 导入只读取 `02-知识库/`；路径中含 `04-黄金数据集` 时拒绝导入，防止答案进入检索上下文 | NFR5，BR1.4 | 单元测试 |
| NFR6.1 | 检索返回的每条结果都带 clause_id，供 U4 写入 trace 和 citations | NFR6，BR2.2 | 单元测试 |
| NFR7.1 | 本地检索 13 条条款时，单次耗时不超过 50 毫秒；Bedrock 检索超时设为 2 秒，超时后按 BR2.3 降级 | NFR7，BR2.3 | 单元测试测本地耗时；Bedrock 超时用桩模拟 |
| NFR8.1 | 本地检索和导入（本地模式）不需要网络和 AWS 凭证；Bedrock 实现放在可选依赖 `boto3` 之后，单元测试用桩替代 | NFR8 | 无网络环境下 `pytest` 通过 |

## 不适用于本单元的需求

- NFR1（红线零漏判）：U3 不做红线判定。红线固定话术由 U1 的路由对照表和 U4 的答复生成负责。

## 威胁与控制

| 威胁 | 控制措施 |
|---|---|
| 检索结果中混入其他车型的条款 | 按车辆档案元数据过滤，并且只接受通用条款作为补充 |
| 评测答案泄露到检索上下文 | 导入路径白名单；导入时拒绝黄金集路径 |
| 知识文档中带入个人信息 | 导入前检查手机号和 VIN 格式 |
| 部署时的访问权限过宽 | Bedrock 检索只授予指定 Knowledge Base 的 `bedrock:Retrieve` 权限，具体在基础设施设计中定义 |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u3-knowledge/functional-design/rules.md`、`construction/u3-knowledge/functional-design/functional-spec.md`
