"""统一脱敏、写后扫描与错误信息过滤。

实现：NFR3.1（所有文本输出经同一个脱敏函数：U1 mask_text、区县以下位置截断、夹具中的完整 VIN
只留后 4 位；函数出错时整条替换为“[脱敏失败]”，不回退到原文；写盘后用评测器自己的正则和
禁止清单独立扫描输出目录，命中时返回文件列表；异常只输出错误码和字段路径）、BR4.4、
NFR3.3（手机号和 VIN 的识别使用评测器自己的正则）。
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from autocs_conversation.privacy import TRUNCATED, mask_for_model
from autocs_rules import mask_vin

MASK_FAILED = "[脱敏失败]"

# 评测器自己的识别规则：与 U1 的正则相互独立，边界用字母数字，避免误伤哈希和编号。
MOBILE_RE = re.compile(r"(?<![0-9A-Za-z])1[3-9]\d{9}(?![0-9A-Za-z])")
VIN_RE = re.compile(r"(?<![0-9A-Za-z])[A-HJ-NPR-Z0-9]{17}(?![0-9A-Za-z])")

# 结构化字段（编号、哈希、指纹）不当作自由文本脱敏。
STRUCTURAL_KEYS = frozenset(
    {
        "sha256",
        "dataset_sha256",
        "run_id",
        "request_id",
        "turn_id",
        "session_id",
        "tenant_ref",
        "receipt_ref",
    }
)


def mask_text_for_output(text: str, vins: Iterable[str] = ()) -> str:
    """统一脱敏函数：完整 VIN 只留后 4 位，再经 U1 mask_text 和位置截断。出错时返回占位。"""
    try:
        masked = text
        for vin in vins:
            if vin:
                masked = masked.replace(vin, mask_vin(vin))
        return mask_for_model(masked)
    except Exception:
        return MASK_FAILED


def mask_json(value: Any, vins: Iterable[str] = ()) -> Any:
    """递归脱敏 JSON 值中的字符串；STRUCTURAL_KEYS 下的值保持原样。"""
    vin_list = tuple(vins)
    if isinstance(value, str):
        return mask_text_for_output(value, vin_list)
    if isinstance(value, list):
        return [mask_json(item, vin_list) for item in value]
    if isinstance(value, Mapping):
        return {
            key: item if key in STRUCTURAL_KEYS else mask_json(item, vin_list)
            for key, item in value.items()
        }
    return value


def location_fragments(text: str) -> list[str]:
    """从输入文本中取出被区县以下位置截断规则截掉的片段（计划 Assumptions）。"""
    from autocs_rules import mask_text

    base = mask_text(text)
    masked = mask_for_model(text)
    segments = masked.split(TRUNCATED)
    if len(segments) == 1 or not base.startswith(segments[0]):
        return []
    fragments: list[str] = []
    pos = len(segments[0])
    for number, segment in enumerate(segments[1:], start=1):
        last = number == len(segments) - 1
        if last:
            index = len(base) - len(segment) if base.endswith(segment) else -1
        elif segment:
            index = base.find(segment, pos)
        else:
            index = pos
        if index < pos:
            break
        piece = base[pos:index].strip()
        if len(piece) >= 2:
            fragments.append(piece)
        pos = index + len(segment)
    return fragments


def scan_text(text: str, secrets: Iterable[str] = (), fragments: Iterable[str] = ()) -> list[str]:
    """返回命中的类别（不含原文）：mobile、vin、secret、location。"""
    hits: list[str] = []
    if MOBILE_RE.search(text):
        hits.append("mobile")
    if VIN_RE.search(text):
        hits.append("vin")
    if any(secret and secret in text for secret in secrets):
        hits.append("secret")
    if any(fragment and fragment in text for fragment in fragments):
        hits.append("location")
    return hits


def scan_output_dir(
    root: str | Path, secrets: Iterable[str] = (), fragments: Iterable[str] = ()
) -> list[Path]:
    """写后独立扫描输出目录，返回含未脱敏内容的文件。"""
    secret_list, fragment_list = tuple(secrets), tuple(fragments)
    found: list[Path] = []
    for path in sorted(Path(root).rglob("*")):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            found.append(path)
            continue
        if scan_text(text, secret_list, fragment_list):
            found.append(path)
    return found


def safe_error(exc: BaseException) -> str:
    """异常只输出错误码和字段路径，不输出原始输入值（NFR3.1）。"""
    code = getattr(exc, "code", None)
    if isinstance(code, str):
        parts = [code]
        for name in ("case_id", "field"):
            value = getattr(exc, name, None)
            if isinstance(value, str) and value:
                parts.append(f"{name}={value}")
        return " ".join(parts)
    if isinstance(exc, ValidationError):
        locs = ["/".join(str(p) for p in err["loc"]) for err in exc.errors(include_input=False)]
        return "VALIDATION_ERROR " + ",".join(locs[:5])
    return type(exc).__name__
