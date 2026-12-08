"""U3 知识库：按二级标题切片导入知识文档，并按车型元数据过滤检索条款。

实现：BR1.1 至 BR1.5（导入，见 ingest.py）、BR2.1 至 BR2.4（检索，见 retriever.py）。
本包是库，嵌入 U4 使用；本地检索不需要网络和 AWS 凭证（NFR8.1）。
"""

from autocs_knowledge.models import (
    KnowledgeClause,
    RetrievalHit,
    RetrievalQuery,
    RetrievalResult,
)
from autocs_knowledge.retriever import (
    BedrockRetriever,
    KnowledgeUnavailableError,
    LocalRetriever,
    Retriever,
    load_clauses,
)

__all__ = [
    "BedrockRetriever",
    "KnowledgeClause",
    "KnowledgeUnavailableError",
    "LocalRetriever",
    "RetrievalHit",
    "RetrievalQuery",
    "RetrievalResult",
    "Retriever",
    "load_clauses",
]
