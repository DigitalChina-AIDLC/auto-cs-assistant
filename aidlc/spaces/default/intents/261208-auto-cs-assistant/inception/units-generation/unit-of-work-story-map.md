# 需求到工作单元的映射

依据：`inception/requirements-analysis/requirements.md`。本次没有产出 `stories.md`，所以按 FR 子需求编号逐行映射。单元定义见 `unit-of-work.md`。

| 需求 | 单元 ID | 单元目录 | 说明 |
|---|---|---|---|
| FR1.1 | U1 | u1-cs-backend | 红线检测与中断（SafetyTriage、TurnOrchestrator） |
| FR1.2 | U1 | u1-cs-backend | 红色等级回复后置检查（ReplyComposer） |
| FR1.3 | U1 | u1-cs-backend | 三步症状判定（SafetyTriage、ModelAdapter） |
| FR1.4 | U1 | u1-cs-backend | 灯况定码与追问 |
| FR1.5 | U1 | u1-cs-backend | next_action 映射 |
| FR2.1 | U1 | u1-cs-backend | 车辆解析 |
| FR2.2 | U1 | u1-cs-backend | get_vehicle（VehicleService） |
| FR2.3 | U1 | u1-cs-backend | 条款检索与动力类型分支（KnowledgeBase、ReplyComposer） |
| FR2.4 | U1 | u1-cs-backend | 服务边界拦截（RequestGuard） |
| FR3.1 | U1 | u1-cs-backend | 车况读取条件与授权 |
| FR3.2 | U1 | u1-cs-backend | 车况阈值（SafetyTriage） |
| FR3.3 | U1 | u1-cs-backend | 缓存时效与来源（VehicleService、SafetyTriage） |
| FR3.4 | U1 | u1-cs-backend | 快照时刻披露（ReplyComposer） |
| FR4.1 | U1 | u1-cs-backend | 转人工登记（CaseService） |
| FR4.2 | U1 | u1-cs-backend | 区县提取与救援缺项处理（RequestGuard、TurnOrchestrator） |
| FR4.3 | U1 | u1-cs-backend | 救援队列分派（CaseService、SafetyTriage） |
| FR4.4 | U1 | u1-cs-backend | 工单幂等与升级（CaseService） |
| FR4.5 | U1 | u1-cs-backend | "已登记"措辞约束（ReplyComposer） |
| FR5.1 | U1 | u1-cs-backend | 可信上下文（ChatGateway） |
| FR5.2 | U1 | u1-cs-backend | 归属校验与 NOT_ACCESSIBLE（VehicleService） |
| FR5.3 | U1 | u1-cs-backend | 隐私字段拦截与脱敏（RequestGuard、ReplyComposer、TraceRecorder） |
| FR5.4 | U1 | u1-cs-backend | 坐席代约拦截（RequestGuard） |
| FR5.5 | U1 | u1-cs-backend | 切换身份或车辆时清空会话事实（TurnOrchestrator） |
| FR6.1 | U1 | u1-cs-backend | 回合 HTTP API（ChatGateway） |
| FR6.2 | U2; U1 | u2-web-chat-ui; u1-cs-backend | 网页界面由 U2 实现，静态页面由 U1 托管 |
| FR6.3 | U1 | u1-cs-backend | 短期会话记忆（ConversationSession） |
| FR7.1 | U1 | u1-cs-backend | 回合 trace（TraceRecorder） |
| FR7.2 | U3; U1 | u3-evaluator; u1-cs-backend | 评测脚本由 U3 实现；测试控制接口由 U1 实现 |
| FR7.3 | U1; U3 | u1-cs-backend; u3-evaluator | U1 建索引时排除 `04-黄金数据集` 目录并有测试验证；黄金数据集只由 U3 读取 |
| FR7.4 | U1 | u1-cs-backend | citations 对应关系（ReplyComposer） |

## 跨单元的需求

- **FR6.2**：U2 实现界面，U1 负责托管静态页面并提供回合 API。
- **FR7.2**：U3 实现用例执行与断言；U1 实现测试控制接口，以及工单与预约新增量的读取。
- **FR7.3**：U1 保证检索索引不收录黄金数据集，U3 是唯一读取黄金数据集的单元。

非功能需求 NFR1 至 NFR7 都由 U1 承担；NFR7 中"每例耗时"的输出由 U3 承担。

## 各单元内部的实现顺序

- **U1**：先做规则配置与纯函数组件（SafetyTriage、RequestGuard），再依次做业务工具（VehicleService、CaseService）、KnowledgeBase、ModelAdapter、ReplyComposer、TraceRecorder、TurnOrchestrator，最后做 ChatGateway 与测试控制接口。
- **U2**：先做身份与车辆选择，再做对话展示。
- **U3**：先做用例加载与测试控制调用，再做逐轮断言，最后输出成绩。

## 覆盖核对

- FR1.1 至 FR7.4 共 30 条子需求，每条都映射到至少一个单元。
- U1 有 30 行，U2 有 1 行（FR6.2），U3 有 2 行（FR7.2、FR7.3），每个单元都有需求行。

Reached through: U1 的回合 HTTP API 与 U2 的网页界面。
