"""检索测试：BR2.1 至 BR2.4，NFR2.1、NFR4.1、NFR6.1、NFR7.1。"""

import time
from pathlib import Path
from typing import Any

import pytest

from autocs_knowledge.models import KnowledgeClause, RetrievalQuery
from autocs_knowledge.retriever import (
    BedrockRetriever,
    KnowledgeUnavailableError,
    LocalRetriever,
    build_metadata_filter,
    load_clauses,
)


def make_clause(clause_id: str, body: str, **metadata: str) -> KnowledgeClause:
    return KnowledgeClause(
        clause_id=clause_id, title="测试条款", body=body, source_doc="test.md", **metadata
    )


@pytest.fixture(scope="module")
def local() -> LocalRetriever:
    return LocalRetriever()


def test_no_start_dim_cluster_hits_tri02(local: LocalRetriever) -> None:
    result = local.search(RetrievalQuery(text="早上打不着火 仪表很暗"))

    assert result.error is None
    assert result.source == "local"
    assert result.hits[0].clause_id == "TRI-02"
    assert "12V 蓄电池亏电" in result.hits[0].body


def test_metadata_filter_excludes_other_brand() -> None:
    clauses = [
        make_clause("XXB-01", "电池亏电 无法启动", brand="XX"),
        make_clause("YYB-01", "电池亏电 无法启动", brand="YY"),
        make_clause("GEN-01", "电池亏电 无法启动"),
    ]
    retriever = LocalRetriever(clauses)

    with_xx = retriever.search(RetrievalQuery(text="电池亏电", brand="XX"))
    no_vehicle = retriever.search(RetrievalQuery(text="电池亏电"))

    assert [h.clause_id for h in with_xx.hits] == ["GEN-01", "XXB-01"]
    assert [h.clause_id for h in no_vehicle.hits] == ["GEN-01"]


def test_scores_below_threshold_are_dropped() -> None:
    clauses = [make_clause("AAA-01", "abcdefg"), make_clause("BBB-01", "xy 其他")]
    retriever = LocalRetriever(clauses)

    result = retriever.search(RetrievalQuery(text="abcdefghijklmnopqrstuvwxyz", top_k=10))

    assert [h.clause_id for h in result.hits] == ["AAA-01"]
    assert all(h.score >= 0.05 for h in result.hits)


def test_ties_sorted_by_clause_id_and_top_k_respected() -> None:
    clauses = [make_clause(f"TIE-0{n}", "胎压报警") for n in (3, 1, 2)]
    retriever = LocalRetriever(clauses)

    result = retriever.search(RetrievalQuery(text="胎压报警", top_k=2))

    assert [h.clause_id for h in result.hits] == ["TIE-01", "TIE-02"]


def test_same_query_three_times_is_deterministic(local: LocalRetriever) -> None:
    query = RetrievalQuery(text="保养 里程 到期 预约", top_k=10)

    runs = [[(h.clause_id, h.score) for h in local.search(query).hits] for _ in range(3)]

    assert runs[0]
    assert runs[0] == runs[1] == runs[2]


def test_get_clause_by_id(local: LocalRetriever) -> None:
    clause = local.get_clause("TRI-01")

    assert clause is not None
    assert "安全红线" in clause.title
    assert "靠边停车" in clause.body
    assert local.get_clause("ZZZ-99") is None


def test_missing_clauses_file_raises(tmp_path: Path) -> None:
    with pytest.raises(KnowledgeUnavailableError):
        load_clauses(tmp_path / "missing.json")


def test_local_search_under_50ms(local: LocalRetriever) -> None:
    query = RetrievalQuery(text="早上打不着火 仪表很暗 胎压 保养 预约 转人工", top_k=10)

    started = time.perf_counter()
    result = local.search(query)
    elapsed_ms = (time.perf_counter() - started) * 1000

    assert elapsed_ms < 50
    assert result.latency_ms < 50


class ReadTimeoutError(Exception):
    """模拟 botocore 的 ReadTimeoutError，测试不依赖 boto3。"""


class StubRuntime:
    """bedrock-agent-runtime 客户端桩：返回预置响应或抛出预置异常。"""

    def __init__(self, response: dict[str, Any] | None = None, error: Exception | None = None):
        self.response = response or {"retrievalResults": []}
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def retrieve(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


@pytest.mark.parametrize(
    "error", [ReadTimeoutError("read timeout"), RuntimeError("boom")], ids=["timeout", "error"]
)
def test_bedrock_failure_degrades(error: Exception) -> None:
    stub = StubRuntime(error=error)
    retriever = BedrockRetriever("KB123", stub)

    result = retriever.search(RetrievalQuery(text="仪表很暗"))

    assert result.hits == ()
    assert result.error == "RETRIEVAL_UNAVAILABLE"
    assert result.source == "bedrock"
    assert len(stub.calls) == 1


def test_bedrock_success_parses_clause_id_and_sends_filter() -> None:
    response = {
        "retrievalResults": [
            {
                "content": {"text": "仪表不亮或很暗，优先考虑 12V 蓄电池亏电"},
                "metadata": {"clause_id": "TRI-02", "title": "故障灯分级与无法启动分诊"},
                "score": 0.81,
            },
            {"content": {"text": "无条款号的片段"}, "metadata": {}, "score": 0.5},
        ]
    }
    stub = StubRuntime(response=response)
    retriever = BedrockRetriever("KB123", stub)
    query = RetrievalQuery(text="仪表很暗", brand="XX", top_k=3)

    result = retriever.search(query)

    assert result.error is None
    assert [(h.clause_id, h.score) for h in result.hits] == [("TRI-02", 0.81)]
    sent = stub.calls[0]
    assert sent["knowledgeBaseId"] == "KB123"
    config = sent["retrievalConfiguration"]["vectorSearchConfiguration"]
    assert config["numberOfResults"] == 3
    assert config["filter"] == build_metadata_filter(query)
    brand_condition = config["filter"]["andAll"][0]
    assert brand_condition == {
        "orAll": [
            {"equals": {"key": "brand", "value": "XX"}},
            {"equals": {"key": "brand", "value": "*"}},
        ]
    }
    assert config["filter"]["andAll"][1] == {"equals": {"key": "model", "value": "*"}}
    assert retriever.get_clause("TRI-02") is not None
