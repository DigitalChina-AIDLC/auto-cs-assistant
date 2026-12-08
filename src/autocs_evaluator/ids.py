"""运行编号、确定性的会话与请求编号、用例编号校验。

实现：NFR2.1（session_id、request_id、turn_id 由 run_id、用例编号、重跑序号和回合序号确定地生成，
评测器自身不引入随机性）、NFR3.3（用例编号只允许字母、数字和连字符，输出文件名只用校验过的编号）。
"""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime

_CASE_ID_RE = re.compile(r"^[A-Za-z0-9-]+$")


class InvalidCaseId(ValueError):
    """用例编号含有不允许的字符（例如路径分隔符）。"""


def validate_case_id(case_id: str) -> str:
    """只允许字母、数字和连字符；否则抛出 InvalidCaseId（消息不含原值）。"""
    if not case_id or not _CASE_ID_RE.fullmatch(case_id):
        raise InvalidCaseId("INVALID_CASE_ID")
    return case_id


def make_run_id(now: datetime | None = None) -> str:
    """run-<yymmdd>-<HHMMSS>-<4 位随机十六进制>；数字段都不超过 6 位，避免被误判为手机号。"""
    moment = now if now is not None else datetime.now(UTC)
    return f"run-{moment:%y%m%d}-{moment:%H%M%S}-{secrets.token_hex(2)}"


def _base(run_id: str, case_id: str, repeat_index: int) -> str:
    return f"{run_id}-{validate_case_id(case_id)}-r{repeat_index}"


def trace_file_name(case_id: str, repeat_index: int) -> str:
    """失败用例 trace 的相对路径，文件名只含校验过的用例编号和重跑序号（BR4.4）。"""
    return f"traces/{validate_case_id(case_id)}-{repeat_index}.json"


def session_id(run_id: str, case_id: str, repeat_index: int) -> str:
    return f"s-{_base(run_id, case_id, repeat_index)}"


def request_id(run_id: str, case_id: str, repeat_index: int, turn_index: int) -> str:
    return f"rq-{_base(run_id, case_id, repeat_index)}-t{turn_index}"


def turn_id(run_id: str, case_id: str, repeat_index: int, turn_index: int) -> str:
    return f"tn-{_base(run_id, case_id, repeat_index)}-t{turn_index}"
