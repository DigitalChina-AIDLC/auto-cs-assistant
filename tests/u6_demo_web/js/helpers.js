"use strict";
// 测试辅助：最小的 document 桩和 fetch 桩，不引入 jsdom 和浏览器。
// 桩只记录 createElement、appendChild、textContent、classList、setAttribute、addEventListener。

class StubNode {
  constructor(doc, tag) {
    this.doc = doc;
    this.tag = tag;
    this.children = [];
    this.textValue = "";
    this.attributes = {};
    this.listeners = {};
    this.classes = new Set();
    this.disabled = false;
    this.value = "";
    this.scrollTop = 0;
    this.scrollHeight = 0;
    this.writes = 0;
    const touch = () => this.touch();
    this.classList = {
      add: (...names) => {
        names.forEach((name) => this.classes.add(name));
        touch();
      },
      remove: (...names) => {
        names.forEach((name) => this.classes.delete(name));
        touch();
      },
      toggle: (name) => {
        if (this.classes.has(name)) this.classes.delete(name);
        else this.classes.add(name);
        touch();
      },
    };
  }

  touch() {
    this.writes += 1;
    this.doc.writes += 1;
  }

  get textContent() {
    return this.textValue;
  }

  set textContent(value) {
    this.textValue = String(value);
    this.children = [];
    this.touch();
  }

  set innerHTML(value) {
    this.doc.htmlWrites.push(String(value));
  }

  set outerHTML(value) {
    this.doc.htmlWrites.push(String(value));
  }

  insertAdjacentHTML(_where, html) {
    this.doc.htmlWrites.push(String(html));
  }

  appendChild(child) {
    this.children.push(child);
    this.doc.appends += 1;
    return child;
  }

  setAttribute(name, value) {
    this.attributes[name] = String(value);
    this.touch();
  }

  addEventListener(type, handler) {
    (this.listeners[type] = this.listeners[type] || []).push(handler);
  }

  fire(type, event) {
    const payload = event || { key: "", shiftKey: false, isComposing: false, preventDefault() {} };
    for (const handler of this.listeners[type] || []) handler(payload);
  }

  allText() {
    return [this.textValue, ...this.children.map((child) => child.allText())].join("\n");
  }
}

function createDoc(ids) {
  const doc = {
    writes: 0,
    appends: 0,
    htmlWrites: [],
    created: [],
    byId: {},
    createElement(tag) {
      const node = new StubNode(doc, tag);
      doc.created.push(node);
      return node;
    },
    getElementById(id) {
      return doc.byId[id];
    },
  };
  for (const id of ids) {
    doc.byId[id] = new StubNode(doc, "div");
  }
  return doc;
}

function jsonResponse(status, body) {
  return { status, json: async () => body };
}

function createFetch(responder) {
  const calls = [];
  const fn = async (url, options) => {
    calls.push({ url, options });
    return responder(calls.length);
  };
  fn.calls = calls;
  return fn;
}

function sampleResponse(overrides) {
  return Object.assign(
    {
      status: "completed",
      result: {
        risk_level: "YELLOW",
        symptom_code: "NO_START_LOW_12V",
        next_action: "SELF_HELP_OFFERED",
        source: "live",
        fetched_at: "2026-12-03T08:28:00+08:00",
        battery_12v_v: 11.1,
      },
      citations: ["C-1.2", "C-3.4"],
      trace: [
        { request_id: "r", turn_id: "t", seq: 2, step: "triage", route: "rules", result_code: "OK", latency_ms: 3, tool: "get_vehicle_status", masked_args: { vehicle_ref: "V-A01" }, source: "live", fetched_at: "2026-12-03T08:28:00+08:00", receipt_ref: "R-1" },
        { request_id: "r", turn_id: "t", seq: 1, step: "session", result_code: "OK", latency_ms: 1 },
      ],
      reply: "请先检查 12V 蓄电池。",
    },
    overrides || {},
  );
}

module.exports = { createDoc, createFetch, jsonResponse, sampleResponse, StubNode };
