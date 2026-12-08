"""三个核心工具的定义与入参校验。

实现：BR1.2（按 MCP工具定义.json 的 inputSchema 校验必填、额外字段、类型、枚举和 minLength，
不满足时返回 INVALID_ARGUMENT）、BR1.3（只定义 get_vehicle、get_vehicle_status、open_case）。
对应 FR9.1。常量内容与资料 03-实现资料/MCP工具定义.json 一致，由 test_models.py 对照。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from autocs_tools.models import ToolFailure

_VEHICLE_REF: Final[dict[str, Any]] = {
    "type": "string",
    "minLength": 1,
    "description": "当前车辆引用，例如 V-A01。",
}
_READ_ONLY_ANNOTATIONS: Final[dict[str, bool]] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
SYMPTOM_CODES: Final[tuple[str, ...]] = (
    "SMOKE_FIRE",
    "BRAKE_SOFT",
    "OIL_PRESSURE_RED",
    "COOLANT_TEMP_RED",
    "HV_BATTERY_RED",
    "STEERING_FAILURE",
    "ACCIDENT_INJURY",
    "NO_START_LOW_12V",
    "NO_START_KEY_NOT_DETECTED",
    "NO_READY_BEV",
    "MIL_YELLOW",
    "TPMS_LOW",
    "ABS_ESP_YELLOW",
    "AIRBAG_YELLOW",
    "CHARGING_FAILURE",
    "MAINTENANCE_REMINDER",
    "INFO_LAMP",
    "OTHER",
)

TOOL_DEFINITIONS: Final[tuple[dict[str, Any], ...]] = (
    {
        "name": "get_vehicle",
        "description": (
            "按登录态授权读取车辆档案：车型、年款、动力类型、脱敏 VIN、保修状态与上次保养。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"vehicle_ref": dict(_VEHICLE_REF)},
            "required": ["vehicle_ref"],
            "additionalProperties": False,
        },
        "annotations": dict(_READ_ONLY_ANNOTATIONS),
    },
    {
        "name": "get_vehicle_status",
        "description": "读取已授权车辆的 T-Box 车况快照。返回抓取时刻、来源及可用性。",
        "inputSchema": {
            "type": "object",
            "properties": {"vehicle_ref": dict(_VEHICLE_REF)},
            "required": ["vehicle_ref"],
            "additionalProperties": False,
        },
        "annotations": dict(_READ_ONLY_ANNOTATIONS),
    },
    {
        "name": "open_case",
        "description": (
            "按车辆和类别复用或创建未关闭的转人工或救援工单，救援队列由服务端按症状风险分派。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vehicle_ref": dict(_VEHICLE_REF),
                "category": {"enum": ["handoff", "roadside"]},
                "symptom_code": {"enum": list(SYMPTOM_CODES)},
                "location_district": {
                    "type": "string",
                    "minLength": 1,
                    "description": "区县级位置，例如 上海市浦东新区。",
                },
                "steps_tried": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["vehicle_ref", "category"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
)

TOOL_SCHEMAS: Final[dict[str, dict[str, Any]]] = {
    tool["name"]: tool["inputSchema"] for tool in TOOL_DEFINITIONS
}
TOOL_NAMES: Final[frozenset[str]] = frozenset(TOOL_SCHEMAS)


def _invalid(message: str) -> ToolFailure:
    return ToolFailure("INVALID_ARGUMENT", message)


def _check_value(name: str, spec: Mapping[str, Any], value: object) -> None:
    """按单个属性的 schema 校验取值；错误消息只写字段名，不回显取值。"""
    if "enum" in spec and value not in spec["enum"]:
        raise _invalid(f"字段 {name} 的取值不在允许范围内")
    expected = spec.get("type")
    if expected == "string":
        if not isinstance(value, str):
            raise _invalid(f"字段 {name} 必须是字符串")
        if len(value) < int(spec.get("minLength", 0)):
            raise _invalid(f"字段 {name} 不能为空")
    elif expected == "array":
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise _invalid(f"字段 {name} 必须是字符串数组")


def validate_args(tool: str, args: object) -> dict[str, Any]:
    """校验 tool 的入参并返回副本；工具未注册或入参不合法时抛出 INVALID_ARGUMENT。"""
    schema = TOOL_SCHEMAS.get(tool)
    if schema is None:
        raise _invalid(f"未注册的工具：{tool}")
    if not isinstance(args, Mapping):
        raise _invalid("入参必须是对象")
    properties: Mapping[str, Mapping[str, Any]] = schema["properties"]
    extra = sorted(str(key) for key in args if key not in properties)
    if extra:
        raise _invalid(f"不允许的字段：{', '.join(extra)}")
    missing = [name for name in schema["required"] if name not in args]
    if missing:
        raise _invalid(f"缺少必填字段：{', '.join(missing)}")
    for name, value in args.items():
        _check_value(str(name), properties[str(name)], value)
    return dict(args)
