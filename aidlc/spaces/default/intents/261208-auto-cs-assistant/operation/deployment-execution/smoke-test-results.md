# 冒烟检查结果（v0.1.0，demo 模式）

检查项来自 `operation/deployment-pipeline/deployment-strategy.md`。

| 序号 | 检查 | 通过条件 | 实际 | 结论 |
|---|---|---|---|---|
| 1 | `GET /healthz` | 200，`status` 为 `ok`，`rule_version` 为 `CS-DEC-V1` | `{"status":"ok","rule_version":"CS-DEC-V1"}` | 通过 |
| 2 | 打开 `/`，身份下拉框有 5 个身份 | 页面加载，5 个身份 | `GET /` 返回 200；`GET /api/demo/identities` 返回 5 个身份（OW-A1、OW-A2、CS-A、SA-A、OW-B1）。下拉框的渲染没有在浏览器里确认：无头 Edge 的 DOM 输出没有可用的计数 | 通过（页面与身份接口已验证，下拉框渲染属门 4 的人工项） |
| 3 | demo 模式用 OW-A1 和 V-A01 发一句话 | 得到回复，没有错误提示 | `POST /api/turn` 返回 `status=completed`，耗时 3562 ms | 通过，带内容问题（见下） |
| 4 | 启动日志 | 有演示接口警告，没有堆栈 | 有 `APP_MODE=demo：演示接口已开启，只能在本机演示或评测时使用`，没有堆栈 | 通过 |

## 第 3 项的内容问题

发送"你好，我想问一下保养周期"。规则结果里 `risk_level` 为 null，`symptom_code` 为 null，但回复写的是"目前风险等级为 RED，初步判断可能存在严重问题，建议立即停车检查"。

这与 BUG-001（CORE-14：回复说红色风险而规则结果 `risk_level` 为 null）是同一类问题：回复后检查没有拦住与规则结果不一致的风险措辞。这次出现在一个普通的保养咨询上，对演示的影响比 BUG-001 记录的场景更大。冒烟条件只要求"有回复、无错误提示"，所以按条件通过。该问题没有修复，需要 U1 重做 Code Generation（计划、评审、批准）。候选修改位置是 `backend/cs_backend/reply_composer.py`。
