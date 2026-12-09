"""安全与分诊规则引擎（BR1.1 至 BR1.7、BR3.2、BR3.3、BR4.3；ADR-002 纯函数）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .models import (
    WHEELS,
    DataSource,
    RedLineRule,
    RiskLevel,
    Route,
    RuleSet,
    TelemetrySnapshot,
    TriageVocabulary,
    Vehicle,
    higher_risk,
)
from .request_guard import SERVICE_BOUNDARY, normalize

COLOR_RISK = {"red": RiskLevel.RED, "yellow": RiskLevel.YELLOW, "green": RiskLevel.GREEN}
NO_START_CODES = {"NO_START_LOW_12V", "NO_START_KEY_NOT_DETECTED", "NO_READY_BEV"}
LAMP_CODES = {
    "MIL_YELLOW",
    "ABS_ESP_YELLOW",
    "AIRBAG_YELLOW",
    "TPMS_LOW",
    "MAINTENANCE_REMINDER",
    "INFO_LAMP",
}
APPOINTMENT_LAMP_CODES = {"MIL_YELLOW", "ABS_ESP_YELLOW", "AIRBAG_YELLOW", "TPMS_LOW"}
ROADSIDE_OFFERED = "ROADSIDE_OFFERED"
APPOINTMENT_OFFERED = "APPOINTMENT_OFFERED"

LAMP_CODED = "coded"
LAMP_RED_UNKNOWN = "red_unknown"
LAMP_UNCODABLE = "uncodable"


@dataclass(frozen=True)
class LampDecision:
    kind: str
    symptom_code: str | None = None
    risk_level: RiskLevel | None = None
    color_upgraded: bool = False


@dataclass(frozen=True)
class SnapshotFindings:
    symptom_code: str | None
    risk_level: RiskLevel | None
    low_tire: str | None
    battery_low: bool


def _occurrences(text: str, word: str) -> list[tuple[int, int]]:
    spans, start = [], text.find(word)
    while start != -1:
        spans.append((start, start + len(word)))
        start = text.find(word, start + 1)
    return spans


def _gap(a: tuple[int, int], b: tuple[int, int]) -> int:
    if a[1] <= b[0]:
        return b[0] - a[1]
    if b[1] <= a[0]:
        return a[0] - b[1]
    return 0


class SafetyTriage:
    def __init__(self, rules: RuleSet, vocabulary: TriageVocabulary) -> None:
        self._rules = rules
        self._vocabulary = vocabulary
        self._aliases = sorted(rules.icon_aliases.items(), key=lambda item: -len(item[0]))

    @property
    def rules(self) -> RuleSet:
        return self._rules

    # BR1.1 红线文本规则
    def match_red_line(self, text: str) -> str | None:
        for rule in self._rules.red_line_rules:
            if self._rule_hits(rule, text):
                return rule.symptom_code
        return None

    @staticmethod
    def _state_spans(rule: RedLineRule, text: str) -> list[tuple[int, int]]:
        excluded = [span for word in rule.excludes for span in _occurrences(text, word)]
        spans = []
        for state in rule.states:
            for span in _occurrences(text, state):
                inside = any(ex[0] <= span[0] and span[1] <= ex[1] for ex in excluded)
                if not inside:
                    spans.append(span)
        return spans

    def _rule_hits(self, rule: RedLineRule, text: str) -> bool:
        states = self._state_spans(rule, text)
        if not states:
            return False
        if not rule.subjects:
            return True
        subjects = [span for word in rule.subjects for span in _occurrences(text, word)]
        return any(_gap(s, t) <= rule.max_gap for s in subjects for t in states)

    # BR1.3、BR1.4 灯况
    def mentions_lamp(self, text: str) -> bool:
        return any(word in text for word in self._vocabulary.lamp_keywords)

    def match_icon(self, text: str) -> str | None:
        normalized = normalize(text)
        for alias, lamp in self._aliases:
            if normalize(alias) in normalized:
                return lamp
        return None

    def detect_color(self, text: str) -> str | None:
        """车主说的颜色；同时出现多种颜色时取风险最高者。"""
        found = [
            color
            for color, words in self._vocabulary.color_words.items()
            if any(word in text for word in words)
        ]
        best: RiskLevel | None = None
        best_color = None
        for color in found:
            risk = COLOR_RISK.get(color)
            if risk is not None and higher_risk(best, risk) != best:
                best, best_color = risk, color
        return best_color

    def classify_lamp(self, icon: str | None, color: str | None) -> LampDecision:
        if icon in self._rules.lamps:
            entry = next(e for e in self._rules.lamp_table if e.lamp == icon)
            table_risk = self._rules.risk_of(entry.symptom_code)
            stated = COLOR_RISK.get(color or "")
            risk = higher_risk(table_risk, stated)
            return LampDecision(LAMP_CODED, entry.symptom_code, risk, risk != table_risk)
        if color == "red":
            return LampDecision(LAMP_RED_UNKNOWN, None, RiskLevel.RED)
        return LampDecision(LAMP_UNCODABLE)

    # BR1.6 症状码校验
    def validate_symptom(self, code: str | None) -> tuple[str | None, RiskLevel | None]:
        risk = self._rules.risk_of(code)
        return (code, risk) if risk is not None else (None, None)

    # BR3.1、BR3.2 车况
    def is_no_start(self, text: str) -> bool:
        normalized = normalize(text)
        return any(normalize(word) in normalized for word in self._vocabulary.no_start)

    def is_battery_query(self, text: str) -> bool:
        normalized = normalize(text)
        return any(normalize(word) in normalized for word in self._vocabulary.battery)

    def needs_telemetry(self, text: str, symptom_code: str | None, lamp_related: bool) -> bool:
        """问题类别属于启动、电瓶、胎压、故障灯（或直接问车况）时需要读取车况。"""
        normalized = normalize(text)
        topics = self._vocabulary.tire + self._vocabulary.status
        return (
            lamp_related
            or self.is_no_start(text)
            or self.is_battery_query(text)
            or any(normalize(word) in normalized for word in topics)
            or symptom_code in NO_START_CODES
            or symptom_code in LAMP_CODES
        )

    def low_tire(self, snapshot: TelemetrySnapshot, vehicle: Vehicle) -> str | None:
        if not snapshot.tire_bar:
            return None
        threshold = vehicle.recommended_tire_bar * self._rules.tire_low_ratio_below
        for wheel in WHEELS:
            bar = snapshot.tire_bar.get(wheel)
            if bar is not None and bar < threshold:
                return wheel
        return None

    def evaluate_snapshot(
        self,
        snapshot: TelemetrySnapshot,
        vehicle: Vehicle,
        *,
        no_start: bool,
        voltage_only: bool,
    ) -> SnapshotFindings:
        battery = snapshot.battery_12v_v
        battery_low = battery is not None and battery < self._rules.battery_12v_low_below_v
        wheel = self.low_tire(snapshot, vehicle)
        if voltage_only:
            return SnapshotFindings(None, None, wheel, battery_low)
        if no_start and battery_low:
            return SnapshotFindings("NO_START_LOW_12V", RiskLevel.YELLOW, wheel, battery_low)
        if wheel is not None:
            return SnapshotFindings("TPMS_LOW", self._rules.risk_of("TPMS_LOW"), wheel, battery_low)
        return SnapshotFindings(None, None, None, battery_low)

    # BR3.3 缓存时效（15 分钟含边界）
    def classify_cache(self, now: datetime, fetched_at: datetime) -> DataSource:
        age = now - fetched_at
        if age <= timedelta(minutes=self._rules.cache_ttl_minutes_inclusive):
            return DataSource.CACHE
        return DataSource.HISTORICAL

    # BR4.3 救援队列
    def roadside_queue(self, risk: RiskLevel | None):
        return self._rules.roadside_queue[risk or RiskLevel.YELLOW]

    # BR1.7 next_action
    @staticmethod
    def next_action(
        *,
        safety_interrupt: bool,
        reason: str | None,
        risk_level: RiskLevel | None,
        symptom_code: str | None,
        route: Route,
    ) -> str | None:
        if safety_interrupt:
            return ROADSIDE_OFFERED
        if reason == SERVICE_BOUNDARY:
            return APPOINTMENT_OFFERED
        if (
            risk_level == RiskLevel.YELLOW
            and symptom_code in APPOINTMENT_LAMP_CODES
            and route == Route.TRIAGE
        ):
            return APPOINTMENT_OFFERED
        return None
