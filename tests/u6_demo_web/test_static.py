"""静态文件扫描：NFR3.1、NFR3.3、NFR4.3、NFR5.1、NFR7.2、NFR8.1、BR5.1 至 BR5.3。"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from .conftest import strip_js_comments

FORBIDDEN = (
    "localStorage",
    "sessionStorage",
    "indexedDB",
    "document.cookie",
    "console.",
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "eval",
    "new Function",
    "XMLHttpRequest",
    "sendBeacon",
    "WebSocket",
    "appointment",
    "payment",
    "prepare_appointment",
)
SCRIPTS = ("app.js", "catalog.js", "login.js")


def find_forbidden(source: str) -> list[str]:
    """去注释后按词边界查找禁用标识符。"""
    code = strip_js_comments(source)
    hits = []
    for name in FORBIDDEN:
        pattern = r"(?<![A-Za-z0-9_$])" + re.escape(name) + r"(?![A-Za-z0-9_$])"
        if name.endswith("."):
            pattern = r"(?<![A-Za-z0-9_$])" + re.escape(name)
        if re.search(pattern, code):
            hits.append(name)
    return hits


def test_scanner_ignores_comments_and_finds_code() -> None:
    assert find_forbidden("// innerHTML localStorage\n/* eval( */ const a = 1;") == []
    assert find_forbidden("x.innerHTML = y;") == ["innerHTML"]
    assert find_forbidden("eval('1')") == ["eval"]
    assert find_forbidden("console.log(1)") == ["console."]
    assert find_forbidden("const s = 'a // b'; document.write(s)") == ["document.write"]
    assert find_forbidden("const evaluate = 1; const retrieval = 2;") == []


@pytest.mark.parametrize("name", SCRIPTS)
def test_scripts_have_no_forbidden_identifiers(web_dir: Path, name: str) -> None:
    source = (web_dir / name).read_text(encoding="utf-8")
    assert find_forbidden(source) == []


def test_index_has_csp_without_inline_script_or_style(web_dir: Path) -> None:
    html = (web_dir / "index.html").read_text(encoding="utf-8")
    assert "Content-Security-Policy" in html
    assert "default-src 'self'" in html and "connect-src 'self'" in html
    for match in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.S):
        assert "src=" in match.group(1)
        assert match.group(2).strip() == ""
    assert "<style" not in html and "style=" not in html
    assert re.search(r"\son[a-z]+\s*=", html) is None


def test_fetch_targets_only_chat_and_no_external_urls(web_dir: Path) -> None:
    code = strip_js_comments((web_dir / "app.js").read_text(encoding="utf-8"))
    calls = set(re.findall(r"\bfetch\w*\([^,)]*", code))
    # 对话只经注入的 fetchFn（以及它的重试包装）发到 CHAT_PATH；页面启动时另外只访问
    # 本站的 /api/me（当前登录用户）和 /logout。
    assert {"fetchFn(CHAT_PATH", "fetchWithRetry(fetchFn"} <= calls
    assert calls <= {"fetchFn(CHAT_PATH", "fetchWithRetry(fetchFn", 'fetchFn("/api/me"',
                     'fetchFn("/logout"', 'fetchFn("/api/new-session"'}
    assert 'const CHAT_PATH = "/chat"' in code
    login = strip_js_comments((web_dir / "login.js").read_text(encoding="utf-8"))
    assert set(re.findall(r"\bfetch\w*\([^,)]*", login)) <= {'fetchFn("/api/users"',
                                                             'fetchFn("/login"'}
    for name in (*SCRIPTS, "app.css", "index.html", "login.html"):
        text = (web_dir / name).read_text(encoding="utf-8")
        stripped = strip_js_comments(text) if name.endswith(".js") else text
        assert re.search(r"[\"'`]https?://", stripped) is None
        assert re.search(r"(src|href)=[\"']https?://", stripped) is None
    assert "url(" not in (web_dir / "app.css").read_text(encoding="utf-8")


def test_no_appointment_confirmation_text_in_index(web_dir: Path) -> None:
    html = (web_dir / "index.html").read_text(encoding="utf-8")
    assert "确认预约" not in html and "预约确认" not in html


def test_index_has_system_title_and_no_test_identity_notice(web_dir: Path) -> None:
    html = (web_dir / "index.html").read_text(encoding="utf-8")
    assert "<title>汽车行业智能客服系统</title>" in html
    assert "<h1>汽车行业智能客服系统</h1>" in html
    assert "测试上下文" not in html and "不是真实登录" not in html
    assert 'id="suggestions"' in html and 'class="tips"' in html


def test_static_dir_has_only_allowed_files_within_size_budget(web_dir: Path) -> None:
    files = [p for p in web_dir.rglob("*") if p.is_file()]
    assert files
    assert {p.suffix for p in files} <= {".html", ".css", ".js"}
    assert sum(p.stat().st_size for p in files) <= 200 * 1024
