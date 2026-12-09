# 前端组件：U6 u6-demo-web

依据：`inception/units-generation/unit-of-work.md`（U6）、`inception/requirements-analysis/requirements.md`（FR11.3）、`construction/u6-demo-web/functional-design/functional-spec.md`；U4 `src/autocs_conversation/api.py` 和 `auth.py`（接口和身份头）。

U6 只交付静态文件（HTML、CSS、JS），不使用构建工具和前端框架。页面由 U4 的 `local_app --static <目录>` 挂载在 `/`，调用同源的 `POST /chat`。

## 文件

| 文件 | 内容 |
|---|---|
| `index.html` | 页面骨架，引入 `app.css` 和 `app.js`（均为同目录相对路径） |
| `app.css` | 样式，含 RED 回合的醒目标识 |
| `app.js` | 全部页面逻辑，不依赖外部脚本或字体（离线可用） |
| `catalog.js` | 登录身份和车辆清单，来自 U2 夹具，作为页面的静态数据 |

## 组件

| 组件 | 职责 | 数据来源 | 对应规则 |
|---|---|---|---|
| IdentityPicker | 下拉选择五个登录身份：OW-A1、OW-A2、CS-A、SA-A、OW-B1，显示角色和租户 | catalog.js | BR1.1 |
| VehiclePicker | 下拉选择当前车辆，含“未选择”，列出夹具中的全部车辆引用和车型 | catalog.js | BR1.2 |
| SessionControls | “新会话”按钮：生成新的 session_id，清空聊天记录和详情面板；切换身份时自动开始新会话 | 页面状态 | BR1.3 |
| ChatLog | 按顺序显示车主消息和系统答复；答复旁标注 status（completed、needs_input、blocked、unavailable），RED 回合用醒目颜色 | `/chat` 返回的 status 和 reply | BR2.1 |
| MessageInput | 文本输入框和发送按钮；回车发送；发送期间禁用；超过 2000 字符时提示 | 用户输入 | BR2.2 |
| ResultPanel | 以键值表显示 result 的全部已确定字段（risk_level、symptom_code、next_action、source、fetched_at、battery_12v_v、low_tire、reason 等） | result | BR3.1 |
| CitationList | 列出 citations 的条款号 | citations | BR3.2 |
| CaseReceiptCard | 当 result 含 case_id 时显示工单回执：case_id、queue、risk_level、escalated、reused；文案写明“已登记”，不写“救援已到达” | result | BR3.3 |
| TracePanel | 折叠面板，按步骤显示返回的 trace（step、route、result_code、latency_ms、tool、masked_args 等） | trace | BR3.4 |
| ErrorBanner | 请求失败（网络错误、非 200 状态）时显示错误码，不显示后端原始文本 | HTTP 响应 | BR4.1 |

页面中没有预约确认按钮，也没有任何调用预约相关接口的代码（FR11.3）。

## 页面结构

```mermaid
flowchart TD
  A[顶栏 身份 车辆 新会话] --> B[聊天区 ChatLog]
  B --> C[输入区 MessageInput]
  B --> D[详情面板]
  D --> D1[ResultPanel]
  D --> D2[CitationList]
  D --> D3[CaseReceiptCard]
  D --> D4[TracePanel]
```

<!-- Text fallback: 顶栏放身份、车辆和新会话；左侧是聊天区和输入区；右侧详情面板依次显示 result、条款号、工单回执和 trace。 -->

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/requirements-analysis/requirements.md`
- U4 `src/autocs_conversation/api.py`、`src/autocs_conversation/auth.py`；U2 `src/autocs_tools/data/cs_ops_v1.json`
