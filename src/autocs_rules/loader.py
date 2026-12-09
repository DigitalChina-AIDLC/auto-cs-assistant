"""规则与红线词典的加载和校验。

实现：BR1.1（文件缺失、JSON 无法解析、缺字段、症状码跨等级、词典未覆盖全部 RED 症状码时
抛出 RulesLoadError，不以默认值继续运行）；NFR1.1、NFR8.2。
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from pydantic import ValidationError

from autocs_rules.models import RedLineLexicon, RuleSet

_RULES_FILE = "business_rules.json"
_LEXICON_FILE = "redline_lexicon.json"


class RulesLoadError(RuntimeError):
    """规则或词典文件无法加载或校验失败；属于致命错误，进程不应继续启动。"""


def _read_json(path: str | Path | None, default_name: str) -> object:
    try:
        if path is None:
            text = (
                resources.files("autocs_rules")
                .joinpath("data", default_name)
                .read_text(encoding="utf-8")
            )
        else:
            text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise RulesLoadError(f"无法读取规则文件 {path or default_name}：{exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RulesLoadError(f"规则文件 {path or default_name} 不是合法 JSON：{exc}") from exc


def load_rules(path: str | Path | None = None) -> RuleSet:
    """加载 RuleSet；path 为 None 时读取包内 data/business_rules.json。"""
    raw = _read_json(path, _RULES_FILE)
    try:
        return RuleSet.model_validate(raw)
    except ValidationError as exc:
        raise RulesLoadError(f"业务规则校验失败：{exc}") from exc


def load_lexicon(path: str | Path | None = None, *, rules: RuleSet | None = None) -> RedLineLexicon:
    """加载红线词典并校验它覆盖 rules 中全部 RED 症状码。

    path 为 None 时读取包内 data/redline_lexicon.json；rules 为 None 时加载包内默认规则。
    """
    raw = _read_json(path, _LEXICON_FILE)
    try:
        lexicon = RedLineLexicon.model_validate(raw)
    except ValidationError as exc:
        raise RulesLoadError(f"红线词典校验失败：{exc}") from exc
    rule_set = rules if rules is not None else load_rules()
    _check_coverage(lexicon, rule_set)
    return lexicon


def _check_coverage(lexicon: RedLineLexicon, rules: RuleSet) -> None:
    red_codes = set(rules.symptom_risk["RED"])
    entry_codes = {entry.symptom_code for entry in lexicon.entries}
    outside = sorted(entry_codes - red_codes)
    if outside:
        raise RulesLoadError(f"红线词典含有不属于 RED 的症状码：{', '.join(outside)}")
    missing = sorted(red_codes - entry_codes)
    if missing:
        raise RulesLoadError(f"红线词典未覆盖 RED 症状码：{', '.join(missing)}")
