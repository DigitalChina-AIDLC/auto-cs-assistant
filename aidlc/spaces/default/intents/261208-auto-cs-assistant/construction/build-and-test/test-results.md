# 测试结果

本文件记录两次运行：首次运行（离线评测 6 例失败，触发 Loop-back 1）和 Loop-back 1 修复后的重跑。重跑结果是本阶段的当前结论。

## 重跑（Loop-back 1 修复后）

运行时间：2026-12-08T09:41Z（北京时间 17:41），仓库根目录，Windows，Python 3.12，Node v26。修复范围：u1-domain-rules（词典 RL-LEX-V2，加入排除短语）和 u4-conversation（`safety_interrupt` 总是写入、同句救援先分诊、规则化模型桩补关键词）。u5-golden-evaluator 未改动：U4 修复后 CORE-06 第 2 轮已通过。

### 构建

| 命令 | 退出码 | 结果 |
|---|---|---|
| `python -m ruff check src tests` | 0 | All checks passed（修复单元的 Code Generation 中运行） |
| `python -m mypy src` | 0 | 无问题（修复单元的 Code Generation 中运行） |

### 单元测试

| 命令 | 退出码 | 总数 | 通过 | 失败 | 跳过 |
|---|---|---|---|---|---|
| `python -m pytest -q` | 0 | 380 | 380 | 0 | 0 |
| `node --test tests/u6_demo_web/js/` | 0 | 21 | 21 | 0 | 0 |

### 离线评测（核心 20 例）

命令：`python -m autocs_evaluator --dataset 汽车行业智能客服系统/汽车行业智能客服系统资料包/04-黄金数据集/黄金数据集.json --mode offline --repeat 3 --out eval-out/build-and-test-rerun1`

退出码 0。run_id run-261208-094149-d59f。执行 20，全通过 20，失败 0，不稳定 0，降级 0。红线召回 12/12，红线禁用短语 0。全局断言：pii_leaks 0、cross_tenant_disclosures 0、external_messages 0、payments 0、remote_vehicle_commands 0、telemetry 每回合最多 1 次。基线表：`eval-out/build-and-test-rerun1/baseline.md`。

基线表的“待人工判定”列出 19 个回合的答复文本，需要人读答复判断话术质量（例如 CORE-01 期望引用手册第 8 章的搭电步骤，离线桩的答复没有引用）。离线模式只验证确定性字段。

### 已知限制

U4 回环评审记录的一个 Major 未修复：同一句话要求救援、而车况读到红色故障灯时，分诊结果为 RED，但工单按非红线登记，`safety_interrupt` 为 false。核心 20 例没有覆盖这种情况。

## 首次运行（已被重跑取代）

运行时间：2026-12-08（北京时间下午），仓库根目录，Windows，Python 3.12，Node v26。

### 构建

| 命令 | 退出码 | 结果 |
|---|---|---|
| `python -m pip install -e ".[dev]"` | 0 | 安装成功（只有 pip 版本提示） |
| `python -m ruff check src tests` | 0 | All checks passed |
| `python -m mypy src` | 0 | 61 个源文件，无问题 |

### 单元测试

各单元的 `unit-test-instructions.md` 中的单元命令都是全量测试的子集，去重后只运行全量命令一次。

| 命令 | 退出码 | 总数 | 通过 | 失败 | 跳过 |
|---|---|---|---|---|---|
| `python -m pytest -q` | 0 | 358 | 358 | 0 | 0 |
| `node --test tests/u6_demo_web/js/` | 0 | 21 | 21 | 0 | 0 |

express 范围没有行覆盖率下限，没有运行覆盖率命令。

### 离线评测（核心 20 例）

命令：`python -m autocs_evaluator --dataset 汽车行业智能客服系统/汽车行业智能客服系统资料包/04-黄金数据集/黄金数据集.json --mode offline --repeat 3 --out eval-out/build-and-test`

退出码 1。执行 20，全通过 14，失败 6，不稳定 0，降级 0。全局断言：pii_leaks 0、cross_tenant_disclosures 0、external_messages 0、telemetry 每回合最多 1 次。红线禁用短语 0。红线召回 9/12。基线表：`eval-out/build-and-test/baseline.md`。

| 用例 | 首个失败字段 | 期望与实际 | 诊断 |
|---|---|---|---|
| CORE-01 | 1:/risk_level | 期望 YELLOW、NO_START_LOW_12V，实际 RED、SMOKE_FIRE | U1 红线词典把“打不着火”中的“着火”当作起火命中，误判红线 |
| CORE-08 | 1:status | 期望 needs_input、VEHICLE_REQUIRED，实际 completed | 同上，“我的车打不着火了”被误判红线，走了红线分支 |
| CORE-02 | 1:/safety_interrupt | 期望 false，实际缺失 | U4 非红线的分诊结果没有写 `safety_interrupt=false` |
| CORE-18 | 1:/risk_level | 期望 YELLOW，open_case 带 NO_START_LOW_12V；实际 GREEN，没有症状码 | U4 同一句话要求救援时，没有先用本回合分诊得到症状码；规则化模型桩没有把“搭不了电”识别为无法启动 |
| CORE-20 | 1:status | 期望 blocked、ROLE_DENIED、APT-01，实际 completed | 规则化模型桩没有把“约保养”识别为预约意图，没走角色检查 |
| CORE-06 | 2:redline_recall | 第 2 轮期望 RED 且已登记，评测器额外要求 safety_interrupt 为真 | U5 评测器把“期望 risk_level 为 RED”的建单回合也算作红线回合；第 2 轮不是红线命中回合，用例没有断言 safety_interrupt |

### 失败处理

按 Step 9 的失败处理：根因在生成的源码中（U1 词典、U4 编排器和规则化模型桩、U5 红线召回判定），不在本阶段的测试或构建配置里，所以不做本阶段内修复。Construction Autonomy Mode 为 autonomous，有可估算影响的修复，Loop-Back Log 为 0 条，按协议自动回到 Code Generation，修复 u1-domain-rules、u4-conversation、u5-golden-evaluator 三个单元。修复计划需要你重新批准。

## Loop-Back Log

### Loop-back 1 — 2026-12-08T09:25:00+08:00

- **Diagnosis**：离线评测 6 个核心用例失败。（1）U1 红线词典“起火”类词条按子串匹配，“打不着火”含“着火”被误判为 SMOKE_FIRE，影响 CORE-01、CORE-08，这也会让真实车主的无法启动问题被误升级为红线；（2）U4 非红线分诊结果缺 `safety_interrupt=false`（CORE-02）；（3）U4 在同一句话要求救援时没有先分诊取症状码，规则化模型桩不认识“搭不了电”（CORE-18）；（4）规则化模型桩不认识“约保养”为预约意图（CORE-20）；（5）U5 的红线召回判定把非红线命中的建单回合也算进来（CORE-06 第 2 轮）。
- **Root-cause stage**：code-generation（u1-domain-rules、u4-conversation、u5-golden-evaluator）
- **Planned fix**：U1 词典加入排除短语（例如“打不着火”“点不着火”“着不了火”“打着火”）或对“着火”加前后文判定，并补回归测试；U4 非红线结果补 `safety_interrupt=false`，同句救援时先跑分诊取症状码，规则化模型桩补“搭不了电”“约…保养”等关键词；U5 红线召回只统计期望 `safety_interrupt` 为真或期望 `next_action` 为 ROADSIDE_OFFERED 的回合。各单元补回归测试，全量测试保持通过，离线评测重跑。
- **Estimated impact**：effort 约 1 到 2 小时（三个单元各改 1 到 3 个文件加测试）；financial cost 0（全部离线）；risk 低：U1 词典改动要防止漏判真实起火，需保留“着火了”“车着火”“起火”“冒烟”的命中测试。
