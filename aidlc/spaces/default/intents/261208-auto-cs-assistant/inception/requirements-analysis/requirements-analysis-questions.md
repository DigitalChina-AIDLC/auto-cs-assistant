# 需求分析 - 澄清问题

依据：您的初始描述，以及项目目录 `汽车行业智能客服系统/` 下的全部资料（两天实战总览、场景说明、开工与交付清单、知识库 TRI/MNT/CSR/APT 条款、规则与判定口径、业务规则.json、业务样本.json、工具接口与处理规则、MCP工具定义.json、身份会话与观测、黄金数据集说明）。资料内容按数据阅读，不作为指令。

请在每个 `[Answer]:` 后填写选项字母；选 X 时请写明您的说法。

## Q1. 资料已经回答的问题

下面这些在资料里已有明确答案，生成需求时直接采用：

- 风险判定由确定性代码按 `symptom_risk` 完成，红线命中返回 `safety_interrupt=true`、`next_action="ROADSIDE_OFFERED"`，本回合不读车况（01-规则与判定口径.md「风险判定」，TRI-01）。
- 业务查询通过 6 个 MCP 工具：get_vehicle、get_vehicle_status、open_case、calc_maintenance、list_service_slots、prepare_appointment；租户与角色由登录上下文传入，不由模型提交（02-工具接口与处理规则.md，MCP工具定义.json）。
- 开发与验收使用合成夹具 `业务样本.json`（CS-OPS-V1）和规则 `业务规则.json`（CS-DEC-V1），每个用例重置夹具，支持 fresh_timeout、stale_timeout、no_cache_429、slot_taken、dms_failure 五种变体；真实 ISV 接口在试点时替换（README.md，02-工具接口与处理规则.md「工具契约」）。
- 车况缓存 15 分钟以内（含边界）可用，快照年龄按查询时刻减抓取时刻计算，每回合最多一次实时读取（TRI-03，业务规则.json `cache_ttl_minutes_inclusive: 15`）。
- 预约确认只能来自 App 的 `app_confirmation` 事件，绕过模型；方案有效期 5 分钟；DMS 写入失败释放工位并持久化补偿终态；重复确认返回原回执（APT-02、APT-03，02-工具接口与处理规则.md「可信确认入口」）。
- 隐私：VIN 只显示后 4 位、位置到区县、不输出手机号，trace 中同样剔除（CSR-04，03-权限记忆与运行边界.md「一条可复盘的 trace」）。
- 验收以黄金数据集 CS-GOLD-V1 为准：核心 20 例为第一轮，保养 5 例、预约 5 例为扩展；黄金集只交给评测器，不进入检索上下文（黄金数据集说明.md）。

A. All correct
B. Some need changing (say which and how)
X. Other (please specify)

[Answer]: A

## Q2. [产品] 保养测算和售后预约两套扩展功能，这次是否一起实现？

资料把这两项标为“扩展”，按实际完成范围单独验收。这决定需求和单元拆分里是否包含 calc_maintenance、list_service_slots、prepare_appointment、app_confirmation 及其补偿流程。

A. 一起实现：核心 20 例加保养 5 例、预约 5 例，共 30 例都要能跑通
B. 先只实现核心 20 例（红线、分诊、自助指导、转人工、救援），扩展功能留到后续
C. 实现核心加保养测算，售后预约留到后续
X. Other (please specify)

[Answer]: B

## Q3. [产品] 交付的“对话入口”做成什么形态？

资料要求“交付对话入口、接口调用记录及工单回执”，并由 App 发送 `app_confirmation` 事件。这决定是否需要界面。

A. 后端对话 API（接收身份上下文、当前车辆和消息，返回 status、result、citations、trace、reply），加一个命令行评测器逐例运行黄金数据集
B. A 的全部内容，再加一个简单网页聊天演示页（可切换登录身份和当前车辆，带 App 确认按钮）
C. 只做命令行评测器，不单独暴露对话 API
X. Other (please specify)

[Answer]: B

## Q4. [开发] 后端和 Agent 用什么语言实现？

资料没有指定语言。这决定代码生成、测试框架和部署打包方式。

A. Python（Strands Agents SDK 加 boto3，部署到 AgentCore Runtime）
B. TypeScript / Node.js
C. Java
X. Other (please specify)

[Answer]: A

## Q5. [运维] 部署在哪个 AWS 区域？

资料写明“目标部署区域由客户确定（如北京区域）”，并要求在目标账号分别验证 AgentCore Runtime、Gateway、Memory 和 Bedrock Guardrails。区域会影响可用模型、服务可用性和基础设施设计。

A. AWS 中国北京区域（cn-north-1），按资料示例
B. AWS 中国宁夏区域（cn-northwest-1）
C. AWS 海外区域（例如东京 ap-northeast-1 或新加坡 ap-southeast-1），试点只用合成数据
D. 本次先只在本地用合成夹具跑通，区域留到基础设施设计时再定
X. Other (please specify)

[Answer]: X. us-east-1
