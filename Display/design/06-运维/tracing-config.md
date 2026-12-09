# 链路追踪（workshop 演示）

依据：`operation/observability-setup/observability-setup-questions.md`“方案变更记录”。

## 结论

不开启 X-Ray，也不开启 CloudWatch Transaction Search。演示环境只有一个进程，对话、工具和检索都在进程内调用，不存在跨服务链路。

每回合的执行过程由应用自己的 trace 记录：/chat 响应的 `trace` 字段按顺序列出会话、红线词典、意图识别、红线槽位、工具调用、分诊、检索、答复各步，带 request_id、turn_id、耗时和结果码。演示页的详情面板直接展示这些内容。

## 正式试点时

如果恢复为多服务部署（对话服务和工具服务分开），按以下步骤开启追踪：开启 Transaction Search，在镜像中加入 `aws-opentelemetry-distro`，并设置 `AGENT_OBSERVABILITY_ENABLED=true`。

## Sources

- `operation/observability-setup/observability-setup-questions.md`
