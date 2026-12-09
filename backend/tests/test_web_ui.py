"""U2 网页界面的静态检查与托管测试（NFR1.1、NFR3.1 至 NFR3.4、NFR6.1、NFR7.4、FR6.2）。

界面的交互行为按人工验证清单核对；这里只检查 web/ 下的文件内容、体积和 U1 的托管。
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from cs_backend.app import _safe_static_path, create_app
from cs_backend.config import DEFAULT_WEB_DIR, Settings
from tests.conftest import StubModel

WEB_FILES = ("index.html", "app.js", "style.css")
MAX_TOTAL_BYTES = 102400
ALLOWED_API_PATHS = {"/api/demo/identities", "/api/demo/login", "/api/turn"}
TESTIDS = (
    "identity-select",
    "vehicle-select",
    "start-session",
    "retry-identities",
    "session-banner",
    "message-list",
    "message-input",
    "char-count",
    "send-button",
)

# 与 U1 密钥扫描相同的三个模式；关键字用拼接构造，避免本文件匹配到自身
SECRET_PATTERNS = [
    re.compile(r"(?<![A-Z0-9])(?:AK" + r"IA|AS" + r"IA)[0-9A-Z]{16}(?![A-Z0-9])"),
    re.compile("aws_secret_" + "access_key", re.IGNORECASE),
    re.compile(r"\.aws[\\/]+" + "credentials" + r"|[\"']\.aws[\"']\s*,\s*[\"']" + "credentials"),
]


def _read(name: str) -> str:
    return (DEFAULT_WEB_DIR / name).read_text(encoding="utf-8")


def _all_text() -> dict[str, str]:
    return {name: _read(name) for name in WEB_FILES}


def _strip_comments(name: str, text: str) -> str:
    if name == "index.html":
        return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    if name == "app.js":
        text = re.sub(r"(?m)^\s*//.*$", "", text)
    return text


def _client() -> TestClient:
    app = create_app(Settings(app_mode="demo", log_dir=None), model=StubModel())
    return TestClient(app)


def test_web_files_exist():
    for name in WEB_FILES:
        assert (DEFAULT_WEB_DIR / name).is_file(), name


@pytest.mark.parametrize("token", ["localStorage", "sessionStorage", "document.cookie"])
def test_no_browser_storage(token):
    for name, text in _all_text().items():
        assert token not in text, f"{name} 含 {token}"


def test_no_html_parsing_apis():
    banned = ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"]
    for name, text in _all_text().items():
        for token in banned:
            assert token not in text, f"{name} 含 {token}"
        assert not re.search(r"\beval\b", text), f"{name} 含 eval"


def test_no_test_control_endpoints_and_no_external_addresses():
    external_patterns = [
        re.compile(r"""(?:src|href)\s*=\s*["']\s*(?:https?:)?//""", re.IGNORECASE),
        re.compile(r"""fetch\(\s*["'`]\s*(?:https?:)?//""", re.IGNORECASE),
        re.compile(r"@import", re.IGNORECASE),
        re.compile(r"""url\(\s*["']?\s*(?:https?:)?//""", re.IGNORECASE),
    ]
    for name, text in _all_text().items():
        assert "/api/test" not in text, f"{name} 引用了测试控制接口"
        code = _strip_comments(name, text)
        for pattern in external_patterns:
            assert not pattern.search(code), f"{name} 含外部地址：{pattern.pattern}"


def test_no_secret_patterns_in_web_files():
    for name, text in _all_text().items():
        for pattern in SECRET_PATTERNS:
            assert not pattern.search(text), f"{name} 匹配密钥模式 {pattern.pattern}"


def test_total_size_within_limit():
    total = sum((DEFAULT_WEB_DIR / name).stat().st_size for name in WEB_FILES)
    assert total <= MAX_TOTAL_BYTES, f"web/ 三个文件合计 {total} 字节，超过 {MAX_TOTAL_BYTES}"


def test_app_js_requests_exactly_the_three_allowed_paths():
    paths = set(re.findall(r"/api/[A-Za-z0-9_/\-]*", _read("app.js")))
    assert paths == ALLOWED_API_PATHS


def test_request_bodies_have_only_contract_fields():
    js = _read("app.js")
    turn = re.search(r'request\("POST", "/api/turn", \{(.*?)\}', js, flags=re.DOTALL)
    assert turn, "找不到回合请求"
    assert set(re.findall(r"(\w+)\s*:", turn.group(1))) == {"session_id", "message"}
    login = re.search(r"var body = \{(.*?)\};", js, flags=re.DOTALL)
    assert login, "找不到登录请求"
    login_keys = re.findall(r"(?:^|,)\s*(\w+)\s*:", login.group(1))
    assert set(login_keys) == {"actor_id", "selected_vehicle"}


def _map_block(js: str, name: str) -> str:
    match = re.search(r"var " + name + r" = \{(.*?)\};", js, flags=re.DOTALL)
    assert match, f"找不到 {name}"
    return match.group(1)


def test_label_maps_cover_all_known_values():
    js = _read("app.js")
    expected = {
        "STATUS_LABELS": {
            "completed": "已完成",
            "needs_input": "需要补充信息",
            "blocked": "已拦截",
            "unavailable": "暂不可用",
            "awaiting_confirmation": "待确认",
        },
        "RISK_LABELS": {"RED": "高风险", "YELLOW": "中风险", "GREEN": "低风险"},
        "QUEUE_LABELS": {
            "roadside_priority": "道路救援（优先）",
            "roadside_standard": "道路救援",
            "service_desk": "服务台",
        },
        "ROLE_LABELS": {"owner": "车主", "agent": "客服坐席", "advisor": "服务顾问"},
    }
    for map_name, pairs in expected.items():
        block = _map_block(js, map_name)
        found = dict(re.findall(r'"?(\w+)"?\s*:\s*"([^"]*)"', block))
        for key, label in pairs.items():
            assert found.get(key) == label, f"{map_name}[{key}]"


def test_index_html_structure():
    html = _read("index.html")
    assert 'lang="zh-CN"' in html
    assert "/static/app.js" in html and "/static/style.css" in html
    for testid in TESTIDS:
        assert f'data-testid="{testid}"' in html, testid
    # 没有内联脚本，也没有内联事件属性
    for match in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, flags=re.DOTALL):
        assert "src=" in match.group(1)
        assert match.group(2).strip() == ""
    assert not re.search(r"\son[a-z]+\s*=", html, flags=re.IGNORECASE)


def test_static_hosting_serves_page_and_assets():
    client = _client()
    page = client.get("/")
    assert page.status_code == 200
    assert 'data-testid="message-input"' in page.text
    script = client.get("/static/app.js")
    assert script.status_code == 200
    assert "/api/turn" in script.text
    style = client.get("/static/style.css")
    assert style.status_code == 200
    assert "risk-RED" in style.text


def test_path_traversal_is_rejected():
    client = _client()
    assert client.get("/static/..%2f..%2fREADME.md").status_code == 404
    assert client.get("/static/../README.md").status_code == 404
    assert _safe_static_path(DEFAULT_WEB_DIR, "../README.md") is None
    assert _safe_static_path(DEFAULT_WEB_DIR, "../../README.md") is None
    assert _safe_static_path(DEFAULT_WEB_DIR, "app.js") is not None
