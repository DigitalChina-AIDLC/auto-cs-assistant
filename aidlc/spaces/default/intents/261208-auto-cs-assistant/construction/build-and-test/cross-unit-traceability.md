# 跨单元追溯：汽车行业智能客服系统（u1、u2、u3）

依据：`aidlc engine sensor-traceability --stage build-and-test` 的输出（本阶段运行）。

## 结论：通过

没有未覆盖的编号：30 条功能子需求（FR1.1 至 FR7.4）和七组非功能需求（NFR1 至 NFR7）都有单元把它们建成，或者按理由标为不适用。

## 本次运行的一处修正

第一次运行检查时，结果是不通过，未覆盖的是 NFR2 与 NFR7，原因有三条：

| 编号 | 单元 | 原因 |
|---|---|---|
| NFR2.2（同一用例重复运行 3 次结果一致） | u1-cs-backend | Code Generation 时标为"留给 Build and Test" |
| NFR7.3（调用了模型的回合 P95 不超过 8 秒） | u1-cs-backend | 同上 |
| NFR7.6（完整运行 5 分钟内） | u3-evaluator | 同上 |

这三条都需要对真实后端和真实模型运行评测，本阶段已经做了（见 `test-results.md`：重复 3 次 60/60 通过且没有不稳定用例；48 个样本 P95 2890 毫秒；整次运行 71 秒）。我把这三条在各自单元的 `code-generation/traceability.json` 里从"留给 Build and Test"改成已建成，目标分别指向做测量的评测代码（`evaluator/cs_evaluator/runner.py`、`stats.py`），再重新运行检查，结果为通过。**这个修改只是把记录对齐到本阶段已经取得的证据**；NFR7.3 的数字来自 Nova Pro，不是最终确认的模型，要在最终模型上重新测量（见 `build-and-test-summary.md` 的已知限制）。

## 按需求编号的覆盖

| 编号 | 单元与落点 |
|---|---|
| FR1.1、FR1.3、FR1.4、FR1.5 | u1：`backend/cs_backend/safety_triage.py` |
| FR1.2、FR2.3、FR3.4、FR4.5、FR7.4 | u1：`backend/cs_backend/reply_composer.py` |
| FR2.1、FR3.1、FR5.5 | u1：`backend/cs_backend/orchestrator.py` |
| FR2.2、FR3.3、FR5.2 | u1：`backend/cs_backend/vehicle_service.py` |
| FR2.4、FR4.2、FR5.3、FR5.4 | u1：`backend/cs_backend/request_guard.py` |
| FR3.2 | u1：`backend/cs_backend/safety_triage.py` |
| FR4.1、FR4.3、FR4.4 | u1：`backend/cs_backend/case_service.py` |
| FR5.1、FR6.1 | u1：`backend/cs_backend/app.py` |
| FR6.2 | u1：`backend/cs_backend/app.py`（托管与回合接口）；u2：`web/app.js`（界面） |
| FR6.3 | u1：`backend/cs_backend/stores.py` |
| FR7.1 | u1：`backend/cs_backend/trace_recorder.py` |
| FR7.2 | u1：`backend/cs_backend/app.py`（测试控制接口）；u3：`evaluator/cs_evaluator/runner.py` |
| FR7.3 | u1：`backend/cs_backend/knowledge_base.py`（索引排除黄金数据集）；u3：`evaluator/cs_evaluator/client.py`（期望不发给 U1） |
| NFR1 | u1：NFR1.1 至 NFR1.4；u2：NFR1.1 |
| NFR2 | u1：NFR2.1 至 NFR2.7；u3：NFR2.1 至 NFR2.6 |
| NFR3 | u1：NFR3.1 至 NFR3.9；u2：NFR3.1 至 NFR3.5；u3：NFR3.1 至 NFR3.5 |
| NFR4 | u1：NFR4.1 至 NFR4.3；u2：NFR4.1；u3：NFR4.1 |
| NFR5 | u1：NFR5.1 至 NFR5.4 |
| NFR6 | u1：NFR6.1 至 NFR6.3；u2：NFR6.1；u3：NFR6.1 |
| NFR7 | u1：NFR7.3 至 NFR7.6、NFR7.8、NFR7.10；u2：NFR7.1 至 NFR7.5；u3：NFR7.1 至 NFR7.9（NFR7.10 按理由标为不适用） |

按单元的编号含义不同：u1、u2、u3 的 NFR7.x 同号不同义，上表的单元前缀不能省略。

## 不适用项

- u3-evaluator NFR7.10：以后扩展保养测算与售后预约两个扩展用例集的设计说明，第一天不实现。

## 没有做的需求

- 保养测算（MNT）、售后预约（APT）两个扩展用例集：不在第一天范围内，不属于本次追溯。
