"""按车型元数据过滤的条款检索（WF2）：本地实现 LocalRetriever 与部署实现 BedrockRetriever。

实现：
- BR2.1 与 NFR4.1：条款的 brand、model、model_year、powertrain 每一项都必须等于查询值或为 ``*``；
  查询中为空的项只匹配 ``*``。车主口述的车型不作为过滤条件。
- BR2.2、NFR2.1 与 NFR6.1：本地实现对查询文本与条款 title、body、topics 做字符二元组重合度打分，
  分数低于 0.05 的不返回，分数相同时按 clause_id 排序，最多返回 top_k 条，每条带 clause_id；
  Bedrock 实现调用 ``bedrock-agent-runtime.retrieve``，带同样含义的元数据过滤，
  从结果元数据中读取 clause_id。
- BR2.3 与 NFR7.1：Bedrock 调用出错或超时（``read_timeout=2``，单次请求，不重试）时返回
  ``hits=()`` 与 ``error=RETRIEVAL_UNAVAILABLE``，不抛出。
- BR2.4：``get_clause(clause_id)`` 按条款号取条款，不存在时返回 None。
- 默认从包内 data/clauses.json 加载条款；文件缺失时抛出 KnowledgeUnavailableError，不返回空库。

调用约定：本单元不对查询文本做脱敏。调用方 U4 必须先调用 U1 的 ``autocs_rules.privacy.mask_text``
处理车主原话，再组装 RetrievalQuery.text。
"""

from __future__ import annotations

import importlib
import json
import logging
import re
import time
import unicodedata
from collections.abc import Iterable, Mapping
from importlib import resources
from pathlib import Path
from typing import Any, Protocol

from pydantic import ValidationError

from autocs_knowledge.models import (
    ANY,
    KnowledgeClause,
    RetrievalHit,
    RetrievalQuery,
    RetrievalResult,
)

SCORE_THRESHOLD = 0.05
BEDROCK_READ_TIMEOUT_SECONDS = 2
DEFAULT_REGION = "us-east-1"
_CLAUSES_FILE = "clauses.json"
_FILTER_FIELDS = ("brand", "model", "model_year", "powertrain")
_SEGMENT_SPLIT_RE = re.compile(r"[\W_]+")

logger = logging.getLogger(__name__)


class KnowledgeUnavailableError(RuntimeError):
    """条款文件缺失或无法解析；检索库不可用，不以空库继续运行。"""


class Retriever(Protocol):
    """U4 使用的检索接口（BR2.1 至 BR2.4）。"""

    def search(self, query: RetrievalQuery) -> RetrievalResult: ...

    def get_clause(self, clause_id: str) -> KnowledgeClause | None: ...


def load_clauses(path: str | Path | None = None) -> tuple[KnowledgeClause, ...]:
    """加载 clauses.json；path 为 None 时读取包内 data/clauses.json。"""
    source = str(path) if path is not None else f"autocs_knowledge/data/{_CLAUSES_FILE}"
    try:
        if path is None:
            text = (
                resources.files("autocs_knowledge")
                .joinpath("data", _CLAUSES_FILE)
                .read_text(encoding="utf-8")
            )
        else:
            text = Path(path).read_text(encoding="utf-8")
        raw = json.loads(text)
        clauses = tuple(KnowledgeClause.model_validate(item) for item in raw)
    except (OSError, json.JSONDecodeError, TypeError, ValidationError) as exc:
        raise KnowledgeUnavailableError(f"无法加载条款文件 {source}：{exc}") from exc
    if not clauses:
        raise KnowledgeUnavailableError(f"条款文件 {source} 中没有条款")
    return clauses


def _index_clauses(clauses: Iterable[KnowledgeClause] | None) -> dict[str, KnowledgeClause]:
    items = tuple(clauses) if clauses is not None else load_clauses()
    index: dict[str, KnowledgeClause] = {}
    for clause in items:
        if clause.clause_id in index:
            raise KnowledgeUnavailableError(f"条款号重复：{clause.clause_id}")
        index[clause.clause_id] = clause
    return index


def _bigrams(text: str) -> frozenset[str]:
    """把文本规范化后切成字符二元组；长度为 1 的片段保留为单字。"""
    normalized = unicodedata.normalize("NFKC", text).lower()
    grams: set[str] = set()
    for segment in _SEGMENT_SPLIT_RE.split(normalized):
        if len(segment) == 1:
            grams.add(segment)
        grams.update(segment[i : i + 2] for i in range(len(segment) - 1))
    return frozenset(grams)


def _metadata_matches(clause: KnowledgeClause, query: RetrievalQuery) -> bool:
    for field in _FILTER_FIELDS:
        clause_value = getattr(clause, field)
        query_value = getattr(query, field)
        if clause_value != ANY and (not query_value or clause_value != query_value):
            return False
    return True


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000


class LocalRetriever:
    """进程内检索，不需要网络和 AWS 凭证（NFR8.1）；结果确定（NFR2.1）。"""

    def __init__(self, clauses: Iterable[KnowledgeClause] | None = None) -> None:
        self._clauses = _index_clauses(clauses)
        self._grams = {
            clause_id: _bigrams(" ".join((clause.title, clause.body, *clause.topics)))
            for clause_id, clause in self._clauses.items()
        }

    def search(self, query: RetrievalQuery) -> RetrievalResult:
        started = time.perf_counter()
        query_grams = _bigrams(query.text)
        scored: list[tuple[float, str]] = []
        if query_grams:
            for clause_id, clause in self._clauses.items():
                if not _metadata_matches(clause, query):
                    continue
                score = round(len(query_grams & self._grams[clause_id]) / len(query_grams), 6)
                if score >= SCORE_THRESHOLD:
                    scored.append((score, clause_id))
        scored.sort(key=lambda item: (-item[0], item[1]))
        hits = tuple(
            RetrievalHit(
                clause_id=clause_id,
                title=self._clauses[clause_id].title,
                body=self._clauses[clause_id].body,
                score=score,
            )
            for score, clause_id in scored[: query.top_k]
        )
        return RetrievalResult(hits=hits, source="local", latency_ms=_elapsed_ms(started))

    def get_clause(self, clause_id: str) -> KnowledgeClause | None:
        return self._clauses.get(clause_id)


def build_metadata_filter(query: RetrievalQuery) -> dict[str, Any]:
    """BR2.1 的 Bedrock 过滤条件：每项元数据等于查询值或为 ``*``，查询为空的项只匹配 ``*``。"""
    conditions: list[dict[str, Any]] = []
    for field in _FILTER_FIELDS:
        generic = {"equals": {"key": field, "value": ANY}}
        value = getattr(query, field)
        if value:
            conditions.append({"orAll": [{"equals": {"key": field, "value": value}}, generic]})
        else:
            conditions.append(generic)
    return {"andAll": conditions}


def create_bedrock_runtime_client(region: str = DEFAULT_REGION) -> Any:
    """创建 bedrock-agent-runtime 客户端：read_timeout=2 秒，单次请求，不重试（NFR7.1）。

    boto3 是可选依赖 ``aws``，只在这里延迟导入。
    """
    boto3: Any = importlib.import_module("boto3")
    config_module: Any = importlib.import_module("botocore.config")
    config = config_module.Config(
        read_timeout=BEDROCK_READ_TIMEOUT_SECONDS,
        connect_timeout=BEDROCK_READ_TIMEOUT_SECONDS,
        retries={"total_max_attempts": 1, "mode": "standard"},
    )
    return boto3.client("bedrock-agent-runtime", region_name=region, config=config)


def _parse_hits(response: Mapping[str, Any], top_k: int) -> tuple[RetrievalHit, ...]:
    hits: list[RetrievalHit] = []
    seen: set[str] = set()
    for item in response.get("retrievalResults", []):
        metadata = item.get("metadata") or {}
        clause_id = metadata.get("clause_id")
        if not isinstance(clause_id, str) or not clause_id or clause_id in seen:
            continue
        seen.add(clause_id)
        hits.append(
            RetrievalHit(
                clause_id=clause_id,
                title=str(metadata.get("title", "")),
                body=str((item.get("content") or {}).get("text", "")),
                score=max(float(item.get("score", 0.0)), 0.0),
            )
        )
    return tuple(hits[:top_k])


class BedrockRetriever:
    """部署模式检索：调用 Bedrock Knowledge Bases 的 retrieve 接口。

    client 由调用方注入（通常来自 create_bedrock_runtime_client）。get_clause 使用与包版本一致的
    条款目录（默认包内 clauses.json），因为 Knowledge Base 不支持按条款号直接取文档。
    """

    def __init__(
        self, kb_id: str, client: Any, clauses: Iterable[KnowledgeClause] | None = None
    ) -> None:
        if not kb_id:
            raise ValueError("kb_id 不能为空")
        self._kb_id = kb_id
        self._client = client
        self._clauses = _index_clauses(clauses)

    def search(self, query: RetrievalQuery) -> RetrievalResult:
        started = time.perf_counter()
        try:
            response = self._client.retrieve(
                knowledgeBaseId=self._kb_id,
                retrievalQuery={"text": query.text},
                retrievalConfiguration={
                    "vectorSearchConfiguration": {
                        "numberOfResults": query.top_k,
                        "filter": build_metadata_filter(query),
                    }
                },
            )
            hits = _parse_hits(response, query.top_k)
        except Exception as exc:  # BR2.3：任何调用失败或超时都降级，不阻断答复
            logger.warning("Bedrock 检索失败，按 BR2.3 降级：%s", type(exc).__name__)
            return RetrievalResult(
                error="RETRIEVAL_UNAVAILABLE", source="bedrock", latency_ms=_elapsed_ms(started)
            )
        return RetrievalResult(hits=hits, source="bedrock", latency_ms=_elapsed_ms(started))

    def get_clause(self, clause_id: str) -> KnowledgeClause | None:
        return self._clauses.get(clause_id)
