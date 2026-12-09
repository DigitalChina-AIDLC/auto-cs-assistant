"use strict";
// 页面逻辑：BR1.1、BR1.3、BR1.4、BR2.2、BR3.1 至 BR3.5、BR4.1、BR4.2、NFR4.1、NFR5.2、NFR6.2。
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const app = require(path.join(__dirname, "..", "..", "..", "web", "demo", "app.js"));
const { sampleResponse } = require("./helpers.js");

test("buildRequest 把身份放进请求头，请求体没有 tenant、role、actor_id", () => {
  const state = app.createState("OW-A1");
  state.vehicle = "V-A01";
  const req = app.buildRequest(state, "你好");
  assert.equal(req.headers["X-Autocs-Actor"], "OW-A1");
  assert.deepEqual(Object.keys(req.body).sort(), ["message", "selected_vehicle", "session_id"]);
  for (const key of ["tenant", "role", "actor_id"]) assert.equal(key in req.body, false);
  assert.equal(req.body.selected_vehicle, "V-A01");
});

test("未选车辆时 selected_vehicle 为 null", () => {
  const state = app.createState("OW-A1");
  assert.equal(app.buildRequest(state, "x").body.selected_vehicle, null);
  app.setVehicle(state, "");
  assert.equal(app.buildRequest(state, "x").body.selected_vehicle, null);
});

test("2000 个汉字通过，2001 个拒绝；空白消息拒绝", () => {
  assert.equal(app.checkMessage("车".repeat(2000)).ok, true);
  const long = app.checkMessage("车".repeat(2001));
  assert.equal(long.ok, false);
  assert.equal(long.code, "too_long");
  assert.equal(app.checkMessage("   \n").ok, false);
  assert.equal(app.checkMessage("").code, "empty");
});

test("含代理对字符的消息按码点计数", () => {
  assert.equal(app.countChars("😀"), 1);
  assert.equal("😀".length, 2);
  assert.equal(app.checkMessage("😀".repeat(2000)).ok, true);
  assert.equal(app.checkMessage("😀".repeat(2001)).ok, false);
});

test("错误文案只含状态码和 error 字段", () => {
  assert.match(app.errorText(401, { error: "unauthorized" }), /401/);
  assert.match(app.errorText(401, null), /重新登录/);
  assert.match(app.errorText(413, { error: "message_too_long" }), /413.*message_too_long/);
  assert.match(app.errorText(400, { error: "invalid_message" }), /400.*invalid_message/);
  assert.equal(app.errorText(0, null), "无法连接客服服务，请稍后重试");
});

test("含敏感文本的错误响应不泄露原文；非 JSON 响应只显示状态码", () => {
  const secret = "Traceback password=hunter2";
  const withDetail = app.errorText(500, { error: secret, detail: secret });
  assert.equal(withDetail.includes("hunter2"), false);
  assert.equal(withDetail, "请求失败（500）");
  const other = app.errorText(502, { message: secret });
  assert.equal(other.includes("hunter2"), false);
  assert.equal(app.errorText(500, null), "请求失败（500）");
  assert.equal(app.errorText(500, "plain text"), "请求失败（500）");
});

test("切换身份重置车辆并换会话；只换车辆不换会话", () => {
  const state = app.createState("OW-A1");
  app.setVehicle(state, "V-A01");
  const before = state.sessionId;
  app.setVehicle(state, "V-A02");
  assert.equal(state.sessionId, before);
  assert.equal(state.vehicle, "V-A02");
  app.switchIdentity(state, "CS-A");
  assert.equal(state.actorId, "CS-A");
  assert.equal(state.vehicle, null);
  assert.notEqual(state.sessionId, before);
  const second = state.sessionId;
  app.newSession(state);
  assert.notEqual(state.sessionId, second);
});

test("toView：缺失字段不出现，没有 null，字段值原样", () => {
  const view = app.toView(
    sampleResponse({ result: { risk_level: "YELLOW", reason: null, case_id: null, fetched_at: "2026-12-03T08:28:00+08:00" } }),
  );
  const keys = view.resultRows.map((row) => row[0]);
  assert.deepEqual(keys, ["risk_level", "fetched_at"]);
  assert.equal(JSON.stringify(view.resultRows).includes("null"), false);
  assert.equal(view.resultRows[1][1], "2026-12-03T08:28:00+08:00");
  assert.equal(view.receipt, null);
  assert.deepEqual(view.citations, ["C-1.2", "C-3.4"]);
});

test("toView：RED 回合有醒目标记，status 样式随状态变化", () => {
  assert.equal(app.toView(sampleResponse({ result: { risk_level: "RED" } })).red, true);
  assert.equal(app.toView(sampleResponse()).red, false);
  assert.equal(app.toView(sampleResponse()).statusClass, "status-completed");
  assert.equal(app.toView(sampleResponse({ status: "blocked" })).statusClass, "status-notice");
  assert.equal(app.toView(sampleResponse({ status: "needs_input" })).statusClass, "status-notice");
});

test("toView：工单回执卡片写“已登记”，不写“已到达”，reused 有说明", () => {
  const fresh = app.toView(
    sampleResponse({ result: { case_id: "CASE-1", queue: "roadside_priority", risk_level: "RED", escalated: true, reused: false } }),
  );
  assert.ok(fresh.receipt);
  assert.match(fresh.receipt.title, /已登记/);
  assert.equal(JSON.stringify(fresh.receipt).includes("已到达"), false);
  assert.equal(fresh.receipt.note, null);
  assert.ok(fresh.receipt.rows.some((line) => line.startsWith("case_id：CASE-1")));
  const reused = app.toView(sampleResponse({ result: { case_id: "CASE-1", reused: true } }));
  assert.equal(reused.receipt.note, "已有工单，未重复登记");
});

test("toView：trace 按 seq 排序，masked_args 转成紧凑 JSON 文本，只含响应字段", () => {
  const view = app.toView(sampleResponse());
  assert.deepEqual(view.trace.map((step) => step.title), ["#1", "#2"]);
  const second = view.trace[1].lines.join("\n");
  assert.ok(second.includes('masked_args：{"vehicle_ref":"V-A01"}'));
  assert.ok(second.includes("receipt_ref：R-1"));
  const all = JSON.stringify(view.trace).toLowerCase();
  assert.equal(all.includes("x-autocs-actor"), false);
  assert.equal(all.includes("request_id"), false);
});
