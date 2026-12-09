/* 汽车智能客服演示页面：原生浏览器脚本，不使用模块与构建工具。
 * 页面只请求同源的三个接口；会话编号只放在页面内存里，刷新页面即丢失。 */
(function () {
  "use strict";

  var MAX_CHARS = 2000;
  var LOGIN_TIMEOUT_MS = 10000;
  var TURN_TIMEOUT_MS = 30000;
  var IDENTITIES_TIMEOUT_MS = 10000;

  var PHASES = {
    LOADING_IDENTITIES: "LOADING_IDENTITIES",
    DEMO_UNAVAILABLE: "DEMO_UNAVAILABLE",
    CHOOSING: "CHOOSING",
    LOGGING_IN: "LOGGING_IN",
    READY: "READY",
    SENDING: "SENDING",
    SESSION_EXPIRED: "SESSION_EXPIRED"
  };

  var ROLE_LABELS = { owner: "车主", agent: "客服坐席", advisor: "服务顾问" };
  var STATUS_LABELS = {
    completed: "已完成",
    needs_input: "需要补充信息",
    blocked: "已拦截",
    unavailable: "暂不可用",
    awaiting_confirmation: "待确认"
  };
  var RISK_LABELS = { RED: "高风险", YELLOW: "中风险", GREEN: "低风险" };
  var QUEUE_LABELS = {
    roadside_priority: "道路救援（优先）",
    roadside_standard: "道路救援",
    service_desk: "服务台"
  };

  var TEXT = {
    unavailable404: "演示登录未开启：请以演示模式或测试模式启动后端",
    unavailableNetwork: "无法连接后端，请确认服务已启动后重试",
    loginNetwork: "网络异常，无法开始会话，请稍后重试",
    loginTimeout: "登录等待超时，会话可能已经建立。请重新点“开始会话”",
    loginBadBody: "登录结果无法确认，请重新点“开始会话”",
    identitiesBadBody: "加载身份列表失败（响应无法解析）",
    sendBadBody: "收到的回复无法解析，这条消息可能已被处理。如需继续，请发一句新的消息询问进展，不要直接重发原句",
    sendExpired: "会话已失效，这条消息未被处理。请重新开始会话后再发送（输入框里的内容已保留）",
    sendNetwork: "网络异常，消息未发送，请稍后重试",
    sendTimeout: "等待回复超时，这条消息可能已被处理。如需继续，请发一句新的消息询问进展，不要直接重发原句",
    sendServerError: "服务端处理出错，这条消息可能已被处理。如需继续，请发一句新的消息询问进展，不要直接重发原句",
    sessionExpired: "会话已失效，请重新开始会话",
    selectionChanged: "已修改选择，点“开始会话”后生效",
    safety: "安全提示：请先确保人身安全",
    noVehicleHint: "可在消息里说明车辆，例如 V-A01"
  };

  /* ---------- 工具函数 ---------- */

  function labelOf(map, value) {
    if (typeof value === "string" && Object.prototype.hasOwnProperty.call(map, value)) {
      return map[value];
    }
    return String(value);
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    return node;
  }

  function clearNode(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function charCount(text) {
    return Array.from(text).length;
  }

  /* ---------- ApiClient：四种结果之一，不向外抛出 ---------- */

  function parseBody(response) {
    return response.text().then(function (raw) {
      try {
        return JSON.parse(raw);
      } catch (e) {
        return null;
      }
    });
  }

  function request(method, path, payload, timeoutMs) {
    var controller = new AbortController();
    var timedOut = false;
    var sent = false;
    var timer = setTimeout(function () {
      timedOut = true;
      controller.abort();
    }, timeoutMs);
    var init = { method: method, signal: controller.signal, headers: {} };
    if (payload !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(payload);
    }
    sent = true;
    return fetch(path, init)
      .then(function (response) {
        return parseBody(response).then(function (data) {
          clearTimeout(timer);
          if (response.ok) {
            if (data === null || typeof data !== "object") {
              return { kind: "badbody" };
            }
            return { kind: "success", data: data };
          }
          var err = data && data.error ? data.error : {};
          return {
            kind: "error",
            status: response.status,
            code: typeof err.code === "string" ? err.code : null,
            message: typeof err.message === "string" ? err.message : null
          };
        });
      })
      .catch(function () {
        clearTimeout(timer);
        if (timedOut && sent) {
          return { kind: "timeout" };
        }
        return { kind: "network" };
      });
  }

  var ApiClient = {
    listIdentities: function () {
      return request("GET", "/api/demo/identities", undefined, IDENTITIES_TIMEOUT_MS);
    },
    login: function (actorId, vehicleRef) {
      var body = { actor_id: actorId, selected_vehicle: vehicleRef ? vehicleRef : null };
      return request("POST", "/api/demo/login", body, LOGIN_TIMEOUT_MS);
    },
    sendTurn: function (sessionId, message) {
      return request("POST", "/api/turn", { session_id: sessionId, message: message }, TURN_TIMEOUT_MS);
    }
  };

  /* ---------- 页面状态 ---------- */

  var state = {
    phase: PHASES.LOADING_IDENTITIES,
    identities: [],
    selectedActor: null,
    selectedVehicle: null,
    sessionId: null,
    sessionGen: 0,
    sessionActor: null,
    sessionVehicle: null,
    messages: [],
    loginError: null,
    unavailableText: ""
  };

  var ui = {
    loading: document.getElementById("identity-loading"),
    unavailable: document.getElementById("identity-unavailable"),
    unavailableText: document.getElementById("unavailable-text"),
    retry: document.getElementById("retry-identities"),
    form: document.getElementById("identity-form"),
    identitySelect: document.getElementById("identity-select"),
    vehicleSelect: document.getElementById("vehicle-select"),
    start: document.getElementById("start-session"),
    vehicleHint: document.getElementById("vehicle-hint"),
    loginError: document.getElementById("login-error"),
    banner: document.getElementById("session-banner"),
    list: document.getElementById("message-list"),
    input: document.getElementById("message-input"),
    count: document.getElementById("char-count"),
    inputError: document.getElementById("input-error"),
    send: document.getElementById("send-button")
  };

  function findIdentity(actorId) {
    for (var i = 0; i < state.identities.length; i += 1) {
      if (state.identities[i].actor_id === actorId) {
        return state.identities[i];
      }
    }
    return null;
  }

  function selectionDiffers() {
    return (
      state.selectedActor !== state.sessionActor || state.selectedVehicle !== state.sessionVehicle
    );
  }

  function hasSession() {
    return state.phase === PHASES.READY || state.phase === PHASES.SENDING;
  }

  /* ---------- 渲染 ---------- */

  function renderIdentityPanel() {
    var phase = state.phase;
    ui.loading.hidden = phase !== PHASES.LOADING_IDENTITIES;
    ui.unavailable.hidden = phase !== PHASES.DEMO_UNAVAILABLE;
    ui.form.hidden = !(
      phase === PHASES.CHOOSING ||
      phase === PHASES.LOGGING_IN ||
      phase === PHASES.READY ||
      phase === PHASES.SENDING ||
      phase === PHASES.SESSION_EXPIRED
    );
    ui.unavailableText.textContent = state.unavailableText;

    var locked = phase === PHASES.LOGGING_IN;
    ui.identitySelect.disabled = locked;
    ui.vehicleSelect.disabled = locked;

    var canStart = false;
    if (state.selectedActor) {
      if (phase === PHASES.CHOOSING || phase === PHASES.SESSION_EXPIRED) {
        canStart = true;
      } else if (hasSession()) {
        canStart = selectionDiffers();
      }
    }
    ui.start.disabled = !canStart;

    if (state.loginError) {
      ui.loginError.hidden = false;
      ui.loginError.textContent = state.loginError;
    } else {
      ui.loginError.hidden = true;
      ui.loginError.textContent = "";
    }
  }

  function fillIdentitySelect() {
    clearNode(ui.identitySelect);
    var placeholder = el("option", "", "请选择身份");
    placeholder.value = "";
    ui.identitySelect.appendChild(placeholder);
    state.identities.forEach(function (item) {
      var option = el(
        "option",
        "",
        item.actor_id + "（" + labelOf(ROLE_LABELS, item.role) + "）"
      );
      option.value = item.actor_id;
      ui.identitySelect.appendChild(option);
    });
    ui.identitySelect.value = state.selectedActor || "";
  }

  function fillVehicleSelect() {
    clearNode(ui.vehicleSelect);
    var none = el("option", "", "不指定车辆");
    none.value = "";
    ui.vehicleSelect.appendChild(none);
    var identity = state.selectedActor ? findIdentity(state.selectedActor) : null;
    var vehicles = identity && Array.isArray(identity.vehicles) ? identity.vehicles : [];
    vehicles.forEach(function (v) {
      var option = el("option", "", v.vehicle_ref + " · " + v.model + " · " + v.powertrain);
      option.value = v.vehicle_ref;
      ui.vehicleSelect.appendChild(option);
    });
    ui.vehicleSelect.value = state.selectedVehicle || "";
    if (identity && vehicles.length === 0) {
      ui.vehicleHint.hidden = false;
      ui.vehicleHint.textContent = TEXT.noVehicleHint;
    } else {
      ui.vehicleHint.hidden = true;
      ui.vehicleHint.textContent = "";
    }
  }

  function renderBanner() {
    clearNode(ui.banner);
    if (hasSession()) {
      var identity = findIdentity(state.sessionActor);
      var role = identity ? labelOf(ROLE_LABELS, identity.role) : "";
      var who = state.sessionActor + (role ? "（" + role + "）" : "");
      var car = state.sessionVehicle ? state.sessionVehicle : "未指定车辆";
      ui.banner.appendChild(el("div", "", "当前会话：" + who + " · " + car));
      if (selectionDiffers()) {
        ui.banner.appendChild(el("div", "banner-warn", TEXT.selectionChanged));
      }
    } else if (state.phase === PHASES.SESSION_EXPIRED) {
      ui.banner.appendChild(el("div", "banner-warn", TEXT.sessionExpired));
    }
  }

  function tag(text, extraClass) {
    return el("span", "tag" + (extraClass ? " " + extraClass : ""), text);
  }

  function buildAssistantBubble(turn) {
    var bubble = el("div", "bubble bubble-assistant");
    var result = turn && turn.result && typeof turn.result === "object" ? turn.result : {};

    if (result.safety_interrupt === true) {
      bubble.appendChild(el("div", "safety-banner", TEXT.safety));
    }
    bubble.appendChild(el("div", "bubble-text", turn && turn.reply !== undefined ? turn.reply : ""));

    var tags = el("div", "tags");
    if (turn && turn.status !== undefined && turn.status !== null) {
      tags.appendChild(tag(labelOf(STATUS_LABELS, turn.status)));
    }
    if (result.risk_level !== undefined && result.risk_level !== null) {
      var risk = String(result.risk_level);
      var riskClass = Object.prototype.hasOwnProperty.call(RISK_LABELS, risk) ? "risk-" + risk : "";
      tags.appendChild(tag(labelOf(RISK_LABELS, risk), riskClass));
    }
    if (tags.childNodes.length > 0) {
      bubble.appendChild(tags);
    }

    if (result.reason !== undefined && result.reason !== null) {
      bubble.appendChild(el("div", "meta", "原因：" + result.reason));
    }
    if (Array.isArray(turn && turn.citations) && turn.citations.length > 0) {
      bubble.appendChild(el("div", "meta", "引用条款：" + turn.citations.join("、")));
    }
    if (result.case_id !== undefined && result.case_id !== null) {
      var parts = ["工单号：" + result.case_id];
      if (result.queue !== undefined && result.queue !== null) {
        parts.push("队列：" + labelOf(QUEUE_LABELS, result.queue));
      }
      if (result.escalated === true) {
        parts.push("已升级");
      }
      bubble.appendChild(el("div", "meta", parts.join(" · ")));
    }
    if (result.fetched_at !== undefined && result.fetched_at !== null) {
      bubble.appendChild(el("div", "meta", "车况时间：" + result.fetched_at));
    }
    return bubble;
  }

  function renderMessages() {
    clearNode(ui.list);
    state.messages.forEach(function (m) {
      if (m.kind === "user") {
        var bubble = el("div", "bubble bubble-user");
        bubble.appendChild(el("div", "bubble-text", m.text));
        if (m.mark === "undelivered") {
          bubble.appendChild(el("span", "mark mark-undelivered", "未送达"));
        } else if (m.mark === "unknown") {
          bubble.appendChild(el("span", "mark mark-unknown", "结果未知"));
        }
        ui.list.appendChild(bubble);
      } else if (m.kind === "assistant") {
        ui.list.appendChild(buildAssistantBubble(m.turn));
      } else {
        ui.list.appendChild(el("div", "system-notice", m.text));
      }
    });
    ui.list.scrollTop = ui.list.scrollHeight;
  }

  function renderComposer() {
    var text = ui.input.value.trim();
    ui.count.textContent = charCount(text) + " / " + MAX_CHARS;
    ui.send.disabled = !(state.phase === PHASES.READY && !selectionDiffers());
  }

  function render() {
    renderIdentityPanel();
    renderBanner();
    renderComposer();
  }

  function setPhase(phase) {
    state.phase = phase;
    render();
  }

  function addSystemNotice(text) {
    state.messages.push({ kind: "system", text: text });
  }

  /* ---------- WF1 页面加载 ---------- */

  function loadIdentities() {
    state.loginError = null;
    setPhase(PHASES.LOADING_IDENTITIES);
    ApiClient.listIdentities().then(function (res) {
      if (res.kind === "success" && res.data && Array.isArray(res.data.identities)) {
        state.identities = res.data.identities;
        state.selectedActor = null;
        state.selectedVehicle = null;
        fillIdentitySelect();
        fillVehicleSelect();
        setPhase(PHASES.CHOOSING);
        return;
      }
      if (res.kind === "error" && res.status === 404) {
        state.unavailableText = TEXT.unavailable404;
      } else if (res.kind === "error") {
        state.unavailableText = "加载身份列表失败（HTTP " + res.status + "）";
      } else if (res.kind === "badbody") {
        state.unavailableText = TEXT.identitiesBadBody;
      } else {
        state.unavailableText = TEXT.unavailableNetwork;
      }
      setPhase(PHASES.DEMO_UNAVAILABLE);
    });
  }

  /* ---------- WF2、WF3 开始或切换会话 ---------- */

  function startSession() {
    if (!state.selectedActor) {
      return;
    }
    state.sessionGen += 1;
    var gen = state.sessionGen;
    var actor = state.selectedActor;
    var vehicle = state.selectedVehicle;
    state.sessionId = null;
    state.sessionActor = null;
    state.sessionVehicle = null;
    state.messages = [];
    state.loginError = null;
    renderMessages();
    setPhase(PHASES.LOGGING_IN);

    ApiClient.login(actor, vehicle).then(function (res) {
      if (gen !== state.sessionGen) {
        return;
      }
      if (res.kind === "success" && res.data && typeof res.data.session_id === "string") {
        state.sessionId = res.data.session_id;
        state.sessionActor = actor;
        state.sessionVehicle = vehicle;
        setPhase(PHASES.READY);
        return;
      }
      if (res.kind === "error") {
        state.loginError = res.message ? res.message : "登录失败（HTTP " + res.status + "）";
      } else if (res.kind === "timeout") {
        state.loginError = TEXT.loginTimeout;
      } else if (res.kind === "badbody" || res.kind === "success") {
        state.loginError = TEXT.loginBadBody;
      } else {
        state.loginError = TEXT.loginNetwork;
      }
      setPhase(PHASES.CHOOSING);
    });
  }

  function onIdentityChange() {
    state.selectedActor = ui.identitySelect.value || null;
    state.selectedVehicle = null;
    state.loginError = null;
    fillVehicleSelect();
    render();
  }

  function onVehicleChange() {
    state.selectedVehicle = ui.vehicleSelect.value || null;
    state.loginError = null;
    render();
  }

  /* 只有输入框内容仍是本次发送的文本时才清空，发送期间新打的草稿保留 */
  function clearInputIfUnchanged(sentText) {
    if (ui.input.value.trim() === sentText) {
      ui.input.value = "";
    }
  }

  /* ---------- WF4 发送消息 ---------- */

  function sendMessage() {
    if (state.phase !== PHASES.READY || selectionDiffers()) {
      return;
    }
    var text = ui.input.value.trim();
    if (text === "") {
      ui.inputError.textContent = "消息不能为空";
      return;
    }
    if (charCount(text) > MAX_CHARS) {
      ui.inputError.textContent = "消息不能超过 " + MAX_CHARS + " 字";
      return;
    }
    ui.inputError.textContent = "";

    var userMsg = { kind: "user", text: text, mark: null };
    state.messages.push(userMsg);
    var gen = state.sessionGen;
    var sessionId = state.sessionId;
    renderMessages();
    setPhase(PHASES.SENDING);

    ApiClient.sendTurn(sessionId, text).then(function (res) {
      if (gen !== state.sessionGen) {
        return;
      }
      if (res.kind === "success" && res.data) {
        state.messages.push({ kind: "assistant", turn: res.data });
        clearInputIfUnchanged(text);
        renderMessages();
        setPhase(PHASES.READY);
        return;
      }
      if (res.kind === "error" && res.status === 401) {
        userMsg.mark = "undelivered";
        addSystemNotice(TEXT.sendExpired);
        state.sessionId = null;
        state.sessionActor = null;
        state.sessionVehicle = null;
        renderMessages();
        setPhase(PHASES.SESSION_EXPIRED);
        return;
      }
      if (
        res.kind === "timeout" ||
        res.kind === "badbody" ||
        res.kind === "success" ||
        (res.kind === "error" && res.status >= 500)
      ) {
        userMsg.mark = "unknown";
        var notice = TEXT.sendServerError;
        if (res.kind === "timeout") {
          notice = TEXT.sendTimeout;
        } else if (res.kind === "badbody" || res.kind === "success") {
          notice = TEXT.sendBadBody;
        }
        addSystemNotice(notice);
        clearInputIfUnchanged(text);
      } else if (res.kind === "error") {
        userMsg.mark = "undelivered";
        addSystemNotice(res.message ? res.message : "请求失败（HTTP " + res.status + "）");
      } else {
        userMsg.mark = "undelivered";
        addSystemNotice(TEXT.sendNetwork);
      }
      renderMessages();
      setPhase(PHASES.READY);
    });
  }

  /* ---------- 事件绑定 ---------- */

  ui.retry.addEventListener("click", loadIdentities);
  ui.identitySelect.addEventListener("change", onIdentityChange);
  ui.vehicleSelect.addEventListener("change", onVehicleChange);
  ui.start.addEventListener("click", startSession);
  ui.send.addEventListener("click", sendMessage);
  ui.input.addEventListener("input", function () {
    ui.inputError.textContent = "";
    renderComposer();
  });
  ui.input.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
      event.preventDefault();
      sendMessage();
    }
  });

  render();
  loadIdentities();
})();
