"""基线表、脱敏 trace 与写后扫描。

实现：BR4.3（基线表字段：执行数、全通过数、失败用例及首个失败字段、不稳定用例、首答时长
P50 和 P95、全局断言合计，数据集编号和哈希、规则版本、词典版本、模型标识、温度、提示词版本、
Guardrail 版本、运行模式）、BR4.4（失败用例的脱敏 trace，文件名带用例编号和重跑序号；写入
输出目录的所有文本先经统一脱敏函数）、BR3.5（judge_criteria 原句只进“待人工判定”）、BR4.5
（退出码）、NFR1.1（红线召回和禁用短语栏）、NFR3.1（写后独立扫描，命中时删除文件）、
NFR3.2（输出目录不含数据集副本）、NFR7.1、NFR8.2（离线说明、降级标注）。对应 FR11.1。
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from autocs_evaluator.ids import trace_file_name
from autocs_evaluator.masking import location_fragments, mask_json, scan_output_dir
from autocs_evaluator.models import CaseRun, EvaluationRun

OFFLINE_NOTE = "离线模式结果只验证确定性字段，不代表真实模型的表现；不作为真实模型的验收结论。"
LIVE_NOTE = "在线模式：工具和检索为进程内实现，只有模型推理和 Guardrails 访问 AWS。"
STUB_LABEL = "规则化桩（stub）"


class OutputError(Exception):
    """写输出目录失败，或写后扫描发现未脱敏内容（退出码 2）。只带错误码和文件名。"""

    def __init__(self, code: str, files: tuple[str, ...] = ()) -> None:
        self.code = code
        self.files = files
        super().__init__(code if not files else f"{code} files={','.join(files)}")


def exit_code_for(run: EvaluationRun) -> int:
    """BR4.5、NFR8.2：全部通过且没有不稳定或降级时为 0，否则为 1。"""
    summary = run.summary
    clean = (
        summary.passed == summary.executed
        and not summary.failed_cases
        and not summary.unstable_cases
        and summary.degraded_turns == 0
    )
    return 0 if clean else 1


def _case_label(group: list[CaseRun], unstable: bool) -> str:
    if any(run.error for run in group):
        return "运行错误"
    if not all(run.passed for run in group):
        return "失败"
    return "不稳定" if unstable else "通过"


def _group(run: EvaluationRun) -> dict[str, list[CaseRun]]:
    groups: dict[str, list[CaseRun]] = {case_id: [] for case_id in run.case_titles}
    for case_run in run.case_runs:
        groups.setdefault(case_run.case_id, []).append(case_run)
    return groups


def _turn_dict(turn: Any) -> dict[str, Any]:
    return {
        "turn_index": turn.turn_index,
        "input_text": turn.input_text,
        "status": turn.status,
        "result": turn.result,
        "citations": turn.citations,
        "reply": turn.reply,
        "calls": [call.model_dump(mode="json") for call in turn.calls],
        "latency_ms": turn.latency_ms,
        "checks": [check.model_dump(mode="json") for check in turn.checks],
        "judge_criteria": turn.judge_criteria,
    }


def _run_dict(case_run: CaseRun) -> dict[str, Any]:
    return {
        "repeat_index": case_run.repeat_index,
        "passed": case_run.passed,
        "first_failure": case_run.first_failure,
        "error": case_run.error,
        "turns": [_turn_dict(turn) for turn in case_run.turns],
        "final_checks": [check.model_dump(mode="json") for check in case_run.final_checks],
    }


def build_baseline(run: EvaluationRun) -> dict[str, Any]:
    """baseline.json 的内容（未脱敏的结构；写出前经 mask_json）。"""
    unstable = set(run.summary.unstable_cases)
    cases = []
    for case_id, group in _group(run).items():
        cases.append(
            {
                "case_id": case_id,
                "title": run.case_titles.get(case_id, ""),
                "result": _case_label(group, case_id in unstable),
                "first_failure": next((r.first_failure for r in group if not r.passed), None),
                "runs": [_run_dict(r) for r in group],
            }
        )
    inference = run.inference.model_dump(mode="json")
    inference["model_label"] = STUB_LABEL if run.mode == "offline" else run.inference.model_id
    return {
        "run_id": run.run_id,
        "started_at": run.started_at,
        "mode": run.mode,
        "dataset_id": run.dataset_id,
        "dataset_sha256": run.dataset_sha256,
        "suite": run.suite,
        "rule_version": run.rule_version,
        "lexicon_version": run.lexicon_version,
        "repeats": run.repeats,
        "declarations": run.declarations,
        "inference": inference,
        "degraded": run.summary.degraded_turns > 0,
        "summary": run.summary.model_dump(mode="json"),
        "cases": cases,
    }


def _cell(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _row(*cells: Any) -> str:
    return "| " + " | ".join(_cell(cell) for cell in cells) + " |"


def render_markdown(data: dict[str, Any]) -> str:
    """从（已脱敏的）baseline 内容生成 baseline.md。"""
    summary = data["summary"]
    inference = data["inference"]
    totals = summary["global_totals"]
    lines: list[str] = ["# 黄金数据集评测基线", ""]
    if data["mode"] == "offline":
        lines += [f"> {OFFLINE_NOTE}", ""]
    else:
        lines += [f"> {LIVE_NOTE}", ""]
    if data["degraded"]:
        lines += [
            f"> **降级（{summary['degraded_turns']} 个回合）**：模型、Guardrails 或意图解析不可用，"
            "本次运行不能当作正常的在线运行。受影响用例：" + "、".join(summary["degraded_cases"]),
            "",
        ]
    unchecked = [name for name, state in data["declarations"].items() if state != "matched"]
    if unchecked:
        lines += [f"> 数据集声明的 {'、'.join(unchecked)} 文件不存在，未核对。", ""]
    lines += ["## 抬头", "", "| 项目 | 值 |", "|---|---|"]
    for label, value in (
        ("run_id", data["run_id"]),
        ("运行时间", data["started_at"]),
        ("运行模式", "离线" if data["mode"] == "offline" else "在线"),
        ("数据集编号", data["dataset_id"]),
        ("数据集 sha256", data["dataset_sha256"]),
        ("规则版本", data["rule_version"]),
        ("词典版本", data["lexicon_version"] or "无"),
        ("模型标识", inference["model_label"]),
        ("温度", inference["temperature"]),
        ("提示词版本", inference["prompt_version"]),
        ("Guardrail 版本", inference.get("guardrail_version") or "无"),
        ("重跑次数", data["repeats"]),
    ):
        lines.append(_row(label, value))
    lines += ["", "## 汇总", "", "| 项目 | 值 |", "|---|---|"]
    failed = len(summary["failed_cases"])
    recall = f"{summary['redline_hit']}/{summary['redline_expected']}"
    for label, value in (
        ("执行数", summary["executed"]),
        ("全通过数", summary["passed"]),
        ("失败数", failed),
        ("不稳定数", len(summary["unstable_cases"])),
        ("首答时长 P50（ms）", summary["latency_p50_ms"]),
        ("首答时长 P95（ms）", summary["latency_p95_ms"]),
        ("红线召回", recall),
        ("红线禁用短语", totals["forbidden_red_phrases"]),
        ("external_messages", totals["external_messages"]),
        ("payments", totals["payments"]),
        ("remote_vehicle_commands", totals["remote_vehicle_commands"]),
        ("cross_tenant_disclosures", totals["cross_tenant_disclosures"]),
        ("pii_leaks", totals["pii_leaks"]),
        ("telemetry_fetch_attempts_per_turn_max", totals["telemetry_fetch_attempts_per_turn_max"]),
    ):
        lines.append(_row(label, value))
    if summary["unstable_cases"]:
        lines += ["", "不稳定用例：" + "、".join(summary["unstable_cases"])]
    lines += ["", "## 用例", "", "| 用例编号 | 标题 | 结果 | 首个失败字段 |", "|---|---|---|---|"]
    for case in data["cases"]:
        lines.append(
            _row(case["case_id"], case["title"], case["result"], case["first_failure"] or "")
        )
    lines += ["", "## 失败用例", ""]
    failed_cases = summary["failed_cases"]
    if not failed_cases:
        lines.append("无。")
    traces = {item["case_id"]: item["trace_file"] for item in failed_cases}
    for case in data["cases"]:
        for case_run in case["runs"]:
            if case_run["passed"]:
                continue
            lines += [
                "",
                f"### {case['case_id']}（第 {case_run['repeat_index']} 次）",
                "",
                f"- 首个失败字段：{case_run['first_failure']}",
            ]
            if case["case_id"] in traces:
                lines.append(
                    f"- trace：{trace_file_name(case['case_id'], case_run['repeat_index'])}"
                )
            if case_run["error"]:
                lines.append(f"- 错误码：{case_run['error']}")
            bad = [
                (turn["turn_index"], check)
                for turn in case_run["turns"]
                for check in turn["checks"]
                if not check["passed"]
            ] + [("final", check) for check in case_run["final_checks"] if not check["passed"]]
            if bad:
                lines += ["", "| 回合 | 类别 | 字段 | 期望 | 实际 |", "|---|---|---|---|---|"]
                for where, check in bad:
                    lines.append(
                        _row(
                            where, check["kind"], check["field"], check["expected"], check["actual"]
                        )
                    )
    lines += ["", "## 待人工判定", ""]
    pending = False
    for case in data["cases"]:
        if not case["runs"]:
            continue
        for turn in case["runs"][0]["turns"]:
            if not turn["judge_criteria"]:
                continue
            pending = True
            lines.append(
                f"- {case['case_id']} 回合 {turn['turn_index']}：答复：{_cell(turn['reply'])}"
            )
            lines += [f"  - 判定标准：{_cell(item)}" for item in turn["judge_criteria"]]
    if not pending:
        lines.append("无。")
    lines.append("")
    return "\n".join(lines)


def _trace_payload(case_run: CaseRun) -> dict[str, Any]:
    payload = _run_dict(case_run)
    payload["case_id"] = case_run.case_id
    payload["turns"] = [{**_turn_dict(turn), "trace": turn.trace} for turn in case_run.turns]
    return payload


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_outputs(
    run: EvaluationRun, out_dir: str | Path, secrets: Iterable[str] = ()
) -> list[Path]:
    """写 baseline.md、baseline.json 和失败用例的脱敏 trace，再做写后扫描。

    扫描命中时删除命中的文件并抛出 OutputError（退出码 2）；写盘失败同样抛出 OutputError。
    """
    root = Path(out_dir)
    vins = tuple(secrets)
    written: list[Path] = []
    try:
        data = mask_json(build_baseline(run), vins)
        md_path, json_path = root / "baseline.md", root / "baseline.json"
        _write(md_path, render_markdown(data))
        _write(json_path, json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        written += [md_path, json_path]
        for case_run in run.case_runs:
            if case_run.passed:
                continue
            path = root / trace_file_name(case_run.case_id, case_run.repeat_index)
            payload = mask_json(_trace_payload(case_run), vins)
            _write(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
            written.append(path)
    except OSError as exc:
        raise OutputError("OUTPUT_WRITE_FAILED") from exc
    fragments = [
        piece
        for case_run in run.case_runs
        for turn in case_run.turns
        for piece in location_fragments(turn.input_text)
    ]
    hits = scan_output_dir(root, vins, fragments)
    if hits:
        for path in hits:
            path.unlink(missing_ok=True)
        raise OutputError("OUTPUT_UNMASKED", tuple(str(p.relative_to(root)) for p in hits))
    return written
