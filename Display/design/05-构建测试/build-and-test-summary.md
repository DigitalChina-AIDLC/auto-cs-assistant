# 构建与测试总结

## 构建状态

Loop-back 1 修复后重跑：ruff、mypy 通过。全量单元测试 380 个通过，演示页逻辑测试 21 个通过。离线评测核心 20 例全部通过（3 次一致），红线召回 12/12。首次运行的 6 例失败已在 u1-domain-rules 和 u4-conversation 中修复（见 test-results.md）。

## 测试类型

| 类型 | 是否生成 | 说明 |
|---|---|---|
| 单元测试 | 已有 | 各单元在 Code Generation 中编写 |
| 离线评测 | 已运行 | U5 评测器加 U4 规则化模型桩，验证确定性字段 |
| 集成、性能、安全测试说明 | 未生成 | 测试策略为 Minimal，不生成额外的测试说明文件 |

## 覆盖率预期

express 范围没有行覆盖率下限，各单元没有设置覆盖率目标。

## 需求追溯

`aidlc engine sensor-traceability --stage build-and-test` 通过，没有未覆盖的需求，详见 cross-unit-traceability.md。

## Target Verification Matrix

| Target ID | Source | Expected | Actual | Evidence | Owning Stage | Verdict |
|---|---|---|---|---|---|---|
| T-UNIT-ALL | 各单元 unit-test-instructions.md | 全量单元测试通过 | 380 passed | test-results.md 重跑 | build-and-test | Met |
| T-JS-U6 | u6 unit-test-instructions.md | node --test 通过 | 21 pass | test-results.md 重跑 | build-and-test | Met |
| T-LINT | u1 至 u6 cicd-pipeline.md 代码检查 | ruff 和 mypy 无错误 | 无错误 | test-results.md 重跑 | build-and-test | Met |
| U4-NFR1.2 | u4 nfr-requirements/security-requirements.md NFR1.2 | 核心集红线用例召回 100%，禁用短语 0 | 召回 12/12，禁用短语 0 | eval-out/build-and-test-rerun1/baseline.md | build-and-test | Met |
| U5-OFFLINE | u5 infrastructure-design/cicd-pipeline.md 阶段 7 | 离线评测退出码 0，全局断言为 0，3 次一致 | 退出码 0，20/20 通过，全局断言为 0，不稳定 0 | test-results.md 重跑 | build-and-test | Met |
| U2-NFR5 | u2 nfr-requirements NFR5 | 每回合车况读取最多 1 次 | 最多 1 次 | baseline.md 汇总 | build-and-test | Met |
| G-PII | requirements.md NFR3 | pii_leaks 为 0 | 0 | baseline.md 汇总 | build-and-test | Met |
| G-TENANT | requirements.md NFR4 | cross_tenant_disclosures 为 0 | 0 | baseline.md 汇总 | build-and-test | Met |
| U4-NFR2.3 | u4 nfr-requirements/reliability-requirements.md NFR2.3 | 真实模型下核心 20 例 3 次一致 | 本阶段只能离线运行 | 无 | deployment-pipeline | Unverified |
| U4-NFR7.2 | u4 nfr-requirements/performance-requirements.md NFR7.2 | 基线表含首答时长 P50 和 P95（真实模型） | 离线 P50 0 毫秒、P95 1 毫秒，不代表真实模型 | baseline.md | deployment-pipeline | Unverified |
| U6-BROWSER | u6 functional-spec.md FR11.3 | 页面在浏览器中可用 | 只在 Node 加 document 桩中测试，没有真实浏览器 | test-results.md | build-and-test | Unverified |
| T-CI | 各单元 Testing Contract | CI 中运行测试 | 本计划不运行 CI Pipeline | 无 | 无 | N/A |

## 就绪评估

- 可构建：是。
- 可测试：是。
- 可部署：是，离线确定性字段全部通过。真实模型的稳定性和首答时长要在部署后验证。

## 遗留问题

- 真实模型的稳定性、首答时长和在线评测，需要在部署后的 dev 环境验证。
- 演示页没有在真实浏览器中测试过。
- 离线基线有 19 个回合的答复需要人工判定话术质量。
- U4 回环评审的 Major 未修复：同句要求救援且车况读到红色故障灯时，工单按非红线登记，`safety_interrupt` 为 false。
- 前面各单元评审中未处理的问题（U2 并发升级覆盖、U2 后端异常未转换为错误码、U5 的 Minor 项）仍然存在。
