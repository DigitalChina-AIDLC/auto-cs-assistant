"""静态规则（NFR3.2、NFR6.1）：关键字用拼接构造，避免本文件匹配到自己。"""

import re
from pathlib import Path

EVALUATOR_DIR = Path(__file__).resolve().parents[1]
PACKAGE_DIR = EVALUATOR_DIR / "cs_evaluator"
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache", "results", ".venv"}
TEXT_SUFFIXES = {".py", ".ps1", ".sh", ".toml", ".md", ".json", ".txt", ".example"}

SECRET_PATTERNS = {
    "access_key_id": re.compile(r"(?<![A-Z0-9])(?:AK" + r"IA|AS" + r"IA)[0-9A-Z]{16}(?![A-Z0-9])"),
    "secret_key_name": re.compile("aws_secret_" + "access_key", re.IGNORECASE),
    "credentials_path": re.compile(
        r"\.aws[\\/]+" + "credentials" + r"|[\"']\.aws[\"']\s*,\s*[\"']" + "credentials"
    ),
}
BACKEND_IMPORT = re.compile(r"^\s*(?:import|from)\s+" + "cs_" + "backend", re.MULTILINE)
DEMO_PATH = "/api/" + "demo"
AWS_DIR = re.compile(r"\." + "aws" + r"\b")


def _text_files(root: Path):
    for path in sorted(root.rglob("*")):
        if path.is_dir() or any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix in TEXT_SUFFIXES or path.name.startswith(".env"):
            yield path


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_evaluator_tree_has_files_to_scan():
    names = {p.name for p in _text_files(EVALUATOR_DIR)}
    assert {"client.py", "pyproject.toml", "check.ps1", "run.sh"} <= names


def test_no_aws_secret_patterns_in_evaluator_files():
    findings = []
    for path in _text_files(EVALUATOR_DIR):
        for number, line in enumerate(_read(path).splitlines(), start=1):
            for name, pattern in SECRET_PATTERNS.items():
                if pattern.search(line):
                    findings.append(f"{path.relative_to(EVALUATOR_DIR)}:{number}: {name}")
    assert findings == []


def test_secret_patterns_do_detect_their_targets():
    sample_key = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
    assert SECRET_PATTERNS["access_key_id"].search(f"key={sample_key}")
    assert SECRET_PATTERNS["secret_key_name"].search("AWS_SECRET_" + "ACCESS_KEY=x")
    assert SECRET_PATTERNS["credentials_path"].search("~/." + "aws/" + "credentials")


def test_package_does_not_import_backend():
    for path in _text_files(PACKAGE_DIR):
        assert not BACKEND_IMPORT.search(_read(path)), path.name


def test_package_has_no_demo_path_and_no_aws_dir_access():
    for path in _text_files(PACKAGE_DIR):
        text = _read(path)
        assert DEMO_PATH not in text, path.name
        assert not AWS_DIR.search(text), path.name


def test_package_uses_only_standard_library_imports():
    allowed_local = re.compile(r"^\s*from\s+\.|^\s*from\s+__future__")
    stdlib_roots = {
        "argparse", "collections", "dataclasses", "datetime", "json", "math", "os", "pathlib",
        "re", "sys", "time", "typing", "urllib", "uuid",
    }  # fmt: skip
    for path in _text_files(PACKAGE_DIR):
        if path.suffix != ".py":
            continue
        for line in _read(path).splitlines():
            match = re.match(r"^(?:from|import)\s+([A-Za-z_][A-Za-z0-9_]*)", line)
            if match and not allowed_local.match(line):
                assert match.group(1) in stdlib_roots, f"{path.name}: {line}"
