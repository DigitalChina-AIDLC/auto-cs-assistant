# 需求分析 - 澄清问题

资料来源：`汽车行业智能客服系统/汽车行业智能客服系统.md` 及资料包中的场景说明、开工与交付清单、规则与判定口径、工具接口与处理规则、权限记忆与运行边界、黄金数据集说明。

资料已经写清了红线规则、车况阈值、工单规则、权限边界和 30 条验收用例，下面只问资料里没有定下来、但会影响需求边界的几件事。

## Q1. [产品负责人] 第一天（fde-day1）要交付的功能范围

资料把"红线识别、按车型分诊与自助指导、转人工与救援登记"列为核心任务（对应核心 20 条用例 CORE-01 至 CORE-20），把"保养测算、售后预约"列为扩展（MNT-01 至 MNT-05、APT-01 至 APT-05）。这次要写进需求的范围是哪些？

A. 只做三个核心任务（核心 20 条用例），保养与预约列为范围外
B. 三个核心任务 + 保养测算（核心 20 条 + MNT 5 条），售后预约列为范围外
C. 三个核心任务 + 保养测算 + 售后预约（全部 30 条用例）
X. Other (please specify)

[Answer]: A

## Q2. [开发] 运行环境：真实 AWS 服务还是本地可替换实现

资料的目标架构用到 Bedrock（模型 + Guardrails + Knowledge Bases）、AgentCore（Runtime / Gateway / Memory）等，但也写了"未通过项使用本地测试数据完成联调"。车辆档案、T-Box、工单等业务后端在资料里是测试夹具（`业务样本.json`）。第一天按哪种方式落地？

A. 模型调用走 Amazon Bedrock（真实账号），业务工具、知识检索、会话记忆先用本地实现（读资料包里的夹具和知识库），接口按 MCP 工具定义保持可替换
B. 全部上 AWS：Bedrock 模型 + Guardrails + Knowledge Bases + AgentCore Gateway / Runtime / Memory
C. 全部本地：模型也用可替换的本地桩，先把确定性规则和流程跑通，后续再接 Bedrock
X. Other (please specify)

[Answer]: A

## Q3. [开发] 对话入口的形态

资料要求"交付对话入口、接口调用记录及工单回执"，第二天还要用评测器逐例跑黄金数据集。对话入口做成什么样？

A. HTTP API（按回合收消息，返回 status / result / citations / trace / reply）+ 评测脚本直接调用它
B. HTTP API + 一个简单的网页聊天界面（模拟 App，可选当前车辆和登录身份）
C. 命令行对话 + 评测脚本，不做 HTTP 服务
X. Other (please specify)

[Answer]: B

## Q4. [开发] 实现语言

后端、规则引擎和评测脚本用哪种语言？

A. Python（Strands Agents / boto3）
B. TypeScript / Node.js（AWS SDK for JavaScript v3）
X. Other (please specify)

[Answer]: A
