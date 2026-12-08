"""数据集加载、校验与用例选择。

实现：BR1.1（数据集路径只由参数传入，按字节读取并计算 sha256，不做换行转换，NFR8.1）、
BR1.2（本期只运行 CORE，MNT 和 APT 拒绝）、BR1.3（结构不符预期时拒绝运行，错误只含文件路径、
用例编号和字段名，不含原始输入值，NFR3.1）、BR1.4（数据集声明的夹具和规则与内置版本核对，
文件不存在时只记录“未核对”）。对应 FR11.1。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import datetime
from importlib import resources
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from autocs_evaluator.ids import InvalidCaseId, validate_case_id
from autocs_evaluator.models import GoldenCase, GoldenDataset

IN_SCOPE_SUITE = "CORE"
FIXTURE_FILE = "cs_ops_v1.json"
RULES_FILE = "business_rules.json"


class DatasetError(Exception):
    """数据集或参数错误（退出码 2）。消息只含错误码、文件路径、用例编号和字段名。"""

    def __init__(
        self, code: str, path: str = "", case_id: str | None = None, field: str | None = None
    ) -> None:
        self.code = code
        self.path = path
        self.case_id = case_id
        self.field = field
        parts = [code]
        if path:
            parts.append(f"file={path}")
        if case_id:
            parts.append(f"case={case_id}")
        if field:
            parts.append(f"field={field}")
        super().__init__(" ".join(parts))


class ScopeError(DatasetError):
    """请求的套件或用例不在本期范围内（BR1.2）。"""


class DeclarationMismatch(DatasetError):
    """数据集声明的夹具或规则与内置版本不一致（BR1.4）。"""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def builtin_fixture_bytes() -> bytes:
    return resources.files("autocs_tools").joinpath("data", FIXTURE_FILE).read_bytes()


def builtin_rules_bytes() -> bytes:
    return resources.files("autocs_rules").joinpath("data", RULES_FILE).read_bytes()


def _loc_text(loc: Sequence[Any]) -> str:
    return "/".join(str(part) for part in loc)


def _case_id_at(raw: dict[str, Any], loc: Sequence[Any]) -> str | None:
    if len(loc) >= 2 and loc[0] == "cases" and isinstance(loc[1], int):
        cases = raw.get("cases")
        if isinstance(cases, list) and loc[1] < len(cases) and isinstance(cases[loc[1]], dict):
            value = cases[loc[1]].get("case_id")
            if isinstance(value, str) and _safe_id(value):
                return value
    return None


def _safe_id(value: str) -> bool:
    try:
        validate_case_id(value)
    except InvalidCaseId:
        return False
    return True


def _check_structure(path: str, dataset: GoldenDataset) -> None:
    """BR1.3 的结构检查：编号、时钟、回合数量和文本。"""
    if dataset.default_clock.tzinfo is None:
        raise DatasetError("DATASET_SCHEMA", path, field="default_clock")
    seen: set[str] = set()
    for index, case in enumerate(dataset.cases):
        if not _safe_id(case.case_id):
            raise DatasetError("INVALID_CASE_ID", path, field=f"cases/{index}/case_id")
        if case.case_id in seen:
            raise DatasetError("DUPLICATE_CASE_ID", path, case.case_id, "case_id")
        seen.add(case.case_id)
        if case.setup.now is not None and case.setup.now.tzinfo is None:
            raise DatasetError("DATASET_SCHEMA", path, case.case_id, "setup/now")
        if len(case.input_turns) != len(case.expected.turns):
            raise DatasetError("TURN_COUNT_MISMATCH", path, case.case_id, "expected/turns")
        for turn_no, turn in enumerate(case.input_turns):
            if turn.kind == "message" and not turn.text:
                raise DatasetError(
                    "DATASET_SCHEMA", path, case.case_id, f"input_turns/{turn_no}/text"
                )


def _declaration(dataset_dir: Path, declared: str, builtin: bytes, name: str, path: str) -> str:
    """BR1.4：声明的文件存在时比较 sha256；不一致抛出，不存在返回“unchecked”。"""
    try:
        candidate = (dataset_dir / declared).resolve()
        data = candidate.read_bytes() if candidate.is_file() else None
    except (OSError, ValueError):
        data = None
    if data is None:
        return "unchecked"
    if sha256_hex(data) != sha256_hex(builtin):
        raise DeclarationMismatch("DECLARATION_MISMATCH", path, field=name)
    return "matched"


def load_dataset(path: str | Path) -> GoldenDataset:
    """加载并校验数据集；任何问题都抛出 DatasetError（退出码 2）。"""
    text_path = str(path)
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise DatasetError("DATASET_UNREADABLE", text_path) from exc
    try:
        raw = json.loads(data.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise DatasetError("DATASET_JSON_INVALID", text_path, field="encoding") from exc
    except json.JSONDecodeError as exc:
        raise DatasetError("DATASET_JSON_INVALID", text_path, field=f"line {exc.lineno}") from exc
    if not isinstance(raw, dict):
        raise DatasetError("DATASET_SCHEMA", text_path, field="(root)")
    try:
        dataset = GoldenDataset.model_validate(raw)
    except ValidationError as exc:
        first = exc.errors(include_input=False, include_url=False)[0]
        loc = first["loc"]
        raise DatasetError(
            "DATASET_SCHEMA", text_path, _case_id_at(raw, loc), _loc_text(loc)
        ) from None
    _check_structure(text_path, dataset)
    base = Path(path).resolve().parent
    declarations = {
        "fixtures": _declaration(
            base, dataset.fixtures, builtin_fixture_bytes(), "fixtures", text_path
        ),
        "rules": _declaration(base, dataset.rules, builtin_rules_bytes(), "rules", text_path),
    }
    return dataset.model_copy(update={"sha256": sha256_hex(data), "declarations": declarations})


def select_cases(
    dataset: GoldenDataset, suite: str = IN_SCOPE_SUITE, case_ids: Sequence[str] = ()
) -> list[GoldenCase]:
    """BR1.2：只选 CORE；--case 只运行指定用例，未知或非 CORE 的编号拒绝。"""
    if suite != IN_SCOPE_SUITE:
        raise ScopeError("SUITE_OUT_OF_SCOPE", field="suite")
    core = [case for case in dataset.cases if case.suite == IN_SCOPE_SUITE]
    if not case_ids:
        return core
    by_id = {case.case_id: case for case in core}
    for case_id in case_ids:
        if case_id not in by_id:
            safe = case_id if _safe_id(case_id) else None
            raise ScopeError("CASE_NOT_FOUND", case_id=safe, field="case")
    wanted = set(case_ids)
    return [case for case in core if case.case_id in wanted]


def parse_clock(value: datetime | None, default: datetime) -> datetime:
    """有效时钟：setup.now，缺省取数据集 default_clock（BR2.1、BR2.3）。"""
    return value if value is not None else default
