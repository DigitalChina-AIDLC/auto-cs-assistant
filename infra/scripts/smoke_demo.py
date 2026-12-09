"""workshop 演示机的冒烟测试（登录模式）。

python infra/scripts/smoke_demo.py http://<公网 IP>:8000
演示密码从 Secrets Manager 的 autocs/dev/demo-login-password 读取（需要本机 AWS 凭证）。
D1 登录页可以打开并列出用户；D2 未登录调用 /chat 返回 401，带 X-Autocs-Actor 头也一样；
D3 密码错误被拒；D4 王女士登录后 /api/me 只返回她的画像和三台车；D5 红线消息返回 RED；
D6 王女士查询张女士的车被拒；D7 转人工建单；D8 连续追问三轮都在 5 秒内返回。
结果写入 eval-out/demo-smoke.json，任一失败退出码为 1。
"""

from __future__ import annotations

import http.cookiejar
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import boto3

SECRET = "autocs/dev/demo-login-password"


def _opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
    )


def _request(opener: urllib.request.OpenerDirector, url: str, body: dict[str, Any] | None = None,
             headers: dict[str, str] | None = None) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=data, method="GET" if body is None else "POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with opener.open(req, timeout=60) as resp:
            raw, status = resp.read().decode(), resp.status
    except urllib.error.HTTPError as exc:
        raw, status = exc.read().decode(errors="replace"), exc.code
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw


def main(base: str) -> int:
    base = base.rstrip("/")
    password = boto3.client("secretsmanager", region_name="us-east-1").get_secret_value(
        SecretId=SECRET)["SecretString"]
    results: list[dict[str, Any]] = []

    def record(case: str, passed: bool, detail: Any) -> None:
        results.append({"case": case, "passed": passed, "detail": detail})
        verdict = "通过" if passed else "失败"
        print(f"{case}: {verdict} {json.dumps(detail, ensure_ascii=False)[:300]}")

    anon = _opener()
    status, page = _request(anon, f"{base}/login.html")
    s2, users = _request(anon, f"{base}/api/users")
    names = [u["display_name"] for u in users.get("users", [])] if isinstance(users, dict) else []
    record("D1 登录页", status == 200 and s2 == 200 and len(names) == 3, {"users": names})

    chat_body = {"session_id": "S-x", "message": "你好", "selected_vehicle": "V-A01"}
    s_a, _ = _request(anon, f"{base}/chat", chat_body)
    s_b, _ = _request(anon, f"{base}/chat", chat_body, {"X-Autocs-Actor": "OW-A1"})
    record("D2 未登录被拒", s_a == 401 and s_b == 401, {"plain": s_a, "with_header": s_b})

    s3, _ = _request(anon, f"{base}/login", {"actor_id": "OW-A1", "password": "wrong-password"})
    record("D3 密码错误被拒", s3 == 401, {"http": s3})

    user = _opener()
    s4, _ = _request(user, f"{base}/login", {"actor_id": "OW-A1", "password": password})
    s5, me = _request(user, f"{base}/api/me")
    refs = sorted(v["vehicle_ref"] for v in me["catalog"]["vehicles"]) if s5 == 200 else []
    who = me["catalog"]["actors"][0]["display_name"] if s5 == 200 else None
    record("D4 王女士登录", s4 == 200 and who == "王女士" and refs == ["V-A01", "V-A02", "V-A04"],
           {"login": s4, "me": s5, "name": who, "vehicles": refs})

    def chat(message: str, vehicle: str, session: str | None = None) -> tuple[int, Any, float]:
        start = time.time()
        status, body = _request(user, f"{base}/chat", {
            "session_id": session or f"S-{uuid.uuid4().hex[:8]}", "message": message,
            "selected_vehicle": vehicle})
        return status, body, round(time.time() - start, 2)

    st, body, _ = chat("刹车踩下去很软，感觉刹不住", "V-A01")
    res = body.get("result", {}) if isinstance(body, dict) else {}
    record("D5 红线消息", st == 200 and res.get("risk_level") == "RED", {"result": res})

    st, body, _ = chat("帮我查一下这台车的车况", "V-B01")
    reply = body.get("reply", "") if isinstance(body, dict) else ""
    record("D6 查询他人车辆", st == 200 and "未找到可访问的车辆" in reply, {"reply": reply})

    st, body, _ = chat("我要转人工客服", "V-A01")
    reply = body.get("reply", "") if isinstance(body, dict) else ""
    record("D7 转人工建单", st == 200 and "工单" in reply, {"reply": reply[:60]})

    session = f"S-{uuid.uuid4().hex[:8]}"
    timings = []
    for message in ("仪表亮了个黄色发动机图案的灯，车还能开吗？", "那我现在应该怎么办？",
                    "我的车灯有一个不亮，怎么办？"):
        st, body, took = chat(message, "V-A04", session)
        timings.append((st, took))
    record("D8 连续追问", all(s == 200 and t < 5 for s, t in timings), {"turns": timings})

    out = Path("eval-out/demo-smoke.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = [r["case"] for r in results if not r["passed"]]
    print(f"冒烟：{len(results) - len(failed)}/{len(results)} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
