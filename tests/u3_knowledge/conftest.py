"""U3 测试共用 fixture：资料中的知识库源目录，以及在临时目录中构造测试文档的工具。"""

from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = REPO_ROOT / "汽车行业智能客服系统" / "汽车行业智能客服系统资料包" / "02-知识库"

DocWriter = Callable[[str, str], Path]


@pytest.fixture(scope="session")
def knowledge_source_dir() -> Path:
    """资料中的 02-知识库/ 目录（4 份文档，13 条条款）。"""
    assert SOURCE_DIR.is_dir(), f"找不到知识库源目录：{SOURCE_DIR}"
    return SOURCE_DIR


@pytest.fixture
def doc_dir(tmp_path: Path) -> Path:
    """存放构造文档的临时目录。"""
    directory = tmp_path / "02-知识库"
    directory.mkdir()
    return directory


@pytest.fixture
def write_doc(doc_dir: Path) -> DocWriter:
    """在 doc_dir 中写一份 Markdown 文档，返回文件路径。"""

    def _write(name: str, text: str) -> Path:
        path = doc_dir / name
        path.write_text(text, encoding="utf-8")
        return path

    return _write
