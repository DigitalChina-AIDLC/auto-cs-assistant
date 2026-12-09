# 性能需求：U4 u4-conversation

依据：`inception/requirements-analysis/requirements.md`（NFR7，待定问题）、`construction/u4-conversation/functional-design/functional-spec.md`。

首答时长的成功阈值由客户开工时确定（需求“待定问题”）。下面的数值是本单元的工程目标，用来发现退化，不作为验收阈值。

| 编号 | 需求 | 来源 | 验证方式 |
|---|---|---|---|
| NFR7.1 | 每回合记录首答时长：从 ChatApi 收到请求到返回 TurnResult 的毫秒数，写入 trace 的 reply 步骤 | NFR7 | 单元测试：trace 中有 latency_ms |
| NFR7.2 | 评测器按核心集统计首答时长的中位数和 P95，写入基线表，同时写模型标识和温度 | NFR7 | U5 评测输出 |
| NFR7.3 | 每回合最多 3 次模型调用：意图识别 1 次，schema 不符时重试 1 次，答复措辞 1 次 | NFR7，BR3.3 | 单元测试：模型桩计数 |
| NFR7.4 | 红线回合的答复不调用答复措辞模型：固定话术加救援询问直接用模板输出 | NFR7，NFR1，BR2.4 | 单元测试：红线回合 ReplyComposer 不调用模型 |
| NFR7.5 | 工程目标：模型用桩时，本单元自身处理（不含工具、检索和模型）每回合 P95 不超过 50 毫秒；部署模式下端到端 P95 不超过 8 秒 | NFR7 | 单元测试测前者；部署后用评测器测后者 |
| NFR7.6 | 外部调用超时：模型 15 秒、检索 2 秒、工具 5 秒、Guardrails 2 秒；超时按 functional-spec.md 的错误处理降级，不重试 | NFR7，BR5.5 | 单元测试：桩超时 |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u4-conversation/functional-design/functional-spec.md`
