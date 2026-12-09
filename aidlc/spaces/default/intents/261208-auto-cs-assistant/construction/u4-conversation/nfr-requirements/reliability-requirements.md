# 可靠性需求：U4 u4-conversation

依据：`inception/requirements-analysis/requirements.md`（NFR2、NFR8）、`construction/u4-conversation/functional-design/rules.md`、`construction/u4-conversation/functional-design/functional-spec.md`。

| 编号 | 需求 | 来源 | 验证方式 |
|---|---|---|---|
| NFR2.1 | 结果确定：同一输入、夹具、变体和时钟下，status、reason、risk_level、symptom_code、safety_interrupt、next_action、source、fetched_at、case_id、queue 每次都相同。这些字段只由代码决定，不取自模型措辞 | NFR2，BR1.2 | 单元测试：同一用例用模型桩运行 3 次，result 完全一致 |
| NFR2.2 | 模型推理使用固定配置：temperature=0，模型标识和提示词版本写入 trace | NFR2 | 单元测试：trace 中有 model_id、temperature、prompt_version |
| NFR2.3 | 意图识别是唯一会影响路由的模型输出。为降低不稳定：输出受 IntentFrame schema 约束；词典能确定的意图（红线、隐私请求、救援请求词）优先用代码判定。通过标准：使用真实模型，评测器把核心 20 例各运行 3 次，NFR2.1 列出的字段在每例的 3 次之间完全一致；不一致的用例记为失败，并在基线表中列出 | NFR2，BR3.3 | 评测器重跑 3 次（FR11.2），部署前在 us-east-1 运行一次 |
| NFR2.4 | 降级而不中断：模型、检索、Guardrails、工具服务任一不可用时，回合仍返回 5 个字段，status 按 functional-spec.md 的错误处理确定；红线回合的固定话术在所有降级情况下都照常输出 | NFR2，BR5.5 | 单元测试：每种依赖分别用失败桩 |
| NFR2.5 | 同一会话的回合串行处理：同一 session_id 的并发请求按到达顺序处理，避免会话状态互相覆盖 | NFR2，BR7.1 | 单元测试：同一会话两个并发请求，会话最终状态正确 |
| NFR2.6 | 工单幂等依赖 U2：U4 对同一回合不重复调用 open_case；请求超时后不自动重试 open_case | NFR2，BR5.1 | 单元测试：工具桩超时后调用次数为 1 |
| NFR8.1 | 进程内模式完全离线：模型、Guardrails 都可以换成桩；工具用 U2 InProcessToolClient，检索用 U3 LocalRetriever；单元测试不需要 AWS 凭证 | NFR8 | 无网络环境下 pytest 通过 |
| NFR8.2 | 模型桩可按规则返回 IntentFrame（例如按关键词），供评测器在离线模式下跑通核心集的确定性字段 | NFR8 | 单元测试 |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u4-conversation/functional-design/rules.md`、`construction/u4-conversation/functional-design/functional-spec.md`
