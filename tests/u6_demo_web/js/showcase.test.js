"use strict";
// 演示改造：用户画像、车辆卡片、提示语；选择器不显示内部编号。
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const app = require(path.join(__dirname, "..", "..", "..", "web", "demo", "app.js"));
const { AUTOCS_CATALOG: catalog } = require(
  path.join(__dirname, "..", "..", "..", "web", "demo", "catalog.js"),
);
const { createDoc, createFetch, jsonResponse, sampleResponse } = require("./helpers.js");

function start() {
  const doc = createDoc(Object.values(app.ELEMENT_IDS));
  const fetchFn = createFetch(() => jsonResponse(200, sampleResponse()));
  const state = app.init(doc, fetchFn, catalog);
  return { doc, fetchFn, state };
}

test("选择器显示称呼和车牌，不显示内部编号或“租户 A”", () => {
  const { doc } = start();
  const identities = doc.getElementById("identity").children.map((node) => node.textContent);
  assert.ok(identities[0].startsWith("王女士 · 车主"));
  for (const label of identities) {
    assert.equal(/OW-|CS-|SA-|租户/.test(label), false, label);
  }
  const vehicles = doc.getElementById("vehicle").children.map((node) => node.textContent);
  assert.ok(vehicles[1].includes("沪A·D58K2") && vehicles[1].includes("王女士"));
  for (const label of vehicles) {
    assert.equal(/V-[AB]\d/.test(label), false, label);
  }
});

test("画像卡片显示王女士的详细信息", () => {
  const { doc } = start();
  const text = doc.getElementById("profile").allText();
  assert.ok(text.includes("王女士（王静怡）"));
  assert.ok(text.includes("外企财务经理") && text.includes("138****5521"));
  assert.ok(text.includes("沟通偏好"));
});

test("车主只看到名下车辆卡片，点击卡片选中车辆且不换会话", () => {
  const { doc, state } = start();
  const cards = doc.getElementById("my-vehicles").children;
  assert.equal(cards.length, 3);
  const session = state.sessionId;
  cards[1].fire("click");
  assert.equal(state.vehicle, "V-A02");
  assert.equal(doc.getElementById("vehicle").value, "V-A02");
  assert.equal(state.sessionId, session);
});

test("切换为客服后画像和提示语随之更新", () => {
  const { doc } = start();
  const identity = doc.getElementById("identity");
  identity.value = "CS-A";
  identity.fire("change");
  assert.ok(doc.getElementById("profile").allText().includes("客服 林悦"));
  const chips = doc.getElementById("suggestions").children.map((node) => node.textContent);
  assert.deepEqual(chips, app.SUGGESTIONS.staff.map((item) => item.text));
});

test("点击提示语只填入输入框，不发送；点击发送后才发送一次", async () => {
  const { doc, fetchFn } = start();
  const chip = doc.getElementById("suggestions").children[0];
  chip.fire("click");
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fetchFn.calls.length, 0);
  assert.equal(doc.getElementById("msg-input").value, app.SUGGESTIONS.owner[0].text);
  assert.equal(doc.getElementById("send-btn").disabled, false);
  doc.getElementById("send-btn").fire("click");
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fetchFn.calls.length, 1);
  const body = JSON.parse(fetchFn.calls[0].options.body);
  assert.equal(body.message, app.SUGGESTIONS.owner[0].text);
});

test("请求被中止（超时）时显示超时提示，输入恢复可用", async () => {
  const doc = createDoc(Object.values(app.ELEMENT_IDS));
  const state = app.createState("OW-A1");
  doc.getElementById("msg-input").value = "我要转人工客服";
  const aborted = createFetch(() => {
    const error = new Error("aborted");
    error.name = "AbortError";
    throw error;
  });
  assert.equal(await app.send(state, doc, aborted), false);
  assert.match(doc.getElementById("error-banner").textContent, /等待时间过长/);
  assert.equal(doc.getElementById("msg-input").disabled, false);
  assert.equal(doc.getElementById("status-line").textContent, "");
});

test("网络连接中断时自动重试一次，第二次成功就正常显示答复", async () => {
  const doc = createDoc(Object.values(app.ELEMENT_IDS));
  const state = app.createState("OW-A1");
  doc.getElementById("msg-input").value = "我要转人工客服";
  const flaky = createFetch((n) => {
    if (n === 1) throw new TypeError("connection reset");
    return jsonResponse(200, sampleResponse());
  });
  assert.equal(await app.send(state, doc, flaky), true);
  assert.equal(flaky.calls.length, 2);
  assert.equal(doc.getElementById("error-banner").textContent, "");
});

test("两次都连不上时提示无法连接，只重试一次", async () => {
  const doc = createDoc(Object.values(app.ELEMENT_IDS));
  const state = app.createState("OW-A1");
  doc.getElementById("msg-input").value = "你好";
  const down = createFetch(() => {
    throw new TypeError("connection reset");
  });
  assert.equal(await app.send(state, doc, down), false);
  assert.equal(down.calls.length, 2);
  assert.equal(doc.getElementById("error-banner").textContent, "无法连接客服服务，请稍后重试");
});

test("请求带上中止信号，完成后不再留下计时", async () => {
  const { doc, fetchFn } = start();
  doc.getElementById("msg-input").value = "你好";
  const state = app.createState("OW-A1");
  assert.equal(await app.send(state, doc, fetchFn), true);
  assert.ok(fetchFn.calls[0].options.signal);
  assert.equal(doc.getElementById("status-line").textContent, "");
});

test("普通回车和输入法确认不发送，只有点击发送或 Ctrl+回车才发送", async () => {
  const { doc, fetchFn } = start();
  const input = doc.getElementById("msg-input");
  input.value = "车子打不着";
  const key = (extra) => Object.assign(
    { key: "Enter", shiftKey: false, ctrlKey: false, metaKey: false, isComposing: false,
      keyCode: 13, preventDefault() {} }, extra);
  input.fire("keydown", key({}));
  input.fire("keydown", key({ isComposing: true, ctrlKey: true }));
  input.fire("keydown", key({ keyCode: 229, ctrlKey: true }));
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fetchFn.calls.length, 0);
  assert.equal(doc.getElementById("send-btn").disabled, false);
  input.fire("keydown", key({ ctrlKey: true }));
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fetchFn.calls.length, 1);
});

test("登录后恢复保存的对话，并沿用原来的会话；开始新会话时通知服务端", () => {
  const doc = createDoc(Object.values(app.ELEMENT_IDS));
  const notified = [];
  const history = {
    session_id: "S-saved",
    turns: [
      { message: "车子打不着火了", response: sampleResponse() },
      { message: "怎么办", response: sampleResponse({ reply: "可以请人搭电" }) },
    ],
  };
  const state = app.init(doc, createFetch(() => jsonResponse(200, sampleResponse())), catalog, {
    history,
    onNewSession: (id) => notified.push(id),
  });
  assert.equal(state.sessionId, "S-saved");
  const log = doc.getElementById("chat-log");
  assert.equal(log.children.length, 4);
  assert.ok(log.allText().includes("可以请人搭电"));
  doc.getElementById("new-session").fire("click");
  assert.equal(notified.length, 1);
  assert.notEqual(notified[0], "S-saved");
  assert.equal(doc.getElementById("chat-log").children.length, 0);
});

test("提示语里没有确认预约类文字", () => {
  const all = [...app.SUGGESTIONS.owner, ...app.SUGGESTIONS.staff].map((item) => item.text).join("\n");
  assert.equal(/确认预约|预约确认/.test(all), false);
});
