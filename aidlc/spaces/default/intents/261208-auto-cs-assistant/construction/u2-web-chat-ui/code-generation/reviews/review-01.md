## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T16:02:18Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | web/app.js > sendMessage 中成功分支 `ui.input.value = ""`，以及 web/index.html 的 message-input | 回合请求进行中（SENDING）输入框没有被禁用，用户可以继续输入下一条草稿。收到 200 或 5xx、超时后，代码无条件清空输入框，会把这段新草稿一起丢掉。发送时没有记下当时的文本，也没有比对。 | 清空前先判断输入框内容是否仍等于本次发送的文本，不等就保留；或在 SENDING 期间把输入框设为只读。并把这一情形加入 unit-test-instructions.md 的人工验证清单。 | New |
| R-02 | Major | backend/tests/test_web_ui.py（整体）与 code-summary.md「写了但没有执行的测试」 | 14 个测试全部是对源码文本的正则检查和 U1 静态托管检查，没有执行任何一行 app.js 的逻辑。WF1 到 WF4、超时、401、sessionGen 丢弃、按钮可用性都没有自动验证，页面逻辑坏了测试照样通过。我只做了 `node --check web/app.js`（语法通过），没有在浏览器里实测。code-summary 已如实说明这一点，但这些行为现在完全依赖人工清单。 | 批准前至少由人在浏览器中按清单跑一遍，重点是：中途切换身份后迟到响应被丢弃、超时、401、IME 回车。也可以后续补一个无框架的 Node 脚本，用假的 fetch 和 DOM 驱动 app.js。 | New |
| R-03 | Minor | web/app.js > request()、sendMessage 末尾分支 | 服务端返回 200 但正文不是合法 JSON 或为空时，request() 给出 `success` 且 data 为 null。sendMessage 因此落入最后的 else，把这条消息标为「未送达」并提示「消息未发送」，但服务端实际已处理，可能已建单。这与规格把可能已处理的情形标为「结果未知」的意图相反，登录和身份列表对应的分支也有同样的归类问题。 | 把「200 但正文不可解析」归为「结果未知」，在回合发送中提示不要直接重发原句。 | New |
| R-04 | Minor | web/app.js > sendMessage 的 401 分支 | 收到 401 后用户那条气泡没有任何标记，对话区也没有系统提示，只有顶部横幅显示「会话已失效」。输入框内容保留，但重新开始会话会清空对话区，用户看不出那条消息是否被处理。 | 给该气泡标「未送达」，或加一条系统提示；并说明重新开始会话后需要重发。 | New |
| R-05 | Minor | web/app.js > renderMessages、web/index.html 的 message-list `aria-live="polite"` | 每次渲染都先清空再整体重建消息列表。列表又是 aria-live 区域，读屏软件可能在每一轮把整段历史重新播报。登录错误、输入错误和不可用提示也没有 `role="alert"` 或 live 区域，输入错误（`input-error`）不会被朗读。 | 只追加新的气泡节点，或把 live 区域缩到最新一条回复；为错误提示加 `role="alert"`。 | New |
| R-06 | Minor | web/app.js > keydown 处理 | 回车判断只用 `event.isComposing`。部分浏览器在组字结束的那次 keydown 里 `isComposing` 已为 false，但 `keyCode` 仍是 229，仍会误发送。这一项是开发者自己加的，没有测试覆盖。 | 同时判断 `event.keyCode === 229`，并在人工清单里用中文输入法验证一次。 | New |
| R-07 | Minor | web/app.js > startSession、renderIdentityPanel | 登录失败的错误提示（`loginError`）只在下次点「开始会话」时才清除，用户改选身份或车辆后旧错误仍显示。登录超时也被当作网络失败，但服务端可能已创建会话，页面上没有告知。 | 在 onIdentityChange 与 onVehicleChange 里清除 loginError。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `python -m pytest backend/tests/test_web_ui.py -q` | 14 passed, 1 warning（starlette 对 httpx 的弃用提示） | 静态检查与托管通过；不覆盖页面运行行为。 |
| `node --check web/app.js` | 退出码 0 | 语法无误；这不等于行为正确。 |
| 主流程已跑的 check.ps1 | 204 个测试通过（引用主流程的结果，我没有重跑） | 仅作参考。 |
| sensor-traceability | 未运行 | 主流程已报告通过且无缺口，我没有独立复核。 |

### Summary

核对结果：实现与 functional-spec 的 WF1 到 WF4 及回合结果展示表基本一致。标签、null 处理、安全横幅、工单与队列、`fetched_at` 原样显示、不展示 trace 都已落实。sessionGen 能丢弃切换身份后的迟到响应。页面不用浏览器存储，也不用 HTML 解析接口，不请求 `/api/test`，请求正文只含契约字段。U1 的静态托管路径检查使目录穿越返回 404。claimed 的四个源路径都与本单元相关，没有发现无关的改动。code-summary 的描述与文件一致，5xx 视为「结果未知」是已声明的差异，没有因此造成缺陷。主要风险是输入框草稿被清空，以及页面交互逻辑没有任何自动执行的验证。批准前建议人工在浏览器里核对一次。
