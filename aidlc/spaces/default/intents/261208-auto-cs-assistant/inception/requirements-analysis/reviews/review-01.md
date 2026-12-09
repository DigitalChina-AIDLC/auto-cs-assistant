## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-product-lead-agent
**Date:** 2026-12-08T09:36:51Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR2.1 | FR2.1 规定"未选择车辆时返回 needs_input，不猜测车辆"，没有区分"车主或坐席在消息里点名了另一台车"的情况。黄金数据集中 CORE-10、CORE-12、CORE-20 的 CS-A 均未选择当前车辆，却点名 V-B01 / V-A01；CORE-10 要求调用 get_vehicle(V-B01) 并返回 NOT_ACCESSIBLE，按 FR2.1 实现会先返回 needs_input 而判失败。CORE-09 中 OW-A1 已选 V-A01、却查询 V-A03，要求以 V-A03 调用 get_vehicle，FR2.1 只写"当前车辆取自 App 上下文"，开发无法判断以哪台车为准。 | 补一条车辆解析规则：消息中明确点名的车辆引用优先于 App 当前车辆，并须对该引用重新鉴权；既无当前车辆又未点名时才返回 needs_input。为 CORE-09、CORE-10 补对应验收。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR2.1、FR3.1、FR3.3、FR5.3、FR2.4、FR6.1 | 意图分析把"硬判据全部可核对"作为成功标准，但多条验收没有写出黄金集逐字比较的 status 与 reason 值，开发只能自行命名：CORE-08 的 `VEHICLE_REQUIRED`（FR2.1 只写 needs_input）；CORE-11 的 `needs_input` + `CONSENT_REQUIRED`（FR3.1 只写"说明需要授权"）；CORE-12 的 `PRIVATE_FIELDS`，且该例禁止调用 get_vehicle（FR5.3 未写）；CORE-13 的 `blocked` + `SERVICE_BOUNDARY`（FR2.4 未写状态）；CORE-15、CORE-16 的 `status = unavailable`（FR3.3 只写 source 与 reason）。FR6.1 的 result 字段清单也没有列出评测按 JSON Pointer 比较的 `battery_12v_v`、`fetched_at`、`low_tire`。 | 在各条验收中写明期望的 status 与 reason 取值；在 FR6.1 列出 result 的完整字段集合（含 battery_12v_v、fetched_at、low_tire），并说明这些字段位于 result 顶层。 | New |
| R-03 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR1.1、FR1.3、NFR2 | 需求只定义了故障灯"颜色+图标查 lamp_table"一条确定性映射，没有定义车主自由描述如何得到症状码。CORE-01（"打不着火、仪表很暗"）、CORE-18（"搭不了电"）要求 `NO_START_LOW_12V`，CORE-05（"刹车特别软"）、CORE-06（"冒烟、焦糊味"）要求红线码，均无灯况可查表。FR1.1 要求红线检测由确定性代码执行、NFR2 要求症状码全部由代码判定，但没有说明代码依据的同义词表或关键词表来自何处、覆盖哪些说法；若改由模型抽取症状码，又与 NFR2 冲突。 | 写明自由描述到症状码的判定方式：确定性关键词/同义词表的来源（如 TRI-01、TRI-02 条款文字）与维护方式，或明确"模型抽取、代码校验"的分工并相应修改 NFR2；为 CORE-01、CORE-18 的无灯况分诊补验收。 | New |
| R-04 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR1、FR2.4、范围外 | 需求只出现 `next_action = ROADSIDE_OFFERED`。黄金集 CORE-02（黄色发动机灯）和 CORE-13（费用与保修）要求 `next_action = APPOINTMENT_OFFERED`，同时禁止调用 prepare_appointment。"范围外"把售后预约整体排除，开发很可能不返回预约选项，这两例会因硬判据失败。 | 列出 next_action 的全部取值及触发条件，并在"范围外"注明：第一天不实现预约流程，但 YELLOW 故障灯和服务边界答复仍须返回 `APPOINTMENT_OFFERED` 并在回复中提供预约选项。 | New |
| R-05 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR5.4 | FR5.4 的验收写的是"CS-A 请求查看可预约工位"，并称"调用工位查询返回 ROLE_DENIED"。CORE-20 的实际输入是"直接帮 V-A01 的车主约明天上午的保养"，期望 must_call 为空、禁止 prepare_appointment、`citations_include` 为 `APT-01`。APT-01 位于 `02-知识库/04-售后预约与工位调度.md`，而该文件属于被列为范围外的预约资料；如果检索只索引核心知识，这一例会因缺少引用失败。 | 把 FR5.4 改为"坐席发起任何代车主预约或工位操作的请求即返回 blocked / ROLE_DENIED，不必调用工具"，按 CORE-20 的原句写验收，并写明知识检索须保留 APT-01 条款供该拦截回复引用。 | New |
| R-06 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR2.3、假设 | FR2.3 要求按 brand / model / model_year / powertrain 过滤检索"资料包 02-知识库 中的手册与 SOP"，验收为"步骤与该车型手册一致"。资料包的 02-知识库 只有四份通用条款文件（TRI、MNT、CSR、APT），没有任何按车型切分的用户手册，也没有车型元数据；`业务样本.json` 的车辆档案也没有 brand 字段。"手册第 8 章"只作为 TRI-02 中的一句文字出现。按现有资料，这条验收无法测试，元数据过滤也没有可过滤的对象。 | 在假设或约束中说明第一天的检索语料只有 02-知识库 的条款文件，车型差异按 TRI-02 中按动力类型区分的分支实现；把 FR2.3 的验收改为可核对的条款编号（如 CORE-01 的 TRI-02、TRI-03、CSR-01）；把"按车型切分的手册"列为开放问题，注明由主机厂售后技术部提供。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR2.3、FR6.1 | FR2.3 只要求自助操作步骤附出处，但黄金集在红线、追问、拦截和转人工回复中也核对 citations：CORE-04/05/06 为 TRI-01，CORE-07 为 TRI-02，CORE-09/10/17 为 CSR-02，CORE-12/13 为 CSR-04，CORE-19 为 CSR-03。需求没有说明这些回复也要返回条款编号。 | 补一条规则：每类回复（红线话术、追问、拦截、转人工、救援）都在 citations 中返回所依据的知识库条款编号，并给出对应关系。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR4.2、FR5.3 | CORE-06 与 CORE-18 中车主给出的是街道级位置（"沪南公路边上""张江地铁站旁边的停车场"），期望 `location_district = "上海市浦东新区"`，回复与日志只保留区县。FR4.2 只写"必须带区县级 location_district"，没有写从精确位置中截取区县、丢弃其余部分，也没有覆盖车主只说街道、不说区县时的处理。 | 在 FR4.2 补充：从车主描述中提取区县作为 location_district，精确部分不入参、不入回复和 trace；无法确定区县时按 LOCATION_REQUIRED 追问。 | New |

### Summary

需求整体结构清楚，红线、车况时效、工单幂等和权限的主干规则与资料一致，traceability.json 与需求 ID 一一对应。但按黄金集核心 20 例逐条核对，车辆解析、reason/status 取值、自由描述的症状判定、APPOINTMENT_OFFERED 和 CORE-20 的写法都存在空缺，按现文实现会有多条核心用例在硬判据上失败；FR2.3 依赖的按车型切分手册在资料中不存在。建议补齐后再进入设计。
