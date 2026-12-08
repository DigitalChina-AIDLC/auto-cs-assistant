"""NFR2.1：相同输入、相同规则和词典版本下，判定结果完全一致。"""

from datetime import datetime, timedelta, timezone

from autocs_rules.models import RedLineLexicon, RuleSet, SafetySlots, TelemetryEvidence
from autocs_rules.privacy import mask_text
from autocs_rules.safety import lexicon_check, slot_check
from autocs_rules.triage import triage


def test_same_input_three_runs_same_result(rules: RuleSet, lexicon: RedLineLexicon) -> None:
    slots = SafetySlots(topic="no_start", no_start_branch="unknown", lamp_color="yellow")
    vehicle = {"powertrain": "ICE", "telemetry_consent": True, "recommended_tire_bar": 2.3}
    evidence = TelemetryEvidence(
        source="cache",
        battery_12v_v=11.1,
        fetched_at=datetime(2026, 12, 3, 8, 28, tzinfo=timezone(timedelta(hours=8))),
    )

    def run_once() -> str:
        parts = [
            lexicon_check("刹车感觉特别软，要踩到底", rules, lexicon).model_dump_json(),
            slot_check(slots, rules, lexicon).model_dump_json(),
            triage(slots, vehicle, evidence, 1, rules, "t1").model_dump_json(),
            mask_text("回电 13812345678，车架号 LSVAB2BM5KN125678"),
        ]
        return "|".join(parts)

    results = {run_once() for _ in range(3)}
    assert len(results) == 1
