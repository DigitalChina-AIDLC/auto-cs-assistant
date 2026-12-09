"""NFR3.1、NFR3.3：统一脱敏、写后扫描、错误信息不含原始输入。"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from autocs_evaluator import masking
from autocs_evaluator.masking import (
    MASK_FAILED,
    location_fragments,
    mask_json,
    mask_text_for_output,
    safe_error,
    scan_output_dir,
)

from .conftest import TEST_PHONE, TEST_VIN

STREET_TEXT = f"我的手机 {TEST_PHONE}，车架 {TEST_VIN}，在上海市浦东新区世纪大道100号"


def test_phone_vin_and_street_are_removed() -> None:
    masked = mask_text_for_output(STREET_TEXT)
    assert TEST_PHONE not in masked
    assert TEST_VIN not in masked
    assert "世纪大道" not in masked
    assert "上海市浦东新区" in masked
    assert "****CDEF" in masked


def test_fixture_vin_keeps_last_four_only() -> None:
    masked = mask_text_for_output("vin=abcdefg12345678XY", vins=["abcdefg12345678XY"])
    assert "abcdefg" not in masked
    assert masked.endswith("****78XY")


def test_masking_failure_yields_placeholder_never_original(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(_: str) -> str:
        raise RuntimeError("boom")

    monkeypatch.setattr(masking, "mask_for_model", boom)
    assert mask_text_for_output(STREET_TEXT) == MASK_FAILED
    assert mask_json({"k": [STREET_TEXT]}) == {"k": [MASK_FAILED]}


def test_structural_keys_are_left_alone() -> None:
    sha = "1" * 11 + "a" * 53
    assert mask_json({"sha256": sha, "text": TEST_PHONE}) == {"sha256": sha, "text": "[已隐藏]"}


def test_post_write_scan_finds_unmasked_file(tmp_path: Path) -> None:
    (tmp_path / "clean.md").write_text("手机 [已隐藏]，VIN ****CDEF", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "dirty.json").write_text(f'{{"x": "{TEST_VIN}"}}', encoding="utf-8")
    (tmp_path / "phone.md").write_text(f"call {TEST_PHONE}", encoding="utf-8")
    (tmp_path / "loc.md").write_text("在世纪大道100号", encoding="utf-8")
    hits = scan_output_dir(tmp_path, fragments=["世纪大道100号"])
    assert sorted(p.name for p in hits) == ["dirty.json", "loc.md", "phone.md"]


def test_scan_does_not_flag_hashes_or_identifiers(tmp_path: Path) -> None:
    digest = "13800138000" + "abcdef" * 8  # 以手机号形状开头的十六进制串
    (tmp_path / "ok.json").write_text(f'{{"sha256": "{digest}", "id": "run-261208-083000-ab12"}}')
    assert scan_output_dir(tmp_path) == []


def test_location_fragments_extracts_truncated_part() -> None:
    assert "世纪大道100号" in location_fragments(STREET_TEXT)
    assert location_fragments("胎压灯亮了") == []


def test_errors_carry_only_code_and_field_path() -> None:
    class Model(BaseModel):
        value: int

    with pytest.raises(ValidationError) as err:
        Model.model_validate({"value": f"secret-{TEST_PHONE}"})
    text = safe_error(err.value)
    assert TEST_PHONE not in text and "value" in text
    assert safe_error(RuntimeError(f"upstream said {TEST_PHONE}")) == "RuntimeError"
