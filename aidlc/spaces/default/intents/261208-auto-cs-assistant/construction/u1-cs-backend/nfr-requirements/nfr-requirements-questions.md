# NFR 需求 - u1-cs-backend - 澄清问题

功能设计已经把安全、隐私、确定性和 trace 的规则定下来了。下面三项还缺具体取值，会写进性能目标和技术选型。

## Q1. [开发] 后端框架与模型调用方式

回合由代码编排（ADR-001），模型只做封闭枚举抽取和组织回复。

A. FastAPI + boto3 直接调用 Bedrock Converse API（结构化 JSON 输出），不引入 Agent 框架
B. FastAPI + Strands Agents（只用它做模型调用封装，不让它决定工具调用）
C. Flask + boto3 直接调用 Bedrock Converse API
X. Other (please specify)

[Answer]: A

## Q2. [产品负责人] 单回合响应时间目标

需求里首答时长没有目标值。目标会用来设置模型调用超时和评测中的耗时告警。

A. P95 不超过 8 秒（含一次抽取和一次生成调用）；模型调用单次超时 6 秒，超时按"未知"处理并走固定模板
B. P95 不超过 5 秒；模型调用单次超时 4 秒
C. 第一天不设目标，只记录耗时
X. Other (please specify)

[Answer]: A

## Q3. [开发] Bedrock 默认区域与模型

区域和模型通过配置读取，这里只定第一天的默认值，环境负责人可以改。

A. 区域 us-east-1，模型用 Claude 3.5 Haiku（快、便宜，抽取够用）
B. 区域 us-west-2，模型用 Claude Sonnet 4（回复质量更好，延迟更高）
C. 区域 cn-north-1（北京），模型按北京区可用的为准，由环境负责人提供
X. Other (please specify)

[Answer]: A
