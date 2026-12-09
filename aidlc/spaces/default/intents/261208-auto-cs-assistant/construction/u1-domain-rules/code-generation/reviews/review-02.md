## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 派发说明未给出 Date for this review 行，此处不填写推测的时间
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | src/autocs_rules/privacy.py > `_MOBILE_RE` 与 `mask_phone` | 手机号脱敏只认连续的 11 位数字。实际运行 `mask_text('电话 +8613812345678 或 138 1234 5678 或 138-1234-5678')`，三个号码全部原样输出：带 +86 或 86 前缀时，前面的数字让 `(?<!d)` 不成立；带空格或连字符的写法完全不匹配。这些文本会原样进入答复、trace、日志和会话（BR3.3、FR7.3）。test_privacy.py 只测了连续 11 位的号码。 | 让手机号正则接受可选的 +86 或 86 前缀，以及号码中间的空格和连字符；为这三种写法各补一条测试。 | New |
| R-02 | Major | src/autocs_rules/triage.py > `_GRADING_SOURCES`、`_red_lamp_code` | 车况来源为 historical 时，快照里的红色灯不会转为红线。功能设计 rules.md 中 BR5.6 的触发条件写明 source 为 live、cache 或 historical 都适用，active_lamps 有红色灯时转 BR4.3。代码和已批准的计划都只用 live、cache 判定，这与 BR5.6 不一致，也不符合 BR4.2 拿不准时按红线处理的原则。code-summary.md 已把这一点列为需要人工确认。 | 由人决定：要么让历史快照里的红色灯同样触发红线（按 BR5.6 原文），要么修改功能设计中的 BR5.6，写明历史快照只用于披露，并补一条测试固定这一行为。 | New |
| R-03 | Minor | src/autocs_rules/privacy.py > `_NON_DISTRICT_PREFIXES`、`mask_location` | 只排除了小区、景区、园区和自治区里的“区”。地址里没有区县、却含“社区”“街区”“校区”“厂区”时，会在这个“区”字处截断，保留的位置细于区县。实际运行 `mask_location('苏州市昆山市花桥镇绿地社区3号楼')`，返回“苏州市昆山市花桥镇绿地社区”，镇和社区都没有去掉（BR3.2）。 | 把社、街、校、厂等前缀加入排除列表，或者改为先按行政区划后缀匹配；为县级市加社区的地址补一条测试。 | New |
| R-04 | Minor | src/autocs_rules/privacy.py > `mask_text` 的处理顺序 | 程序先按 VIN 脱敏，再处理令牌。长度正好 17 位的令牌会先被当作 VIN，只剩后 4 位，之后的令牌正则因为“****”不再匹配，于是令牌的后 4 位留在了输出里。实际运行 `mask_text('token=ABCDEFGHJK1234567 ok')`，返回 `token=****4567 ok`（BR3.3 要求删除令牌）。 | 先处理令牌，再处理 VIN；并补一条 17 位令牌的测试。 | New |
| R-05 | Minor | src/autocs_rules/privacy.py > `_REQUEST_CUES` 与 `detect_private_request` | 请求动词按单字子串匹配，“发”也会出现在“发动机”里。实际运行 `detect_private_request('我手机号刚换了，发动机故障灯亮了')`，返回 True，这个普通的故障灯回合会被拦截为 PRIVATE_FIELDS。如果 U4 先做隐私拦截、后做红线检查，带这类字眼的红线回合也会被拦截，不会提供救援。 | 改为匹配“发给我”“发我”这类完整短语，或者先删去“发动机”“发现”等词再匹配；补一条反例测试。在 U4 中确认红线检查排在隐私拦截之前。 | New |
| R-06 | Minor | src/autocs_rules/safety.py > `FORBIDDEN_RED_PHRASES` | 禁用表述“开到 4S 店”中间带空格。U4 如果直接按子串检查答复，“开到4S店”这种不带空格的常见写法查不出来（BR4.5）。 | 给出不带空格的写法，或者提供一个先经过 `normalize` 再比对的检查函数，供 U4 调用。 | New |
| R-07 | Minor | src/autocs_rules/models.py > `TelemetryEvidence`；traceability.json > BR1.3 | BR1.3 要求里程取整数公里，但 TelemetryEvidence 里没有里程字段，也没有对应的取整逻辑。另外，traceability.json 把 BR1.3 指向 triage.py，北京时间换算和一位小数的取整实际在 models.py 中。 | 如果本单元需要处理里程，补上里程字段和取整逻辑；否则把这一条在追溯里标为 N/A 并写明原因。把 BR1.3 的追溯目标改为 models.py。 | New |
| R-08 | Minor | source-manifest.json > `src/autocs.egg-info/` | 清单把 pip 自动生成的 `src/autocs.egg-info/` 登记为本单元写入的文件。它不是本单元的交付物，计划的 Touches 里也没有它，而且它不在 `.gitignore` 中，可能被一起提交。 | 从清单中去掉这一项，并由人决定是否把 egg-info 和各类工具缓存加入 `.gitignore`。 | New |
| R-09 | Critical | src/autocs_rules/data/redline_lexicon.json > SMOKE_FIRE.exclude_terms 中的“着车” | “着车”本身不含任何 SMOKE_FIRE 词条，对“打不着火”的缺陷没有任何作用，却会吃掉组合条目的“车头”锚点。实测在 V1 命中、在 V2 漏判的真实冒烟描述：“看着车头一直冒白烟”“开着车头冒黑烟”“车停着车头冒白烟”（“着车头”被替换成“\|头”，组合条目 烟 加 车头 不再成立）。这违反 NFR1 零漏判，属于本次修复引入的新漏判。 | 从 exclude_terms 中删除“着车”。补一条结构性测试：每个排除短语都必须包含至少一个 any_terms 词（否则它只会删字、不会修误报）。 | New |
| R-10 | Critical | src/autocs_rules/data/redline_lexicon.json > SMOKE_FIRE.exclude_terms 中的“打着火”“点着火” | 这两个短语的字面意思可以就是“被点燃”。实测 V2 漏判、V1 命中：“车被点着火了”“点着火了”“线路打着火了”“电瓶打着火了”。原缺陷只涉及否定式（打不着火、点不着火、不着火），肯定式“打着火”最多造成“早上打着火，怠速抖”这类误报，而 BR4.2 已明确接受误报换零漏判。 | 删除“打着火”“点着火”两个排除短语，接受“打着火后怠速抖”类误报。若产品方坚持要压这类误报，只能用更窄且不可能描述起火的写法（例如“能打着火”“打得着火”），并逐条配真实起火的保留测试，经售后与法务确认。 | New |
| R-11 | Major | src/autocs_rules/data/redline_lexicon.json > SMOKE_FIRE.any_terms | 排除后暴露出词典缺口：“打不着火但闻到烧焦”在 V1 里只是碰巧靠“着火”命中，V2 漏判，因为 any_terms 只有“烧焦味”“焦味”，没有“烧焦”。同类口语“冒白烟”“冒黑烟”“冒青烟”在不带部位词时也不命中（“车冒白烟”V1、V2 都漏判，属于既有缺口）。 | 在 SMOKE_FIRE.any_terms 中加入“烧焦”“冒白烟”“冒黑烟”“冒青烟”（必要时加“烧起来”“着了火”），并为“打不着火但闻到烧焦”加保留测试。 | New |
| R-12 | Major | tests/u1_domain_rules/test_safety.py > test_real_fire_still_hits_after_exclusion | 保留测试只有 4 句，都靠“着火”或“冒烟”命中，没有覆盖排除短语与组合条目同句、肯定式“点着火/打着火”表示起火、以及“着车”紧挨“车头”这三类风险，所以上面两个 Critical 漏判在全部 365 个测试通过的情况下没有被发现。 | 把以下句子加入保留测试（期望 SMOKE_FIRE）：“看着车头一直冒白烟”“开着车头冒黑烟”“车被点着火了”“线路打着火了”“打不着火但闻到烧焦”“打着火就冒烟”“车子着车后起火”“着车就闻到焦味”“启动打着火时发动机着火”“打不着火车头有白烟”。同时加上面提到的结构性测试。 | New |
| R-13 | Minor | src/autocs_rules/data/redline_lexicon.json > SMOKE_FIRE.exclude_terms 中的“打不着”“着不了火” | 这两个短语不含任何词条，“打不着火”已由更长的短语覆盖，它们对修复没有作用，只增加以后误吃字的面。 | 删除这两个短语，排除清单收敛为“打不着火”“点不着火”“不着火”。 | New |
| R-14 | Minor | src/autocs_rules/safety.py > _strip_excluded 的 docstring | 注释说“归一化后的文本不含标点，分隔符不会与任何词条重合”。实际上“\|”属于 Unicode Sm 类，normalize 不会删除它，车主原文里的“\|”会保留。目前没有词条含“\|”，所以不影响结果，但说法不准确。 | 把注释改为“任何词条都不含分隔符”，或换成一个不可能出现在词条中的控制字符，并加一条断言测试：词条中都不含分隔符。 | New |
| R-15 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/entities.md > LexiconEntry；rules.md > BR4.2 | 功能设计的 LexiconEntry 没有 exclude_terms 字段，BR4.2 也没有写排除短语的语义，代码 docstring 已经引用了它们；entities.md 还写明词典“经售后与法务签字后更新”，RL-LEX-V2 的签字没有记录。版本号升级本身只影响 SafetyVerdict 的 lexicon_version，全量测试已同步，没有其他代码硬编码 V1（test_triage 里的 V1 是显式传参）。 | 在 entities.md 和 rules.md BR4.2 中补上 exclude_terms 的定义和“只允许排除不表示起火的否定式短语”的约束；在 code-summary.md 记录 RL-LEX-V2 的变更内容和签字状态。 | New |

> R-01 Not re-checked this round

> R-02 Not re-checked this round

> R-03 Not re-checked this round

> R-04 Not re-checked this round

> R-05 Not re-checked this round

> R-06 Not re-checked this round

> R-07 Not re-checked this round

> R-08 Not re-checked this round

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| python -m pytest tests/u1_domain_rules -q | 75 passed | 现有及新增的 Step 9 测试全部通过，但测试没有覆盖上面的漏判句 |
| python -m pytest -q | 365 passed | 全量通过，版本号升级没有破坏其他单元 |
| 临时探测脚本（只读调用 lexicon_check，对比 V1 无排除、V2 当前、只保留否定式排除三种词典） | V2 漏判 7 句真实起火或冒烟描述，V1 全部命中；只保留“打不着火”“点不着火”“着不了火”“打不着”“不着火”时这些句子全部恢复命中，且“打不着火”“我的车打不着火了”“点不着火”仍不命中 | 证实两个 Critical 都由“着车”“打着火”“点着火”三个排除短语造成，收窄后原缺陷依然修复 |

### Summary

分隔符替换的做法和只作用于 SMOKE_FIRE 的范围是对的，“打着火就冒烟”“车子着车后起火”“着车就闻到焦味”“启动打着火时发动机着火”都仍然命中。但“着车”“打着火”“点着火”三个排除短语带来了 V1 没有的真实起火漏判，违反 NFR1 零漏判。把排除清单收窄为否定式短语，补“烧焦”等词条，并加上相应的保留测试和结构性测试后即可通过。
