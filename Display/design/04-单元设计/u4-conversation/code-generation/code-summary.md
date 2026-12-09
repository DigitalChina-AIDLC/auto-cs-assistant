# 代码摘要：U4 u4-conversation

## 结果

- 新包 `src/autocs_conversation/`：对话编排（ConversationOrchestrator）、意图识别、答复组织、会话与长期事实、脱敏 trace、对话 HTTP 接口（本地 `/chat`，部署 `/invocations` 和 `/ping`）、登录中间件、本地运行入口 `local_app`，以及进程内和 AWS 两套适配器。
- 测试 `tests/u4_conversation/`：92 个，全部通过（计划约 45 个，红线症状码和车况变体用了参数化）。全量 `python -m pytest -q` 为 232 passed（U1、U2、U3 原有的 140 个不受影响）。
- 评审后修复了两个 Major：车主拒绝救援（如“不用救援了”）时不再建单；区县以下的位置（小区、广场、园区、路名等）在发给模型和 Guardrails 之前整段截断。已知限制：区县名和症状之间没有逗号时，症状文字会和位置一起被截断（红线词典用原文判断，不受影响）。
- `ruff check` 无报错；`mypy src/autocs_conversation` 检查 19 个文件，无问题。全程离线，没有真实 AWS 或模型调用。
- 构建：`deploy/u4-conversation/Dockerfile`（arm64，非 root）。构建前需要流水线生成 `inference.json`，否则构建失败，这是有意的。尚未在本地构建验证。

## 模块

| 模块 | 内容 | 规则 |
|---|---|---|
| config.py、inference.py | 运行模式与配置，部署模式缺配置时启动失败；推理配置 | NFR2.2、NFR7.2 |
| models.py、privacy.py | 实体模型；模型输入脱敏与区县提取 | BR1.2、NFR3.1、BR5.3 |
| ports.py | 工具、检索、模型、Guardrails、会话、trace 七个端口 | NFR8.1 |
| session.py | 会话清空规则、过期、长期事实与 90 天查询 | BR1.3、BR7.1、BR7.2 |
| interpreter.py | 意图识别，schema 不符重试一次 | BR3.3 |
| composer.py | 红线固定话术、模板、禁用短语检查、免责提示、脱敏 | BR2.4、BR2.5、BR5.4、BR6.1、BR6.3 |
| trace.py | 脱敏 trace，tenant_ref 为 HMAC 前 12 位 | NFR6.1 至 NFR6.3 |
| orchestrator.py | 回合编排 | BR1 至 BR6 |
| auth.py、api.py、local_app.py | 登录中间件（部署模式校验 Cognito 令牌）；HTTP 接口；本地入口 | BR1.1、NFR4.1、NFR4.4、NFR5.3 |
| adapters/ | 进程内实现、规则化模型桩、Strands 模型、AWS 适配器 | NFR2.5、NFR4.2、NFR4.5、NFR8.2 |

## 与计划的偏差

1. 固定话术常量 `RED_SCRIPT` 写在 `composer.py`。U1 的红线词典只有匹配词，没有 TRI-01 的话术文本。测试对照 U3 的 TRI-01 条款确认两者一致。
2. `low_tire` 取自 U2 快照自带的字段。U2 的 `VehiclePublic` 没有 `recommended_tire_bar`，U1 `triage` 算不出欠压轮位。
3. 新增 `ReplyContext.safety_prefix`：红线回合建单没成功时，答复前面仍先放安全话术。
4. 允许预约的角色提出预约时，返回 `unavailable` 且不带 `reason`，因为 `reason` 枚举里没有对应取值。
5. 检索查询用了 `mask_for_model`（比计划的 `mask_text` 更严）；拒绝救援的判断用了代码里的关键词；handoff 和 roadside 增加了 U1 `check_operation` 的角色检查；新增了 U1 路由表之外的路由：`roadside_offer`、`triage_generic`、`telemetry_timeout`、`appointment_unavailable`、`upstream_unavailable`、`chitchat`。
6. API 层的 `turn_id` 用 uuid 生成，entities.md 写的是“同一会话内递增”。
7. 红线之后的会话字段、roadside 工单入参的位置等行为与 functional-design 一致，没有其他偏差。

## 已知限制

- `adapters/aws.py` 里的 `AgentCoreMemoryStore`、`CloudWatchTraceSink`、`mcp_caller`，以及 `build_deployed_app` 的装配，只用桩客户端测过；`mcp_caller` 和 `build_deployed_app` 完全没有被测试覆盖。需要在部署流水线阶段的 dev 环境确认。
- 规则化模型桩只用于离线测试和离线评测；真实模型的稳定性按 NFR2.3 在线评测验证。
- 区县以下位置的截断按关键词实现，可能漏掉少见的写法；工单入参始终只用 `extract_district` 的结果。
- Gateway 是否转发 `_meta.autocs_context`、是否改用 IAM 授权，在 dev 环境验证后再定。
- `src/autocs.egg-info/` 由 pip 在安装时改写。

## Loop-back 1

- 分诊结果总是写入 `safety_interrupt`：红线结果（含 redline_roadside）为 true，其余为 false。
- 同一句话要求救援时，`_roadside_symptom` 先做本回合分诊，取症状码再登记救援。
- 规则化模型桩补关键词：搭不了电、搭电、着不了车识别为 no_start；约保养、帮我约、约…保养识别为 appointment。
- 全量测试 380 个通过，离线评测 20/20。
- 评审的一个 Major 未修复：同句要求救援、车况读到红色故障灯时，分诊为 RED，但工单按非红线登记，`safety_interrupt` 为 false。
