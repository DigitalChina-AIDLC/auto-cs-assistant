/*
 * 登录页逻辑（login.js）：列出可登录的用户，选中后输入密码登录。
 * 会话 cookie 由服务端以 HttpOnly 下发，本页不读写 cookie，也不保存任何数据。
 * 所有文本只经 textContent 写入。
 */
"use strict";

function loginText(node, text) {
  node.textContent = text;
}

function loginNode(doc, tag, className, text) {
  const node = doc.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined) {
    loginText(node, text);
  }
  return node;
}

function loginErrorText(status) {
  if (status === 401) {
    return "密码不正确，请重试";
  }
  if (status === 429) {
    return "尝试次数过多，请一分钟后再试";
  }
  return status ? "登录失败（" + status + "），请稍后重试" : "无法连接服务，请稍后重试";
}

function renderUsers(doc, users, state, onChange) {
  const box = doc.getElementById("login-users");
  loginText(box, "");
  for (const user of users) {
    const card = loginNode(doc, "button", "login-user");
    card.setAttribute("type", "button");
    if (state.selected === user.id) {
      card.classList.add("selected");
    }
    card.appendChild(loginNode(doc, "span", "avatar", String(user.display_name).slice(0, 1)));
    const info = loginNode(doc, "span", "login-user-info");
    info.appendChild(loginNode(doc, "span", "profile-name", user.display_name));
    const sub = [user.city, user.occupation].filter((x) => x).join(" · ");
    info.appendChild(loginNode(doc, "span", "profile-sub", sub));
    card.appendChild(info);
    card.addEventListener("click", () => {
      state.selected = user.id;
      onChange();
    });
    box.appendChild(card);
  }
}

async function startLogin(doc, fetchFn, go) {
  const state = { selected: null, users: [], busy: false };
  const button = doc.getElementById("login-btn");
  const password = doc.getElementById("login-password");
  const error = doc.getElementById("login-error");
  const refresh = () => {
    renderUsers(doc, state.users, state, refresh);
    button.disabled = state.busy || state.selected === null;
  };
  try {
    const response = await fetchFn("/api/users", { cache: "no-store" });
    const body = await response.json();
    state.users = Array.isArray(body.users) ? body.users : [];
    // 服务端开启“显示演示密码”时，把密码写在页面上并预先填好
    if (typeof body.demo_password === "string" && body.demo_password !== "") {
      loginText(doc.getElementById("login-password-value"), body.demo_password);
      doc.getElementById("login-password-hint").classList.remove("hidden");
      password.value = body.demo_password;
    }
  } catch (err) {
    loginText(error, loginErrorText(0));
  }
  refresh();

  const submit = async () => {
    if (state.busy || state.selected === null) {
      return;
    }
    state.busy = true;
    refresh();
    loginText(error, "");
    try {
      const response = await fetchFn("/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actor_id: state.selected, password: password.value }),
      });
      if (response.status === 200) {
        go("/");
        return;
      }
      loginText(error, loginErrorText(response.status));
    } catch (err) {
      loginText(error, loginErrorText(0));
    } finally {
      state.busy = false;
      refresh();
    }
  };
  button.addEventListener("click", submit);
  password.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) {
      event.preventDefault();
      submit();
    }
  });
  return state;
}

if (typeof module !== "undefined") {
  module.exports = { startLogin, loginErrorText };
} else if (typeof document !== "undefined") {
  const begin = () =>
    startLogin(document, window.fetch.bind(window), (url) => window.location.replace(url));
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", begin);
  } else {
    begin();
  }
}
