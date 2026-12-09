"""发给模型和 Guardrails 的文本脱敏，以及救援区县提取。

实现：NFR3.1、BR1.5（先经 U1 mask_text，再把区县之后的路名、门牌、地标截断为
“[位置已截断]”）、BR5.3（区县由代码从原话中用 U1 mask_location 提取，不交给模型）。
先按行政区划名称串截断其后的整段位置，再按关键词补充截断；工单入参始终只用 extract_district 的结果。
"""

from __future__ import annotations

import re

from autocs_rules import mask_location, mask_text
from autocs_rules.privacy import HIDDEN

TRUNCATED = "[位置已截断]"

# 区县之后紧跟的道路、门牌、地标片段；“小区”“景区”“园区”中的“区”不算区县。
_DETAIL_RE = re.compile(
    r"(?<=[^小景园治][区县旗])"
    r"[\u4e00-\u9fffA-Za-z0-9]{0,10}?"
    r"(?:服务区|高速|大道|路|街|道|巷|弄|号|村|桥|口)"
    r"(?:边上|旁边|附近|对面|路段|出口|入口|边|旁)?"
)
# 省市区县乡镇街道名称串；其后到逗号、句号或结尾的内容视为街道以下位置（NFR3.1）。
_ADMIN_RE = re.compile(
    r"((?:[\u4e00-\u9fff]{1,6}?(?:省|市|(?<![小景园治])区|县|镇|乡|街道))+)"
    r"([^，。,.;；！!？?\n]+)"
)
_CLAUSE_SPLIT_RE = re.compile(r"[，。,.;；！!？?\s]+")
_FILLER_RE = re.compile(
    r"^(?:(?:我们|我|现在|目前|刚刚|车子|车|人)?(?:正)?(?:在|位于|停在|到了|到|是))+"
)
_PREFIX_RE = re.compile(r"^(?:位置|地址|定位)(?:是|在)?")
_COUNTY_CHARS = "区县旗"
_NON_DISTRICT_PREFIXES = "小景园治"


def mask_for_model(text: str) -> str:
    """先脱敏 VIN、手机号，再截断区县以下位置（NFR3.1）。"""
    cut = _ADMIN_RE.sub(lambda m: m.group(1) + TRUNCATED, mask_text(text))
    return _DETAIL_RE.sub(TRUNCATED, cut)


def extract_district(text: str) -> str | None:
    """从原话中提取区县级位置，例如“上海市浦东新区”；提取不到区县时返回 None（BR5.3）。"""
    for clause in _CLAUSE_SPLIT_RE.split(text):
        if not _has_county(clause):
            continue
        located = mask_location(clause)
        if located == HIDDEN or located[-1] not in _COUNTY_CHARS:
            continue
        cleaned = _PREFIX_RE.sub("", _FILLER_RE.sub("", located))
        if len(cleaned) >= 3:
            return cleaned
    return None


def _has_county(clause: str) -> bool:
    for index, char in enumerate(clause):
        if char not in _COUNTY_CHARS:
            continue
        if char == "区" and index > 0 and clause[index - 1] in _NON_DISTRICT_PREFIXES:
            continue
        return True
    return False
