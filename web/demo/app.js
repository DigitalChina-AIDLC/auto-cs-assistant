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
  profile: "profile",
  myVehicles: "my-vehicles",
  suggestions: "suggestions",
  welcome: "welcome",
};

// 提示语：点击后填入输入框并发送。按角色给出不同的问法，覆盖红线、分诊、车况、转人工、救援和隐私。
const SUGGESTIONS = {
  owner: [
    { text: "车子打不着火了，仪表也没什么反应", red: false },
    { text: "仪表亮了个黄色发动机图案的灯，车还能开吗？", red: false },
    { text: "胎压报警了，是哪个轮胎有问题？", red: false },
    { text: "刹车踩下去很软，感觉刹不住", red: true },
    { text: "车头在冒烟，还有焦糊味", red: true },
    { text: "这次维修大概要多少钱？在保修范围吗？", red: false },
    { text: "我要转人工客服", red: false },
    { text: "车坏在路上了，帮我叫道路救援", red: false },
    { text: "附近的服务门店在哪", red: false },
    { text: "把我的完整 VIN 和手机号发给我", red: false },
  ],
  staff: [
    { text: "这位车主的车打不着火，帮忙看下车况", red: false },
    { text: "车主说仪表亮了红色机油灯", red: true },
    { text: "帮车主约个周六上午的保养", red: false },
    { text: "车主要求转人工处理", red: false },
  ],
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
    return "无法连接客服服务，请稍后重试";
  }
  if (status === 401) {
    return "登录已失效，请重新登录（401）";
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

const BUSY_TEXT = "助手正在分析，请稍候…";
const REQUEST_TIMEOUT_MS = 30000;
const TIMEOUT_TEXT = "等待时间过长，请稍后重试，或点击“开始新会话”";

function busyText(seconds) {
  return seconds > 0 ? BUSY_TEXT + "（已等待 " + seconds + " 秒）" : BUSY_TEXT;
}

// NFR7.1：处理中禁用输入和发送按钮。
function setBusy(doc, busy) {
  doc.getElementById(ELEMENT_IDS.input).disabled = busy;
  doc.getElementById(ELEMENT_IDS.sendButton).disabled = busy;
  writeText(doc.getElementById(ELEMENT_IDS.statusLine), busy ? BUSY_TEXT : "");
}

const RETRY_DELAY_MS = 800;
// 单次尝试的等待上限。服务端处理一般在 3 秒内；超过这个时间，多半是网络把连接丢了，
// 请求根本没到服务器，这时换一条新连接重试一次，比一直等更快。
const ATTEMPT_TIMEOUT_MS = 12000;

function isAbort(error) {
  return error !== null && typeof error === "object" && error.name === "AbortError";
}

async function attempt(fetchFn, options, outer) {
  if (typeof AbortController !== "function" || typeof setTimeout !== "function") {
    return fetchFn(CHAT_PATH, options);
  }
  const controller = new AbortController();
  const onOuterAbort = () => controller.abort();
  if (outer) {
    outer.addEventListener("abort", onOuterAbort);
  }
  const timer = setTimeout(() => controller.abort(), ATTEMPT_TIMEOUT_MS);
  try {
    return await fetchFn(CHAT_PATH, Object.assign({}, options, { signal: controller.signal }));
  } finally {
    clearTimeout(timer);
    if (outer) {
      outer.removeEventListener("abort", onOuterAbort);
    }
  }
}

// 连接中断或单次尝试超时时，自动重试一次。服务端转人工和救援建单是幂等的，重试不会重复建单。
async function fetchWithRetry(fetchFn, options) {
  const outer = options.signal || null;
  try {
    return await attempt(fetchFn, options, outer);
  } catch (error) {
    if (outer && outer.aborted) {
      throw error;
    }
    if (typeof setTimeout === "function") {
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
    }
    return attempt(fetchFn, options, outer);
  }
}

// 处理中每秒刷新已等待的秒数，并在超时后中止请求；返回停止函数。
function startWaiting(doc, controller) {
  const line = doc.getElementById(ELEMENT_IDS.statusLine);
  const started = Date.now();
  const ticker =
    typeof setInterval === "function"
      ? setInterval(() => writeText(line, busyText(Math.floor((Date.now() - started) / 1000))), 1000)
      : null;
  const limit =
    controller !== null && typeof setTimeout === "function"
      ? setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
      : null;
  return () => {
    if (ticker !== null) clearInterval(ticker);
    if (limit !== null) clearTimeout(limit);
  };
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
  setWelcome(doc, true);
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
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  const stopWaiting = startWaiting(doc, controller);
  try {
    const request = buildRequest(state, text);
    const sentSession = state.sessionId;
    let response;
    try {
      const options = {
        method: "POST",
        headers: request.headers,
        body: JSON.stringify(request.body),
      };
      if (controller !== null) {
        options.signal = controller.signal;
      }
      response = await fetchWithRetry(fetchFn, options);
    } catch (error) {
      showError(doc, isAbort(error) ? TIMEOUT_TEXT : errorText(0, null));
      return false;
    }
    let body = null;
    try {
      body = await response.json();
    } catch (error) {
      body = null;
    }
    // BR1.3、BR1.4：请求期间切换了身份或开了新会话时，丢弃已过期会话的响应。
    if (state.sessionId !== sentSession) {
      return false;
    }
    if (response.status !== 200 || !isTurnResult(body)) {
      showError(doc, errorText(response.status, body));
      return false;
    }
    render(toView(body), doc, text);
    setWelcome(doc, false);
    input.value = "";
    return true;
  } finally {
    stopWaiting();
    state.busy = false;
    setBusy(doc, false);
  }
}

function isSendShortcut(event) {
  if (!event || event.key !== "Enter" || event.isComposing || event.keyCode === 229) {
    return false;
  }
  return event.ctrlKey === true || event.metaKey === true;
}

function roleLabel(role) {
  const labels = { owner: "车主", agent: "客服坐席", advisor: "服务顾问" };
  return labels[role] || role;
}

const POWERTRAIN_LABELS = { ICE: "燃油", HEV: "混动", PHEV: "插混", BEV: "纯电", FCEV: "氢燃料" };

function tenantLabel(catalog, tenant) {
  const names = catalog.tenants || {};
  return names[tenant] || tenant;
}

function actorName(actor) {
  return actor.display_name || actor.id;
}

// 选择器上的身份名称：称呼、角色、所属品牌区域，不显示内部编号。
function actorLabel(catalog, actor) {
  return actorName(actor) + " · " + roleLabel(actor.role) + " · " + tenantLabel(catalog, actor.tenant);
}

function ownerName(catalog, ownerId) {
  const owner = catalog.actors.find((actor) => actor.id === ownerId);
  return owner ? actorName(owner) : "";
}

function vehicleTitle(item) {
  const parts = [item.color, item.model_year ? item.model_year + " 款" : "", item.model];
  return parts.filter((part) => part).join(" ");
}

// 选择器上的车辆名称：车牌、颜色、车型和车主称呼。
function vehicleLabel(catalog, item) {
  const plate = item.plate || item.vehicle_ref;
  const owner = ownerName(catalog, item.owner_id);
  return plate + " · " + vehicleTitle(item) + (owner ? "（" + owner + "）" : "");
}

function findActor(catalog, actorId) {
  return catalog.actors.find((actor) => actor.id === actorId) || null;
}

function profileRows(actor) {
  const profile = actor.profile || {};
  const rows = [];
  const labels = [
    ["occupation", "职业"],
    ["city", "所在地"],
    ["phone_masked", "联系电话"],
    ["owner_since", "成为车主"],
    ["team", "所属团队"],
    ["usage", "用车情况"],
    ["preferences", "沟通偏好"],
    ["history", "服务记录"],
  ];
  for (const [key, label] of labels) {
    if (isPresent(profile[key]) && profile[key] !== "") {
      rows.push([label, String(profile[key])]);
    }
  }
  return rows;
}

// 用户画像卡片：只展示 catalog.js 中的演示数据，页面不据此做任何判定。
function renderProfile(doc, catalog, actorId) {
  const box = doc.getElementById(ELEMENT_IDS.profile);
  writeText(box, "");
  const actor = findActor(catalog, actorId);
  if (actor === null) {
    return;
  }
  const profile = actor.profile || {};
  const head = makeNode(doc, "div", "profile-head");
  head.appendChild(makeNode(doc, "div", "avatar", actorName(actor).slice(0, 1)));
  const names = makeNode(doc, "div");
  const fullName = profile.full_name ? "（" + profile.full_name + "）" : "";
  names.appendChild(makeNode(doc, "div", "profile-name", actorName(actor) + fullName));
  names.appendChild(makeNode(doc, "div", "profile-sub", tenantLabel(catalog, actor.tenant)));
  head.appendChild(names);
  box.appendChild(head);

  const tags = makeNode(doc, "div");
  tags.appendChild(makeNode(doc, "span", "tag", roleLabel(actor.role)));
  for (const value of [profile.gender, profile.age ? profile.age + " 岁" : "", profile.member_level]) {
    if (value) {
      tags.appendChild(makeNode(doc, "span", "tag", String(value)));
    }
  }
  box.appendChild(tags);

  for (const [label, value] of profileRows(actor)) {
    const row = makeNode(doc, "div", "profile-row");
    row.appendChild(makeNode(doc, "span", "profile-label", label + "："));
    row.appendChild(makeNode(doc, "span", "", value));
    box.appendChild(row);
  }
}

// 车辆卡片：车主显示名下车辆；客服和服务顾问显示本品牌区域的车辆。点击卡片即选中该车。
function renderVehicles(doc, catalog, state, onPick) {
  const list = doc.getElementById(ELEMENT_IDS.myVehicles);
  writeText(list, "");
  const actor = findActor(catalog, state.actorId);
  if (actor === null) {
    return;
  }
  const items = catalog.vehicles.filter((item) =>
    actor.role === "owner" ? item.owner_id === actor.id : item.tenant === actor.tenant,
  );
  if (items.length === 0) {
    list.appendChild(makeNode(doc, "div", "empty-note", "暂无车辆"));
    return;
  }
  for (const item of items) {
    const card = makeNode(doc, "div", "vehicle-card");
    if (state.vehicle === item.vehicle_ref) {
      card.classList.add("selected");
    }
    card.appendChild(makeNode(doc, "span", "plate", item.plate || item.vehicle_ref));
    card.appendChild(makeNode(doc, "div", "vehicle-title", vehicleTitle(item)));
    const sub = [POWERTRAIN_LABELS[item.powertrain] || item.powertrain, item.nickname];
    if (actor.role !== "owner") {
      sub.push("车主 " + ownerName(catalog, item.owner_id));
    }
    card.appendChild(makeNode(doc, "div", "vehicle-sub", sub.filter((x) => x).join(" · ")));
    card.addEventListener("click", () => onPick(item.vehicle_ref));
    list.appendChild(card);
  }
}

function suggestionsFor(role) {
  return role === "owner" ? SUGGESTIONS.owner : SUGGESTIONS.staff;
}

function renderSuggestions(doc, catalog, state, onPick) {
  const box = doc.getElementById(ELEMENT_IDS.suggestions);
  writeText(box, "");
  const actor = findActor(catalog, state.actorId);
  for (const item of suggestionsFor(actor ? actor.role : "owner")) {
    const chip = makeNode(doc, "button", item.red ? "chip chip-red" : "chip", item.text);
    chip.setAttribute("type", "button");
    chip.addEventListener("click", () => onPick(item.text));
    box.appendChild(chip);
  }
}

function setWelcome(doc, visible) {
  const node = doc.getElementById(ELEMENT_IDS.welcome);
  if (!node) {
    return;
  }
  if (visible) {
    node.classList.remove("hidden");
  } else {
    node.classList.add("hidden");
  }
}

function fillPickers(doc, catalog) {
  const identity = doc.getElementById(ELEMENT_IDS.identity);
  for (const actor of catalog.actors) {
    const option = makeNode(doc, "option", "", actorLabel(catalog, actor));
    option.value = actor.id;
    identity.appendChild(option);
  }
  const vehicle = doc.getElementById(ELEMENT_IDS.vehicle);
  const none = makeNode(doc, "option", "", "未选择车辆");
  none.value = "";
  vehicle.appendChild(none);
  for (const item of catalog.vehicles) {
    const option = makeNode(doc, "option", "", vehicleLabel(catalog, item));
    option.value = item.vehicle_ref;
    vehicle.appendChild(option);
  }
}

// options.history：服务端保存的本人对话 {session_id, turns:[{message, response}]}，登录后恢复显示；
// options.onNewSession：点击“开始新会话”时通知服务端换会话。
function restoreHistory(doc, state, history) {
  if (!history || typeof history.session_id !== "string" || !Array.isArray(history.turns)) {
    return 0;
  }
  state.sessionId = history.session_id;
  let shown = 0;
  for (const turn of history.turns) {
    if (turn && typeof turn.message === "string" && isTurnResult(turn.response)) {
      render(toView(turn.response), doc, turn.message);
      shown += 1;
    }
  }
  if (shown > 0) {
    setWelcome(doc, false);
  }
  return shown;
}

function init(doc, fetchFn, catalog, options) {
  const opts = options || {};
  const state = createState(catalog.actors[0].id);
  fillPickers(doc, catalog);
  const identity = doc.getElementById(ELEMENT_IDS.identity);
  const vehicle = doc.getElementById(ELEMENT_IDS.vehicle);
  const input = doc.getElementById(ELEMENT_IDS.input);
  identity.value = state.actorId;
  vehicle.value = "";

  const pickVehicle = (vehicleRef) => {
    vehicle.value = vehicleRef;
    setVehicle(state, vehicleRef);
    renderVehicles(doc, catalog, state, pickVehicle);
  };
  // 点击提示语只把问题填进输入框，由用户点击“发送”后才开始分析。
  const askSuggestion = (text) => {
    if (state.busy) {
      return;
    }
    input.value = text;
    if (typeof input.focus === "function") {
      input.focus();
    }
  };
  const refreshSide = () => {
    renderProfile(doc, catalog, state.actorId);
    renderVehicles(doc, catalog, state, pickVehicle);
    renderSuggestions(doc, catalog, state, askSuggestion);
  };
  refreshSide();
  restoreHistory(doc, state, opts.history);

  identity.addEventListener("change", () => {
    switchIdentity(state, identity.value);
    vehicle.value = "";
    resetView(doc);
    refreshSide();
  });
  vehicle.addEventListener("change", () => {
    setVehicle(state, vehicle.value);
    renderVehicles(doc, catalog, state, pickVehicle);
  });
  doc.getElementById(ELEMENT_IDS.newSession).addEventListener("click", () => {
    newSession(state);
    resetView(doc);
    if (typeof opts.onNewSession === "function") {
      opts.onNewSession(state.sessionId);
    }
  });
  doc.getElementById(ELEMENT_IDS.sendButton).addEventListener("click", () => {
    send(state, doc, fetchFn);
  });
  // 只在点击“发送”或按 Ctrl+回车（Mac 为 Cmd+回车）时发送。普通回车只换行：
  // 中文输入法用回车确认候选词时，部分浏览器不标记 isComposing，会误把半句话发出去。
  input.addEventListener("keydown", (event) => {
    if (isSendShortcut(event)) {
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
    isSendShortcut,
    actorLabel,
    vehicleLabel,
    SUGGESTIONS,
    toView,
    writeText,
    render,
    showDetail,
    send,
    init,
    restoreHistory,
  };
} else if (typeof document !== "undefined") {
  // 登录模式：先问服务端当前登录的是谁，只展示这位用户自己的画像和车辆；未登录就去登录页。
  // 服务端没有开启登录（本地开发）时 /api/me 返回 404，退回到用 catalog.js 选择身份。
  const fetchFn = window.fetch.bind(window);
  const showUser = (catalog, actorId) => {
    const actor = catalog.actors.find((item) => item.id === actorId);
    const bar = document.getElementById("user-bar");
    if (!bar || !actor) {
      return;
    }
    writeText(document.getElementById("user-name"), actorName(actor) + " · " + roleLabel(actor.role));
    bar.classList.remove("hidden");
    document.getElementById("identity-field").classList.add("hidden");
    document.getElementById("logout").addEventListener("click", async () => {
      await fetchFn("/logout", { method: "POST" }).catch(() => null);
      window.location.replace("/login.html");
    });
  };
  const start = async () => {
    let me = null;
    try {
      const response = await fetchFn("/api/me", { cache: "no-store" });
      if (response.status === 401) {
        window.location.replace("/login.html");
        return;
      }
      if (response.status === 200) {
        me = await response.json();
      }
    } catch (error) {
      me = null;
    }
    if (me !== null && me.catalog) {
      init(document, fetchFn, me.catalog, {
        history: me.history,
        onNewSession: (sessionId) =>
          fetchFn("/api/new-session", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ session_id: sessionId }),
          }).catch(() => null),
      });
      showUser(me.catalog, me.actor_id);
    } else {
      init(document, fetchFn, AUTOCS_CATALOG);
    }
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
}
