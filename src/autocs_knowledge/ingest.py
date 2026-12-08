"""知识文档导入（WF1），命令行入口 ``python -m autocs_knowledge.ingest``。

实现：
- BR1.1：按二级标题切片，标题中“·”之前是条款号、之后是标题；一级标题和第一个二级标题之前的
  前言不算条款。标题没有条款号、同一文件内条款号重复、正文为空时抛出 IngestError（带文件名和行号）。
- BR1.2：跨文件检查条款号唯一。
- BR1.3：按可选的元数据映射文件附上车型元数据，没有映射的条款四项都填 ``*``。
- BR1.4 与 NFR5.1：路径中含 ``04-黄金数据集`` 时直接拒绝。
- NFR3.1：正文中出现大陆手机号或 17 位 VIN 时导入失败。
- BR1.5：``--target bedrock`` 时逐条上传 ``<clause_id>.txt`` 与 ``<clause_id>.txt.metadata.json``，
  删除数据源前缀下已不存在的旧条款，启动 Knowledge Base 同步并轮询到结束；失败时非零退出。
  ``--target local``（默认）只写出 clauses.json，不需要网络和 AWS 凭证（NFR8.1）。

boto3 只在 bedrock 模式的入口中延迟导入；S3 与 bedrock-agent 客户端可由调用方注入。
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from autocs_knowledge.models import ANY, KnowledgeClause

GOLDEN_DATASET_MARKER = "04-黄金数据集"
DEFAULT_CLAUSES_PATH = Path(__file__).resolve().parent / "data" / "clauses.json"
DEFAULT_REGION = "us-east-1"

_HEADING_RE = re.compile(r"^##\s+([A-Z]{3}-\d{2})\s*·\s*(.+)$")
_PHONE_RE = re.compile(r"(?<!\d)1\d{10}(?!\d)")
_VIN_RE = re.compile(r"(?<![A-Z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Z0-9])")
_METADATA_FIELDS = ("brand", "model", "model_year", "powertrain")
_TERMINAL_JOB_STATUSES = frozenset({"COMPLETE", "FAILED", "STOPPED"})


class IngestError(ValueError):
    """导入失败：文档格式、条款号、个人信息检查、路径或 Bedrock 同步出错。"""


@dataclass(frozen=True)
class _Section:
    clause_id: str
    title: str
    line_no: int
    body_lines: list[str]


@dataclass(frozen=True)
class BedrockTarget:
    """bedrock 模式的目标配置，从环境变量读取。"""

    kb_id: str
    data_source_id: str
    bucket: str
    prefix: str

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> BedrockTarget:
        names = {
            "kb_id": "AUTOCS_KB_ID",
            "data_source_id": "AUTOCS_KB_DATA_SOURCE_ID",
            "bucket": "AUTOCS_KB_BUCKET",
            "prefix": "AUTOCS_KB_PREFIX",
        }
        missing = [var for var in names.values() if not env.get(var)]
        if missing:
            raise IngestError(f"缺少环境变量：{', '.join(missing)}")
        values = {field: env[var] for field, var in names.items()}
        prefix = values["prefix"]
        values["prefix"] = prefix if prefix.endswith("/") else f"{prefix}/"
        return cls(**values)


def _reject_golden_path(path: Path) -> None:
    if GOLDEN_DATASET_MARKER in str(path.resolve()):
        raise IngestError(f"拒绝导入黄金数据集路径：{path}")


def _split_sections(path: Path, lines: list[str]) -> list[_Section]:
    sections: list[_Section] = []
    for line_no, line in enumerate(lines, start=1):
        if not line.startswith("##") or line.startswith("###"):
            if sections:
                sections[-1].body_lines.append(line)
            continue
        match = _HEADING_RE.match(line.strip())
        if match is None:
            raise IngestError(f"{path.name}:{line_no}：二级标题没有合法的条款号：{line.strip()}")
        sections.append(_Section(match.group(1), match.group(2).strip(), line_no, []))
    return sections


def _check_personal_info(path: Path, section: _Section, body: str) -> None:
    if _PHONE_RE.search(body) or _VIN_RE.search(body):
        location = f"{path.name}:{section.line_no}"
        raise IngestError(f"{location}：条款 {section.clause_id} 正文含手机号或 VIN 格式的字符串")


def parse_document(path: str | Path) -> list[KnowledgeClause]:
    """按 BR1.1 把一份 Markdown 文档切成条款，元数据都是通用 ``*``。"""
    doc_path = Path(path)
    _reject_golden_path(doc_path)
    try:
        lines = doc_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise IngestError(f"无法读取知识文档 {doc_path}：{exc}") from exc
    clauses: list[KnowledgeClause] = []
    seen: set[str] = set()
    for section in _split_sections(doc_path, lines):
        if section.clause_id in seen:
            raise IngestError(
                f"{doc_path.name}:{section.line_no}：同一文件中条款号重复：{section.clause_id}"
            )
        seen.add(section.clause_id)
        body = "\n".join(section.body_lines).strip()
        if not body:
            raise IngestError(
                f"{doc_path.name}:{section.line_no}：条款 {section.clause_id} 正文为空"
            )
        _check_personal_info(doc_path, section, body)
        clauses.append(
            KnowledgeClause(
                clause_id=section.clause_id,
                title=section.title,
                body=body,
                source_doc=doc_path.name,
            )
        )
    return clauses


def _load_metadata_map(path: str | Path | None) -> dict[str, dict[str, Any]]:
    if path is None:
        return {}
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IngestError(f"无法读取元数据映射文件 {path}：{exc}") from exc
    if not isinstance(raw, dict) or not all(isinstance(v, dict) for v in raw.values()):
        raise IngestError(f"元数据映射文件 {path} 的结构应为 {{clause_id: {{...}}}}")
    return raw


def _apply_metadata(clause: KnowledgeClause, entry: Mapping[str, Any] | None) -> KnowledgeClause:
    if entry is None:
        return clause
    unknown = set(entry) - {*_METADATA_FIELDS, "topics"}
    if unknown:
        raise IngestError(
            f"条款 {clause.clause_id} 的元数据含未知字段：{', '.join(sorted(unknown))}"
        )
    data = clause.model_dump()
    data.update({field: entry.get(field, ANY) for field in _METADATA_FIELDS})
    data["topics"] = tuple(entry.get("topics", ()))
    try:
        return KnowledgeClause.model_validate(data)
    except ValidationError as exc:
        raise IngestError(f"条款 {clause.clause_id} 的元数据不合法：{exc}") from exc


def ingest(source_dir: str | Path, metadata_map: str | Path | None = None) -> list[KnowledgeClause]:
    """读取 source_dir 下全部 ``*.md``（按文件名排序），切片、校验并附上元数据。"""
    source = Path(source_dir)
    _reject_golden_path(source)
    if not source.is_dir():
        raise IngestError(f"知识库源目录不存在：{source}")
    metadata = _load_metadata_map(metadata_map)
    clauses: list[KnowledgeClause] = []
    origin: dict[str, str] = {}
    for doc in sorted(source.glob("*.md")):
        for clause in parse_document(doc):
            if clause.clause_id in origin:
                raise IngestError(
                    f"条款号重复：{clause.clause_id}（{origin[clause.clause_id]} 与 {doc.name}）"
                )
            origin[clause.clause_id] = doc.name
            clauses.append(_apply_metadata(clause, metadata.get(clause.clause_id)))
    unmatched = sorted(set(metadata) - set(origin))
    if unmatched:
        raise IngestError(f"元数据映射中的条款号不存在：{', '.join(unmatched)}")
    if not clauses:
        raise IngestError(f"知识库源目录中没有条款：{source}")
    return clauses


def write_clauses(clauses: Sequence[KnowledgeClause], out_path: str | Path) -> Path:
    """把条款写成 clauses.json（UTF-8，保留中文，顺序与导入顺序一致）。"""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [clause.model_dump(mode="json") for clause in clauses]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def read_clauses(path: str | Path) -> list[KnowledgeClause]:
    """读取已有的 clauses.json（回滚时使用）。"""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return [KnowledgeClause.model_validate(item) for item in raw]
    except (OSError, json.JSONDecodeError, TypeError, ValidationError) as exc:
        raise IngestError(f"无法读取条款文件 {path}：{exc}") from exc


def _metadata_document(clause: KnowledgeClause) -> dict[str, Any]:
    attributes: dict[str, Any] = {
        "clause_id": clause.clause_id,
        "title": clause.title,
        "source_doc": clause.source_doc,
        **{field: getattr(clause, field) for field in _METADATA_FIELDS},
    }
    if clause.topics:
        attributes["topics"] = list(clause.topics)
    return {"metadataAttributes": attributes}


def _list_keys(s3_client: Any, bucket: str, prefix: str) -> set[str]:
    keys: set[str] = set()
    kwargs: dict[str, Any] = {"Bucket": bucket, "Prefix": prefix}
    while True:
        response = s3_client.list_objects_v2(**kwargs)
        keys.update(item["Key"] for item in response.get("Contents", []))
        if not response.get("IsTruncated"):
            return keys
        kwargs["ContinuationToken"] = response["NextContinuationToken"]


def _upload_clauses(
    s3_client: Any, target: BedrockTarget, clauses: Sequence[KnowledgeClause]
) -> None:
    for clause in clauses:
        key = f"{target.prefix}{clause.clause_id}.txt"
        documents = {
            key: f"{clause.title}\n\n{clause.body}",
            f"{key}.metadata.json": json.dumps(_metadata_document(clause), ensure_ascii=False),
        }
        for object_key, text in documents.items():
            s3_client.put_object(
                Bucket=target.bucket,
                Key=object_key,
                Body=text.encode("utf-8"),
                ContentType="text/plain; charset=utf-8",
            )


def _wait_for_job(
    agent_client: Any,
    target: BedrockTarget,
    job_id: str,
    options: tuple[Callable[[float], None], float, int],
) -> dict[str, Any]:
    sleep, poll_seconds, max_polls = options
    for _ in range(max_polls):
        job: dict[str, Any] = agent_client.get_ingestion_job(
            knowledgeBaseId=target.kb_id,
            dataSourceId=target.data_source_id,
            ingestionJobId=job_id,
        )["ingestionJob"]
        if job.get("status") in _TERMINAL_JOB_STATUSES:
            return job
        sleep(poll_seconds)
    raise IngestError(f"同步作业 {job_id} 在 {max_polls} 次轮询后仍未结束")


def sync_to_bedrock(
    clauses: Sequence[KnowledgeClause],
    target: BedrockTarget,
    clients: tuple[Any, Any],
    *,
    sleep: Callable[[float], None] = time.sleep,
    poll_seconds: float = 5.0,
    max_polls: int = 120,
) -> dict[str, Any]:
    """BR1.5：删除旧条款、上传条款与元数据、启动同步并等待结束；作业未成功时抛出 IngestError。

    clients 为 (s3_client, bedrock_agent_client)。返回结束时的 ingestionJob。
    """
    s3_client, agent_client = clients
    existing = _list_keys(s3_client, target.bucket, target.prefix)
    wanted = {f"{target.prefix}{c.clause_id}.txt" for c in clauses}
    wanted |= {f"{key}.metadata.json" for key in wanted}
    for stale_key in sorted(existing - wanted):
        s3_client.delete_object(Bucket=target.bucket, Key=stale_key)
    _upload_clauses(s3_client, target, clauses)
    started = agent_client.start_ingestion_job(
        knowledgeBaseId=target.kb_id, dataSourceId=target.data_source_id
    )
    job_id = started["ingestionJob"]["ingestionJobId"]
    job = _wait_for_job(agent_client, target, job_id, (sleep, poll_seconds, max_polls))
    failed = job.get("statistics", {}).get("numberOfDocumentsFailed", 0)
    if job.get("status") != "COMPLETE" or failed:
        reasons = "; ".join(job.get("failureReasons", []))
        raise IngestError(
            f"同步作业 {job_id} 未成功：状态 {job.get('status')}，失败文档 {failed} 个 {reasons}"
        )
    return job


def _create_aws_clients() -> tuple[Any, Any]:
    boto3: Any = importlib.import_module("boto3")
    region = os.environ.get("AWS_REGION", DEFAULT_REGION)
    return boto3.client("s3", region_name=region), boto3.client("bedrock-agent", region_name=region)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m autocs_knowledge.ingest", description="导入 02-知识库/ 文档"
    )
    parser.add_argument("--source", type=Path, help="知识库源目录（02-知识库/）")
    parser.add_argument("--target", choices=("local", "bedrock"), default="local")
    parser.add_argument("--from-clauses", type=Path, help="直接使用已有的 clauses.json（回滚）")
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_CLAUSES_PATH, help="local 模式的输出文件"
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    clients: tuple[Any, Any] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """命令行入口；成功返回 0，导入或同步失败返回 1，参数错误返回 2。"""
    parser = _build_parser()
    args = parser.parse_args(argv)
    if (args.source is None) == (args.from_clauses is None):
        parser.error("--source 与 --from-clauses 必须且只能给出一个")
    try:
        if args.from_clauses is not None:
            clauses = read_clauses(args.from_clauses)
        else:
            clauses = ingest(args.source)
        if args.target == "local":
            path = write_clauses(clauses, args.out)
            print(f"已写出 {len(clauses)} 条条款到 {path}")
            return 0
        target = BedrockTarget.from_env(os.environ)
        job = sync_to_bedrock(clauses, target, clients or _create_aws_clients(), sleep=sleep)
        print(f"已同步 {len(clauses)} 条条款，作业 {job.get('ingestionJobId')} 状态 COMPLETE")
        return 0
    except IngestError as exc:
        print(f"导入失败：{exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # 命令行边界：AWS 调用的任何异常都以非零状态退出（BR1.5）
        print(f"导入失败：{type(exc).__name__}：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
