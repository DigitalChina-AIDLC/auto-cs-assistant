"""U3 实体模型（entities.md），全部为不可变的 pydantic 值对象。

KnowledgeClause、RetrievalQuery、RetrievalHit 来自 entities.md；RetrievalResult 是
functional-spec.md 中 ``search`` 的返回值，字段按代码生成计划 Step 3 写明。
实现：BR1.1（条款号格式、正文非空）、BR1.3（元数据默认为通用 ``*``）、
BR2.2 与 NFR6.1（每条结果带 clause_id）、BR2.3（error 取值 RETRIEVAL_UNAVAILABLE）。
"""

from __future__ import annotations

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

Powertrain = Literal["*", "ICE", "HEV", "PHEV", "BEV", "FCEV"]
RetrievalError = Literal["RETRIEVAL_UNAVAILABLE"]
RetrievalSource = Literal["local", "bedrock"]

CLAUSE_ID_PATTERN: Final = r"^[A-Z]{3}-\d{2}$"
ANY: Final = "*"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class KnowledgeClause(_Frozen):
    """知识库中的一条条款，按文档的二级标题切出。"""

    clause_id: str = Field(pattern=CLAUSE_ID_PATTERN)
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    source_doc: str = Field(min_length=1)
    brand: str = Field(default=ANY, min_length=1)
    model: str = Field(default=ANY, min_length=1)
    model_year: str = Field(default=ANY, min_length=1)
    powertrain: Powertrain = ANY
    topics: tuple[str, ...] = ()


class RetrievalQuery(_Frozen):
    """一次检索请求。车辆元数据为空时只检索通用条款（BR2.1）。"""

    text: str = Field(min_length=1)
    brand: str | None = None
    model: str | None = None
    model_year: str | None = None
    powertrain: str | None = None
    top_k: int = Field(default=4, ge=1, le=10)


class RetrievalHit(_Frozen):
    """检索返回的一条结果；clause_id 供 U4 写入 trace 和 citations（NFR6.1）。"""

    clause_id: str = Field(min_length=1)
    title: str
    body: str
    score: float = Field(ge=0)


class RetrievalResult(_Frozen):
    """一次检索的返回值。error 不为 None 时 hits 为空（BR2.3）；只作返回值，不持久化。"""

    hits: tuple[RetrievalHit, ...] = ()
    error: RetrievalError | None = None
    source: RetrievalSource
    latency_ms: float = Field(ge=0)
