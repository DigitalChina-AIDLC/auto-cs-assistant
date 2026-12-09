"use strict";
// 渲染与交互：BR2.1、BR3.1 至 BR3.5、BR5.1、BR5.3、NFR3.2、NFR5.1、NFR6.1、NFR7.1、NFR7.3。
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const app = require(path.join(__dirname, "..", "..", "..", "web", "demo", "app.js"));
const { createDoc, createFetch, jsonResponse, sampleResponse } = require("./helpers.js");

function newDoc() {
  return createDoc(Object.values(app.ELEMENT_IDS));
}

test("含 script 和 img onerror 的 reply 只作为文本写入", () => {
  const doc = newDoc();
  const evil = '<script>alert(1)</script><img src=x onerror="alert(2)">';
  app.render(app.toView(sampleResponse({ reply: evil })), doc, "<b>hi</b>");
  assert.deepEqual(doc.htmlWrites, []);
  const log = doc.getElementById("chat-log");
  assert.ok(log.allText().includes(evil));
  assert.ok(log.allText().includes("<b>hi</b>"));
  assert.equal(doc.created.some((node) => node.tag === "script" || node.tag === "img"), false);
});

test("一次发送恰好调用一次 fetch，目标是 /chat；处理中第二次发送被忽略", async () => {
  const doc = newDoc();
  doc.getElementById("msg-input").value = "车子打不着";
  let release;
  const gate = new Promise((resolve) => (release = resolve));
  const fetchFn = createFetch(() => gate.then(() => jsonResponse(200, sampleResponse())));
  const state = app.createState("OW-A1");
  const first = app.send(state, doc, fetchFn);
  assert.equal(doc.getElementById("msg-input").disabled, true);
  assert.equal(doc.getElementById("send-btn").disabled, true);
  assert.equal(doc.getElementById("status-line").textContent, "助手正在分析，请稍候…");
  assert.equal(await app.send(state, doc, fetchFn), false);
  release();
  assert.equal(await first, true);
  assert.equal(fetchFn.calls.length, 1);
  assert.equal(fetchFn.calls[0].url, "/chat");
  assert.equal(fetchFn.calls[0].options.headers["X-Autocs-Actor"], "OW-A1");
  assert.equal(doc.getElementById("msg-input").disabled, false);
  assert.equal(doc.getElementById("msg-input").value, "");
});

test("失败后输入恢复可用并显示错误条，不显示原始响应", async () => {
  const doc = newDoc();
  const state = app.createState("OW-A1");
  doc.getElementById("msg-input").value = "你好";
  const bad = createFetch(() => jsonResponse(413, { error: "message_too_long", detail: "secret" }));
  assert.equal(await app.send(state, doc, bad), false);
  assert.equal(doc.getElementById("msg-input").disabled, false);
  const banner = doc.getElementById("error-banner").textContent;
  assert.match(banner, /413.*message_too_long/);
  assert.equal(banner.includes("secret"), false);
  assert.equal(doc.getElementById("msg-input").value, "你好");

  const down = createFetch(() => {
    throw new Error("boom password=1");
  });
  assert.equal(await app.send(state, doc, down), false);
  assert.equal(doc.getElementById("error-banner").textContent, "无法连接客服服务，请稍后重试");
  assert.equal(state.busy, false);
});

test("请求期间切换身份，旧身份的响应被丢弃，不写进新视图", async () => {
  const doc = newDoc();
  doc.getElementById("msg-input").value = "车子打不着";
  let release;
  const gate = new Promise((resolve) => (release = resolve));
  const fetchFn = createFetch(() => gate.then(() => jsonResponse(200, sampleResponse())));
  const state = app.createState("OW-A1");
  const pending = app.send(state, doc, fetchFn);
  const before = state.sessionId;
  app.switchIdentity(state, "OW-B1");
  assert.notEqual(state.sessionId, before);
  release();
  assert.equal(await pending, false);
  assert.equal(doc.getElementById("chat-log").children.length, 0);
  assert.equal(state.busy, false);
});

test("空白和超长消息不发请求", async () => {
  const doc = newDoc();
  const state = app.createState("OW-A1");
  const fetchFn = createFetch(() => jsonResponse(200, sampleResponse()));
  doc.getElementById("msg-input").value = "  ";
  assert.equal(await app.send(state, doc, fetchFn), false);
  doc.getElementById("msg-input").value = "字".repeat(2001);
  assert.equal(await app.send(state, doc, fetchFn), false);
  assert.equal(fetchFn.calls.length, 0);
});

test("聊天记录已有 200 条时再渲染一次，写入次数不超过 50 加字段数", () => {
  const doc = newDoc();
  for (let i = 0; i < 100; i += 1) app.render(app.toView(sampleResponse()), doc, "第 " + i + " 轮");
  assert.equal(doc.getElementById("chat-log").children.length, 200);
  const response = sampleResponse();
  const fields =
    Object.keys(response.result).length + response.citations.length + response.trace.length * 9 + 1;
  const before = doc.writes;
  app.render(app.toView(response), doc, "再来一轮");
  assert.ok(doc.writes - before <= 50 + fields, "writes=" + (doc.writes - before));
  assert.equal(doc.getElementById("chat-log").children.length, 202);
});

test("点击较早的答复，详情面板切换为那一轮；trace 不含请求头", () => {
  const doc = newDoc();
  app.render(app.toView(sampleResponse({ result: { risk_level: "RED" }, citations: ["C-FIRST"] })), doc, "一");
  app.render(app.toView(sampleResponse({ result: { risk_level: "GREEN" }, citations: ["C-SECOND"] })), doc, "二");
  const log = doc.getElementById("chat-log");
  assert.ok(doc.getElementById("detail-citations").allText().includes("C-SECOND"));
  const firstBot = log.children[1];
  firstBot.fire("click");
  assert.ok(doc.getElementById("detail-citations").allText().includes("C-FIRST"));
  assert.equal(doc.getElementById("detail-citations").allText().includes("C-SECOND"), false);
  assert.ok(doc.getElementById("detail-result").allText().includes("risk_level：RED"));
  const trace = doc.getElementById("detail-trace").allText();
  assert.ok(trace.includes("route：rules"));
  assert.equal(trace.toLowerCase().includes("x-autocs-actor"), false);
  assert.equal(trace.includes("OW-A1"), false);
});

test("RED 回合的答复带 RED 标识，工单回执卡片显示在详情里", () => {
  const doc = newDoc();
  const response = sampleResponse({ result: { risk_level: "RED", case_id: "CASE-9", reused: true } });
  app.render(app.toView(response), doc, "着火了");
  const bubble = doc.getElementById("chat-log").children[1];
  assert.ok(bubble.allText().includes("RED"));
  const receipt = doc.getElementById("detail-receipt").allText();
  assert.ok(receipt.includes("已登记") && receipt.includes("已有工单，未重复登记"));
  assert.equal(receipt.includes("已到达"), false);
});

test("页面没有预约确认控件", () => {
  const doc = newDoc();
  app.render(app.toView(sampleResponse()), doc, "我要预约");
  const texts = doc.created.map((node) => node.allText()).join("\n");
  assert.equal(doc.created.some((node) => node.tag === "button" || node.tag === "input"), false);
  assert.equal(/确认预约|预约确认/.test(texts), false);
});

test("init 填充选择器，切换身份重置车辆和记录，新会话换 session_id", () => {
  const doc = newDoc();
  const catalog = require(path.join(__dirname, "..", "..", "..", "web", "demo", "catalog.js")).AUTOCS_CATALOG;
  const state = app.init(doc, createFetch(() => jsonResponse(200, sampleResponse())), catalog);
  assert.equal(doc.getElementById("identity").children.length, catalog.actors.length);
  assert.equal(doc.getElementById("vehicle").children.length, catalog.vehicles.length + 1);
  const sessionBefore = state.sessionId;
  doc.getElementById("vehicle").value = "V-A02";
  doc.getElementById("vehicle").fire("change");
  assert.equal(state.vehicle, "V-A02");
  assert.equal(state.sessionId, sessionBefore);
  app.render(app.toView(sampleResponse()), doc, "x");
  doc.getElementById("identity").value = "OW-B1";
  doc.getElementById("identity").fire("change");
  assert.equal(state.actorId, "OW-B1");
  assert.equal(state.vehicle, null);
  assert.notEqual(state.sessionId, sessionBefore);
  assert.equal(doc.getElementById("chat-log").children.length, 0);
  assert.equal(doc.getElementById("vehicle").value, "");
  const second = state.sessionId;
  doc.getElementById("new-session").fire("click");
  assert.notEqual(state.sessionId, second);
});
