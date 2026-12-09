# 跨单元需求追溯

来源：`aidlc engine sensor-traceability --stage build-and-test`，结果 pass，未覆盖需求：无。

## 功能需求

| 需求 | 实现位置 |
|---|---|
| FR1.1 | u1-domain-rules: src/autocs_rules/access.py；u4-conversation: src/autocs_conversation/api.py |
| FR1.2 | u4-conversation: src/autocs_conversation/orchestrator.py |
| FR1.3 | u4-conversation: src/autocs_conversation/session.py |
| FR1.4 | u1-domain-rules: src/autocs_rules/routes.py；u4-conversation: src/autocs_conversation/orchestrator.py |
| FR2.1 | u1-domain-rules: src/autocs_rules/safety.py |
| FR2.2 | u1-domain-rules: src/autocs_rules/safety.py；u4-conversation: src/autocs_conversation/orchestrator.py |
| FR2.3 | u4-conversation: src/autocs_conversation/composer.py |
| FR2.4 | u2-business-tools: src/autocs_tools/services/case.py；u4-conversation: src/autocs_conversation/orchestrator.py |
| FR3.1 | u1-domain-rules: src/autocs_rules/triage.py；u4-conversation: src/autocs_conversation/orchestrator.py |
| FR3.2 | u1-domain-rules: src/autocs_rules/triage.py |
| FR3.3 | u1-domain-rules: src/autocs_rules/triage.py；u4-conversation: src/autocs_conversation/models.py |
| FR4.1 | u1-domain-rules: src/autocs_rules/triage.py；u2-business-tools: src/autocs_tools/services/telemetry.py |
| FR4.2 | u2-business-tools: src/autocs_tools/services/telemetry.py |
| FR4.3 | u2-business-tools: src/autocs_tools/services/telemetry.py |
| FR4.4 | u2-business-tools: src/autocs_tools/services/telemetry.py；u4-conversation: src/autocs_conversation/composer.py |
| FR5.1 | u3-knowledge: src/autocs_knowledge/retriever.py |
| FR5.2 | u4-conversation: src/autocs_conversation/composer.py |
| FR5.3 | u4-conversation: src/autocs_conversation/orchestrator.py |
| FR6.1 | u2-business-tools: src/autocs_tools/services/case.py；u4-conversation: src/autocs_conversation/orchestrator.py |
| FR6.2 | u2-business-tools: src/autocs_tools/services/case.py |
| FR6.3 | u2-business-tools: src/autocs_tools/services/case.py；u4-conversation: src/autocs_conversation/orchestrator.py |
| FR6.4 | u2-business-tools: src/autocs_tools/models.py；u4-conversation: src/autocs_conversation/composer.py |
| FR6.5 | u4-conversation: src/autocs_conversation/orchestrator.py |
| FR7.1 | u1-domain-rules: src/autocs_rules/access.py；u2-business-tools: src/autocs_tools/services/vehicle.py |
| FR7.2 | u1-domain-rules: src/autocs_rules/access.py；u4-conversation: src/autocs_conversation/orchestrator.py |
| FR7.3 | u1-domain-rules: src/autocs_rules/privacy.py；u2-business-tools: src/autocs_tools/services/vehicle.py；u4-conversation: src/autocs_conversation/privacy.py |
| FR8.1 | u4-conversation: src/autocs_conversation/session.py |
| FR8.2 | u4-conversation: src/autocs_conversation/session.py |
| FR9.1 | u2-business-tools: src/autocs_tools/gateway.py |
| FR9.2 | u2-business-tools: src/autocs_tools/fixture.py |
| FR9.3 | u1-domain-rules: src/autocs_rules/loader.py |
| FR10.1 | u3-knowledge: src/autocs_knowledge/ingest.py |
| FR11.1 | u5-golden-evaluator: src/autocs_evaluator/runner.py |
| FR11.2 | u5-golden-evaluator: src/autocs_evaluator/runner.py |
| FR11.3 | u6-demo-web: web/demo/app.js |

## 非功能需求

| 需求 | 经由各单元的细化需求 | 部署后验证的项 |
|---|---|---|
| NFR1 | u1 NFR1.1 至 1.4；u2 NFR1.1；u4 NFR1.1 至 1.5；u5 NFR1.1 | 无 |
| NFR2 | u1 NFR2.1；u2 NFR2.1 至 2.4；u3 NFR2.1；u4 NFR2.1 至 2.6；u5 NFR2.1 | u4 NFR2.3：部署后用真实模型做在线评测 |
| NFR3 | u1 NFR3.1、3.2；u2 NFR3.1；u3 NFR3.1；u4 NFR3.1 至 3.3；u5 NFR3.1 至 3.3；u6 NFR3.1 至 3.3 | 无 |
| NFR4 | u1 NFR4.1 至 4.3；u2 NFR4.1 至 4.4；u3 NFR4.1；u4 NFR4.1 至 4.10；u5 NFR4.1；u6 NFR4.1 至 4.3 | u2 NFR4.4、u4 NFR4.7：部署后冒烟压测；u4 NFR4.6：Runtime 会话隔离属部署配置 |
| NFR5 | u2 NFR5.1、5.2；u3 NFR5.1；u4 NFR5.1 至 5.3；u5 NFR5.1、5.2；u6 NFR5.1、5.2 | 无 |
| NFR6 | u3 NFR6.1；u5 NFR6.1；u6 NFR6.1、6.2 | 无 |
| NFR7 | u2 NFR7.1 至 7.3；u3 NFR7.1；u4 NFR7.1 至 7.6；u5 NFR7.1；u6 NFR7.1 至 7.3 | u4 NFR7.5：部署后在线评测 |
| NFR8 | u1 NFR8.1、8.2；u2 NFR8.1；u3 NFR8.1；u4 NFR8.1、8.2；u5 NFR8.1 至 8.3；u6 NFR8.1 | 无 |
