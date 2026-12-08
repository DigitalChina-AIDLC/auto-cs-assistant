# 可扩展性需求：U2 u2-business-tools

依据：`inception/requirements-analysis/requirements.md`（NFR4、NFR7）、`construction/u2-business-tools/functional-design/functional-spec.md`、`construction/u2-business-tools/functional-design/rules.md`。

资料没有给出试点阶段的并发量，只说“SQS 承接 400 高峰积压”。下面的数字是试点阶段的假设，接入真实租户后需要重新评估。

| ID | 需求 | 来源 | 验收方式 |
|---|---|---|---|
| NFR4.3 | 工具服务是无状态服务。会话状态、缓存和工单都存放在外部存储中，部署模式下分别是 ElastiCache 和 SQS，加上 ISV 系统。服务实例可以水平扩展 | NFR4 | 设计审查：进程内的内存实现只用于本地 |
| NFR4.4 | 试点阶段的假设负载：两个租户合计峰值 20 次工具调用每秒；高峰时段工单写入峰值每分钟 30 张，由 SQS 缓冲 | NFR4 | 部署后做冒烟压测，记录实际数据 |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u2-business-tools/functional-design/functional-spec.md`、`construction/u2-business-tools/functional-design/rules.md`
- 项目资料：`01-场景说明.md`「系统与职责」
