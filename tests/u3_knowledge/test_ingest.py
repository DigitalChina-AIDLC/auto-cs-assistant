"""导入测试：BR1.1 至 BR1.5，NFR3.1、NFR5.1。"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from autocs_knowledge.ingest import (
    BedrockTarget,
    IngestError,
    ingest,
    main,
    parse_document,
    sync_to_bedrock,
)
from autocs_knowledge.retriever import load_clauses

DocWriter = Callable[[str, str], Path]

EXPECTED_IDS = {
    "TRI-01",
    "TRI-02",
    "TRI-03",
    "MNT-01",
    "MNT-02",
    "MNT-03",
    "CSR-01",
    "CSR-02",
    "CSR-03",
    "CSR-04",
    "APT-01",
    "APT-02",
    "APT-03",
}

KB_ENV = {
    "AUTOCS_KB_ID": "KB123",
    "AUTOCS_KB_DATA_SOURCE_ID": "DS456",
    "AUTOCS_KB_BUCKET": "autocs-kb-bucket",
    "AUTOCS_KB_PREFIX": "clauses",
}


def test_source_docs_produce_13_clauses(knowledge_source_dir: Path) -> None:
    clauses = ingest(knowledge_source_dir)

    assert len(clauses) == 13
    assert {c.clause_id for c in clauses} == EXPECTED_IDS
    tri02 = next(c for c in clauses if c.clause_id == "TRI-02")
    assert tri02.title == "故障灯分级与无法启动分诊"
    assert tri02.source_doc == "01-安全红线与故障分诊.md"
    assert "12V 蓄电池亏电" in tri02.body


def test_heading_dot_with_or_without_spaces(write_doc: DocWriter) -> None:
    path = write_doc(
        "a.md",
        "# 标题\n前言不算条款\n\n## ABC-01 · 有空格\n正文一\n\n## ABC-02·无空格\n正文二\n",
    )

    clauses = parse_document(path)

    assert [(c.clause_id, c.title, c.body) for c in clauses] == [
        ("ABC-01", "有空格", "正文一"),
        ("ABC-02", "无空格", "正文二"),
    ]


def test_duplicate_clause_id_across_files_fails(write_doc: DocWriter, doc_dir: Path) -> None:
    write_doc("a.md", "## ABC-01 · 一\n正文\n")
    write_doc("b.md", "## ABC-01 · 二\n正文\n")

    with pytest.raises(IngestError, match="ABC-01"):
        ingest(doc_dir)


def test_empty_body_fails_with_file_and_line(write_doc: DocWriter) -> None:
    path = write_doc("a.md", "# 标题\n\n## ABC-01 · 空正文\n\n## ABC-02 · 有正文\n正文\n")

    with pytest.raises(IngestError, match=r"a\.md:3"):
        parse_document(path)


def test_heading_without_clause_id_fails(write_doc: DocWriter) -> None:
    path = write_doc("a.md", "## 没有条款号\n正文\n")

    with pytest.raises(IngestError, match=r"a\.md:1"):
        parse_document(path)


def test_golden_dataset_path_rejected(tmp_path: Path) -> None:
    golden = tmp_path / "04-黄金数据集"
    golden.mkdir()
    (golden / "answers.md").write_text("## ABC-01 · 答案\n正文\n", encoding="utf-8")

    with pytest.raises(IngestError, match="黄金数据集"):
        ingest(golden)


@pytest.mark.parametrize(
    "body",
    ["请联系 13812345678 处理", "车架号 LSVAB2BR5KN123456 的车辆"],
    ids=["phone", "vin"],
)
def test_personal_info_in_body_fails(write_doc: DocWriter, doc_dir: Path, body: str) -> None:
    write_doc("a.md", f"## ABC-01 · 含个人信息\n{body}\n")

    with pytest.raises(IngestError, match="手机号或 VIN"):
        ingest(doc_dir)


def test_missing_metadata_defaults_to_generic(knowledge_source_dir: Path) -> None:
    clauses = ingest(knowledge_source_dir)

    for clause in clauses:
        assert (clause.brand, clause.model, clause.model_year, clause.powertrain) == ("*",) * 4
        assert clause.topics == ()


def test_metadata_map_applied(write_doc: DocWriter, doc_dir: Path, tmp_path: Path) -> None:
    write_doc("a.md", "## ABC-01 · 专用\n正文\n\n## ABC-02 · 通用\n正文\n")
    mapping = tmp_path / "metadata.json"
    mapping.write_text(
        '{"ABC-01": {"brand": "XX", "model": "M1", "model_year": "2024",'
        ' "powertrain": "BEV", "topics": ["无法启动"]}}',
        encoding="utf-8",
    )

    special, generic = ingest(doc_dir, mapping)

    assert (special.brand, special.model, special.model_year, special.powertrain) == (
        "XX",
        "M1",
        "2024",
        "BEV",
    )
    assert special.topics == ("无法启动",)
    assert generic.brand == "*"


def test_packaged_clauses_match_reingest(knowledge_source_dir: Path) -> None:
    assert list(load_clauses()) == ingest(knowledge_source_dir)


def test_local_cli_writes_clauses(knowledge_source_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "clauses.json"

    code = main(["--source", str(knowledge_source_dir), "--target", "local", "--out", str(out)])

    assert code == 0
    assert len(load_clauses(out)) == 13


class StubS3:
    """S3 客户端桩：记录 put_object 与 delete_object，list_objects_v2 返回预置对象。"""

    def __init__(self, existing: list[str]) -> None:
        self.existing = existing
        self.puts: dict[str, bytes] = {}
        self.deletes: list[str] = []

    def list_objects_v2(self, **kwargs: Any) -> dict[str, Any]:
        prefix = kwargs["Prefix"]
        keys = [k for k in self.existing if k.startswith(prefix)]
        return {"Contents": [{"Key": k} for k in keys], "IsTruncated": False}

    def put_object(self, **kwargs: Any) -> dict[str, Any]:
        self.puts[kwargs["Key"]] = kwargs["Body"]
        return {}

    def delete_object(self, **kwargs: Any) -> dict[str, Any]:
        self.deletes.append(kwargs["Key"])
        return {}


class StubAgent:
    """bedrock-agent 客户端桩：get_ingestion_job 依次返回预置的状态。"""

    def __init__(self, statuses: list[str], failed_docs: int = 0) -> None:
        self.statuses = statuses
        self.failed_docs = failed_docs
        self.started: list[dict[str, Any]] = []

    def start_ingestion_job(self, **kwargs: Any) -> dict[str, Any]:
        self.started.append(kwargs)
        return {"ingestionJob": {"ingestionJobId": "job-1", "status": "STARTING"}}

    def get_ingestion_job(self, **kwargs: Any) -> dict[str, Any]:
        status = self.statuses.pop(0)
        stats = {"numberOfDocumentsFailed": self.failed_docs}
        return {"ingestionJob": {"ingestionJobId": "job-1", "status": status, "statistics": stats}}


def test_bedrock_sync_uploads_metadata_and_removes_stale(knowledge_source_dir: Path) -> None:
    clauses = ingest(knowledge_source_dir)
    s3 = StubS3(["clauses/OLD-01.txt", "clauses/OLD-01.txt.metadata.json", "clauses/TRI-01.txt"])
    agent = StubAgent(["IN_PROGRESS", "COMPLETE"])
    target = BedrockTarget.from_env(KB_ENV)

    job = sync_to_bedrock(clauses, target, (s3, agent), sleep=lambda _: None)

    assert job["status"] == "COMPLETE"
    assert sorted(s3.deletes) == ["clauses/OLD-01.txt", "clauses/OLD-01.txt.metadata.json"]
    assert len(s3.puts) == 26
    metadata = s3.puts["clauses/TRI-02.txt.metadata.json"].decode("utf-8")
    assert '"clause_id": "TRI-02"' in metadata
    assert '"powertrain": "*"' in metadata
    assert agent.started == [{"knowledgeBaseId": "KB123", "dataSourceId": "DS456"}]


@pytest.mark.parametrize(
    ("statuses", "failed_docs"),
    [(["FAILED"], 0), (["COMPLETE"], 2)],
    ids=["job-failed", "documents-failed"],
)
def test_bedrock_cli_exits_nonzero_when_sync_fails(
    knowledge_source_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    statuses: list[str],
    failed_docs: int,
) -> None:
    for name, value in KB_ENV.items():
        monkeypatch.setenv(name, value)
    clients = (StubS3([]), StubAgent(statuses, failed_docs))

    code = main(
        ["--source", str(knowledge_source_dir), "--target", "bedrock"],
        clients=clients,
        sleep=lambda _: None,
    )

    assert code == 1


def test_bedrock_cli_missing_env_exits_nonzero(
    knowledge_source_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in KB_ENV:
        monkeypatch.delenv(name, raising=False)

    code = main(
        ["--source", str(knowledge_source_dir), "--target", "bedrock"],
        clients=(StubS3([]), StubAgent(["COMPLETE"])),
    )

    assert code == 1
