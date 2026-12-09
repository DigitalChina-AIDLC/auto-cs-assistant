# 代码摘要：U2 u2-business-tools

## 结果

- 新包 `src/autocs_tools/`：三个 MCP 工具（get_vehicle、get_vehicle_status、open_case），以及车辆、车况、工单三个服务、端口与夹具适配器、AWS 适配器（DynamoDB、Valkey、SQS）、HS256 上下文令牌校验、进程内客户端、FastMCP 服务器和工单补发 Lambda 处理函数。
- 测试 `tests/u2_business_tools/`：45 个，全部通过。全量 `python -m pytest -q` 为 140 passed（U1、U3 原有的 95 个不受影响）。
- `ruff check` 无报错；`mypy src/autocs_tools` 检查 16 个源文件，无问题。
- 构建：`deploy/u2-business-tools/Dockerfile`（arm64，非 root 用户，暴露 8000 端口）。尚未在本地构建验证。

## 模块

| 模块 | 内容 | 规则 |
|---|---|---|
| config.py | 运行模式与环境变量；部署模式缺少配置时报 ConfigError | NFR8.1 |
| models.py、schemas.py | 实体模型；按 MCP工具定义.json 严格校验入参 | BR1.2、BR2.2、BR4.6 |
| ports.py、fixture.py | 六个端口；夹具加载、重置、变体和内存实现 | BR5.1、BR5.2 |
| aws_adapters.py | 回合计数（`attribute_not_exists` 占位）、工单库（`sk=OPEN` 锁记录加事务）、Valkey 缓存、按队列名发送的 SQS | NFR2.2、NFR4.3 |
| services/vehicle.py | 统一 NOT_ACCESSIBLE，只返回公开字段 | BR2.1、BR2.2 |
| services/telemetry.py | 授权检查、每回合一次实时读取、按 fetched_at 降级、车况判据 | BR3.1 至 BR3.6 |
| services/case.py | 归属核对、唯一未关闭工单、升级、区县位置、服务端风险与队列、notify_pending | BR4.1 至 BR4.7 |
| resend.py | 补发函数和 Lambda 入口 | NFR2.3 |
| context.py、gateway.py | ToolContext 读取与令牌校验；调用流程和带 rule_version 的调用记录 | BR1.1、BR1.3 |
| inprocess.py、server.py | 进程内客户端；FastMCP 服务器（streamable HTTP，`0.0.0.0:8000/mcp`） | FR9.1 |

## 与计划的偏差

1. mcp 依赖加了上限 `<2`。mcp 2.x 去掉了 FastMCP，实际安装的是 1.30.0。
2. `AutocsMCP` 继承 FastMCP，并重写了工具列表和工具调用：工具列表直接使用资料中的 schema 常量，每次调用都交给 ToolGateway，使严格校验生效。
3. 升级消息的去重键为 `case_id#escalated#{等级}`，避免连续两次升级被当作重复消息。
4. 进程内模式和部署模式都从 `_meta.autocs_context` 读取上下文。
5. `CaseRepository` 增加了 `get`；补发前先读当前状态，标志已清除的工单不再发送。
6. `mask_location` 无法识别区县时，按 LOCATION_REQUIRED 处理。
7. `steps_tried` 在保存和发送前，先经过 U1 `mask_text` 脱敏。
8. 部署模式下，车辆档案和车况仍使用夹具数据，等 ISV 适配器替换。
9. 缓存读写失败、回合计数不可用、清除 notify_pending 失败时，记录 warning 后继续处理；计数不可用时不做实时读取。

## 与 NFR 文本的差异

- NFR4.2 写的令牌有效期是 60 秒，计划和代码按“不超过 5 分钟”校验。
- NFR2.3 写的错误码是 `CASE_NOTIFY_PENDING`，代码中的回执使用 `notify_error=QUEUE_UNAVAILABLE`。
- NFR5.1 写的是按车辆计数，代码按需求 FR4.3 和 NFR5，以每回合合计一次为准。

## 已知限制

- 关闭工单不在核心范围内，没有实现删除 `sk=OPEN` 锁记录。以后加入关闭操作时必须同时删除锁记录。
- 进程内模式下，变体以 `reset(variant, now)` 为准；ToolContext 中的 `now` 如果提供，会覆盖夹具时钟。
- Gateway 入站授权（RS256 和 JWKS）、CDK 栈、队列数量的调整，都留给后续阶段处理。
- `src/autocs.egg-info/` 由 pip 在安装时改写。
