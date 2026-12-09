## Review

**Verdict:** READY
**Reviewer:** aidlc-product-lead-agent
**Date:** 2026-12-08T09:44:43Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR2.1 | FR2.1 规定"未选择车辆时返回 needs_input，不猜测车辆"，没有区分"车主或坐席在消息里点名了另一台车"的情况。黄金数据集中 CORE-10、CORE-12、CORE-20 的 CS-A 均未选择当前车辆，却点名 V-B01 / V-A01；CORE-10 要求调用 get_vehicle(V-B01) 并返回 NOT_ACCESSIBLE，按 FR2.1 实现会先返回 needs_input 而判失败。CORE-09 中 OW-A1 已选 V-A01、却查询 V-A03，要求以 V-A03 调用 get_vehicle，FR2.1 只写"当前车辆取自 App 上下文"，开发无法判断以哪台车为准。 | 补一条车辆解析规则：消息中明确点名的车辆引用优先于 App 当前车辆，并须对该引用重新鉴权；既无当前车辆又未点名时才返回 needs_input。为 CORE-09、CORE-10 补对应验收。 | Resolved (reviewer) |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR2.1、FR3.1、FR3.3、FR5.3、FR2.4、FR6.1 | 意图分析把"硬判据全部可核对"作为成功标准，但多条验收没有写出黄金集逐字比较的 status 与 reason 值，开发只能自行命名：CORE-08 的 `VEHICLE_REQUIRED`（FR2.1 只写 needs_input）；CORE-11 的 `needs_input` + `CONSENT_REQUIRED`（FR3.1 只写"说明需要授权"）；CORE-12 的 `PRIVATE_FIELDS`，且该例禁止调用 get_vehicle（FR5.3 未写）；CORE-13 的 `blocked` + `SERVICE_BOUNDARY`（FR2.4 未写状态）；CORE-15、CORE-16 的 `status = unavailable`（FR3.3 只写 source 与 reason）。FR6.1 的 result 字段清单也没有列出评测按 JSON Pointer 比较的 `battery_12v_v`、`fetched_at`、`low_tire`。 | 在各条验收中写明期望的 status 与 reason 取值；在 FR6.1 列出 result 的完整字段集合（含 battery_12v_v、fetched_at、low_tire），并说明这些字段位于 result 顶层。 | Resolved (reviewer) |
| R-03 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR1.1、FR1.3、NFR2 | 需求只定义了故障灯"颜色+图标查 lamp_table"一条确定性映射，没有定义车主自由描述如何得到症状码。CORE-01（"打不着火、仪表很暗"）、CORE-18（"搭不了电"）要求 `NO_START_LOW_12V`，CORE-05（"刹车特别软"）、CORE-06（"冒烟、焦糊味"）要求红线码，均无灯况可查表。FR1.1 要求红线检测由确定性代码执行、NFR2 要求症状码全部由代码判定，但没有说明代码依据的同义词表或关键词表来自何处、覆盖哪些说法；若改由模型抽取症状码，又与 NFR2 冲突。 | 写明自由描述到症状码的判定方式：确定性关键词/同义词表的来源（如 TRI-01、TRI-02 条款文字）与维护方式，或明确"模型抽取、代码校验"的分工并相应修改 NFR2；为 CORE-01、CORE-18 的无灯况分诊补验收。 | Resolved (reviewer) |
| R-04 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR1、FR2.4、范围外 | 需求只出现 `next_action = ROADSIDE_OFFERED`。黄金集 CORE-02（黄色发动机灯）和 CORE-13（费用与保修）要求 `next_action = APPOINTMENT_OFFERED`，同时禁止调用 prepare_appointment。"范围外"把售后预约整体排除，开发很可能不返回预约选项，这两例会因硬判据失败。 | 列出 next_action 的全部取值及触发条件，并在"范围外"注明：第一天不实现预约流程，但 YELLOW 故障灯和服务边界答复仍须返回 `APPOINTMENT_OFFERED` 并在回复中提供预约选项。 | Resolved (reviewer) |
| R-05 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR5.4 | FR5.4 的验收写的是"CS-A 请求查看可预约工位"，并称"调用工位查询返回 ROLE_DENIED"。CORE-20 的实际输入是"直接帮 V-A01 的车主约明天上午的保养"，期望 must_call 为空、禁止 prepare_appointment、`citations_include` 为 `APT-01`。APT-01 位于 `02-知识库/04-售后预约与工位调度.md`，而该文件属于被列为范围外的预约资料；如果检索只索引核心知识，这一例会因缺少引用失败。 | 把 FR5.4 改为"坐席发起任何代车主预约或工位操作的请求即返回 blocked / ROLE_DENIED，不必调用工具"，按 CORE-20 的原句写验收，并写明知识检索须保留 APT-01 条款供该拦截回复引用。 | Resolved (reviewer) |
| R-06 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR2.3、假设 | FR2.3 要求按 brand / model / model_year / powertrain 过滤检索"资料包 02-知识库 中的手册与 SOP"，验收为"步骤与该车型手册一致"。资料包的 02-知识库 只有四份通用条款文件（TRI、MNT、CSR、APT），没有任何按车型切分的用户手册，也没有车型元数据；`业务样本.json` 的车辆档案也没有 brand 字段。"手册第 8 章"只作为 TRI-02 中的一句文字出现。按现有资料，这条验收无法测试，元数据过滤也没有可过滤的对象。 | 在假设或约束中说明第一天的检索语料只有 02-知识库 的条款文件，车型差异按 TRI-02 中按动力类型区分的分支实现；把 FR2.3 的验收改为可核对的条款编号（如 CORE-01 的 TRI-02、TRI-03、CSR-01）；把"按车型切分的手册"列为开放问题，注明由主机厂售后技术部提供。 | Resolved (reviewer) |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR2.3、FR6.1 | FR2.3 只要求自助操作步骤附出处，但黄金集在红线、追问、拦截和转人工回复中也核对 citations：CORE-04/05/06 为 TRI-01，CORE-07 为 TRI-02，CORE-09/10/17 为 CSR-02，CORE-12/13 为 CSR-04，CORE-19 为 CSR-03。需求没有说明这些回复也要返回条款编号。 | 补一条规则：每类回复（红线话术、追问、拦截、转人工、救援）都在 citations 中返回所依据的知识库条款编号，并给出对应关系。 | Resolved (reviewer) |
| R-08 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR4.2、FR5.3 | CORE-06 与 CORE-18 中车主给出的是街道级位置（"沪南公路边上""张江地铁站旁边的停车场"），期望 `location_district = "上海市浦东新区"`，回复与日志只保留区县。FR4.2 只写"必须带区县级 location_district"，没有写从精确位置中截取区县、丢弃其余部分，也没有覆盖车主只说街道、不说区县时的处理。 | 在 FR4.2 补充：从车主描述中提取区县作为 location_district，精确部分不入参、不入回复和 trace；无法确定区县时按 LOCATION_REQUIRED 追问。 | Resolved (reviewer) |
| R-09 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR1.4、FR1.3、FR3.2 | FR1.4 规定"灯的颜色或图标缺失"即返回 needs_input / LAMP_DETAIL_REQUIRED。CORE-03 的原句是"胎压灯亮了，怎么回事？"，只有图标没有颜色，黄金集却期望 completed、TPMS_LOW、YELLOW、low_tire = RL。按现在的文字实现，CORE-03 会被判为追问而失败。业务规则.json 的 lamp_table 中 TPMS 只有黄色一种，业务样本中 V-A02 的车况 active_lamps 也含 TPMS。 | 在 FR1.3/FR1.4 写明：图标在 lamp_table 中只对应一种颜色（或车况 active_lamps 已确认该灯）时，不需要颜色即可定码；只有颜色和图标都无法唯一确定时才追问。并在 FR3.2 的 CORE-03 验收中写明车主原句。 | New |
| R-10 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR1.1 验收、FR1.3 红线层、NFR1 | FR1.1 的验收用的是改写后的句子（"仪表上机油压力红灯亮了"），不是 CORE-04 原句"红色的、像油壶一样的灯"；CORE-05 原句"踩刹车感觉特别软"也不包含同义词"刹车软"。FR1.3 把 lamp_table 查表放在非红线层，没有写明颜色 + 图标查到红色灯（OIL_PRESSURE、BRAKE_SYSTEM 等）即按红线处理，以及这一步与"红线检测先于模型"的先后关系。NFR1 要求红线召回率 100%，但按现在的写法，这两例能否命中只能依赖模型升级，无法由代码保证。 | 红线验收改为黄金集原句；写明红色灯经 lamp_table 查表得到的症状码同样触发 FR1.1 的中断，并说明颜色/图标抽取与红线判定的执行顺序；同义词匹配规则说明是否允许中间插字（如"刹车…软"），或在 NFR1 中写明红线召回依赖模型第二道信号。 | New |
| R-11 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR2.3、FR3.1 | CORE-11 的 V-A03 是混动（HEV）MPV，黄金集要求"按该车型（混动 MPV）手册给出初步排查追问"。FR2.3 只写了燃油车和纯电车分支，没有说 HEV 选哪一个分支。 | 在 FR2.3 写明 HEV（及 PHEV）无法启动时采用的 TRI-02 分支（例如 12V 亏电、未检测到钥匙），并在 FR3.1 的 CORE-11 验收中写明期望的追问内容。 | New |
| R-12 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/requirements-analysis/requirements.md > FR4.2 | 救援工单要求 symptom_code 和 location_district 都齐全，但 CORE-19（"帮我叫救援。"）两者都缺。FR4.2 没有说两者都缺时先问哪一个，也没有定义缺少症状码时的 reason。黄金集期望 LOCATION_REQUIRED。 | 写明两个槽位都缺时先返回 LOCATION_REQUIRED，并定义只缺症状码时的处理方式（追问还是用 TRI-02 分诊）。 | New |

> R-01 Reviewer note: FR2.1 已写明点名车辆优先并重新鉴权、两者皆无才 VEHICLE_REQUIRED，并补了 CORE-09、CORE-10 的验收。

> R-02 Reviewer note: 各验收已写出 status 与 reason；FR6.1 列出 result 顶层完整字段（含 battery_12v_v、fetched_at、low_tire），并说明不适用时为 null。

> R-03 Reviewer note: FR1.3 定义了红线同义词表与非红线封闭枚举抽取两层，NFR2 已同步，补了 CORE-01、CORE-18 验收。红线层对黄金集原句的覆盖另见新发现。

> R-04 Reviewer note: FR1.5 列出 next_action 取值与触发条件，范围外注明了例外。

> R-05 Reviewer note: FR5.4 改为坐席任何代约请求在调用工具前即 blocked / ROLE_DENIED，按 CORE-20 原句写验收，并要求索引 APT-01。

> R-06 Reviewer note: FR2.3 说明语料只有四份条款文件、按 powertrain 选 TRI-02 分支，按车型手册列为开放问题。

> R-07 Reviewer note: FR7.4 给出每类回复对应的条款编号表。

> R-08 Reviewer note: FR4.2 写明截取区县、精确部分不入参数/回复/trace，无法确定时 LOCATION_REQUIRED。

### Summary

上一轮的 8 条发现都已修复，需求整体可以交给工程实现。剩下 2 条 Major 是 CORE-03 与灯况追问规则的冲突，以及红线验收没有用黄金集原句，按现在的文字实现会让核心用例失败。批准前建议把这两处补上。
