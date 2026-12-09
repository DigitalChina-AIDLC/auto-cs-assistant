## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 派发说明中没有 `Date for this review:` 一行，未填写
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | src/autocs_tools/aws_adapters.py > DynamoCaseRepository.update；src/autocs_tools/services/case.py > CaseService._notify、CaseService._reuse；src/autocs_tools/resend.py > resend_pending | 工单更新用内存中的旧副本整体覆盖 risk_level、queue、escalated、notify_pending，条件只有 status=open，没有版本或原值条件。并发时会丢失升级：请求一新建 YELLOW 工单并发送消息，请求二同时把同一工单升级为 RED；请求一随后“清除 notify_pending”的 UpdateItem 会把 risk_level 改回 YELLOW、queue 改回 roadside_standard、escalated 改回 false。补发 Lambda 清除标志时同样会覆盖。两个不同等级的升级并发时，也可能由较低等级覆盖较高等级。重复提交正是 BR4.2 和 CORE-17 要处理的场景，所以这种并发是现实情况 | 清除标志时只写 notify_pending=false，并以 risk_level 等于发送时的等级（或一个递增的 version 字段）为条件；升级时以 risk_level 等于读取到的原等级为条件，条件失败时重新读取再判断是否需要升级。补一条用桩模拟“升级发生在清除之前”的测试 | New |
| R-02 | Major | src/autocs_tools/gateway.py > ToolGateway.call 的 except Exception 分支 | 服务层抛出的 StorageUnavailable（工单表或锁记录读写失败）、CaseConflict（升级时工单已关闭）、队列名 ValueError 都不转换为 ToolError，而是原样抛出。MCP SDK 会把异常文本作为 isError 结果返回给 U4，文本中带有表操作名和上游错误码；上游异常没有错误码时还会带上上游原文，违反 NFR6.2。U4 也拿不到可判断的错误码，无法按约定告知车主“稍后由人工跟进” | 在 ErrorCode 中增加一个后端不可用的错误码（例如 BACKEND_UNAVAILABLE），网关把 PortError 统一转换为这个错误码和固定的消息文本，调用记录只写错误码；CaseConflict 按“工单已关闭”处理（重新走新建流程或返回固定错误）。补一条网关在工单表不可用时返回该错误码的测试 | New |
| R-03 | Minor | src/autocs_tools/gateway.py > ToolGateway._record；aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/code-generation/traceability.json > upstream_ids | 调用记录与 NFR6.1、NFR7.3 和 monitoring-design.md 不一致：写的是原始 tenant，不是哈希后的 tenant_ref；缺少脱敏入参、source、fetched_at、receipt_ref；耗时字段叫 duration_ms，且只写日志，不随结果返回给 U4（NFR7.3 要求返回 latency_ms）；NFR6.3 的 EMF 指标没有实现。traceability.json 完全没有列出 NFR6.1 至 NFR6.3，却把 NFR7.3 标为 OK 并指向 gateway.py | 按 NFR6.1 补齐调用记录字段并把 latency_ms 放入 ToolResult，或在 NFR 文档中记录缩减后的字段集合；traceability.json 加入 NFR6.1 至 NFR6.3，按实际情况标 OK、Deferred 或 N/A，并修正 NFR7.3 的状态 | New |
| R-04 | Minor | src/autocs_tools/services/case.py > _receipt；src/autocs_tools/models.py > CaseReceipt.notify_error；construction/u2-business-tools/nfr-requirements/reliability-requirements.md > NFR2.3 | NFR2.3 规定发送失败返回错误码 CASE_NOTIFY_PENDING，且同一工单下次复用或升级时补发；代码返回 notify_error=QUEUE_UNAVAILABLE，复用但不升级时不补发，只依赖部署模式的 Streams 补发 Lambda，进程内模式没有任何补发路径。traceability.json 仍把 NFR2.3 标为 OK | 二选一：在 _reuse 中对 notify_pending=true 的工单补发；或修订 NFR2.3 的错误码和补发方式，使之与计划中的 Lambda 方案一致，并把这个字段名告知 U4 | New |
| R-05 | Minor | src/autocs_tools/resend.py > _pending_case；src/autocs_tools/services/case.py > CaseService.open_case | 每张新工单写入时都带 notify_pending=true，所以每次新建和升级都会触发一次 Streams 补发 Lambda。Lambda 读取工单时，主流程可能还没清除标志，正常流程下也会重复发送同一条消息。消息正文带去重键，但 SQS 标准队列不去重，坐席和救援调度端是否按 dedup_key 去重没有写明 | 在消费方契约（infrastructure-design 或 U4 的对接说明）中写明必须按 dedup_key 去重；或让 Lambda 只处理写入超过一定时长仍为 pending 的记录 | New |
| R-06 | Minor | src/autocs_tools/services/telemetry.py > TelemetryService.memo、TelemetryService._claim | “同一回合同一车辆的第二次调用返回第一次结果”靠进程内的 TurnMemo 实现。部署模式下若两次调用落到不同实例，第二次会因计数已占用而走降级路径，返回 source=cache（或 none 加 RATE_LIMITED），与第一次的 live 或 TIMEOUT 不同，不符合 BR3.2。另外计数表不可用时也返回 reason=RATE_LIMITED，会被误读为上游限流 | 把首次结果按 tenant#turn_id#vehicle_ref 写入 Valkey 或计数表，供其他实例读取；或在 BR3.2 中记录部署模式只保证“最多一次实时读取”。计数表不可用时使用能区分的原因，或在调用记录中写明 | New |
| R-07 | Minor | src/autocs_tools/aws_adapters.py > DynamoCaseRepository.find_open、DynamoCaseRepository._resolve_conflict | 工单关闭（由坐席在 U2 之外完成）后如果没有删除 sk=OPEN 锁记录，find_open 返回 None，insert_open 的事务因锁记录已存在而失败，_resolve_conflict 再次找不到未关闭工单，抛出 StorageUnavailable。此后同一车辆同一类别永远无法新建工单。关闭方必须同时删除锁记录这一点没有写在任何契约中 | 在 _resolve_conflict 中识别“锁记录指向已关闭工单”，用条件写入替换为新锁记录；或在工单表的对接说明中写明关闭时必须在同一事务中删除锁记录，并加一条测试 | New |
| R-08 | Minor | tests/u2_business_tools/test_gateway.py、test_telemetry.py、test_case.py | 现有测试都在验证真实行为，没有恒为真的测试，45 个全部通过。但缺少以下用例：部署令牌中带 now 被拒绝（只测了 fixture_variant）；NFR4.1 要求的坐席 CS-A 访问 V-B01 返回 NOT_ACCESSIBLE，以及跨租户调用车况和建单；网关在后端不可用时的返回；并发升级与清除标志的交错；NFR7.1 的 P95 测试（traceability 标为 OK） | 补上这些用例，或在 traceability.json 中把没有测试支撑的 NFR 改为 Deferred 并写明原因 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| python -m pytest tests/u2_business_tools -q | PASS：45 passed in 0.60s | 单元测试全部通过 |
| python -m pytest -q | PASS：140 passed in 0.70s | U1、U3 的测试仍然通过 |
| python -m ruff check src/autocs_tools tests/u2_business_tools | PASS：All checks passed | 无代码风格问题 |
| python -m mypy src/autocs_tools | PASS：16 个源文件无问题 | 类型检查通过 |

### Summary

代码与已批准的计划一致，BR1.1 至 BR5.2 都有实现：上下文令牌校验（签名、exp、aud、有效期上限、拒绝 fixture_variant 和 now）、租户隔离（车辆、缓存键、工单分区、计数键都带租户）、sk=OPEN 锁记录事务、降级路径和消息脱敏都正确，测试真实有效。主要风险有两处：工单更新整体覆盖导致并发时丢失升级；网关不转换后端异常，U4 拿不到错误码，且可能带出上游原文。建议在部署前修复这两处。
