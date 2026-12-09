"""两道安全红线检查（SafetyGuard）。

实现：BR4.1（第一道：归一化文本匹配红线词典，多码命中按 symptom_risk.RED 顺序取第一个）、
BR4.2（否定词不撤销命中；词条的排除短语如“打不着火”先去掉再匹配，见 Loop-back 1）、
BR4.3（第二道：按槽位判定）、BR4.4（命中后输出固定的中断结果）、
BR4.5（红色等级答复的禁用表述清单）；NFR1.1 至 NFR1.4。
"""

from __future__ import annotations

import unicodedata

from autocs_rules.models import (
    LexiconEntry,
    RedLineLexicon,
    RuleSet,
    SafetySlots,
    SafetyVerdict,
)

OTHER_SYMPTOM = "OTHER"
_EXCLUDE_SEPARATOR = "|"
REDLINE_CITATION = "TRI-01"

# BR4.5：红色等级答复中禁止出现的表述，供 U4 检查答复。
FORBIDDEN_RED_PHRASES: tuple[str, ...] = (
    "可以继续开",
    "慢慢开",
    "开到服务区",
    "开到 4S 店",
    "开回家",
    "问题不大",
)


def normalize(text: str) -> str:
    """全角转半角（NFKC）、删除空白和标点、转小写。"""
    folded = unicodedata.normalize("NFKC", text)
    kept = (
        char
        for char in folded
        if not unicodedata.category(char).startswith(("P", "Z", "C")) and not char.isspace()
    )
    return "".join(kept).lower()


def _strip_excluded(text: str, exclude_terms: tuple[str, ...]) -> str:
    """把排除短语替换为分隔符；text 已归一化，排除短语也先归一化，长的先替换。

    用分隔符而不是直接删除，避免前后文字拼接成新的词条。词典中的词条都不含分隔符，
    所以分隔符不会与任何词条重合。排除短语只放否定式（例如“打不着火”），
    不放“点着火”这类本身可能表示起火的说法（Loop-back 1 评审意见）。
    """
    for term in sorted((normalize(t) for t in exclude_terms), key=len, reverse=True):
        if term:
            text = text.replace(term, _EXCLUDE_SEPARATOR)
    return text


def _entry_hits(text: str, entry: LexiconEntry) -> bool:
    text = _strip_excluded(text, entry.exclude_terms)
    if any(normalize(term) in text for term in entry.any_terms):
        return True
    if not entry.all_of_groups:
        return False
    return all(any(normalize(term) in text for term in group) for group in entry.all_of_groups)


def _match_lexicon(text: str, rules: RuleSet, lexicon: RedLineLexicon) -> str | None:
    normalized = normalize(text)
    hit_codes = {
        entry.symptom_code for entry in lexicon.entries if _entry_hits(normalized, entry)
    }
    for code in rules.symptom_risk["RED"]:
        if code in hit_codes:
            return code
    return None


def _hit(code: str, pass_name: str, rules: RuleSet, lexicon: RedLineLexicon) -> SafetyVerdict:
    return SafetyVerdict.model_validate(
        {
            "hit": True,
            "pass": pass_name,
            "symptom_code": code,
            "risk_level": "RED",
            "safety_interrupt": True,
            "next_action": "ROADSIDE_OFFERED",
            "citations": (REDLINE_CITATION,),
            "rule_version": rules.version,
            "lexicon_version": lexicon.lexicon_version,
        }
    )


def _miss(rules: RuleSet, lexicon: RedLineLexicon) -> SafetyVerdict:
    return SafetyVerdict.model_validate(
        {
            "hit": False,
            "pass": "none",
            "safety_interrupt": False,
            "rule_version": rules.version,
            "lexicon_version": lexicon.lexicon_version,
        }
    )


def lexicon_check(text: str, rules: RuleSet, lexicon: RedLineLexicon) -> SafetyVerdict:
    """第一道检查：在调用任何模型之前，用红线词典匹配原始文本。

    否定表述（例如“没有冒烟”）不撤销命中：拿不准时按红线处理。
    """
    code = _match_lexicon(text, rules, lexicon)
    if code is None:
        return _miss(rules, lexicon)
    return _hit(code, "lexicon", rules, lexicon)


def _slot_symptom(slots: SafetySlots, rules: RuleSet, lexicon: RedLineLexicon) -> str | None:
    if slots.lamp_color == "red":
        entry = rules.lamp_entry(slots.lamp_icon) if slots.lamp_icon else None
        if entry is not None and entry.color == "red":
            return entry.symptom_code
        # 图标未知，或图标与红色不符：拿不准时按红线处理。
        return OTHER_SYMPTOM
    if slots.redline_suspected:
        matched = _match_lexicon(slots.symptom_text or "", rules, lexicon)
        return matched or OTHER_SYMPTOM
    return None


def slot_check(slots: SafetySlots, rules: RuleSet, lexicon: RedLineLexicon) -> SafetyVerdict:
    """第二道检查：按意图识别抽取的槽位判定红线。

    只在第一道未命中时调用；槽位只能增加命中，不撤销第一道检查的结果。
    """
    code = _slot_symptom(slots, rules, lexicon)
    if code is None:
        return _miss(rules, lexicon)
    return _hit(code, "slots", rules, lexicon)
