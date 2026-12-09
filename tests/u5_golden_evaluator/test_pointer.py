"""BR3.1、NFR8.3：JSON Pointer 取值和深度比较。"""

from __future__ import annotations

from autocs_evaluator.pointer import MISSING, deep_equal, resolve

DOC = {"a": {"b": [10, {"c": None}]}, "x/y": 1, "m~n": 2, "flag": True}


def test_missing_path_is_not_null() -> None:
    assert resolve(DOC, "/a/nope") is MISSING
    assert not deep_equal(None, resolve(DOC, "/a/nope"))
    assert deep_equal(None, resolve(DOC, "/a/b/1/c"))


def test_missing_for_bad_array_index_and_scalar_descent() -> None:
    assert resolve(DOC, "/a/b/9") is MISSING
    assert resolve(DOC, "/a/b/01") is MISSING
    assert resolve(DOC, "/flag/z") is MISSING
    assert resolve(DOC, "a/b") is MISSING


def test_escapes_and_array_index() -> None:
    assert resolve(DOC, "/x~1y") == 1
    assert resolve(DOC, "/m~0n") == 2
    assert resolve(DOC, "/a/b/0") == 10
    assert resolve(DOC, "") is DOC


def test_bool_never_equals_number() -> None:
    assert not deep_equal(True, 1)
    assert not deep_equal(0, False)
    assert deep_equal(True, True)


def test_numbers_compare_by_value() -> None:
    assert deep_equal(11.1, 11.10)
    assert deep_equal(2, 2.0)
    assert not deep_equal(2, 3)


def test_datetimes_compare_by_instant() -> None:
    assert deep_equal("2026-12-03T08:28:00+08:00", "2026-12-03T00:28:00+00:00")
    assert not deep_equal("2026-12-03T08:28:00+08:00", "2026-12-03T08:28:00+00:00")


def test_strings_without_timezone_compare_literally() -> None:
    assert not deep_equal("2026-12-03T08:28:00", "2026-12-03T00:28:00+00:00")
    assert deep_equal("RED", "RED")
    assert not deep_equal("RED", "red")


def test_nested_structures() -> None:
    assert deep_equal({"a": [1, {"b": True}]}, {"a": [1.0, {"b": True}]})
    assert not deep_equal({"a": 1}, {"a": 1, "b": 2})
    assert not deep_equal([1, 2], [1])
    assert not deep_equal({"a": True}, {"a": 1})
