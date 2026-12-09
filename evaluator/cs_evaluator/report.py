"""控制台汇总与结果文件（BR6.2、BR6.5、BR5.4；NFR7.11 至 NFR7.16）。

时间戳用固定东八区偏移，不依赖系统时区数据库（NFR4.1）。
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .models import EvalRun
from .stats import latency_stats

CST = timezone(timedelta(hours=8))
UNCHECKED_ASSERTIONS = "external_messages、payments、remote_vehicle_commands"


def cst_timestamp() -> str:
    return datetime.now(CST).isoformat(timespec="seconds")


def run_latency_stats(run: EvalRun) -> dict[str, Any]:
    traces = [o.trace for r in run.results for o in r.turn_outcomes]
    return latency_stats(traces)


def _value(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _case_label(result: Any, repeat: int) -> str:
    suffix = f"（第 {result.repeat_index} 次）" if repeat > 1 else ""
    return f"{result.eval_case_id}{suffix}"


def _latency_line(group: dict[str, Any]) -> str:
    if group["count"] == 0:
        figures = "回合数 0"
    else:
        figures = f"回合数 {group['count']}  P50 {group['p50']}  P95 {group['p95']}"
    note = f"  （{group['note']}）" if group["note"] else ""
    return f"  {group['name']}  {figures}{note}"


def render_console(run: EvalRun, unregistered_tools: list[str]) -> str:
    rule_version = run.rule_version or "未知"
    total = len(run.results)
    passed = sum(1 for r in run.results if r.passed)
    lines = [
        f"评测数据集：{run.dataset_id}    规则版本：{rule_version}    后端：{run.base_url}",
        f"执行数：{total}    全通过数：{passed}    失败：{total - passed}",
        "",
        "失败用例",
    ]
    failed = [r for r in run.results if not r.passed]
    if not failed:
        lines.append("  （无）")
    for result in failed:
        unstable = "  不稳定" if result.eval_case_id in run.unstable else ""
        lines.append(
            f"  {_case_label(result, run.repeat)}  首个失败字段 {result.first_failed_field}{unstable}"
        )
        for number, failure in enumerate(result.failures, start=1):
            trace = f"   trace_id {failure.trace_id}" if failure.trace_id else ""
            lines.append(
                f"    {number}. {failure.field}   期望 {_value(failure.expected)}"
                f"   实际 {_value(failure.actual)}{trace}"
            )
    stable_notes = [(cid, notes) for cid, notes in run.unstable.items()]
    if stable_notes:
        lines += ["", "不稳定的用例（重复运行结果不一致）"]
        for case_id, notes in stable_notes:
            lines.append(f"  {case_id}  不稳定")
            lines.extend(f"    {note}" for note in notes)

    lines += ["", "每例耗时（毫秒）"]
    for result in run.results:
        lines.append(f"  {_case_label(result, run.repeat)}  {result.latency_ms}")

    stats = run_latency_stats(run)
    lines += ["", "延迟统计（毫秒，取自响应 trace.latency_ms，只输出不判定）"]
    lines.extend(_latency_line(group) for group in stats["routes"])
    lines.append(_latency_line(stats["model_called"]))
    lines.append(_latency_line(stats["no_model"]))

    lines += ["", "人工核对（文字判据，不计入通过数）"]
    review_lines: list[str] = []
    for result in run.results:
        for outcome in result.turn_outcomes:
            if not outcome.review_items:
                continue
            review_lines.append(f"  {_case_label(result, run.repeat)} 第 {outcome.turn_index} 轮")
            for item in outcome.review_items:
                review_lines.append(f"    判据：{item.criterion}")
                review_lines.append(f"    回复：{item.reply}")
    lines.extend(review_lines or ["  （无）"])

    lines += [
        "",
        "未检查的项目",
        f"  全局断言：{UNCHECKED_ASSERTIONS}（trace 里没有对应信息）",
        "  final_state.new_appointments：第一天由后端固定为 0，只是形式核对",
    ]
    if unregistered_tools:
        lines.append(f"出现未登记的工具名：{'、'.join(unregistered_tools)}")
    return "\n".join(lines) + "\n"


def build_result_document(run: EvalRun) -> dict[str, Any]:
    return {
        "run_id": run.run_id,
        "config_version": run.config_version,
        "dataset_id": run.dataset_id,
        "rule_version": run.rule_version,
        "base_url": run.base_url,
        "repeat": run.repeat,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "latency_stats": run_latency_stats(run),
        "unstable": run.unstable,
        "results": [asdict(result) for result in run.results],
    }


def write_result_file(run: EvalRun, path: Path | str) -> str | None:
    """写结果文件；失败时返回要提示的文字，不抛出，不影响评测结论（BR6.5）。"""
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(build_result_document(run), ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as exc:
        return f"结果文件写入失败（{target}）：{exc.strerror or exc}"
    return None
