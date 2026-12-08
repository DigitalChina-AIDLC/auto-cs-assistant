# AI-DLC State Tracking

## Project Information
- **Project**: 以 express 为基础，加上 domain-design、units-generation、functional-design、nfr-requirements、infrastructure-design。depth minimal，评审 advisory，计划审批 on，sensors on，汇总确认 off，learnings off，collaborators off。场景：# 汽车行业智能客服系统 ## 目标客户与使用者 面向主机厂（OEM）客户服务中心、经销商集团 400 呼叫中心及新能源品牌 App 服务团队，服务对象为燃油、混动与纯电存量车主。车主在 App、小程序或公众号中直接发起咨询；客服坐席承接转人工会话；道路救援调度承接救援工单；售后服务顾问接收预约并提前准备工位与备件。 ## 业务痛点 呼叫中心大量来电集中在“打不着火、亮了个灯、充不进电、胎压报警、钥匙没反应”等少数几类问题，答案相对标准，却占用大量坐席时长。车主一句“仪表上亮了个黄灯”，坐席要反复追问车型、灯的颜色形状和发生场景；不同车型的启动方式和应急钥匙感应位置差异很大，关键词 FAQ 机器人容易给出别的车型的步骤。更危险的是，刹车变软、冒烟、机油压力红灯、高压电池告警等必须立即停车救援的症状，若被当作普通问题排查，或被答复“可以慢慢开到 4S 店”，会直接带来安全与法律风险。转人工时若只留一句“车主说车坏了”，坐席还得从头问一遍。 ## 输入与输出 | 来源 | 输入或输出 | 发生冲突时的处理 | | --- | --- | --- | | 车主描述 / 仪表照片 | 症状、灯的颜色与图标、发生场景、所在区县 | 红线症状以车主描述为准立即升级，不等待车况佐证 | | 车辆档案（CRM / DMS） | 车辆归属、车型、年款、动力类型、保修状态、上次保养 | 车型以档案为准，用于手册检索过滤；车主口述的车型仅作核对 | | T-Box 车况快照 | 12V 电压、SOC、四轮胎压、当前点亮的故障灯、上报时刻 | 快照只说明上报时刻的状态，需带时刻披露；与车主描述不一致时以车主描述做安全判断并说明差异 | | 工位表（DMS） | 服务中心、时段、可用工位 | 预览时有位仍需在确认时再次校验 | | 知识库 | 红线话术、故障灯分级、分诊 SOP、保养周期、客服话术 | 条款编号随答复保存；实时车况单独标明上报时刻 | 车主输入问题，App 同时传入当前选中的车辆。系统返回风险等级、症状码、可核实的车况与上报时刻、分步自助指导（附手册出处）及下一步选项。转人工或救援时另外返回工单号和受理队列；车主确认预约后返回预约回执。 ## 业务处理流程 1. **红线检测。** 先检查车主描述是否命中安全红线（冒烟起火、刹车失灵、机油压力或水温红灯、高压系统红色告警、转向失效、事故伤人）。命中时中断排查，输出固定安全话术，并提供一键登记救援。 2. **分诊。** 未命中红线时，确认当前车辆与车型；灯况不清时追问颜色与图标或请车主上传照片，最多追问 3 轮。问题涉及启动、电瓶、胎压、故障灯且车主已授权时，读取一次车况快照。 3. **自助指导。** 按该车型手册给出分步操作，写明车况的上报时刻和引用的手册章节，附免责提示。不给出维修费用、保修判定或“肯定没问题”的担保。 4. **移交人工与救援。** 车主要求人工时创建转人工工单，附车辆、症状码与已尝试步骤；要求救援时须先取得区县级位置，按症状风险进入优先或普通救援队列。 5. **保养与预约。** 按动力类型保养周期计算下次保养里程与日期。车主查询工位后，系统生成待确认方案；车主在 App 点击确认时重新校验工位，名额已满则刷新时段，DMS 写入失败则释放本次占用的工位。 ## 系统与职责 | 业务环节 | AWS 组件与职责 | | --- | --- | | 请求受理 | Bedrock Guardrails 与确定性红线规则双重前置；Supervisor Agent 识别红线、分诊、转人工、救援、保养与预约意图，交给对应职责处理 | | 业务查询 | AgentCore Gateway 通过 MCP 提供业务工具；后端按租户与车主归属查询车辆档案、T-Box 车况与工位，返回可核实的记录 | | 知识检索 | Bedrock Knowledge Bases 按 brand / model / model_year / powertrain 元数据过滤检索，避免跨车型引用 | | 峰值与预约 | ElastiCache 缓存车况快照，SQS 承接 400 高峰积压，EventBridge 接收 T-Box 告警事件；Step Functions 编排工位占位、DMS 写入及失败后的补偿 | | 运营分析 | CloudWatch 记录工具调用、错误和耗时；Amazon Quick 可基于汇总数据展示自助解决率、首答时长、红线升级与转人工原因 | ## 试点成效 在同一租户、渠道和统计窗口内，用“未转人工且车主确认已解决的有效会话 ÷ 全部有效会话”计算自助解决率。按同一请求的接入时间至首条可用答复时间统计中位数和 P95。坐席处理时长（AHT）只统计转人工会话，单独标出等待救援到场的时间。安全红线漏判以质检抽样复核，目标为 0。用试点前基线与灰度组比较，成功阈值由客户在开工时确定。 # 开工与交付清单 | 时间 | 负责人 | 操作 | 交付或过关证据 | | --- | --- | --- | --- | | 课前 | 业务负责人 | 审阅 V-A01 亏电答复草稿、红线话术、故障灯分级表、救援分级及预约确认动作 | 标记已接受的规则版本和待确认项；红线话术需售后与法务签字 | | 课前 | 环境负责人 | 在拟用账号验证模型推理、Guardrails、工具鉴权、知识检索和脱敏日志各一次 | 区域、模型标识、授权调用和 trace ID；未通过项记录接口差异并使用本地测试数据完成联调 | | 第一天上午 | 组长、接口负责人 | 用两家租户的样车画出数据流；确定字段、权限、授权状态、失败码和两种时刻（上报时刻、查询时刻） | 来源映射、一次需求澄清和一条设计决策记录 | | 第一天下午 | 开发、业务负责人 | 接车辆档案、T-Box、工单队列，跑通红线、正常分诊、车况超时 | V-A01 的对话记录；再次转人工只产生一张工单；红线用例不读取车况 | | 第二天上午 | 评测负责人 | 从空状态逐例运行核心集，采集逐轮输出、工具参数、耗时和业务写入差值 | 带版本与配置的基线表、失败回合和原始脱敏 trace | | 第二天下午 | 全组 | 定位一条实际失败，调整规则实现、路由或提示词，再跑同版全集 | 修订点、前后差异和遗留问题；单列两套扩展成绩 | ## 试点替换与验收 由 ISV 提供已授权的车辆档案、T-Box 车况、工单与工位映射，以及 T-Box 限流与回调契约。主机厂售后技术部核定最新版用户手册、故障灯分级表与保养手册，客服质检与法务核定红线话术和免责提示。实施方核对部署区域、密钥、监控、备份恢复和租户隔离。先让一个租户只读灰度（只答复、不写工单），再开放转人工与救援写入，最后开放预约；回滚时保留工单和预约回执供人工对账。 建议试点项目按以下节点组织评审： W4 架构、W8 安全、W10 试点、W12 上线。各阶段收集签字与运行记录。车主问题由统一客服窗口受理；车辆数据映射和 T-Box 回调交 ISV，运行环境交云实施团队，平台故障由其升级 AWS Support。
- **Project Description Source**: project-description.json
- **Project Type**: Greenfield
- **Project Type Source**: workspace scan
- **Scope**: express
- **Plan**: auto-cs-express-design
- **Start Date**: 2026-12-08T03:52:00Z
- **Question Id**: a33a24d4
- **State Version**: 8
- **Active Agent**: aidlc-architect-agent
- **Worktree Path**:
- **Bolt Refs**:
- **Practices Affirmed Timestamp**:

## Scope Configuration
- **Stages to Execute**: 0.1 (workspace-scaffold), 0.2 (workspace-detection), 0.3 (state-init), 2.3 (requirements-analysis), 2.6 (domain-design), 2.7 (units-generation), 3.1 (functional-design), 3.2 (nfr-requirements), 3.4 (infrastructure-design), 3.5 (code-generation), 3.6 (build-and-test), 4.1 (deployment-pipeline), 4.3 (deployment-execution), 4.4 (observability-setup)
- **Stages to Skip**: 1.1 (intent-capture), 1.2 (market-research), 1.3 (feasibility), 1.4 (scope-definition), 1.5 (team-formation), 1.6 (rough-mockups), 1.7 (approval-handoff), 2.2 (practices-discovery), 2.4 (user-stories), 2.5 (refined-mockups), 2.8 (contract-design), 2.9 (delivery-planning), 3.3 (nfr-design), 3.7 (ci-pipeline), 4.2 (environment-provisioning), 4.5 (incident-response), 4.6 (performance-validation), 4.7 (feedback-optimization), 2.1 (reverse-engineering — greenfield)
- **Depth**: Minimal
- **Test Strategy**: Minimal
- **Review Override**: advisory
- **Guard Policy**: off (from scope express)
- **Sensors**: on (set by you)
- **Learnings**: off (from scope express)
- **Summary Confirmation**: off (from scope express)
- **Plan Approval**: on (set by a command)
- **Collaborators**: off (from scope express)

## Workspace State
- **Project Root**: .
- **Languages**: Unknown
- **Frameworks**: Unknown
- **Build System**: Unknown

## Execution Plan Summary
- **Total Stages**: 14
- **Completed**: 6
- **In Progress**: functional-design

## Runtime State
- **Revision Count**: 0
- **Construction Checkpoints**: enabled
- **Construction Iteration**: unit-major
- **Construction Execution**: serial

- **Unit Ownership**: solo

- **Skeleton Stance**: scope-dependent













- **Construction Verification Command**: python -m pytest -q


























































- **Active Unit**: u6-demo-web

- **Unit Stage**: code-generation

- **Unit State**: in-progress

## Phase Progress
<!-- Status values: Pending, Active, Verified, Skipped -->

- **Initialization**: Verified
- **Ideation**: Skipped
- **Inception**: Verified
- **Construction**: Active
- **Operation**: Pending

## Stage Progress
<!-- Checkbox states: [ ] not started, [-] in progress, [?] awaiting approval (gate open), [R] revising (user rejected gate), [x] completed, [S] skipped via --stage/--phase jump -->

### INITIALIZATION PHASE
- [x] workspace-scaffold — EXECUTE
- [x] workspace-detection — EXECUTE
- [x] state-init — EXECUTE

### IDEATION PHASE
- [ ] intent-capture — SKIP
- [ ] market-research — SKIP
- [ ] feasibility — SKIP
- [ ] scope-definition — SKIP
- [ ] team-formation — SKIP
- [ ] rough-mockups — SKIP
- [ ] approval-handoff — SKIP

### INCEPTION PHASE
- [ ] reverse-engineering — SKIP
- [ ] practices-discovery — SKIP
- [x] requirements-analysis — EXECUTE
- [ ] user-stories — SKIP
- [ ] refined-mockups — SKIP
- [x] domain-design — EXECUTE
- [x] units-generation — EXECUTE
- [ ] contract-design — SKIP
- [ ] delivery-planning — SKIP

### CONSTRUCTION PHASE
- [-] functional-design — EXECUTE
- [ ] nfr-requirements — EXECUTE
- [ ] nfr-design — SKIP
- [ ] infrastructure-design — EXECUTE
- [ ] code-generation — EXECUTE
- [ ] build-and-test — EXECUTE
- [ ] ci-pipeline — SKIP

### OPERATION PHASE
- [ ] deployment-pipeline — EXECUTE
- [ ] environment-provisioning — SKIP
- [ ] deployment-execution — EXECUTE
- [ ] observability-setup — EXECUTE
- [ ] incident-response — SKIP
- [ ] performance-validation — SKIP
- [ ] feedback-optimization — SKIP

## Current Status
- **Lifecycle Phase**: CONSTRUCTION
- **Current Stage**: functional-design
- **Next Stage**: nfr-requirements
- **Status**: Running
- **Last Updated**: 2026-12-08T08:57:48Z

- **Construction Autonomy Mode**: autonomous

## Session Resume Point
- **Last Completed Stage**: units-generation
- **Next Action**: Execute Functional Design
- **Pending Artifacts**: none
