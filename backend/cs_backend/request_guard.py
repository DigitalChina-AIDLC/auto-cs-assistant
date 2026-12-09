"""输入把关：脱敏、区县提取、隐私 / 坐席代约 / 服务边界拦截（BR2.4、BR4.2、BR5.3、BR5.4、NFR3.4）。

所有判定都是纯函数，规则来自 guard_rules.json 与 districts_shanghai.json。
"""

from __future__ import annotations

import re

from .models import DistrictEntry, GuardRuleSet, Intent, KeywordRule, Role, TriageVocabulary

PRIVATE_FIELDS = "PRIVATE_FIELDS"
ROLE_DENIED = "ROLE_DENIED"
SERVICE_BOUNDARY = "SERVICE_BOUNDARY"

VEHICLE_REF_PATTERN = re.compile(r"(?<![A-Za-z0-9])V-[A-Z]\d{2}(?![0-9])", re.IGNORECASE)
PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
VIN_PATTERN = re.compile(r"(?<![A-Za-z0-9])[A-HJ-NPR-Za-hj-npr-z0-9]{17}(?![A-Za-z0-9])")
STREET_KIND = "street_or_landmark"
# 否定词须紧挨意图词，或两者之间只隔这些动词或助词（如"不要给我叫救援""别转人工客服"）；
# 隔着其他词（"别废话转人工""不要再问我转人工"）或"了"、标点（"不用了，帮我转人工"）时仍算要求。
NEGATION_FILLERS = ("帮我", "给我", "替我", "帮忙", "帮", "给", "叫", "再", "转", "找", "请", "个")
NEGATION_FILLER_MAX = 3
NEGATION_FILLER = (
    "(?:"
    + "|".join(re.escape(w) for w in NEGATION_FILLERS)
    + "){0,"
    + str(NEGATION_FILLER_MAX)
    + "}"
)
# "特别""区别"等词里的"别"不是否定。
NEGATION_LOOKBEHIND = r"(?<![特区分类级个])"


def normalize(text: str) -> str:
    """去掉空白并转大写，用于关键词匹配。"""
    return re.sub(r"\s+", "", text).upper()


def _matches(rule: KeywordRule, normalized: str) -> bool:
    return all(any(normalize(word) in normalized for word in group) for group in rule.all_groups)


def find_vehicle_ref(text: str) -> str | None:
    """消息中点名的车辆引用（形如 V-A03）。"""
    match = VEHICLE_REF_PATTERN.search(text)
    return match.group(0).upper() if match else None


def mask_output(text: str) -> str:
    """回复、trace 与日志写出前的脱敏：手机号去掉，VIN 只留后 4 位（BR5.3、NFR3.3）。"""
    text = PHONE_PATTERN.sub("[手机号]", text)
    return VIN_PATTERN.sub(lambda m: "****" + m.group(0)[-4:], text)


class RequestGuard:
    def __init__(
        self, guard: GuardRuleSet, districts: list[DistrictEntry], vocabulary: TriageVocabulary
    ) -> None:
        self._guard = guard
        self._vocabulary = vocabulary
        negations = sorted(
            (normalize(w) for w in vocabulary.intent_negations), key=len, reverse=True
        )
        self._negation = re.compile(
            NEGATION_LOOKBEHIND
            + "(?:"
            + "|".join(re.escape(w) for w in negations)
            + ")"
            + NEGATION_FILLER
            + "$"
        )
        self._negation_window = (
            max(len(w) for w in negations)
            + NEGATION_FILLER_MAX * max(len(w) for w in NEGATION_FILLERS)
            + 1
        )
        self._aliases = sorted(
            ((alias, entry.district_full) for entry in districts for alias in entry.aliases),
            key=lambda item: -len(item[0]),
        )
        self._global = [
            (re.compile(rule.pattern), rule.replacement)
            for rule in guard.redaction_rules
            if rule.kind != STREET_KIND
        ]
        self._street = [
            (re.compile(rule.pattern), rule.replacement)
            for rule in guard.redaction_rules
            if rule.kind == STREET_KIND
        ]

    @property
    def version(self) -> str:
        return self._guard.version

    def _district_spans(self, text: str) -> list[tuple[int, int, str]]:
        spans: list[tuple[int, int, str]] = []
        index = 0
        while index < len(text):
            for alias, full in self._aliases:
                if text.startswith(alias, index):
                    spans.append((index, index + len(alias), full))
                    index += len(alias)
                    break
            else:
                index += 1
        return spans

    def extract_district(self, text: str) -> str | None:
        """按区划表提取区县并补全为全称（如 浦东 → 上海市浦东新区）。"""
        spans = self._district_spans(text)
        return spans[0][2] if spans else None

    def redact(self, text: str) -> str:
        """给模型用的文本：去掉手机号、17 位 VIN、街道 / 门牌 / 地标，保留区县。"""
        for pattern, replacement in self._global:
            text = pattern.sub(replacement, text)
        pieces: list[str] = []
        cursor = 0
        for start, end, _ in self._district_spans(text):
            pieces.append(self._redact_street(text[cursor:start]))
            pieces.append(text[start:end])
            cursor = end
        pieces.append(self._redact_street(text[cursor:]))
        return "".join(pieces)

    def _redact_street(self, segment: str) -> str:
        for pattern, replacement in self._street:
            segment = pattern.sub(replacement, segment)
        return segment

    def check(self, text: str, role: Role) -> str | None:
        """依次判隐私字段、坐席代约、服务边界；命中返回 reason，否则 None。"""
        normalized = normalize(text)
        if any(_matches(rule, normalized) for rule in self._guard.private_field_rules):
            return PRIVATE_FIELDS
        for rule in self._guard.role_denied_rules:
            if rule.role == role and _matches(rule, normalized):
                return ROLE_DENIED
        if any(_matches(rule, normalized) for rule in self._guard.service_boundary_rules):
            return SERVICE_BOUNDARY
        return None

    def _intent_hits(self, normalized: str, intent: Intent) -> list[bool]:
        """意图词在消息中的每次出现，按是否被否定返回（True 表示被否定）。"""
        hits: list[bool] = []
        for word in self._vocabulary.intent_keywords.get(intent, []):
            target = normalize(word)
            start = normalized.find(target)
            while start >= 0:
                window = normalized[max(0, start - self._negation_window) : start]
                hits.append(bool(self._negation.search(window)))
                start = normalized.find(target, start + 1)
        return hits

    def detect_intent(self, text: str) -> Intent | None:
        """转人工与救援意图的关键词识别（BR4.1：只有明确要求才登记）。

        紧邻意图词的否定前缀（如"不需要救援""不用转人工"）不算要求。
        """
        normalized = normalize(text)
        for intent in (Intent.HANDOFF, Intent.ROADSIDE):
            if any(not negated for negated in self._intent_hits(normalized, intent)):
                return intent
        return None

    def negated_intents(self, text: str) -> set[Intent]:
        """消息里只以否定形式出现的意图；编排器据此忽略模型给出的同一意图。"""
        normalized = normalize(text)
        negated: set[Intent] = set()
        for intent in (Intent.HANDOFF, Intent.ROADSIDE):
            hits = self._intent_hits(normalized, intent)
            if hits and all(hits):
                negated.add(intent)
        return negated
