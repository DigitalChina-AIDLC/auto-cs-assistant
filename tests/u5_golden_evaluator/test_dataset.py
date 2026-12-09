"""BR1.1 至 BR1.4：加载、哈希、范围、结构校验、夹具和规则一致性。"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from autocs_evaluator.dataset import (
    DatasetError,
    DeclarationMismatch,
    ScopeError,
    builtin_fixture_bytes,
    load_dataset,
    select_cases,
)
from autocs_evaluator.ids import InvalidCaseId, validate_case_id
from autocs_evaluator.masking import safe_error

Writer = Callable[..., Path]


def test_load_and_hash_match(dataset_dict: dict[str, Any], write_dataset: Writer) -> None:
    path = write_dataset(dataset_dict)
    dataset = load_dataset(path)
    assert dataset.dataset_id == "UT-SMALL-V1"
    assert len(dataset.cases) == 5
    assert dataset.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert dataset.cases[2].setup.now is not None


def test_hash_is_by_bytes_not_normalised(tmp_path: Path, dataset_dict: dict[str, Any]) -> None:
    import json

    text = json.dumps(dataset_dict, ensure_ascii=False, indent=2)
    lf, crlf = tmp_path / "lf.json", tmp_path / "crlf.json"
    lf.write_bytes(text.encode("utf-8"))
    crlf.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert load_dataset(lf).sha256 != load_dataset(crlf).sha256


def test_missing_file_and_bad_json(tmp_path: Path) -> None:
    with pytest.raises(DatasetError) as missing:
        load_dataset(tmp_path / "nope.json")
    assert missing.value.code == "DATASET_UNREADABLE"
    bad = tmp_path / "bad.json"
    bad.write_text('{"a": 1,\n  oops}', encoding="utf-8")
    with pytest.raises(DatasetError) as invalid:
        load_dataset(bad)
    assert invalid.value.code == "DATASET_JSON_INVALID"
    assert invalid.value.field == "line 2"


def test_missing_required_field_names_case_and_field(
    dataset_dict: dict[str, Any], write_dataset: Writer
) -> None:
    del dataset_dict["cases"][1]["setup"]["actor_id"]
    with pytest.raises(DatasetError) as err:
        load_dataset(write_dataset(dataset_dict))
    assert err.value.case_id == "UT-002"
    assert err.value.field == "cases/1/setup/actor_id"


def test_turn_count_mismatch_rejected(dataset_dict: dict[str, Any], write_dataset: Writer) -> None:
    dataset_dict["cases"][0]["expected"]["turns"].append({"status": "completed"})
    with pytest.raises(DatasetError) as err:
        load_dataset(write_dataset(dataset_dict))
    assert err.value.code == "TURN_COUNT_MISMATCH"
    assert err.value.case_id == "UT-001"


def test_bad_kind_rejected_without_echoing_input(
    dataset_dict: dict[str, Any], write_dataset: Writer
) -> None:
    dataset_dict["cases"][0]["input_turns"][0]["kind"] = "SECRET-KIND-VALUE"
    with pytest.raises(DatasetError) as err:
        load_dataset(write_dataset(dataset_dict))
    assert "SECRET-KIND-VALUE" not in str(err.value)
    assert "SECRET-KIND-VALUE" not in safe_error(err.value)
    assert err.value.field == "cases/0/input_turns/0/kind"


def test_case_id_with_path_separator_rejected(
    dataset_dict: dict[str, Any], write_dataset: Writer
) -> None:
    dataset_dict["cases"][0]["case_id"] = "../evil"
    with pytest.raises(DatasetError) as err:
        load_dataset(write_dataset(dataset_dict))
    assert err.value.code == "INVALID_CASE_ID"
    with pytest.raises(InvalidCaseId):
        validate_case_id("a/b")
    assert validate_case_id("CORE-001") == "CORE-001"


def test_default_selects_only_core(dataset_dict: dict[str, Any], write_dataset: Writer) -> None:
    dataset_dict["cases"][4]["suite"] = "MNT"
    dataset = load_dataset(write_dataset(dataset_dict))
    assert [c.case_id for c in select_cases(dataset)] == ["UT-001", "UT-002", "UT-003", "UT-004"]
    assert [c.case_id for c in select_cases(dataset, "CORE", ["UT-002"])] == ["UT-002"]


@pytest.mark.parametrize("suite", ["MNT", "APT"])
def test_other_suites_refused(dataset: Any, suite: str) -> None:
    with pytest.raises(ScopeError):
        select_cases(dataset, suite)


def test_unknown_case_refused(dataset: Any) -> None:
    with pytest.raises(ScopeError):
        select_cases(dataset, "CORE", ["NOPE"])


def test_declared_fixture_mismatch_is_error(
    dataset_dict: dict[str, Any], write_dataset: Writer, tmp_path: Path
) -> None:
    (tmp_path / "cs_ops_v1.json").write_bytes(builtin_fixture_bytes() + b" ")
    with pytest.raises(DeclarationMismatch) as err:
        load_dataset(write_dataset(dataset_dict))
    assert err.value.field == "fixtures"


def test_declared_files_matching_or_absent(
    dataset_dict: dict[str, Any], write_dataset: Writer, tmp_path: Path
) -> None:
    assert load_dataset(write_dataset(dataset_dict)).declarations == {
        "fixtures": "unchecked",
        "rules": "unchecked",
    }
    (tmp_path / "cs_ops_v1.json").write_bytes(builtin_fixture_bytes())
    assert load_dataset(write_dataset(dataset_dict)).declarations["fixtures"] == "matched"
