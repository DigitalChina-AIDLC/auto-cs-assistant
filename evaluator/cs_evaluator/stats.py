"""延迟统计（NFR7.3、NFR7.4）：最近秩百分位，按 trace.route 分组并给出两行合计。"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

MODEL_ROUTES = ("clarify", "triage", "handoff", "roadside")
NO_MODEL_ROUTES = ("guard_blocked",)
MIXED_ROUTES = ("red_line", "error")
MIN_SAMPLES = 40
LABEL_MODEL = "调用了模型的回合"
LABEL_NO_MODEL = "确定不调用模型的回合"
NOTE_MIXED = "混合"
NOTE_FEW = "样本不足 40，仅供参考"
NOTE_NONE = "无样本"


def percentile(samples: list[int | float], pct: int) -> int | float | None:
    """最近秩法：升序后取第 ceil(pct × n / 100) 个（从 1 数）；无样本返回 None。"""
    n = len(samples)
    if n == 0:
        return None
    rank = max(1, (pct * n + 99) // 100)
    return sorted(samples)[rank - 1]


def _group(name: str, samples: list[int | float], *, mixed: bool = False) -> dict[str, Any]:
    notes = []
    if mixed:
        notes.append(NOTE_MIXED)
    if not samples:
        notes.append(NOTE_NONE)
    elif len(samples) < MIN_SAMPLES:
        notes.append(NOTE_FEW)
    return {
        "name": name,
        "count": len(samples),
        "p50": percentile(samples, 50),
        "p95": percentile(samples, 95),
        "note": "；".join(notes),
    }


def collect_samples(traces: Iterable[dict | None]) -> list[tuple[str, int | float]]:
    """从各回合的 trace 取（route, latency_ms）；没有 trace 或缺字段的回合不进入样本。"""
    samples: list[tuple[str, int | float]] = []
    for trace in traces:
        if not isinstance(trace, dict):
            continue
        route, latency = trace.get("route"), trace.get("latency_ms")
        if not isinstance(route, str) or isinstance(latency, bool):
            continue
        if not isinstance(latency, int | float):
            continue
        samples.append((route, latency))
    return samples


def latency_stats(traces: Iterable[dict | None]) -> dict[str, Any]:
    samples = collect_samples(traces)
    by_route: dict[str, list[int | float]] = {}
    for route, latency in samples:
        by_route.setdefault(route, []).append(latency)
    routes = [
        _group(route, by_route[route], mixed=route in MIXED_ROUTES) for route in sorted(by_route)
    ]
    model = [v for r in MODEL_ROUTES for v in by_route.get(r, [])]
    no_model = [v for r in NO_MODEL_ROUTES for v in by_route.get(r, [])]
    return {
        "routes": routes,
        "model_called": _group(LABEL_MODEL, model),
        "no_model": _group(LABEL_NO_MODEL, no_model),
    }
