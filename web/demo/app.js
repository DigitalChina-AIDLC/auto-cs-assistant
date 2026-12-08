/*
 * U6 演示页逻辑（app.js）。
 * 实现：BR1.1 至 BR1.4、BR2.1、BR2.2、BR3.1 至 BR3.5、BR4.1、BR4.2、BR5.1 至 BR5.3、BR6.2；需求 FR11.3。
 * 对应非功能需求：NFR3.1、NFR3.2、NFR4.1、NFR4.3、NFR5.1、NFR5.2、NFR6.1、NFR6.2、NFR7.1、NFR7.3。
 *
 * 结构：前半部分是纯函数（构造请求、长度检查、错误文案、响应整理成展示数据），可用 node --test 引入；
 * 后半部分是 DOM 绑定，所有文本只经 writeText 写入（textContent）。页面不做任何判定，也不保存任何数据。
 */
"use strict";

const CHAT_PATH = "/chat";
const ACTOR_HEADER = "X-Autocs-Actor";
const MAX_MESSAGE_CHARS = 2000;

const ELEMENT_IDS = {
  identity: "identity",
  vehicle: "vehicle",
  newSession: "new-session",
  chatLog: "chat-log",
  input: "msg-input",
  sendButton: "send-btn",
  statusLine: "status-line",
  errorBanner: "error-banner",
  result: "detail-result",
  citations: "detail-citations",
  receipt: "detail-receipt",
  trace: "detail-trace",
};

const TRACE_FIELDS = [
  "step",
  "route",
  "result_code",
  "latency_ms",
  "tool",
  "masked_args",
  "source",
  "fetched_at",
  "receipt_ref",
];

const MAX_ERROR_CODE_CHARS = 64;

/* ---------------------------------------------------------------- 纯逻辑 */

function randomId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  let out = "s-";
  for (let i = 0; i < 24; i += 1) {
    out += Math.floor(Math.random() * 36).toString(36);
  }
  return out;
}

function createState(actorId) {
  return { actorId: actorId, vehicle: null, sessionId: randomId(), busy: false };
}

// BR1.1、NFR4.1：身份只在请求头，请求体只有 session_id、message、selected_vehicle。
function buildRequest(state, text) {
  return {
    headers: { [ACTOR_HEADER]: state.actorId, "Content-Type": "application/json" },
    body: {
      session_id: state.sessionId,
      message: text,
      selected_vehicle: state.vehicle === undefined || state.vehicle === "" ? null : state.vehicle,
    },
  };
}

// NFR5.2：按 Unicode 码点计数，与后端的字符数一致。
function countChars(text) {
  return Array.from(text).length;
}

function checkMessage(text) {
  if (typeof text !== "string" || text.trim() === "") {
    return { ok: false, code: "empty", message: "请输入消息" };
  }
  if (countChars(text) > MAX_MESSAGE_CHARS) {
    return { ok: false, code: "too_long", message: "消息不能超过 " + MAX_MESSAGE_CHARS + " 个字符" };
  }
  return { ok: true, code: "ok", message: "" };
}

function isErrorCode(value) {
  if (typeof value !== "string" || value.length === 0 || value.length > MAX_ERROR_CODE_CHARS) {
    return false;
  }
  for (const ch of value) {
    const isLower = ch >= "a" && ch <= "z";
    const isDigit = ch >= "0" && ch <= "9";
    if (!isLower && !isDigit && ch !== "_") {
      return false;
    }
  }
  return true;
}

// BR4.1、BR4.2、NFR6.2：只显示状态码和 error 字段，不显示后端原始文本。
function errorText(status, body) {
  if (!status) {
    return "无法连接本地服务";
  }
  if (status === 401) {
    return "身份无效，请重新选择身份（401）";
  }
  const code = body !== null && typeof body === "object" ? body.error : undefined;
  if (isErrorCode(code)) {
    return "请求失败（" + status + "：" + code + "）";
  }
  return "请求失败（" + status + "）";
}

// BR1.3：新会话。
function newSession(state) {
  state.sessionId = randomId();
  return state;
}

// BR1.4：切换身份时车辆重置并开始新会话。
function switchIdentity(state, actorId) {
  state.actorId = actorId;
  state.vehicle = null;
  return newSession(state);
}

// BR1.3：只换车辆不换会话。
function setVehicle(state, vehicleRef) {
  state.vehicle = vehicleRef === undefined || vehicleRef === "" ? null : vehicleRef;
  return state;
}

function isPresent(value) {
  return value !== null && value !== undefined;
}

function isObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function formatValue(value) {
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

function statusStyle(status) {
  return status === "completed" ? "status-completed" : "status-notice";
}

// BR2.1、BR3.1 至 BR3.5：把响应整理成只含字符串的展示数据；字段缺失不显示，不显示 null。
function toView(response) {
  const result = isObject(response.result) ? response.result : {};
  const status = String(response.status);
  const resultRows = Object.keys(result)
    .filter((key) => isPresent(result[key]))
    .map((key) => [key, formatValue(result[key])]);
  const citations = Array.isArray(response.citations) ? response.citations.map(String) : [];

  let receipt = null;
  if (isPresent(result.case_id)) {
    const rows = ["case_id", "queue", "risk_level", "escalated", "reused"]
      .filter((key) => isPresent(result[key]))
      .map((key) => key + "：" + formatValue(result[key]));
    receipt = {
      title: "工单已登记",
      rows: rows,
      note: result.reused === true ? "已有工单，未重复登记" : null,
    };
  }

  const events = Array.isArray(response.trace) ? response.trace.slice() : [];
  events.sort((a, b) => a.seq - b.seq);
  const trace = events.map((event) => ({
    title: "#" + event.seq,
    lines: TRACE_FIELDS.filter((key) => isPresent(event[key])).map(
      (key) => key + "：" + formatValue(event[key]),
    ),
  }));

  return {
    status: status,
    statusClass: statusStyle(status),
    red: result.risk_level === "RED",
    reply: String(response.reply),
    resultRows: resultRows,
    citations: citations,
    receipt: receipt,
    trace: trace,
  };
}

function isTurnResult(body) {
  return (
    isObject(body) &&
    typeof body.status === "string" &&
    typeof body.reply === "string" &&
    isObject(body.result)
  );
}

/* ---------------------------------------------------------------- DOM 绑定 */

// 唯一写文本的函数；写入空串同时清空子节点。
function writeText(node, text) {
  node.textContent = text;
}

function makeNode(doc, tag, classNames, text) {
  const node = doc.createElement(tag);
  if (classNames) {
    node.classList.add(...classNames.split(" "));
  }
  if (text !== undefined) {
    writeText(node, text);
  }
  return node;
}

function showError(doc, text) {
  writeText(doc.getElementById(ELEMENT_IDS.errorBanner), text);
}

// NFR7.1：处理中禁用输入和发送按钮。
function setBusy(doc, busy) {
  doc.getElementById(ELEMENT_IDS.input).disabled = busy;
  doc.getElementById(ELEMENT_IDS.sendButton).disabled = busy;
  writeText(doc.getElementById(ELEMENT_IDS.statusLine), busy ? "处理中…" : "");
}

function clearDetail(doc) {
  writeText(doc.getElementById(ELEMENT_IDS.result), "");
  writeText(doc.getElementById(ELEMENT_IDS.citations), "");
  writeText(doc.getElementById(ELEMENT_IDS.receipt), "");
  writeText(doc.getElementById(ELEMENT_IDS.trace), "");
}

function resetView(doc) {
  writeText(doc.getElementById(ELEMENT_IDS.chatLog), "");
  writeText(doc.getElementById(ELEMENT_IDS.errorBanner), "");
  clearDetail(doc);
}

// BR3.1 至 BR3.5：详情面板显示某一轮的响应。
function showDetail(view, doc) {
  clearDetail(doc);
  const result = doc.getElementById(ELEMENT_IDS.result);
  if (view.resultRows.length === 0) {
    result.appendChild(makeNode(doc, "div", "empty", "无"));
  }
  for (const row of view.resultRows) {
    result.appendChild(makeNode(doc, "div", "kv", row[0] + "：" + row[1]));
  }

  const citations = doc.getElementById(ELEMENT_IDS.citations);
  if (view.citations.length === 0) {
    citations.appendChild(makeNode(doc, "div", "empty", "无"));
  }
  for (const clause of view.citations) {
    citations.appendChild(makeNode(doc, "div", "kv", clause));
  }

  if (view.receipt !== null) {
    const card = makeNode(doc, "div", "receipt");
    card.appendChild(makeNode(doc, "div", "receipt-title", view.receipt.title));
    for (const line of view.receipt.rows) {
      card.appendChild(makeNode(doc, "div", "kv", line));
    }
    if (view.receipt.note !== null) {
      card.appendChild(makeNode(doc, "div", "receipt-note", view.receipt.note));
    }
    doc.getElementById(ELEMENT_IDS.receipt).appendChild(card);
  }

  const trace = doc.getElementById(ELEMENT_IDS.trace);
  for (const step of view.trace) {
    const block = makeNode(doc, "div", "trace-step");
    block.appendChild(makeNode(doc, "div", "trace-title", step.title));
    for (const line of step.lines) {
      block.appendChild(makeNode(doc, "div", "trace-line", line));
    }
    trace.appendChild(block);
  }
}

function buildReplyBubble(doc, view) {
  const bubble = makeNode(doc, "div", "bubble bot " + view.statusClass);
  bubble.appendChild(makeNode(doc, "span", "badge", view.status));
  if (view.red) {
    bubble.appendChild(makeNode(doc, "span", "badge badge-red", "RED"));
  }
  bubble.appendChild(makeNode(doc, "div", "reply", view.reply));
  return bubble;
}

// NFR7.3：只追加新的一轮，不重绘已有记录。
function render(view, doc, userText) {
  const log = doc.getElementById(ELEMENT_IDS.chatLog);
  log.appendChild(makeNode(doc, "div", "bubble user", userText));
  const bubble = buildReplyBubble(doc, view);
  bubble.addEventListener("click", () => showDetail(view, doc));
  log.appendChild(bubble);
  showDetail(view, doc);
  log.scrollTop = log.scrollHeight;
}

// NFR7.1：一次发送恰好一次请求；处理中再次发送被忽略。
async function send(state, doc, fetchFn) {
  if (state.busy) {
    return false;
  }
  const input = doc.getElementById(ELEMENT_IDS.input);
  const text = input.value;
  const check = checkMessage(text);
  if (!check.ok) {
    showError(doc, check.message);
    return false;
  }
  state.busy = true;
  setBusy(doc, true);
  showError(doc, "");
  try {
    const request = buildRequest(state, text);
    let response;
    try {
      response = await fetchFn(CHAT_PATH, {
        method: "POST",
        headers: request.headers,
        body: JSON.stringify(request.body),
      });
    } catch (error) {
      showError(doc, errorText(0, null));
      return false;
    }
    let body = null;
    try {
      body = await response.json();
    } catch (error) {
      body = null;
    }
    if (response.status !== 200 || !isTurnResult(body)) {
      showError(doc, errorText(response.status, body));
      return false;
    }
    render(toView(body), doc, text);
    input.value = "";
    return true;
  } finally {
    state.busy = false;
    setBusy(doc, false);
  }
}

function roleLabel(role) {
  const labels = { owner: "车主", agent: "客服", advisor: "服务顾问" };
  return labels[role] || role;
}

function fillPickers(doc, catalog) {
  const identity = doc.getElementById(ELEMENT_IDS.identity);
  for (const actor of catalog.actors) {
    const option = makeNode(
      doc,
      "option",
      "",
      actor.id + "（" + roleLabel(actor.role) + "，租户 " + actor.tenant + "）",
    );
    option.value = actor.id;
    identity.appendChild(option);
  }
  const vehicle = doc.getElementById(ELEMENT_IDS.vehicle);
  const none = makeNode(doc, "option", "", "未选择");
  none.value = "";
  vehicle.appendChild(none);
  for (const item of catalog.vehicles) {
    const option = makeNode(
      doc,
      "option",
      "",
      item.vehicle_ref + "（" + item.model + "，租户 " + item.tenant + "）",
    );
    option.value = item.vehicle_ref;
    vehicle.appendChild(option);
  }
}

function init(doc, fetchFn, catalog) {
  const state = createState(catalog.actors[0].id);
  fillPickers(doc, catalog);
  const identity = doc.getElementById(ELEMENT_IDS.identity);
  const vehicle = doc.getElementById(ELEMENT_IDS.vehicle);
  const input = doc.getElementById(ELEMENT_IDS.input);
  identity.value = state.actorId;
  vehicle.value = "";

  identity.addEventListener("change", () => {
    switchIdentity(state, identity.value);
    vehicle.value = "";
    resetView(doc);
  });
  vehicle.addEventListener("change", () => {
    setVehicle(state, vehicle.value);
  });
  doc.getElementById(ELEMENT_IDS.newSession).addEventListener("click", () => {
    newSession(state);
    resetView(doc);
  });
  doc.getElementById(ELEMENT_IDS.sendButton).addEventListener("click", () => {
    send(state, doc, fetchFn);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      send(state, doc, fetchFn);
    }
  });
  return state;
}

if (typeof module !== "undefined") {
  module.exports = {
    CHAT_PATH,
    ACTOR_HEADER,
    MAX_MESSAGE_CHARS,
    ELEMENT_IDS,
    createState,
    buildRequest,
    countChars,
    checkMessage,
    errorText,
    newSession,
    switchIdentity,
    setVehicle,
    toView,
    writeText,
    render,
    showDetail,
    send,
    init,
  };
} else if (typeof document !== "undefined") {
  const start = () => init(document, window.fetch.bind(window), AUTOCS_CATALOG);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
}
