import pytest

from cs_backend.knowledge_base import KnowledgeBase, KnowledgeBaseError
from tests.conftest import SETTINGS


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase.from_directory(SETTINGS.knowledge_dir)


def test_clauses_are_split_by_clause_id(kb):
    for clause_id in [
        "TRI-01",
        "TRI-02",
        "TRI-03",
        "CSR-01",
        "CSR-02",
        "CSR-03",
        "CSR-04",
        "APT-01",
    ]:
        clause = kb.get(clause_id)
        assert clause is not None, clause_id
        assert clause.text
    assert kb.get("TRI-01").title == "安全红线优先"
    assert "120 / 119" in kb.get("TRI-01").text


def test_index_contains_only_knowledge_base_files(kb):
    assert all(source.startswith("02-知识库/") for source in kb.source_files)
    assert not any("04-黄金数据集" in source for source in kb.source_files)


def test_golden_dataset_file_in_index_fails_startup():
    golden = SETTINGS.data_pack_dir / "04-黄金数据集" / "黄金数据集说明.md"
    with pytest.raises(KnowledgeBaseError):
        KnowledgeBase.from_files([golden])


def test_search_finds_relevant_clause(kb):
    ids = [clause.clause_id for clause in kb.search("胎压与12V电压的车况快照")]
    assert "TRI-03" in ids
