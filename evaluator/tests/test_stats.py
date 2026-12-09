from cs_evaluator.stats import NOTE_FEW, NOTE_MIXED, NOTE_NONE, latency_stats, percentile


def _trace(route, latency):
    return {"route": route, "latency_ms": latency}


def test_percentile_one_to_forty():
    samples = list(range(1, 41))
    assert percentile(samples, 50) == 20
    assert percentile(samples, 95) == 38


def test_percentile_single_value():
    assert percentile([7], 50) == 7
    assert percentile([7], 95) == 7


def test_percentile_four_values():
    samples = [40, 10, 30, 20]
    assert percentile(samples, 50) == 20
    assert percentile(samples, 95) == 40


def test_percentile_empty_is_none():
    assert percentile([], 50) is None


def test_forty_samples_not_marked_and_thirty_nine_marked():
    stats40 = latency_stats([_trace("triage", v) for v in range(1, 41)])
    assert stats40["model_called"]["count"] == 40
    assert stats40["model_called"]["note"] == ""
    assert stats40["model_called"]["p50"] == 20 and stats40["model_called"]["p95"] == 38
    stats39 = latency_stats([_trace("triage", v) for v in range(1, 40)])
    assert stats39["model_called"]["note"] == NOTE_FEW


def test_groups_and_totals():
    traces = [
        _trace("clarify", 100),
        _trace("triage", 200),
        _trace("handoff", 300),
        _trace("roadside", 400),
        _trace("guard_blocked", 5),
        _trace("guard_blocked", 7),
        _trace("red_line", 9000),
        _trace("error", 8000),
    ]
    stats = latency_stats(traces)
    names = [g["name"] for g in stats["routes"]]
    assert names == sorted(names) and "guard_blocked" in names
    assert stats["model_called"]["count"] == 4
    assert stats["no_model"]["count"] == 2
    by_name = {g["name"]: g for g in stats["routes"]}
    assert NOTE_MIXED in by_name["red_line"]["note"]
    assert NOTE_MIXED in by_name["error"]["note"]
    assert NOTE_MIXED not in by_name["triage"]["note"]
    # red_line 与 error 不并入任何合计
    assert stats["model_called"]["p95"] == 400
    assert stats["no_model"]["p95"] == 7


def test_turns_without_trace_are_excluded():
    stats = latency_stats([None, {}, {"route": "triage"}, _trace("triage", 10)])
    assert stats["model_called"]["count"] == 1
    assert [g["count"] for g in stats["routes"]] == [1]


def test_no_samples_marked():
    stats = latency_stats([])
    assert stats["model_called"]["note"] == NOTE_NONE
    assert stats["model_called"]["p50"] is None
    assert stats["no_model"]["note"] == NOTE_NONE
    assert stats["routes"] == []
