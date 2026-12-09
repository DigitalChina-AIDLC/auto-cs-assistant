"""知识库条款切分与检索（BR7.3、NFR3.7）。

只收录 02-知识库 目录下的 Markdown；出现其他目录（尤其 04-黄金数据集）的文件即启动失败。
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from .models import Clause

ALLOWED_DIR_NAME = "02-知识库"
FORBIDDEN_DIR_NAME = "04-黄金数据集"
CLAUSE_HEADING = re.compile(r"^##\s+([A-Z]{2,4}-\d{2})\s*·\s*(.+?)\s*$", re.MULTILINE)


class KnowledgeBaseError(RuntimeError):
    """索引中出现不允许的文件或条款格式错误。"""


def _check_source(path: Path) -> None:
    if FORBIDDEN_DIR_NAME in path.parts:
        raise KnowledgeBaseError(f"检索索引不得收录黄金数据集文件：{path}")
    if path.parent.name != ALLOWED_DIR_NAME:
        raise KnowledgeBaseError(f"检索索引只收录 {ALLOWED_DIR_NAME} 目录：{path}")


def split_clauses(text: str, source_file: str) -> list[Clause]:
    """按 `## TRI-01 · 标题` 形式的标题切分条款。"""
    matches = list(CLAUSE_HEADING.finditer(text))
    clauses = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end() : end].strip()
        clauses.append(
            Clause(
                clause_id=match.group(1),
                title=match.group(2),
                text=body,
                source_file=source_file,
            )
        )
    return clauses


class KnowledgeBase:
    def __init__(self, clauses: Iterable[Clause]) -> None:
        self._clauses: dict[str, Clause] = {}
        for clause in clauses:
            if clause.clause_id in self._clauses:
                raise KnowledgeBaseError(f"条款编号重复：{clause.clause_id}")
            self._clauses[clause.clause_id] = clause

    @classmethod
    def from_files(cls, files: Iterable[Path]) -> KnowledgeBase:
        clauses: list[Clause] = []
        for path in files:
            _check_source(path)
            text = path.read_text(encoding="utf-8")
            clauses.extend(split_clauses(text, f"{ALLOWED_DIR_NAME}/{path.name}"))
        if not clauses:
            raise KnowledgeBaseError("知识库中没有可用条款")
        return cls(clauses)

    @classmethod
    def from_directory(cls, kb_dir: Path) -> KnowledgeBase:
        if not kb_dir.is_dir():
            raise KnowledgeBaseError(f"知识库目录不存在：{kb_dir}")
        return cls.from_files(sorted(kb_dir.glob("*.md")))

    def get(self, clause_id: str) -> Clause | None:
        return self._clauses.get(clause_id)

    def texts(self, clause_ids: Iterable[str]) -> list[Clause]:
        return [self._clauses[cid] for cid in clause_ids if cid in self._clauses]

    def search(self, query: str, limit: int = 3) -> list[Clause]:
        """按查询中两字词片段在条款中的出现次数排序的简单检索。"""
        grams = {query[i : i + 2] for i in range(len(query) - 1)}
        scored = []
        for clause in self._clauses.values():
            content = clause.title + clause.text
            score = sum(1 for gram in grams if gram in content)
            if score:
                scored.append((score, clause.clause_id, clause))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [clause for _, _, clause in scored[:limit]]

    @property
    def clause_ids(self) -> list[str]:
        return sorted(self._clauses)

    @property
    def source_files(self) -> set[str]:
        return {clause.source_file for clause in self._clauses.values()}
