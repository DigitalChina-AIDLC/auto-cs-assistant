# 跨单元追踪：云端演示

来源：`aidlc engine sensor-traceability --stage build-and-test` 的输出。这个计划没有拆分单元，所有条目都由 Code Generation 阶段的一次实现完成。2026-12-09 加入 Step 11（ALB 出站 443 规则）后重新运行，结果与第一次相同；这条规则没有单独的需求编号，在 Code Generation 的 `traceability.json` 里记为对 NFR Design 1.1 入口认证的补充。

**结论：未通过（1 个未覆盖）。**

## 未覆盖

| ID | 情况 | 负责阶段 |
|---|---|---|
| FR4.3 | 明文 HTTP 不返回业务内容。80 端口由 Express Mode 管理，代码里设不了，Code Generation 标为 Deferred；需部署后用冒烟检查第 9 项验证 | deployment-execution |

没有由一个单元交给另一个单元却无人实现的条目。

## 已覆盖

| ID | 实现位置 |
|---|---|
| FR1.1、FR1.2 | `Dockerfile` |
| FR1.3 | `.dockerignore` |
| FR2、FR3.2、FR4.1、FR4.2、FR5.1、FR5.2、FR6.1、FR6.2、FR7、FR11 | `infra/cs_demo/stack.py` |
| FR3.1、FR3.3 | `infra/app.py` |
| FR8.1、FR8.2、FR9、FR10 | `infra/README.md` |
| FR12.1、FR12.3 | `backend/cs_backend/trace_recorder.py` |
| FR12.2 | `backend/tests/test_trace_stdout.py` |
| NFR1.1、NFR1.2 | `infra/cs_demo/stack.py` |
| NFR1.3 | 不适用：后端已有 2000 字符校验，不改；部署后冒烟检查第 6 项验证 |
| NFR2（经 NFR2.1、NFR2.2、NFR2.3） | Code Generation 的对应条目 |
| NFR3（经 NFR3.1 至 NFR3.4） | NFR3.1、NFR3.2 不适用：云上不统计 P95；ALB 默认 60 秒超时 |
| NFR4.1 | `infra/tests/test_stack.py` |
| NFR4.2 | `infra/README.md` |
| NFR5（经 NFR5.1、NFR5.2） | Code Generation 的对应条目 |
| NFR6.1、NFR6.2 | 不适用：会话只在进程内存里；数据包合成性由负责人确认 |
