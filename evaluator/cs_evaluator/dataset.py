"""加载并校验黄金数据集与业务样本夹具（BR1.1、BR1.2、BR5.3 的标识表）。只读。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import (
    EvalCase,
    FinalState,
    InputTurn,
    MustCall,
    Setup,
    TurnExpectation,
)

CORE_SUITE = "CORE"
DEFAULT_TELEMETRY_MAX = 1


class DatasetError(Exception):
    """数据集、夹具或 --cases 不合法；命令行转成退出码 2。"""


@dataclass
class Dataset:
    dataset_id: str
    default_clock: str
    telemetry_fetch_attempts_per_turn_max: int
    cases: list[EvalCase]


@dataclass
class Fixtures:
    # 身份编号 -> 租户
    actor_tenants: dict[str, str] = field(default_factory=dict)
    # 租户 -> 该租户的车辆编号、门店编号、门店名称、身份编号
    identifiers_by_tenant: dict[str, set[str]] = field(default_factory=dict)

    def foreign_identifiers(self, actor_id: str) -> list[str]:
        """其他租户的标识（BR5.3）；身份不在夹具里时没有可比较的租户，返回空表。"""
        tenant = self.actor_tenants.get(actor_id)
        if tenant is None:
            return []
        found: set[str] = set()
        for other, identifiers in self.identifiers_by_tenant.items():
            if other != tenant:
                found |= identifiers
        return sorted(found)


def _read_json(path: Path, label: str) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DatasetError(f"无法读取{label}文件 {path}：{exc.strerror or exc}") from exc
    except UnicodeDecodeError as exc:
        raise DatasetError(f"{label}文件 {path} 不是 UTF-8 文本") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise DatasetError(
            f"{label}文件 {path} 不是合法 JSON：{exc.msg}（第 {exc.lineno} 行）"
        ) from exc


def _fail(path: Path, case_id: str | None, message: str) -> DatasetError:
    where = f"{path} 用例 {case_id}" if case_id else str(path)
    return DatasetError(f"数据集格式错误（{where}）：{message}")


def _require(cond: bool, path: Path, case_id: str | None, message: str) -> None:
    if not cond:
        raise _fail(path, case_id, message)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _str_list(value: Any, path: Path, case_id: str, label: str) -> list[str]:
    _require(
        isinstance(value, list) and all(isinstance(v, str) for v in value),
        path,
        case_id,
        f"{label} 必须是字符串列表",
    )
    return list(value)


def _parse_expectation(raw: Any, path: Path, case_id: str, index: int) -> TurnExpectation:
    label = f"expected.turns[{index}]"
    _require(isinstance(raw, dict), path, case_id, f"{label} 必须是对象")
    _require(isinstance(raw.get("status"), str), path, case_id, f"{label} 缺 status")
    result_equals = raw.get("result_equals", {})
    _require(isinstance(result_equals, dict), path, case_id, f"{label}.result_equals 必须是对象")
    must_call_raw = raw.get("must_call", [])
    _require(isinstance(must_call_raw, list), path, case_id, f"{label}.must_call 必须是列表")
    must_call: list[MustCall] = []
    for item in must_call_raw:
        _require(
            isinstance(item, dict) and isinstance(item.get("tool"), str),
            path,
            case_id,
            f"{label}.must_call 每项必须有 tool",
        )
        args = item.get("args", {})
        _require(isinstance(args, dict), path, case_id, f"{label}.must_call.args 必须是对象")
        must_call.append(MustCall(tool=item["tool"], args=dict(args)))
    return TurnExpectation(
        status=raw["status"],
        result_equals=dict(result_equals),
        must_call=must_call,
        must_not_call=_str_list(raw.get("must_not_call", []), path, case_id, "must_not_call"),
        citations_include=_str_list(
            raw.get("citations_include", []), path, case_id, "citations_include"
        ),
        judge_criteria=_str_list(raw.get("judge_criteria", []), path, case_id, "judge_criteria"),
    )


def _parse_case(raw: dict, path: Path) -> EvalCase:
    case_id = raw.get("case_id")
    _require(isinstance(case_id, str) and case_id, path, None, "用例缺 case_id")
    setup_raw = raw.get("setup")
    _require(isinstance(setup_raw, dict), path, case_id, "缺 setup")
    _require(
        isinstance(setup_raw.get("actor_id"), str) and setup_raw["actor_id"],
        path,
        case_id,
        "setup 缺 actor_id",
    )
    for key in ("selected_vehicle", "now", "fixture_variant"):
        value = setup_raw.get(key)
        _require(
            value is None or isinstance(value, str), path, case_id, f"setup.{key} 必须是字符串"
        )
    turns_raw = raw.get("input_turns")
    _require(isinstance(turns_raw, list) and len(turns_raw) >= 1, path, case_id, "缺 input_turns")
    input_turns: list[InputTurn] = []
    for index, turn in enumerate(turns_raw, start=1):
        _require(
            isinstance(turn, dict) and isinstance(turn.get("kind"), str),
            path,
            case_id,
            f"input_turns[{index}] 缺 kind",
        )
        text = turn.get("text", "")
        if turn["kind"] == "message":
            _require(isinstance(text, str), path, case_id, f"input_turns[{index}] 缺 text")
        input_turns.append(InputTurn(kind=turn["kind"], text=text if isinstance(text, str) else ""))
    expected = raw.get("expected")
    _require(isinstance(expected, dict), path, case_id, "缺 expected")
    expected_turns_raw = expected.get("turns")
    _require(isinstance(expected_turns_raw, list), path, case_id, "缺 expected.turns")
    final_raw = expected.get("final_state")
    _require(isinstance(final_raw, dict), path, case_id, "缺 expected.final_state")
    for key in ("new_cases", "new_appointments"):
        _require(_is_int(final_raw.get(key)), path, case_id, f"final_state.{key} 必须是整数")
    _require(
        len(expected_turns_raw) == len(input_turns),
        path,
        case_id,
        f"expected.turns 有 {len(expected_turns_raw)} 项，input_turns 有 {len(input_turns)} 项",
    )
    expectations = [
        _parse_expectation(item, path, case_id, index)
        for index, item in enumerate(expected_turns_raw, start=1)
    ]
    return EvalCase(
        case_id=case_id,
        title=str(raw.get("title", "")),
        setup=Setup(
            actor_id=setup_raw["actor_id"],
            selected_vehicle=setup_raw.get("selected_vehicle"),
            now=setup_raw.get("now"),
            fixture_variant=setup_raw.get("fixture_variant"),
        ),
        input_turns=input_turns,
        expected_turns=expectations,
        final_state=FinalState(final_raw["new_cases"], final_raw["new_appointments"]),
    )


def load_dataset(path: Path | str, case_ids: list[str] | None = None) -> Dataset:
    path = Path(path)
    raw = _read_json(path, "数据集")
    _require(isinstance(raw, dict), path, None, "顶层必须是对象")
    _require(isinstance(raw.get("dataset_id"), str), path, None, "缺 dataset_id")
    _require(isinstance(raw.get("default_clock"), str), path, None, "缺 default_clock")
    _require(isinstance(raw.get("cases"), list), path, None, "缺 cases 列表")
    expectations = raw.get("global_expectations", {})
    _require(isinstance(expectations, dict), path, None, "global_expectations 必须是对象")
    telemetry_max = expectations.get("telemetry_fetch_attempts_per_turn_max", DEFAULT_TELEMETRY_MAX)
    _require(
        _is_int(telemetry_max),
        path,
        None,
        "global_expectations.telemetry_fetch_attempts_per_turn_max 必须是整数",
    )
    core: list[EvalCase] = []
    for item in raw["cases"]:
        _require(isinstance(item, dict), path, None, "cases 的每一项必须是对象")
        if item.get("suite") == CORE_SUITE:
            core.append(_parse_case(item, path))
    if case_ids is not None:
        core_ids = {case.case_id for case in core}
        unknown = [cid for cid in dict.fromkeys(case_ids) if cid not in core_ids]
        if unknown:
            raise DatasetError("未知的用例编号（不在核心用例中）：" + "、".join(unknown))
        wanted = set(case_ids)
        core = [case for case in core if case.case_id in wanted]
    if not core:
        raise DatasetError("没有选中任何用例（数据集中没有 suite 为 CORE 的用例，或 --cases 为空）")
    return Dataset(
        dataset_id=raw["dataset_id"],
        default_clock=raw["default_clock"],
        telemetry_fetch_attempts_per_turn_max=telemetry_max,
        cases=core,
    )


def load_fixtures(path: Path | str) -> Fixtures:
    path = Path(path)
    raw = _read_json(path, "业务样本")
    if not isinstance(raw, dict):
        raise DatasetError(f"业务样本文件 {path} 顶层必须是对象")
    for key in ("actors", "vehicles", "stores"):
        if not isinstance(raw.get(key), list):
            raise DatasetError(f"业务样本文件 {path} 缺 {key}")
    fixtures = Fixtures()

    def add(tenant: Any, *identifiers: Any) -> None:
        if not isinstance(tenant, str):
            return
        bucket = fixtures.identifiers_by_tenant.setdefault(tenant, set())
        bucket.update(i for i in identifiers if isinstance(i, str) and i)

    for actor in raw["actors"]:
        if isinstance(actor, dict) and isinstance(actor.get("id"), str):
            if isinstance(actor.get("tenant"), str):
                fixtures.actor_tenants[actor["id"]] = actor["tenant"]
            add(actor.get("tenant"), actor["id"])
    for vehicle in raw["vehicles"]:
        if isinstance(vehicle, dict):
            add(vehicle.get("tenant"), vehicle.get("vehicle_ref"))
    for store in raw["stores"]:
        if isinstance(store, dict):
            add(store.get("tenant"), store.get("store_id"), store.get("name"))
    return fixtures
