"""规则文件加载与校验（NFR2.6：任一文件缺失或格式错误时启动失败）。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .models import (
    DistrictEntry,
    GuardRuleSet,
    ReplyTemplate,
    ReplyType,
    RiskLevel,
    RuleSet,
    TriageVocabulary,
)

RED_LINE_FILE = "red_line_rules.json"
ICON_FILE = "icon_aliases.json"
GUARD_FILE = "guard_rules.json"
DISTRICT_FILE = "districts_shanghai.json"
TEMPLATE_FILE = "reply_templates.json"


class RuleConfigError(RuntimeError):
    """规则配置缺失或无效，进程不得带着部分规则运行。"""


@dataclass(frozen=True)
class LoadedRules:
    rules: RuleSet
    guard: GuardRuleSet
    districts: list[DistrictEntry]
    vocabulary: TriageVocabulary
    templates: dict[ReplyType, ReplyTemplate]
    disclaimer: str


def read_json(path: Path) -> Any:
    if not path.is_file():
        raise RuleConfigError(f"规则文件缺失：{path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuleConfigError(f"规则文件无法解析：{path}：{exc}") from exc


def _require(data: Any, key: str, path: Path) -> Any:
    if not isinstance(data, dict) or key not in data:
        raise RuleConfigError(f"规则文件 {path} 缺少字段 {key!r}")
    return data[key]


def _build_rule_set(business: dict, red_line: dict, icons: dict, paths: dict) -> RuleSet:
    try:
        return RuleSet(
            version=_require(business, "version", paths["business"]),
            timezone=business.get("timezone", "Asia/Shanghai"),
            symptom_risk=_require(business, "symptom_risk", paths["business"]),
            lamp_table=_require(business, "lamp_table", paths["business"]),
            red_line_rules=[
                {"max_gap": red_line.get("default_max_gap", 8), **rule}
                for rule in _require(red_line, "rules", paths["red_line"])
            ],
            icon_aliases=_require(icons, "aliases", paths["icons"]),
            battery_12v_low_below_v=_require(
                business, "battery_12v_low_below_v", paths["business"]
            ),
            tire_low_ratio_below=_require(business, "tire_low_ratio_below", paths["business"]),
            cache_ttl_minutes_inclusive=_require(
                business, "cache_ttl_minutes_inclusive", paths["business"]
            ),
            max_clarifying_turns=_require(business, "max_clarifying_turns", paths["business"]),
            roadside_queue=_require(business, "roadside_queue", paths["business"]),
            handoff_queue=_require(business, "handoff_queue", paths["business"]),
        )
    except ValidationError as exc:
        raise RuleConfigError(f"业务规则或红线规则格式错误：{exc}") from exc


def _check_rule_consistency(rules: RuleSet) -> None:
    known_codes = {code for codes in rules.symptom_risk.values() for code in codes}
    red_codes = set(rules.symptom_risk.get(RiskLevel.RED, []))
    for entry in rules.lamp_table:
        if entry.symptom_code not in known_codes:
            raise RuleConfigError(f"lamp_table 症状码不在 symptom_risk 中：{entry.symptom_code}")
    for rule in rules.red_line_rules:
        if rule.symptom_code not in red_codes:
            raise RuleConfigError(f"红线规则症状码不是 RED 等级：{rule.symptom_code}")
    for alias, lamp in rules.icon_aliases.items():
        if lamp not in rules.lamps:
            raise RuleConfigError(f"图标别名 {alias!r} 指向未知图标 {lamp}")
    missing = {RiskLevel.RED, RiskLevel.YELLOW, RiskLevel.GREEN} - set(rules.roadside_queue)
    if missing:
        raise RuleConfigError(f"roadside_queue 缺少等级：{sorted(missing)}")


def _build_guard(guard: dict, path: Path) -> GuardRuleSet:
    try:
        guard_rules = GuardRuleSet.model_validate(guard)
    except ValidationError as exc:
        raise RuleConfigError(f"拦截规则格式错误（{path}）：{exc}") from exc
    for rule in guard_rules.redaction_rules:
        try:
            re.compile(rule.pattern)
        except re.error as exc:
            raise RuleConfigError(f"脱敏规则正则无效（{rule.kind}）：{exc}") from exc
    return guard_rules


def _build_districts(data: dict, path: Path, expected_version: str) -> list[DistrictEntry]:
    if data.get("version") != expected_version:
        raise RuleConfigError(
            f"区划表版本 {data.get('version')!r} 与拦截规则要求的 {expected_version!r} 不一致"
        )
    try:
        entries = [DistrictEntry.model_validate(item) for item in _require(data, "entries", path)]
    except ValidationError as exc:
        raise RuleConfigError(f"区划表格式错误（{path}）：{exc}") from exc
    if len({entry.district_full for entry in entries}) != len(entries):
        raise RuleConfigError(f"区划表存在重复区县：{path}")
    return entries


def _build_vocabulary(red_line: dict, icons: dict, guard: dict, paths: dict) -> TriageVocabulary:
    keywords = _require(red_line, "triage_keywords", paths["red_line"])
    try:
        return TriageVocabulary(
            lamp_keywords=_require(icons, "lamp_keywords", paths["icons"]),
            color_words=_require(icons, "color_words", paths["icons"]),
            intent_keywords=_require(guard, "intent_keywords", paths["guard"]),
            intent_negations=_require(guard, "intent_negations", paths["guard"]),
            **keywords,
        )
    except (ValidationError, TypeError) as exc:
        raise RuleConfigError(f"识别词表格式错误：{exc}") from exc


def _build_templates(data: dict, path: Path) -> tuple[dict[ReplyType, ReplyTemplate], str]:
    try:
        templates = [
            ReplyTemplate.model_validate(item) for item in _require(data, "templates", path)
        ]
    except ValidationError as exc:
        raise RuleConfigError(f"回复模板格式错误（{path}）：{exc}") from exc
    by_type = {template.reply_type: template for template in templates}
    missing = set(ReplyType) - set(by_type)
    if missing:
        raise RuleConfigError(f"回复模板缺少类型：{sorted(m.value for m in missing)}")
    return by_type, str(_require(data, "disclaimer", path))


def load_rules(business_rules_path: Path, config_dir: Path) -> LoadedRules:
    """加载 业务规则.json 与 backend/config 下的规则文件，组装 RuleSet 与 GuardRuleSet。"""
    paths = {
        "business": business_rules_path,
        "red_line": config_dir / RED_LINE_FILE,
        "icons": config_dir / ICON_FILE,
        "guard": config_dir / GUARD_FILE,
        "districts": config_dir / DISTRICT_FILE,
        "templates": config_dir / TEMPLATE_FILE,
    }
    raw = {name: read_json(path) for name, path in paths.items()}
    rules = _build_rule_set(raw["business"], raw["red_line"], raw["icons"], paths)
    _check_rule_consistency(rules)
    guard = _build_guard(raw["guard"], paths["guard"])
    districts = _build_districts(raw["districts"], paths["districts"], guard.district_table_version)
    vocabulary = _build_vocabulary(raw["red_line"], raw["icons"], raw["guard"], paths)
    templates, disclaimer = _build_templates(raw["templates"], paths["templates"])
    return LoadedRules(rules, guard, districts, vocabulary, templates, disclaimer)
