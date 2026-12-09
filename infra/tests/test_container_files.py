"""容器文件测试（FR1）：只读文件内容，不需要 Docker。"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
DOCKERIGNORE = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()


def test_start_command_is_fixed():
    cmd = next(line for line in DOCKERFILE.splitlines() if line.startswith("CMD "))
    for token in ('"--host", "0.0.0.0"', '"--port", "8000"', '"--workers", "1"'):
        assert token in cmd
    assert "--factory" in cmd


def test_no_app_mode_or_secrets_in_dockerfile():
    code_lines = [x for x in DOCKERFILE.splitlines() if not x.lstrip().startswith("#")]
    code = "\n".join(code_lines)
    assert "APP_MODE" not in code
    assert not re.search(r"AKIA[0-9A-Z]{8,}", DOCKERFILE)
    assert not re.search(r"(?i)(secret|password|token|key)\s*=", code)


def test_dockerfile_copies_runtime_inputs():
    assert "COPY backend/config" in DOCKERFILE
    assert "COPY web web" in DOCKERFILE
    assert "汽车行业智能客服系统资料包" in DOCKERFILE


def test_dockerignore_excludes_sensitive_paths():
    # 整行匹配，不是子串匹配：`**/.env` 不能靠 `.env` 子串蒙混过关。
    lines = {line.strip() for line in DOCKERIGNORE}
    for entry in (".env", ".env.*", "**/.env", "**/.env.*", ".git", "backend/logs/", "aidlc/"):
        assert entry in lines, entry


def test_base_image_pinned_and_platform_set():
    from_line = next(x for x in DOCKERFILE.splitlines() if x.startswith("FROM "))
    assert "--platform=linux/amd64" in from_line
    assert "latest" not in from_line
    assert re.search(r"python:3\.11\.\d+-", from_line)
