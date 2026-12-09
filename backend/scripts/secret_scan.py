"""密钥扫描（NFR6.1）：在 backend/ 下查找 AWS 访问密钥 ID、secret 字样与凭证文件路径拼接。

用法（仓库根目录）：python backend/scripts/secret_scan.py
发现任一匹配时返回 1。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"logs", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
TEXT_SUFFIXES = {
    ".py",
    ".json",
    ".toml",
    ".md",
    ".txt",
    ".ps1",
    ".sh",
    ".example",
    ".cfg",
    ".ini",
    ".yaml",
    ".yml",
}

# 关键字用拼接构造，避免扫描器匹配到自身
PATTERNS = [
    (
        "access_key_id",
        re.compile(r"(?<![A-Z0-9])(?:AK" + r"IA|AS" + r"IA)[0-9A-Z]{16}(?![A-Z0-9])"),
    ),
    ("secret_key_name", re.compile("aws_secret_" + "access_key", re.IGNORECASE)),
    (
        "credentials_path",
        re.compile(
            r"\.aws[\\/]+" + "credentials" + r"|[\"']\.aws[\"']\s*,\s*[\"']" + "credentials"
        ),
    ),
]


def iter_files(root: Path):
    for path in root.rglob("*"):
        if path.is_dir() or any(
            part in SKIP_DIRS or part.endswith(".egg-info") for part in path.parts
        ):
            continue
        if path.suffix in TEXT_SUFFIXES or path.name.startswith(".env"):
            yield path


def scan(root: Path) -> list[str]:
    findings = []
    for path in iter_files(root):
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            for name, pattern in PATTERNS:
                if pattern.search(line):
                    findings.append(f"{path.relative_to(root.parent)}:{number}: {name}")
    return findings


def main() -> int:
    findings = scan(BACKEND_DIR)
    for finding in findings:
        print(finding)
    if findings:
        print(f"密钥扫描失败：发现 {len(findings)} 处匹配")
        return 1
    print("密钥扫描通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
