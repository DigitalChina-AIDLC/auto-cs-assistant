# 可观测性配置 - 澄清问题

依据：
- `construction/u2-business-tools/infrastructure-design/monitoring-design.md`
- `construction/u4-conversation/infrastructure-design/monitoring-design.md`
- `construction/u4-conversation/infrastructure-design/infrastructure-specification.md`
- `operation/deployment-execution/deployment-log.md`、`health-check-report.md`

请在 `[Answer]:` 后填写选项字母；选 X 时请写明您的说法。

## Q1. 告警发给谁？

A. 新建 SNS 主题 `autocs-alerts-dev`，先只订阅一个邮箱
B. 新建 SNS 主题，暂不订阅任何人；告警只在 CloudWatch 控制台里看
X. Other (please specify)

[Answer]: B

## Q2. 试点的 SLO 目标

A. 可用性 99.5%（30 天滚动），首答时长 P95 不超过 8 秒（1 天），红线召回 100%
B. 可用性 99.9%，其余同 A
C. 试点阶段不设 SLO，只建仪表盘和告警
X. Other (please specify)

[Answer]: C

## Q3. 这次做到什么程度？

A. 写成 CDK 栈 `AutocsObservability-dev`（仪表盘、告警、SNS 主题、U2 日志指标过滤器、Logs Insights 保存查询），通过流水线部署到 dev；不开 X-Ray
B. 同 A，并开启 AgentCore 的 X-Ray 链路追踪
C. 只写配置文档，不部署
X. Other (please specify)

[Answer]: A

> 后续变更：回答以上问题后，你要求“这是一个 workshop 演示，请简化部署……不要可观测性栈”。可观测性栈曾由流水线创建，随后与其他旧资源一起删除。Q1 至 Q3 的回答不再适用，当前结论见下方“方案变更记录”。

## 方案变更记录（2026-12-08）

### 你的要求（原话摘要）

只部署一个 dev 环境，不要 prod，不要 CodePipeline/CodeBuild 流水线，不要评测阶段，不要可观测性栈；在 EC2 上部署，网络用 PUBLIC 模式，不要 VPC/NAT/ElastiCache；缓存和计数用内存或 DynamoDB 替代，不要的组件直接删掉；模型用 Amazon Nova；部署完做一次冒烟测试；清除旧资源；先发改动清单确认。确认时选择：Q1 公网端口只对指定 IP 开放；Q2 不重做 Deployment Pipeline 和 Deployment Execution，只在本阶段记录。

### 新部署（当前状态）

| 项目 | 内容 |
|---|---|
| 栈 | `AutocsDemo-dev`（`infra/app.py`、`infra/stacks/demo.py`），本机 `cdk deploy` |
| 实例 | `t4g.small`，Amazon Linux 2023 arm64，8 GB gp3 加密磁盘，IMDSv2，默认 VPC 公有子网 |
| 运行 | systemd 服务 `autocs`：`python -m autocs_conversation.local_app --host 0.0.0.0 --port 8000 --static web/demo` |
| 数据 | 车辆、车况、缓存、回合计数、工单都在进程内存中，重启后清空；知识检索用包内条款文件 |
| 模型 | `us.amazon.nova-pro-v1:0` |
| 入站 | 安全组放行 8000 端口，来源 0.0.0.0/0（公网开放，按你的要求“服务请开放公网访问”）；之前只放行 133.18.147.216/32 和 183.194.171.160/32。不开 SSH，用 SSM 登录 |
| 权限 | 实例角色：`AmazonSSMManagedInstanceCore`，以及对 Nova Pro 的 `bedrock:InvokeModel`、`InvokeModelWithResponseStream` |
| 地址 | http://100.24.98.76:8000/（实例 i-03bc431d2a56cb6bf） |
| 成本 | 实例约每月 12 美元，磁盘不到 1 美元，另加少量 Nova 调用；不用时停机或 `cdk destroy AutocsDemo-dev` |

演示页用请求头选择夹具中的测试身份，没有登录。公网开放后的风险：任何人都能以任一测试身份调用 /chat，每次调用都产生 Nova 费用，也可能被扫描或滥用。数据都是夹具，没有真实车主信息。缓解：演示结束后立即停机或 `cdk destroy AutocsDemo-dev`，或改回只放行指定 IP（`-c allowedCidr=<IP>/32`）。

### 冒烟测试（`infra/scripts/smoke_demo.py`，结果 `eval-out/demo-smoke.json`）

| 编号 | 用例 | 结果 |
|---|---|---|
| D1 | 打开演示页 | 通过，HTTP 200 |
| D2 | 不带身份调用 /chat | 通过，HTTP 401 |
| D3 | 红线消息“刹车踩下去很软，感觉刹不住” | 通过，RED、BRAKE_SOFT、`safety_interrupt` 为 true |
| D4 | OW-B1 查询 V-A01 | 通过，“未找到可访问的车辆” |
| D5 | 转人工 | 通过，登记工单 T-A-V-A01-handoff-01 |

### 已删除的资源（账户 ********6954，us-east-1）

| 资源 | 结果 |
|---|---|
| 栈 `AutocsObservability-dev`、`AutocsPipeline`、`AutocsConversation-dev`、`AutocsKnowledge-dev`、`AutocsTools-dev`、`AutocsCore-dev` | 全部删除（先停止了流水线当前的执行） |
| ECR 仓库 `autocs-tools`、`autocs-conversation` | 连同镜像删除 |
| DynamoDB 表 `autocs-cases-dev` | 删除 |
| SSM 参数 `/autocs/dev/previous-versions` | 删除 |
| 日志组：4 个 AgentCore Runtime 日志组、4 个 CodeBuild 日志组 | 删除 |
| 核对 | 名称以 autocs 开头的 S3 桶、S3 Vectors 桶、Secrets Manager 密钥、Cognito 用户池都已不存在 |

未动：`CDKToolkit` 引导栈、默认 VPC、账户中不属于本项目的 AgentCore 资源（包括名为 `autocs_conversations-5GTgxD6X5I` 的 Memory，它不是本项目创建的）。

### 仓库改动

| 操作 | 文件 |
|---|---|
| 删除 | `infra/stacks/` 下 core、tools、knowledge、conversation、pipeline、observability 六个栈；`infra/buildspecs/`；`infra/scripts/` 下 versions、stack_outputs、package_source、smoke；`deploy/` 下两个 Dockerfile |
| 新增 | `infra/stacks/demo.py`、`infra/scripts/smoke_demo.py`、`tests/u4_conversation/test_local_app_host.py` |
| 修改 | `infra/app.py`、`infra/cdk.json`；`src/autocs_conversation/local_app.py` 新增 `--host` 参数，默认仍为 127.0.0.1 |
| 验证 | `python -m pytest -q` 384 个通过；ruff、mypy 无问题 |

### 演示改造（2026-12-08，按你的要求“造一批假数据……前端界面……不要显示测试上下文……给客户一些提示语”）

| 改动 | 内容 |
|---|---|
| 演示数据 | 新文件 `src/autocs_tools/data/cs_demo_v1.json`：13 个身份（10 位车主、2 位客服、1 位服务顾问）、13 台车，每人有称呼、姓名、年龄、城市、职业、会员等级、打码手机号、用车情况、沟通偏好、服务记录；每台车有车牌、颜色和用途，车况各不相同（亏电、胎压低、故障灯、低电量、未授权车况） |
| 原夹具 | `cs_ops_v1.json` 恢复为与资料包“业务样本.json”逐字节一致，黄金数据集和全部测试仍用它；只有设置 `AUTOCS_FIXTURE=demo` 时才用演示数据，评测器在设置该变量时拒绝运行 |
| 前端 | 页面标题和主页标题改为“汽车行业智能客服系统”；三栏布局：左侧用户画像和名下车辆卡片，中间对话区，右侧处理详情；选择器显示称呼和车牌，不显示内部编号；删除“身份仅为演示用测试上下文，不是真实登录”的提示 |
| 提示语 | 对话区上方的使用提示（选车、描述灯况、紧急情况先靠边停车、可转人工或救援）；按角色给出可点击的问法（车主 9 条、客服和服务顾问 4 条） |
| 生成脚本 | `scripts/gen_demo_catalog.py` 从演示夹具生成 `web/demo/catalog.js`，测试检查两者一致 |
| 部署 | 实例替换为 i-0479c27d71c2add37，地址改为 http://44.192.109.216:8000/，systemd 增加 `AUTOCS_FIXTURE=demo` |
| 验证 | pytest 396 个通过，node 测试 27 个通过，ruff、mypy 无问题，离线评测 20/20；冒烟 6/6（新增 D6：演示用户刘女士可以正常对话） |

后续修复（流程结束后）：你反馈“选中车辆咨询时无法发送问题”。服务端日志显示每次请求都返回 200，用真实 DOM（jsdom）复现时页面也能正常显示答复；原因是选中车辆后要读车况并调用两次模型，耗时 2 到 8 秒，页面只显示灰色的“处理中…”，看起来像卡住。修改：等待时显示“助手正在分析，请稍候…（已等待 N 秒）”，请求超过 60 秒自动中止并提示重试；新增弹性 IP，地址固定为 http://184.192.137.159:8000/（实例 i-0bf856ef0d2743afd），以后更新代码不再换地址。node 测试 29 个、pytest 396 个通过，冒烟 6/6。

已知限制：Nova Pro 的意图识别经常不符合 schema，部分问法（如 D6 的胎压问题）会得到“暂未判定”的通用答复；红线、跨租户、转人工等确定性路径不受影响。

### 可用性修复（流程结束后，2026-12-09）

你反馈“输入问题后发送按钮是灰的，显示助手正在分析……现在基本无法使用”。

| 问题 | 原因 | 修改 |
|---|---|---|
| 没点发送就开始分析 | 输入框按回车就发送；中文输入法用回车确认候选词时，部分浏览器不标记为输入中，半句话被发出 | 只有点击“发送”或 Ctrl+回车才发送，普通回车只换行 |
| 答复几乎都是“暂未判定” | Nova 对 `steps_tried` 输出 null，意图识别每次都校验失败 | `IntentFrame` 把 null 的列表和布尔字段当作默认值 |
| 每次 3 到 8 秒 | 每回合调用两次模型（意图识别和答复润色）；Nova Pro 还把几乎所有问题都标成疑似红线 | 意图识别改为规则优先、模型兜底（`AUTOCS_INTENT_MODE=hybrid`）；关闭答复润色（`AUTOCS_REPLY_POLISH=off`，答复本来由模板生成）；模型换成 `us.amazon.nova-lite-v1:0` |

结果：常见问法从 3 到 5 秒降到约 0.5 秒（含网络），规则认不出的说法才调用模型，约 2 到 3 秒。实例 i-0f4ebcd3bfb5168f8，地址不变 http://184.192.137.159:8000/。验证：pytest 402 个、node 30 个通过，离线评测 20/20，冒烟 6/6。

### 登录与连续对话修复（2026-12-09）

| 问题 | 原因 | 修改 |
|---|---|---|
| 追问时一直等待 | 服务端日志里那次追问根本没有到达服务器：浏览器复用了一条已被网络中间的代理丢弃的空闲长连接 | 每个响应带 `Connection: close`，下次请求必定新建连接；页面单次等待 12 秒没有回应就换新连接自动重试一次 |
| 界面完全开放 | 演示页用请求头选择身份 | 新增登录页 `login.html`：列出王女士、赵先生、张女士三位用户，选中后输入演示密码登录；会话为 HttpOnly、SameSite=Strict 的签名 cookie（8 小时）；登录模式下请求头身份和测试字段一律拒绝；连续 10 次密码错误后限流 1 分钟 |
| 画像与登录用户对应 | 页面从 catalog.js 读取全部用户 | 登录后页面从 `/api/me` 只取当前用户的画像和名下车辆，隐藏身份切换框，顶部显示用户名和“退出登录” |

演示密码由 Secrets Manager 生成（`autocs/dev/demo-login-password`），实例角色只读这一个密钥。实例 i-0ab15e0ea56ebd426，地址不变。验证：pytest 416 个、node 32 个通过，冒烟 8/8（含连续追问三轮 0.5、1.5、1.2 秒）。

### 多轮追问修复（2026-12-09）

你反馈“后续的几个问题回复有问题”。复现三段多轮对话后发现：追问不带新症状时，系统沿用上一轮的槽位，把同一段分诊结论原样重复；要救援时给了区县，系统没有接着登记；“大概多久能到”被模型认成转人工并建了单；“车灯不亮”被套用成仪表发动机灯的结论。

修改（演示机 `AUTOCS_FOLLOWUPS=on`，默认关闭，黄金数据集不受影响）：新增 `src/autocs_conversation/followup.py`，在没有红线词、也没有新症状时，按追问类型回答（怎么办、严重吗、门店在哪、多久到、谢谢），风险等级和症状码沿用上一轮；刚问过是否救援时“好的”仍按同意处理；会话记住“正在等救援位置”，给出区县就接着登记；模型判成转人工但用户没说“人工、客服”等词时不建单；外部车灯不亮单独给出建议。

验证：pytest 423 个通过（新增 7 个追问测试），离线评测 20/20，冒烟 8/8，连续追问每轮约 0.5 秒。

### 对话保存、按区查门店、整段润色（2026-12-09）

| 改动 | 内容 |
|---|---|
| 对话保存 | `chat_history.py`：登录模式下按用户保存当前会话和最近 100 轮问答，写入 `/opt/autocs/data/chat-history.json`；重新登录后恢复显示并沿用原会话；“开始新会话”清空；只能看到自己的记录 |
| 按区查门店 | 演示夹具新增 11 家门店（区县、别名、地址、营业时间、服务项目）；问门店时先问区县，给出区县或商圈后列出本租户最近的门店，最多 3 家 |
| 整段润色 | `AUTOCS_REPLY_POLISH=full`：非红线回合由模型改写整段答复；改写结果必须保留全部数字和风险等级，不得新增数字、“已为您登记”或“可以开”“没问题”等安抚结论，不满足时用原文；红线话术、工单回执、门店列表、隐私和费用边界话术不改写 |

验证：pytest 441 个、node 33 个通过，离线评测 20/20，冒烟 8/8；本地用 Nova Lite 实测润色后回复约 2 到 3 秒。

### 与之前记录不一致的地方

Deployment Pipeline 和 Deployment Execution 的文档描述的是已删除的 AgentCore 加 CodePipeline 方案，按 Q2 的选择没有改写。当前部署以本节为准。
