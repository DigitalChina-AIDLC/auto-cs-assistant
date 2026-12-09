## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T05:37:04Z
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

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `python -m pytest tests/u1_domain_rules -q` | 68 passed in 0.09s | 与 code-summary.md 一致，没有跳过的测试，包括与资料原文件逐字节比对的那条测试 |
| `python -m ruff check src/autocs_rules tests/u1_domain_rules` | All checks passed! | 代码风格检查全部通过 |
| `python -m mypy src/autocs_rules` | Success: no issues found in 8 source files | 在 strict 模式下类型检查全部通过 |
| 隐私边界探测（只读的 `python -c` 调用） | +86、空格、连字符三种手机号均未脱敏；县级市加社区的地址保留到了社区；含“发动机”的句子被判为隐私请求；17 位令牌留下了后 4 位 | 证实了上表中的第 1、3、4、5 条发现 |

### Summary

库的结构与功能设计一致：加载时校验并在出错时直接失败，红线两道检查、分诊、权限和路由对照表都已实现，三项验证工具全部通过。主要问题在隐私脱敏的覆盖面：带前缀或分隔符的手机号会原样泄露。另一项需要人拍板：历史快照中的红色灯不触发红线，这与 BR5.6 的原文不一致。
