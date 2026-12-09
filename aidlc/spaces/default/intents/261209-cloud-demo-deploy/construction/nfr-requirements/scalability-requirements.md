# 扩展性需求：云端演示

依据：`inception/requirements-analysis/requirements.md` 的 NFR3、NFR2、FR3.2；`nfr-requirements-questions.md` 的 Q1（本文档里的"本阶段 Q"指它，"需求分析 Q"指 `requirements-analysis-questions.md`）。

结论：不做扩展。演示规模是几个人同时使用，一个实例足够，没有扩缩容、没有多实例。

| ID | 需求 | 验证方式 | 出处 |
|---|---|---|---|
| NFR2.1 | 云上只运行一个应用实例，不配置自动扩缩容。原因：会话和工单存在进程内存里，多个实例之间不共享，请求落到另一个实例就会"会话无效" | 部署后运行实例数恰好为 1（`requirements.md` 的 FR3.2 验收） | NFR2；FR3.2 |

并发处理能力（NFR3.4，同时 5 个演示回合）只在 `performance-requirements.md` 里定义，这里不重复。

## 容量与增长

- 负载：最多 5 人同时使用（本阶段 Q1），没有增长预期；环境只开几天（需求分析 Q2），随后整体删除。
- 数据增长：没有持久数据。会话空闲 30 分钟后失效，但后端只在同一个 `session_id` 再次被读取时才清除过期会话，没有定期清理（`stores.py` 的 `InMemorySessionStore`）。所以进程内存只增不减，有人持续创建会话时会增长到容器被杀为止。在几个人用几天的规模下不会发生；被人刻意刷时会发生，处理见 `security-requirements.md` 的威胁表。
- 并发上限：超过 5 人没有保证，超出后表现没有定义。要支持更多人，需要把会话与工单移出进程内存，这不在本次范围内（`requirements.md` 的"不在范围内"）。
- 模型侧：Bedrock 对这个模型有调用频率配额，几个人的使用量不会触及；被刷时由 Bedrock 限流返回 `UPSTREAM_RATE_LIMITED`，后端已有对应结果码。
